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


def _layout(registry):
    compact = registry.get("compact") if isinstance(registry, dict) else None
    if compact is None:
        return None
    if not isinstance(compact, dict) or compact.get("version") != 1:
        raise ValueError("compact.version должен быть 1")
    layout = compact.get("layout", GRID)
    if not isinstance(layout, dict):
        raise ValueError("compact.layout должен быть объектом")
    return compact, layout


def _key_parts(key):
    match = re.fullmatch(r"([a-zA-Z0-9_-]+)\.(\d+)/(\d+)", key) if isinstance(key, str) else None
    if not match or int(match[3]) < 1:
        raise ValueError(f"Некорректный адрес compact slot: {key!r}")
    return match[1], int(match[2]), int(match[3])


def validate(data: bytes, registry: dict):
    """Raise ValueError for invalid compact metadata or placements; legacy maps pass."""
    result = _layout(registry)
    if result is None:
        return {"enabled": False, "errors": []}
    compact, layout = result
    slots, addresses = compact.get("slots"), compact.get("addresses")
    if not isinstance(slots, dict) or not isinstance(addresses, dict):
        raise ValueError("compact требует объекты slots и addresses")
    required = {"origin", "columnStep", "rowStep", "width", "height", "columns", "maxLod"}
    if not required <= layout.keys():
        raise ValueError("compact.layout не содержит параметры сетки")
    try:
        ox, oy = layout["origin"]
        step_x, step_y = layout["columnStep"], layout["rowStep"]
        width, height = layout["width"], layout["height"]
        columns, max_lod = layout["columns"], layout["maxLod"]
        if not all(math.isfinite(v) and v > 0 for v in (step_x, step_y, width, height)):
            raise ValueError
        if not all(type(v) is int and v > 0 for v in (columns, max_lod)) or not all(math.isfinite(v) for v in (ox, oy)) or step_x < width or step_y < height:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError("Некорректные параметры compact.layout")
    domains = {d["id"] for d in registry["domains"]}
    for key, value in slots.items():
        domain, lod, number = _key_parts(key)
        if not isinstance(value, list) or len(value) != 2 or any(type(v) is not int or v < 0 for v in value):
            raise ValueError(f"compact.slots[{key}] должен быть [column,row]")
        col, row = value
        if domain not in domains or lod > max_lod or col >= columns:
            raise ValueError(f"compact slot {key} за пределами сетки")
    arch = Architecture(data)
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
        left, top = float(ox) + col * float(step_x), float(oy) + row * float(step_y)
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
        expected_x = float(ox) + col*float(step_x)
        expected_y = float(oy) + row*float(step_y)
        if abs(float(box.get("x", math.inf))-expected_x) > 1 or abs(float(box.get("y", math.inf))-expected_y) > 1:
            raise ValueError(f"go для {address} смещён относительно своего кадра")
        home = _viewbox(back)
        if not home or home.get("atlasLod") != f"lod-{lod}" or (home.get("x"), home.get("y")) != (0, -1300):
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
    column = _domain_column(registry, compact, domain, lod, layout)
    occupied_rows = {slots[key][1] for key in slots if _key_parts(key)[1] == lod and slots[key][0] == column}
    ox, oy = layout.get("origin", GRID["origin"])
    step_x, step_y = layout.get("columnStep", 2048), layout.get("rowStep", 1200)
    x = ox + column*step_x
    row = 0
    skipped_rows = []
    rectangles = list(_rectangles(data))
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
            "note": "Ось закреплена. Для переноса между колонками нужна отдельная миграция."}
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
    registry = json.loads(geo_path.read_bytes())
    data = map_path.read_bytes()
    validate(data, registry)
    compact, layout = _layout(registry)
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
    if not all((go_template, section_template, back_template)):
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


def bind(folder, address, ids):
    """Attach newly created figures to a reserved address, checking IDs and LOD."""
    _assert_safe_folder(folder)
    geo_path, map_path = folder / "geography.json", folder / "draft.drawio"
    if (folder / "applied.json").exists():
        raise ValueError("Эта копия уже применена. Создайте новую через start")
    if geo_path.is_symlink() or map_path.is_symlink():
        raise ValueError("geography.json и draft.drawio должны быть обычными файлами")
    registry = json.loads(geo_path.read_bytes())
    data = map_path.read_bytes()
    validate(data, registry)
    compact, _ = _layout(registry)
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
    validate(data, registry)
    geo_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2)+"\n")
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
