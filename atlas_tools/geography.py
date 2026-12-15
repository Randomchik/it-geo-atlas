"""Check spatial anchors, native directed routes, and on-canvas HTML tables."""
import argparse
from collections import defaultdict, deque
import json
import math
from pathlib import Path
import re

from atlas_tools.topology import Architecture


def _style(cell):
    result = {}
    for part in cell.get("style", "").split(";"):
        if "=" in part:
            key, value = part.split("=", 1)
            result[key] = value
    return result


def _center(uid, arch):
    """Return an mxGeometry center in diagram coordinates, including ancestors."""
    cell = arch.cells[uid]
    geometry = cell.find("mxGeometry")
    if geometry is None:
        raise ValueError(f"{uid}: нет mxGeometry")
    try:
        x, y = float(geometry.get("x", "0")), float(geometry.get("y", "0"))
        width, height = float(geometry.get("width", "0")), float(geometry.get("height", "0"))
    except ValueError as error:
        raise ValueError(f"{uid}: некорректные координаты") from error
    aliases = getattr(arch, "_geo_aliases", {})
    parent = aliases.get(cell.get("parent"), cell.get("parent"))
    seen = {uid}
    while parent in arch.cells:
        if parent in seen:
            raise ValueError(f"{uid}: цикл parent")
        seen.add(parent)
        pcell = arch.cells[parent]
        pgeom = pcell.find("mxGeometry")
        if pgeom is not None:
            try:
                x += float(pgeom.get("x", "0"))
                y += float(pgeom.get("y", "0"))
            except ValueError as error:
                raise ValueError(f"{uid}: некорректные координаты parent {parent}") from error
        parent = aliases.get(pcell.get("parent"), pcell.get("parent"))
    return x + width / 2, y + height / 2


def _level(uid, arch):
    aliases = getattr(arch, "_geo_aliases", {})
    uid = aliases.get(uid, uid)
    seen = set()
    while uid in arch.cells and uid not in seen:
        seen.add(uid)
        match = re.fullmatch(r"layer-(\d+)", uid)
        if match:
            return int(match[1])
        uid = aliases.get(arch.cells[uid].get("parent"), arch.cells[uid].get("parent"))
    return None


def _is_visible(uid, arch):
    aliases = getattr(arch, "_geo_aliases", {})
    seen = set()
    while uid in arch.cells and uid not in seen:
        seen.add(uid)
        # LOD layers are navigation containers whose own visibility is toggled
        # by the viewer. Their state must not suppress spatial checks.
        if re.fullmatch(r"layer-\d+", uid):
            break
        cell = arch.cells[uid]
        style = _style(cell)
        if cell.get("visible") == "0" or style.get("opacity") == "0":
            return False
        uid = aliases.get(cell.get("parent"), cell.get("parent"))
    return True


def _directed_ends(cell):
    """Return (source, target) directions represented by actual arrowheads."""
    style = _style(cell)
    directions = []
    # draw.io's default edge marker is a classic end arrow unless explicitly disabled.
    if style.get("endArrow", "classic") not in ("none", ""):
        directions.append((cell.get("source"), cell.get("target")))
    if style.get("startArrow", "none") not in ("none", "", "oval", "diamond", "diamondThin"):
        directions.append((cell.get("target"), cell.get("source")))
    return directions


LINK_KINDS = {"data", "control", "cause", "branch", "related"}


def locate(data, ids):
    arch = Architecture(data)
    rows = []
    for uid in ids:
        if uid not in arch.cells or arch.cells[uid].get("vertex") != "1":
            raise ValueError(f"{uid}: нет фигуры на minion-atlas")
        x, y = _center(uid, arch)
        cell = arch.cells[uid]
        g = cell.find("mxGeometry")
        w, h = float(g.get("width", 0)), float(g.get("height", 0))
        rows.append(dict(id=uid, lod=arch.levels[uid], x=x, y=y, parent=cell.get("parent"),
                         bounds=[x-w/2, y-h/2, x+w/2, y+h/2]))
    return rows


def _registry_errors(registry):
    errors = []
    if not isinstance(registry, dict):
        return ["Реестр должен быть JSON-объектом"]
    domains, paths = registry.get("domains"), registry.get("paths")
    compact_v2 = (isinstance(registry, dict) and isinstance(registry.get("compact"), dict)
                  and registry["compact"].get("version") == 2)
    seen_domains = set()
    if not isinstance(domains, list) or not domains:
        errors.append("Реестр domains должен быть непустым списком")
    if not isinstance(paths, list):
        errors.append("Реестр paths должен быть списком")
    for i, domain in enumerate(domains if isinstance(domains, list) else []):
        if not isinstance(domain, dict):
            errors.append(f"domains[{i}] должен быть объектом")
            continue
        domain_id = domain.get("id")
        if not isinstance(domain_id, str) or not domain_id:
            errors.append(f"domains[{i}].id должен быть непустой строкой")
            continue
        elif domain_id in seen_domains:
            errors.append(f"domains[{i}].id повторяется: {domain_id}")
            continue
        else:
            seen_domains.add(domain_id)
        axis = domain.get("axisX")
        if not compact_v2 and (isinstance(axis, bool) or not isinstance(axis, (int, float)) or not math.isfinite(axis)):
            errors.append(f"domains[{i}].axisX должен быть конечным числом")
        anchors = domain.get("anchors")
        if not isinstance(anchors, list) or not anchors:
            errors.append(f"domains[{i}].anchors должен быть непустым списком")
            continue
        for j, anchor in enumerate(anchors):
            if not isinstance(anchor, dict) or not isinstance(anchor.get("id"), str) or not anchor.get("id") or isinstance(anchor.get("lod"), bool) or not isinstance(anchor.get("lod"), int):
                errors.append(f"domains[{i}].anchors[{j}] должен содержать id и целочисленный lod")
            elif not isinstance(anchor.get("members", []), list) or any(
                    not isinstance(m, str) or not m for m in anchor.get("members", [])):
                errors.append(f"Некорректные members у {anchor['id']}")
    for i, path in enumerate(paths if isinstance(paths, list) else []):
        if not isinstance(path, dict) or not isinstance(path.get("from"), str) or not path.get("from") or not isinstance(path.get("to"), str) or not path.get("to"):
            errors.append(f"paths[{i}] должен содержать from и to с непустыми ID")
        elif "edge" in path and (not isinstance(path["edge"], str) or not path["edge"]):
            errors.append(f"Некорректный ID ребра paths[{i}]")
        elif path.get("kind", "walk") not in (*LINK_KINDS, "walk", "flow"):
            errors.append(f"Неизвестный тип пути paths[{i}]")
    return errors


def inspect_map(data: bytes, registry: dict) -> dict:
    arch = Architecture(data)
    objects = arch.objects
    # draw.io object wrappers expose an outer ID while some edges/parents still
    # refer to the nested mxCell ID. Keep both spellings addressable.
    arch._geo_aliases = {cell.get("id"): uid for uid, cell in arch.cells.items()
                         if cell.get("id") and cell.get("id") not in arch.cells}
    errors, anchors, paths = _registry_errors(registry), [], []
    compact_v2 = (isinstance(registry, dict) and isinstance(registry.get("compact"), dict)
                  and registry["compact"].get("version") == 2)
    tables = defaultdict(lambda: {"tables": 0, "figures": 0})
    for uid, cell in arch.cells.items():
        level = _level(uid, arch)
        if level is not None and cell.get("vertex") == "1":
            obj = objects.get(uid)
            # object.label is the rendered value for object-wrapped mxCells.
            rendered = (obj.get("label") if obj is not None and obj.get("label") is not None
                        else cell.get("value", ""))
            count = len(re.findall(r"<\s*table(?:\s|>)", rendered or "", re.I))
            if count:
                tables[f"L{level}"]["tables"] += count
                tables[f"L{level}"]["figures"] += 1

    if errors:
        return {"errors": errors, "anchors": [], "paths": [], "tables": dict(sorted(tables.items()))}

    buttons = set(arch.links) | {uid for uid, obj in objects.items() if obj.get("kind") == "navigation"}
    for domain in registry["domains"]:
        axis_x = domain.get("axisX")
        for anchor in domain["anchors"]:
            uid, lod = anchor["id"], anchor["lod"]
            uid = arch._geo_aliases.get(uid, uid)
            row = {"domain": domain.get("id"), "id": uid, "lod": lod}
            if uid not in arch.cells or arch.cells[uid].get("vertex") != "1":
                errors.append(f"Опора {uid!r} домена {domain.get('id')!r} не является фигурой")
            elif _level(uid, arch) != lod:
                errors.append(f"Опора {uid!r}: ожидается L{lod}, фактически L{_level(uid, arch)}")
            elif uid in buttons:
                errors.append(f"Кнопка {uid!r} не может служить опорой домена")
            elif not _is_visible(uid, arch):
                errors.append(f"Опора {uid!r} скрыта вместе с фигурой или родительским контейнером")
            else:
                try:
                    x, y = _center(uid, arch)
                    row.update(x=x, y=y)
                    if not compact_v2:
                        row.update(axisX=axis_x, dx=x-axis_x)
                    if not math.isfinite(x) or not math.isfinite(y):
                        errors.append(f"Некорректный центр {uid}")
                    for member in anchor.get("members", []):
                        if member == uid:
                            errors.append(f"{uid}: исключи саму опору из members, укажи соседние фигуры механизма")
                            continue
                        if (member in buttons or _level(member, arch) != lod
                                or arch.cells[member].get("vertex") != "1" or not _is_visible(member, arch)):
                            errors.append(f"{uid}: проверь участника области {member} на L{lod}")
                            continue
                        mx, my = _center(member, arch)
                        if not (abs(mx-x) <= 1840 and abs(my-y) <= 1040):
                            errors.append(f"{uid}: {member} вне области опоры, проверь размещение ветви")
                    if not compact_v2 and abs(x - axis_x) > 1:
                        errors.append(f"Опора {uid!r} на L{lod}: центр X={x:g}, ось X={axis_x}")
                except ValueError as error:
                    errors.append(str(error))
            anchors.append(row)

    # Build per-LOD adjacency from visible native edges that carry an arrowhead.
    adjacency = defaultdict(lambda: defaultdict(list))
    for uid, cell in arch.cells.items():
        if cell.get("edge") != "1" or not _is_visible(uid, arch):
            continue
        level = _level(uid, arch)
        style = _style(cell)
        if style.get("strokeColor", "") == "none" or style.get("strokeOpacity") == "0":
            continue
        for source, target in _directed_ends(cell):
            aliases = arch._geo_aliases
            source = aliases.get(source, source)
            target = aliases.get(target, target)
            if not source or not target or source not in arch.cells or target not in arch.cells:
                continue
            if source in buttons or target in buttons or not _is_visible(source, arch) or not _is_visible(target, arch):
                continue
            if (_level(source, arch) != level or _level(target, arch) != level or
                    arch.cells[source].get("vertex") != "1" or arch.cells[target].get("vertex") != "1"):
                continue
            kind = arch.relations[uid]
            adjacency[level][source].append((target, uid, kind))

    def heading(uid):
        obj = objects.get(uid, arch.cells[uid])
        return (obj.get("kind") in ("caption", "navigation", "topic") or
                uid.endswith(("-title", "-heading", "-context")))

    for route in registry["paths"]:
        requested_source, requested_target = route["from"], route["to"]
        mode = route.get("kind", "walk")
        source = arch._geo_aliases.get(requested_source, requested_source)
        target = arch._geo_aliases.get(requested_target, requested_target)
        found = None
        if (source != target and source in arch.cells and target in arch.cells and source not in buttons and target not in buttons
                and _is_visible(source, arch) and _is_visible(target, arch)):
            level = _level(source, arch)
            if (level is not None and level == _level(target, arch) and
                    arch.cells[source].get("vertex") == "1" and arch.cells[target].get("vertex") == "1"):
                queue = deque([(source, [source], [])])
                visited = {source}
                while queue:
                    node, nodes, edges = queue.popleft()
                    if node == target:
                        found = {"lod": level, "nodes": nodes, "edges": edges}
                        break
                    for next_node, edge_id, kind in adjacency[level].get(node, []):
                        if route.get("edge") and edge_id != route["edge"]:
                            continue
                        if mode == "flow" and kind not in ("data", "control", "cause"):
                            continue
                        if mode not in ("walk", "flow") and kind != mode:
                            continue
                        if mode in ("data", "control", "cause", "flow") and (heading(node) or heading(next_node)):
                            continue
                        if next_node not in visited:
                            visited.add(next_node)
                            queue.append((next_node, nodes + [next_node], edges + [edge_id]))
        ok = found is not None
        paths.append({"from": requested_source, "to": requested_target, "kind": mode, "ok": ok, "route": found})
        if not ok:
            errors.append(f"Нет ориентированного нативного пути {source!r} → {target!r} на одном LOD ({mode})")
    return {"errors": errors, "anchors": anchors, "paths": paths, "tables": dict(sorted(tables.items()))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map", type=Path)
    parser.add_argument("registry", type=Path)
    args = parser.parse_args(argv)
    try:
        registry = json.loads(args.registry.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        result = {"errors": [f"Не удалось прочитать реестр: {error}"], "anchors": [], "paths": [], "tables": {}}
    else:
        result = inspect_map(args.map.read_bytes(), registry)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
