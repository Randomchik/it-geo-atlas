"""Compact, append-only placement helpers for the six-level Atlas map."""
import argparse
import copy
import html
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from atlas_tools.geography import _center, _is_visible
from atlas_tools.topology import Architecture

ROOT = Path(__file__).resolve().parents[1]
GRID = {"origin": [104, 100], "columnStep": 2048, "rowStep": 1200,
        "width": 1840, "height": 1040, "columns": 4, "maxLod": 5}
V2_GRID = {"origin": [104, 100], "columnStep": 2048, "rowStep": 1200,
           "width": 1840, "height": 1040, "center": [2, 2], "maxLod": 5}
STANDARD_DOMAINS = {"client", "identity", "edge", "network", "application", "concurrency",
                    "messaging", "processing", "storage", "telemetry", "runtime", "isolation",
                    "execution", "hardware", "infrastructure", "orchestration", "capacity", "build"}


def _layout(registry):
    compact = registry.get("compact") if isinstance(registry, dict) else None
    if compact is None:
        return None
    if not isinstance(compact, dict) or compact.get("version") not in (1, 2):
        raise ValueError("compact.version должен быть 1 или 2")
    if compact.get("version") == 2:
        supplied = compact.get("layout", {})
        if not isinstance(supplied, dict) or any(supplied.get(key, value) != value
                                                  for key, value in V2_GRID.items()):
            raise ValueError("compact v2 использует закреплённую сетку 1840×1040 / 2048×1200")
        layout = dict(V2_GRID)
    else:
        layout = compact.get("layout", GRID)
    if not isinstance(layout, dict):
        raise ValueError("compact.layout должен быть объектом")
    return compact, layout


def _key_parts(key):
    match = re.fullmatch(r"([a-zA-Z0-9_-]+)\.(\d+)/(\d+)", key) if isinstance(key, str) else None
    if not match or int(match[3]) < 1:
        raise ValueError(f"Некорректный адрес compact slot: {key!r}")
    return match[1], int(match[2]), int(match[3])


def _slot_xy(col, row, layout, version):
    if version == 2:
        return 104 + col*2048 + (row % 2)*1024, 100 + row*1200
    ox, oy = layout.get("origin", GRID["origin"])
    sx, sy = layout.get("columnStep", 2048), layout.get("rowStep", 1200)
    return float(ox) + col * float(sx), float(oy) + row * float(sy)


def _hex_neighbors(col, row):
    parity = row % 2
    return ((col-1, row), (col+1, row), (col-1+parity, row-1),
            (col+parity, row-1), (col-1+parity, row+1), (col+parity, row+1))


def _hex_distances(origins):
    from collections import deque
    distance = {tuple(point): 0 for point in origins}
    queue = deque(distance)
    while queue:
        col, row = queue.popleft()
        yield (col, row), distance[(col, row)]
        next_distance = distance[(col, row)] + 1
        for point in _hex_neighbors(col, row):
            if point not in distance:
                distance[point] = next_distance
                queue.append(point)


def _rebuild_v2(tree, registry):
    from scripts.geo10.overview import rebuild
    rebuild(tree, registry)


def _return_to_overview(root, lod, back_id):
    fit_ids = ([f"atlas-map-fit-{lod}", "atlas-map-fit-0", "atlas-map-fit"] if lod == 0
               else [f"atlas-map-fit-{lod}"])
    objects = {item.get("id"): item for item in root.findall("object")}
    fit = next((objects.get(uid) for uid in fit_ids if objects.get(uid) is not None), None)
    back = objects.get(back_id)
    box = _viewbox(fit) if fit is not None else None
    if back is None or box is None:
        raise ValueError(f"Нет whole-map viewbox для L{lod}")
    box = dict(box, atlasLod=f"lod-{lod}")
    _set_viewbox(back, box)


def validate(data: bytes, registry: dict):
    """Raise ValueError for invalid compact metadata or placements; legacy maps pass."""
    result = _layout(registry)
    if result is None:
        return {"enabled": False, "errors": []}
    compact, layout = result
    version = compact["version"]
    slots, addresses = compact.get("slots"), compact.get("addresses")
    if not isinstance(slots, dict) or not isinstance(addresses, dict):
        raise ValueError("compact требует объекты slots и addresses")
    required = ({"origin", "columnStep", "rowStep", "width", "height", "maxLod"}
                if version == 2 else
                {"origin", "columnStep", "rowStep", "width", "height", "columns", "maxLod"})
    if not required <= layout.keys():
        raise ValueError("compact.layout не содержит параметры сетки")
    try:
        ox, oy = layout["origin"]
        step_x, step_y = layout["columnStep"], layout["rowStep"]
        width, height = layout["width"], layout["height"]
        columns, max_lod = layout.get("columns", 0), layout["maxLod"]
        if not all(math.isfinite(v) and v > 0 for v in (step_x, step_y, width, height)):
            raise ValueError
        if (type(max_lod) is not int or max_lod < 1 or
                (version == 1 and (type(columns) is not int or columns < 1)) or
                not all(math.isfinite(v) for v in (ox, oy)) or step_x < width or step_y < height):
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError("Некорректные параметры compact.layout")
    domains = {d["id"] for d in registry["domains"]}
    directions = compact.get("directions")
    if version == 2:
        if (not isinstance(directions, dict) or not STANDARD_DOMAINS <= set(directions)
                or not domains <= set(directions)):
            raise ValueError("compact.version 2 требует 18 стандартных directions и направление каждого домена")
        for domain, degree in directions.items():
            if isinstance(degree, bool) or not isinstance(degree, (int, float)) or not math.isfinite(degree) or not 0 <= degree < 360:
                raise ValueError(f"Некорректное направление домена {domain}")
    arch = Architecture(data)
    if version == 2:
        for lod in range(6):
            map_id, layer_id = f"map-{lod}", f"layer-{lod}"
            if map_id not in arch.cells or arch.cells[map_id].get("value", "").startswith(f"map-{lod} · ") is False:
                raise ValueError(f"Нет обязательного слоя {map_id} с подписью map-{lod} · …")
            if layer_id not in arch.cells:
                raise ValueError(f"Нет semantic layer {layer_id}")
            if any(arch.cells[uid].get("parent") != "0" for uid in (map_id, layer_id)):
                raise ValueError(f"{map_id} и {layer_id} должны быть одноранговыми корневыми слоями")
            if not arch.cells[layer_id].get("value", "").startswith(f"lod-{lod} · "):
                raise ValueError(f"Нет обязательного semantic layer label lod-{lod} · …")
        for uid, obj in arch.objects.items():
            source, why = obj.get("atlasSource"), obj.get("atlasWhy")
            if source is None and why is None:
                continue
            if not isinstance(source, str) or not source or not isinstance(why, str) or not why.strip():
                raise ValueError(f"Portal {uid} requires atlasSource and atlasWhy")
            if source not in arch.cells or arch.cells[source].get("vertex") != "1":
                raise ValueError(f"Portal {uid} references missing figure atlasSource={source}")
            if source in arch.links or arch.levels.get(source) != arch.levels.get(uid):
                raise ValueError(f"Portal {uid} atlasSource must be a non-navigation figure in its semantic LOD")
            if compact.get("homes"):
                addr = addresses.get(source)
                if not addr or addr not in slots:
                    raise ValueError(f"Переход {uid} требует адреса участника {source}")
                x, y = _center(uid, arch)
                left, top = _slot_xy(*slots[addr], layout, version)
                if not (left <= x <= left+width and top <= y <= top+height):
                    raise ValueError(f"Переход {uid} вне кадра {addr} участника {source}")
                if not obj.get("link", "").startswith("data:action/json,"):
                    raise ValueError(f"Нет адреса цели у {uid}")
                payload = json.loads(obj.get("link").split(",",1)[1])
                box = payload.get("actions", [{}])[-1].get("viewbox", {})
                if not any(box.get("atlasLod") == f"lod-{_key_parts(key)[1]}" and
                           (box.get("x"),box.get("y")) == _slot_xy(*pos,layout,version)
                           for key,pos in slots.items()):
                    raise ValueError(f"У {uid} нет целевого кадра")
            if not why.strip().endswith("?"):
                raise ValueError(f"Portal {uid} atlasWhy must be a question")
    for key, value in slots.items():
        domain, lod, number = _key_parts(key)
        if (not isinstance(value, list) or len(value) != 2 or
                any(type(v) is not int or (version == 1 and v < 0) for v in value)):
            raise ValueError(f"compact.slots[{key}] должен быть [column,row]")
        col, row = value
        if domain not in domains or lod > max_lod or (version == 1 and col >= columns):
            raise ValueError(f"compact slot {key} за пределами сетки")
    for uid, address in addresses.items():
        if uid not in arch.cells or arch.cells[uid].get("vertex") != "1":
            raise ValueError(f"compact address {uid} не указывает на фигуру")
        if not isinstance(address, str) or address not in slots:
            raise ValueError(f"compact address {uid} указывает на неизвестный slot {address!r}")
        _, lod, _ = _key_parts(address)
        if arch.levels.get(uid) != lod:
            raise ValueError(f"compact address {uid}: LOD XML не совпадает с {address}")
        col, row = slots[address]
        x, y = _center(uid, arch)
        left, top = _slot_xy(col, row, layout, version)
        geometry = arch.cells[uid].find("mxGeometry")
        item_w, item_h = float(geometry.get("width", 0)), float(geometry.get("height", 0))
        if not (left - 1 <= x-item_w/2 and x+item_w/2 <= left + float(width) + 1 and
                top - 1 <= y-item_h/2 and y+item_h/2 <= top + float(height) + 1):
            raise ValueError(f"Фигура {uid} вышла из закреплённого кадра {address}; отдельная миграция нужна")
    reservations = compact.get("reservations", {})
    if not isinstance(reservations, dict):
        raise ValueError("compact.reservations должен быть объектом")
    objects = arch.objects
    for address, booking in reservations.items():
        if address not in slots or not isinstance(booking, dict):
            raise ValueError(f"Reservation для неизвестного slot {address}")
        domain, lod, _ = _key_parts(address)
        col, row = slots[address]
        if booking.get("lod") != lod or booking.get("column") != col or booking.get("row") != row:
            raise ValueError(f"Reservation metadata не совпадает со slot {address}")
        base = f"{domain}-{lod}-{_key_parts(address)[2]}"
        go = objects.get(booking.get("go", f"go-{base}"))
        section = objects.get(booking.get("section", f"section-{base}"))
        back = objects.get(booking.get("back", f"link-home-{base}"))
        if any(node is None for node in (go, section, back)):
            raise ValueError(f"Reservation {address} требует go/section/home кнопки")
        box = _viewbox(go)
        if not box or box.get("atlasLod") != f"lod-{lod}":
            raise ValueError(f"go для {address} не открывает нужный LOD")
        expected_x, expected_y = _slot_xy(col, row, layout, version)
        if abs(float(box.get("x", math.inf))-expected_x) > 1 or abs(float(box.get("y", math.inf))-expected_y) > 1:
            raise ValueError(f"go для {address} смещён относительно своего кадра")
        home = _viewbox(back)
        if (not home or home.get("atlasLod") != f"lod-{lod}" or
                (version == 1 and (home.get("x"), home.get("y")) != (0, -1300))):
            raise ValueError(f"Кнопка возврата {address} не возвращает в обзор L{lod}")
    return {"enabled": True, "addresses": len(addresses), "slots": len(slots)}


def _rectangles(data, *, content_only=False):
    arch = Architecture(data)
    for uid, cell in arch.cells.items():
        if content_only and arch.objects[uid].get("link"):
            continue
        geometry = cell.find("mxGeometry")
        if arch.levels.get(uid) is None or cell.get("vertex") != "1" or geometry is None or not _is_visible(uid, arch):
            continue
        try:
            width, height = float(geometry.get("width", 0)), float(geometry.get("height", 0))
            x, y = _center(uid, arch)
        except (TypeError, ValueError):
            continue
        if width > 0 and height > 0:
            yield arch.levels[uid], uid, x-width/2, y-height/2, width, height


def _union_area(rects):
    events = []
    for left, top, right, bottom in rects:
        events.extend(((left, 1, top, bottom), (right, -1, top, bottom)))
    total, previous, active = 0.0, None, []
    for x, delta, top, bottom in sorted(events):
        if previous is not None and x > previous:
            covered = 0.0
            end = -math.inf
            for a, b in sorted(active):
                covered += max(0, b - max(a, end))
                end = max(end, b)
            total += (x-previous) * covered
        if delta > 0:
            active.append((top, bottom))
        else:
            active.remove((top, bottom))
        previous = x
    return total


def density(data: bytes, registry: dict, additions=None):
    """Return whole-layer bounds, occupied union area, fill and projected fit."""
    configured = _layout(registry)
    compact = configured[0] if configured else {"addresses": {}}
    addressed = set(compact.get("addresses", {}))
    rows = [r for r in _rectangles(data, content_only=True) if r[1] in addressed]
    objects = Architecture(data).objects
    if additions:
        for item in additions:
            lod, x, y, width, height = (item[k] for k in ("lod", "x", "y", "width", "height"))
            if not all(math.isfinite(v) for v in (x, y, width, height)) or min(width, height) <= 0 or not 0 <= lod <= 5:
                raise ValueError("Некорректные границы прогноза плотности")
            rows.append((lod, item.get("id", "<planned>"), x, y, width, height))
    layers = {}
    for lod in sorted({r[0] for r in rows} | {r["lod"] for r in additions or []}):
        layer = [r for r in rows if r[0] == lod]
        if not layer:
            continue
        left = min(r[2] for r in layer); top = min(r[3] for r in layer)
        right = max(r[2]+r[4] for r in layer); bottom = max(r[3]+r[5] for r in layer)
        area = _union_area([(r[2], r[3], r[2]+r[4], r[3]+r[5]) for r in layer])
        button = objects.get(f"atlas-map-fit-{lod}" if lod else "atlas-map-fit")
        fit = (_viewbox(button) if button is not None else None) or {}
        fit_x, fit_y = fit.get("x", -40), fit.get("y", -1320)
        fit_w = max(fit.get("width", 0), right-fit_x+28)
        fit_h = max(fit.get("height", 0), bottom-fit_y+28)
        layers[str(lod)] = {"lod": lod, "figures": len(layer), "bounds": [left, top, right, bottom],
                            "width": right-left, "height": bottom-top, "occupiedArea": area,
                            "fillPercent": 100*area/((right-left)*(bottom-top)) if right > left and bottom > top else 0,
                            "wholeLayer": {"x": fit_x, "y": fit_y, "width": fit_w, "height": fit_h}}
    return {"layers": layers}


def plan(data: bytes, registry: dict, domain: str, lod: int, width: float, height: float, gap: float = 40):
    configured = _layout(registry)
    if configured is None:
        raise ValueError("Для авторазмещения нужен geography.json с compact")
    compact, layout = configured
    slots = compact["slots"]
    if not any(d.get("id") == domain for d in registry.get("domains", [])):
        raise ValueError(f"Неизвестный домен {domain}")
    if type(lod) is not int or not 0 <= lod <= layout.get("maxLod", 5):
        raise ValueError("LOD вне compact-сетки")
    if not all(math.isfinite(float(v)) and float(v) > 0 for v in (width, height)) or not math.isfinite(gap) or gap < 0:
        raise ValueError("Размеры должны быть положительными, gap неотрицательным")
    if width > layout["width"] or height > layout["height"]:
        raise ValueError("Размеры выходят за границы кадра")
    keys = [key for key in slots if _key_parts(key)[:2] == (domain, lod)]
    version = compact["version"]
    rectangles = list(_rectangles(data))
    skipped_rows = []
    if version == 2:
        occupied = {tuple(pos) for key, pos in slots.items() if _key_parts(key)[1] == lod}
        angle = math.radians(compact["directions"][domain])
        dc, dr = math.sin(angle), -math.cos(angle)
        own = [pos for key, pos in slots.items() if _key_parts(key)[:2] == (domain, lod)]
        same_domain = [pos for key, pos in slots.items() if _key_parts(key)[0] == domain]
        if own:
            origins = own
            preferred_radius = max((col-2)*dc + (row-2)*dr for col, row in own) + 1
        elif same_domain:
            radius = max(0.0, max((col-2)*dc + (row-2)*dr for col, row in same_domain)) + 1
            origins = [(round(2+dc*radius), round(2+dr*radius))]
            preferred_radius = radius
        else:
            origins = [(2, 2)]
            preferred_radius = None
        distances = _hex_distances(origins)
        candidates = []
        for (col, row), ring in distances:
            if candidates and ring > candidates[0][0]:
                break
            if (ring == 0 and (own or not same_domain)) or (col, row) in occupied:
                continue
            x0, y0 = _slot_xy(col, row, layout, version)
            projection = (col+0.5*(row%2)-2)*dc + (row-2)*dr
            if projection < 0:
                continue
            overlap = [uid for level, uid, left, top, w, h in rectangles
                       if level == lod and left < x0+width+gap and left+w+gap > x0
                       and top < y0+height+gap and top+h+gap > y0]
            if not overlap:
                cross = abs((col+0.5*(row%2)-2)*dr - (row-2)*dc)
                expansion = (math.atan2(cross, projection) if preferred_radius is None
                             else abs(projection - preferred_radius))
                candidates.append((ring, expansion, cross, col, row, x0, y0))
        if not candidates:
            raise ValueError("Не найдено свободное место в географии map")
        _, _, _, column, row, x, y = min(candidates)
    else:
        column = _domain_column(registry, compact, domain, lod, layout)
        occupied_rows = {slots[key][1] for key in slots if _key_parts(key)[1] == lod and slots[key][0] == column}
        ox, oy = layout.get("origin", GRID["origin"])
        step_x, step_y = layout.get("columnStep", 2048), layout.get("rowStep", 1200)
        x = ox + column*step_x
        row = 0
        while True:
            y = oy + row*step_y
            overlap = [uid for level, uid, left, top, w, h in rectangles
                       if level == lod and left < x+width+gap and left+w+gap > x
                       and top < y+height+gap and top+h+gap > y]
            if row not in occupied_rows and not overlap:
                break
            skipped_rows.append({"row": row, "reserved": row in occupied_rows, "figures": overlap})
            row += 1
    slot_number = max((_key_parts(key)[2] for key in keys), default=0)+1
    address = f"{domain}.{lod}/{slot_number}"
    result = {"domain": domain, "lod": lod, "address": address, "column": column,
            "row": row, "x": x, "y": y, "width": width, "height": height,
            "gap": gap, "blockers": [i for r in skipped_rows if not r["reserved"] for i in r["figures"]], "skippedRows": skipped_rows,
            "note": ("Направление домена закреплено; существующие адреса не сдвигаются." if version == 2 else
                     "Ось закреплена. Для переноса между колонками нужна отдельная миграция.")}
    result["projectedWholeLayer"] = density(data, registry, [result])["layers"].get(str(lod))
    return result


def _domain_column(registry, compact, domain, lod, layout):
    # Keep the domain in its existing column across LODs, even where its axis is offset.
    slots = compact["slots"]
    direct = [slots[key][0] for key in slots if _key_parts(key)[:2] == (domain, lod)]
    if direct:
        return direct[0]
    related = [(abs(_key_parts(key)[1]-lod), slots[key][0]) for key in slots if _key_parts(key)[0] == domain]
    if related:
        related.sort()
        return related[0][1]
    axis = next(d["axisX"] for d in registry["domains"] if d["id"] == domain)
    column = math.floor((axis - layout["origin"][0]) / layout["columnStep"])
    if not 0 <= column < layout["columns"] or (axis - layout["origin"][0]) % layout["columnStep"] >= layout["width"]:
        raise ValueError("Ось нового домена должна проходить через рабочую колонку")
    return column


def _mx_cell(element):
    return element if element.tag == "mxCell" else element.find("mxCell")


def _viewbox(element):
    try:
        actions = json.loads(element.get("link", "").split(",", 1)[1])["actions"]
        return actions[-1]["viewbox"]
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def _set_viewbox(element, box):
    payload = json.loads(element.get("link").split(",", 1)[1])
    payload["actions"][-1]["viewbox"] = box
    element.set("link", "data:action/json," + json.dumps(payload, separators=(",", ":")))


def reserve(folder, proposal, title=None):
    """Persist an empty frame and navigation controls in one lesson working copy."""
    geo_path, map_path = folder / "geography.json", folder / "draft.drawio"
    _assert_safe_folder(folder)
    if (folder / "applied.json").exists():
        raise ValueError("Эта копия уже применена. Создайте новую через start")
    if geo_path.is_symlink() or map_path.is_symlink():
        raise ValueError("geography.json и draft.drawio должны быть обычными файлами")
    geo_before = geo_path.read_bytes()
    registry = json.loads(geo_before)
    data = map_path.read_bytes()
    validate(data, registry)
    compact, layout = _layout(registry)
    if compact["version"] == 2:
        return _reserve_v2(folder, proposal, title, registry, data, layout)
    address, lod, col, row = proposal["address"], proposal["lod"], proposal["column"], proposal["row"]
    original = copy.deepcopy(registry)
    current = plan(data, registry, proposal["domain"], lod, proposal["width"], proposal["height"], proposal["gap"])
    if any(current[field] != proposal[field] for field in ("address", "column", "row", "x", "y")):
        raise ValueError("Копия изменилась. Заново выберите свободное место")
    if address in compact["slots"]:
        raise ValueError(f"Кадр уже зарезервирован: {address}")
    tree = ET.fromstring(data)
    diagram = tree.find("diagram[@id='minion-atlas']")
    root = diagram.find("mxGraphModel/root") if diagram is not None else None
    if root is None:
        raise ValueError("Нет листа minion-atlas")
    existing = {element.get("id"): element for element in root if element.get("id")}
    base = f"{address.split('/')[0].replace('.', '-')}-{address.split('/')[1]}"
    go_id, section_id, back_id = f"go-{base}", f"section-{base}", f"link-home-{base}"
    if any(uid in existing for uid in (go_id, section_id, back_id)):
        raise ValueError(f"ID навигации уже заняты для {address}")
    go_template = next((e for e in existing.values() if e.get("id", "").startswith("go-") and _mx_cell(e).get("parent") == f"layer-{lod}"), None)
    section_template = next((e for e in existing.values() if e.get("id", "").startswith("section-") and _mx_cell(e).get("parent") == f"layer-{lod}"), None)
    back_template = next((e for e in existing.values() if e.get("id", "").startswith("link-home-") and _mx_cell(e).get("parent") == f"layer-{lod}"), None)
    if any(item is None for item in (go_template, section_template, back_template)):
        raise ValueError(f"Нет шаблонов навигации на L{lod}")
    go = copy.deepcopy(go_template); go.set("id", go_id)
    section = copy.deepcopy(section_template); section.set("id", section_id)
    back = copy.deepcopy(back_template); back.set("id", back_id)
    safe_title = html.escape(title or "Новая ветвь")
    go.set("label", f"<font color=\"#428375\" style=\"font-size:15px\">{address}</font><br>{safe_title}")
    section.set("label", f"L{lod} &nbsp; / &nbsp; {safe_title}")
    ox, oy = layout.get("origin", GRID["origin"]); sx, sy = layout.get("columnStep", 2048), layout.get("rowStep", 1200)
    x, y = ox+col*sx, oy+row*sy
    vbox = {"x": x, "y": y, "width": layout["width"], "height": layout["height"], "atlasLod": f"lod-{lod}", "smooth": True}
    _set_viewbox(go, vbox)
    _set_viewbox(back, {"x": 0, "y": -1300, "width": 1840, "height": 1040, "atlasLod": f"lod-{lod}", "smooth": True})
    go_cell, section_cell, back_cell = _mx_cell(go), _mx_cell(section), _mx_cell(back)
    go_geo = go_cell.find("mxGeometry")
    section_geo = section_cell.find("mxGeometry")
    back_geo = back_cell.find("mxGeometry")
    overview = [e for e in existing.values() if e.get("id", "").startswith("go-") and _mx_cell(e).get("parent") == f"layer-{lod}"]
    template_geo = _mx_cell(go_template).find("mxGeometry")
    overview_width, overview_height = float(template_geo.get("width", 0)), float(template_geo.get("height", 0))
    fit_id = f"atlas-map-fit-{lod}" if lod else "atlas-map-fit"
    if fit_id not in existing or not _viewbox(existing[fit_id]):
        raise ValueError(f"Нет целевого viewbox для всего слоя L{lod}")
    overview_box = _viewbox(back)
    x_columns = sorted({float(_mx_cell(e).find("mxGeometry").get("x", 0)) for e in overview})
    if not x_columns:
        x_columns = [56, 632.67, 1209.33]
    min_y = min((float(_mx_cell(e).find("mxGeometry").get("y", 0)) for e in overview), default=-966)
    candidates = [(gx, min_y + r*112) for r in range(10) for gx in x_columns]
    occupied = [(left, top, left+w, top+h) for level, _uid, left, top, w, h in _rectangles(data) if level == lod]
    selected = None
    for cx, cy in candidates:
        candidate_rect = (cx, cy, cx+overview_width, cy+overview_height)
        if cy + overview_height > overview_box["y"] + overview_box["height"] - 24:
            continue
        if candidate_rect[0] < overview_box["x"] or candidate_rect[2] > overview_box["x"]+overview_box["width"]:
            continue
        if all(min(candidate_rect[2], r[2])-max(candidate_rect[0], r[0]) <= 0 or min(candidate_rect[3], r[3])-max(candidate_rect[1], r[1]) <= 0 for r in occupied):
            selected = (cx, cy)
            break
    if selected is None:
        top = min_y
        bottom = min([y0 for x0, y0, x1, y1 in occupied
                      if y0 > top and y0 < -260 and not any(
                          float(_mx_cell(item).find("mxGeometry").get("y", 0)) == y0 for item in overview)]
                     + [-300])
        rows = math.ceil((len(overview)+1) / len(x_columns))
        pitch = (bottom - top - 10) / rows
        if pitch < 74:
            raise ValueError(f"Обзор L{lod} заполнен. Сначала объедините связанные входы")
        for index, item in enumerate([*overview, go]):
            g = _mx_cell(item).find("mxGeometry")
            g.set("x", str(x_columns[index % len(x_columns)]))
            g.set("y", str(top + (index // len(x_columns))*pitch))
            g.set("height", str(pitch - 8))
        selected = (float(go_geo.get("x")), float(go_geo.get("y")))
    gx, gy = selected
    go_geo.set("x", str(gx)); go_geo.set("y", str(gy))
    section_geo.set("x", str(x+192)); section_geo.set("y", str(y+5))
    back_geo.set("x", str(x)); back_geo.set("y", str(y+6))
    root.extend((go, section, back))
    compact["slots"][address] = [col, row]
    compact.setdefault("reservations", {})[address] = {"title": title or "Новая ветвь", "lod": lod,
                                                       "column": col, "row": row, "width": layout["width"],
                                                       "height": layout["height"], "go": go_id,
                                                       "section": section_id, "back": back_id}
    for element in root.findall("object"):
        if element.get("id") == fit_id:
            box = _viewbox(element)
            if box and box.get("atlasLod") in ("current", f"lod-{lod}"):
                box["width"] = max(float(box["width"]), x+layout["width"]+28-box["x"],
                                    gx+overview_width-box["x"]+28)
                box["height"] = max(float(box["height"]), y+layout["height"]+28-box["y"],
                                    gy+overview_height-box["y"]+28)
                _set_viewbox(element, box)
        if element.get("id") == "atlas-extent":
            geom = _mx_cell(element).find("mxGeometry")
            geom.set("x", str(max(float(geom.get("x", 0)), x+layout["width"]+200)))
            geom.set("y", str(max(float(geom.get("y", 0)), y+layout["height"]+200)))
    geo_bytes = (json.dumps(registry, ensure_ascii=False, indent=2)+"\n").encode()
    map_bytes = ET.tostring(tree, encoding="utf-8", xml_declaration=True)
    validate(map_bytes, registry)
    if map_path.read_bytes() != data or json.loads(geo_path.read_bytes()) != original:
        raise ValueError("Копия изменилась во время бронирования")
    map_path.write_bytes(map_bytes)
    try:
        geo_path.write_bytes(geo_bytes)
    except OSError:
        map_path.write_bytes(data)
        raise
    return {"address": address, "go": go_id, "section": section_id, "back": back_id,
            "wholeLayer": density(map_bytes, registry, [proposal])["layers"].get(str(lod))}


def _action_link(box):
    return "data:action/json," + json.dumps({"actions": [{"viewbox": box}]}, separators=(",", ":"))


def _v2_control(root, uid, parent, label, x, y, width, height, *, link=None):
    attrs = {"id": uid, "label": label, "kind": "navigation", "roleReason": "Навигация по карте"}
    if link:
        attrs["link"] = _action_link(link)
    obj = ET.SubElement(root, "object", attrs)
    cell = ET.SubElement(obj, "mxCell", parent=parent, vertex="1",
                         style="html=1;whiteSpace=wrap;align=center;verticalAlign=middle;fontFamily=Helvetica;fontSize=17;fillColor=#e9f1fe;strokeColor=#b3c9ec;rounded=1;arcSize=12;")
    ET.SubElement(cell, "mxGeometry", x=str(x), y=str(y), width=str(width), height=str(height), **{"as": "geometry"})
    return obj


def _reserve_v2(folder, proposal, title, registry, data, layout):
    geo_path, map_path = folder / "geography.json", folder / "draft.drawio"
    compact = registry["compact"]
    original_registry = copy.deepcopy(registry)
    current = plan(data, registry, proposal["domain"], proposal["lod"],
                   proposal["width"], proposal["height"], proposal["gap"])
    if any(current[field] != proposal[field] for field in ("address", "column", "row", "x", "y")):
        raise ValueError("Копия изменилась. Заново выберите свободное место")
    address, lod = proposal["address"], proposal["lod"]
    if address in compact["slots"]:
        raise ValueError(f"Кадр уже зарезервирован: {address}")
    tree = ET.ElementTree(ET.fromstring(data))
    root = tree.getroot().find("diagram[@id='minion-atlas']/mxGraphModel/root")
    if root is None:
        raise ValueError("Нет листа minion-atlas")
    existing = {item.get("id") for item in root if item.get("id")}
    base = f"{address.split('/')[0].replace('.', '-')}-{address.split('/')[1]}"
    ids = (f"go-{base}", f"section-{base}", f"link-home-{base}")
    if existing.intersection(ids):
        raise ValueError(f"ID навигации уже заняты для {address}")
    domain, _, _ = _key_parts(address)
    col, row = proposal["column"], proposal["row"]
    x, y = _slot_xy(col, row, layout, 2)
    layer, safe_title = f"layer-{lod}", html.escape(title or "Новая ветвь")
    box = {"x": x, "y": y, "width": layout["width"], "height": layout["height"],
           "atlasLod": f"lod-{lod}", "smooth": True}
    _v2_control(root, ids[0], layer, safe_title, x+12, y+48, 180, 38, link=box)
    _v2_control(root, ids[1], layer, f"L{lod} · {safe_title}", x, y+4, min(layout["width"], 760), 38)
    _v2_control(root, ids[2], layer, "↖ Обзор", x+205, y+48, 150, 38,
                link={"x": x, "y": y, "width": layout["width"], "height": layout["height"],
                      "atlasLod": f"lod-{lod}", "smooth": True})
    compact["slots"][address] = [col, row]
    compact.setdefault("reservations", {})[address] = {"title": title or "Новая ветвь", "lod": lod,
        "column": col, "row": row, "width": layout["width"], "height": layout["height"],
        "go": ids[0], "section": ids[1], "back": ids[2]}
    _rebuild_v2(tree, registry)
    _return_to_overview(tree.getroot().find("diagram[@id='minion-atlas']/mxGraphModel/root"), lod, ids[2])
    map_bytes = ET.tostring(tree.getroot(), encoding="utf-8", xml_declaration=True)
    validate(map_bytes, registry)
    if map_path.read_bytes() != data or json.loads(geo_path.read_bytes()) != original_registry:
        raise ValueError("Черновик изменился во время бронирования")
    map_path.write_bytes(map_bytes)
    try:
        geo_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2)+"\n")
    except OSError:
        map_path.write_bytes(data)
        raise
    return {"address": address, "go": ids[0], "section": ids[1], "back": ids[2],
            "x": x, "y": y, "direction": registry["compact"]["directions"][domain]}


def bind(folder, address, ids):
    """Attach newly created figures to a reserved address, checking IDs and LOD."""
    _assert_safe_folder(folder)
    geo_path, map_path = folder / "geography.json", folder / "draft.drawio"
    if (folder / "applied.json").exists():
        raise ValueError("Эта копия уже применена. Создайте новую через start")
    if geo_path.is_symlink() or map_path.is_symlink():
        raise ValueError("geography.json и draft.drawio должны быть обычными файлами")
    geo_before = geo_path.read_bytes()
    registry = json.loads(geo_before)
    data = map_path.read_bytes()
    map_bytes = data
    validate(data, registry)
    compact, layout = _layout(registry)
    if address not in compact["slots"]:
        raise ValueError(f"Нет зарезервированного кадра {address}")
    arch = Architecture(data)
    _, wanted_lod, _ = _key_parts(address)
    for uid in ids:
        if uid not in arch.cells or arch.cells[uid].get("vertex") != "1":
            raise ValueError(f"Нет фигуры {uid}")
        if arch.levels.get(uid) != wanted_lod:
            raise ValueError(f"{uid}: LOD не совпадает с {address}")
        previous = compact["addresses"].get(uid)
        if previous and previous != address:
            raise ValueError(f"{uid} уже привязан к {previous}")
        compact["addresses"][uid] = address
    if compact["version"] == 2:
        tree = ET.ElementTree(ET.fromstring(data))
        booking = compact.get("reservations", {}).get(address)
        _rebuild_v2(tree, registry)
        if booking:
            _return_to_overview(tree.getroot().find("diagram[@id='minion-atlas']/mxGraphModel/root"),
                                wanted_lod, booking["back"])
        data = ET.tostring(tree.getroot(), encoding="utf-8", xml_declaration=True)
    validate(data, registry)
    if map_path.read_bytes() != map_bytes or geo_path.read_bytes() != geo_before:
        raise ValueError("Копия изменилась во время привязки")
    geo_bytes = (json.dumps(registry, ensure_ascii=False, indent=2)+"\n").encode()
    if data != map_bytes:
        map_path.write_bytes(data)
    try:
        geo_path.write_bytes(geo_bytes)
    except OSError:
        if data != map_bytes:
            map_path.write_bytes(map_bytes)
        raise
    return {"address": address, "bound": list(ids)}


def _assert_safe_folder(folder):
    expected = ROOT / "atlas-work"
    if folder.is_symlink() or folder.resolve().parent != expected.resolve():
        raise ValueError("Рабочая папка должна быть обычным прямым каталогом atlas-work/<lesson>")


def _folder(root, lesson):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}", lesson):
        raise ValueError("Укажи короткое имя урока")
    folder = root / "atlas-work" / lesson
    if not folder.is_dir():
        raise ValueError(f"Нет рабочей папки {folder}")
    _assert_safe_folder(folder)
    return folder


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lesson", help="имя папки в atlas-work")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan", help="найти свободный кадр домена и LOD")
    p.add_argument("domain"); p.add_argument("lod", type=int); p.add_argument("width", type=float); p.add_argument("height", type=float)
    p.add_argument("--gap", type=float, default=40)
    p.add_argument("--reserve", action="store_true", help="записать бронь и навигацию в рабочую копию")
    p.add_argument("--title", help="подпись новой ветви для резерва")
    d = sub.add_parser("density", help="пересчитать охват и заполнение 'Весь слой'")
    d.add_argument("--add", nargs=5, action="append", metavar=("LOD", "X", "Y", "WIDTH", "HEIGHT"),
                   help="добавить прогнозируемый кадр; можно повторять")
    b = sub.add_parser("bind", help="привязать созданные фигуры к зарезервированному адресу")
    b.add_argument("address"); b.add_argument("ids", nargs="+")
    args = parser.parse_args(argv)
    try:
        folder = _folder(ROOT, args.lesson)
        data = (folder / "draft.drawio").read_bytes()
        registry = json.loads((folder / "geography.json").read_bytes())
        validate(data, registry)
        additions = ([dict(lod=int(v[0]), x=float(v[1]), y=float(v[2]), width=float(v[3]), height=float(v[4]))
                      for v in args.add] if args.command == "density" and args.add else None)
        if args.command == "plan":
            result = plan(data, registry, args.domain, args.lod, args.width, args.height, args.gap)
            if args.reserve:
                result = reserve(folder, result, args.title)
        elif args.command == "bind":
            result = bind(folder, args.address, args.ids)
        else:
            result = density(data, registry, additions)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, ET.ParseError) as error:
        print(f"compact: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
