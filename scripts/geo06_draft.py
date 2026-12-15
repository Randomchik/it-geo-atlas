#!/usr/bin/env python3
"""Apply the geo06-b central-row migration to a start-created working copy."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from atlas_tools.geography import _center
from atlas_tools.topology import Architecture

LESSON = "geo06-b"
GRID = {"x": 104.0, "y": 100.0, "column": 2048.0, "row": 1200.0,
        "width": 1840.0, "height": 1040.0}
OLD_OVERVIEW = (0.0, -1300.0)
NEW_OVERVIEW = (2152.0, 2500.0)  # center (3072, 3020)
ROW_INSERTION = 1200.0
INSERTION_Y = GRID["y"] + 2 * GRID["row"]
FIT_BORDER = 80


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cell(element):
    return element if element.tag == "mxCell" else element.find("mxCell")


def viewbox(element):
    try:
        return json.loads(element.get("link", "").split(",", 1)[1])["actions"][-1]["viewbox"]
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def set_viewbox(element, box):
    payload = json.loads(element.get("link").split(",", 1)[1])
    payload["actions"][-1]["viewbox"] = box
    element.set("link", "data:action/json," + json.dumps(payload, separators=(",", ":")))


def migrate(folder: Path):
    map_path, geo_path = folder / "draft.drawio", folder / "geography.json"
    if not map_path.is_file() or not geo_path.is_file():
        raise SystemExit(f"Expected start-created files in {folder}")
    original, geo_original = map_path.read_bytes(), geo_path.read_bytes()
    registry = json.loads(geo_original)
    if digest(original) != "d60c23603d6ed35dd68c485184f04e80941e2378b4403ca2c6feef67d2bedd8e":
        raise SystemExit("The geo06 migration only supports the map from 3c70fb7")
    if digest(original) != (folder / "base.sha256").read_text().strip():
        raise SystemExit("draft.drawio is not the untouched `start` copy; refusing to overwrite edits")
    compact = registry["compact"]
    slots = compact["slots"]
    tree = ET.fromstring(original)
    diagram = tree.find("diagram[@id='minion-atlas']")
    root = diagram.find("mxGraphModel/root")
    elements = {e.get("id"): e for e in root if e.get("id")}
    sheet = elements.get("atlas-sheet")
    sheet_cell = cell(sheet) if sheet is not None else None
    sheet_geo = sheet_cell.find("mxGeometry") if sheet_cell is not None else None
    if sheet_geo is None or (float(sheet_geo.get("x", 0)), float(sheet_geo.get("y", 0))) != OLD_OVERVIEW:
        raise SystemExit("Expected original atlas-sheet at (0,-1300); migration may already be applied")

    moved_ids: set[str] = set()
    slot_boxes = {}
    for address, (column, row) in slots.items():
        domain_lod, _ = address.split("/")
        lod = int(domain_lod.rsplit(".", 1)[1])
        if row >= 2:
            x = GRID["x"] + column * GRID["column"]
            y = GRID["y"] + row * GRID["row"]
            slot_boxes[address] = (lod, x, y, x + GRID["width"], y + GRID["height"])

    # Move each top-level frame member as a unit; nested children follow their parent.
    for element in root:
        c = cell(element)
        if c is None or c.get("vertex") != "1" or not c.get("parent", "").startswith("layer-"):
            continue
        lod = int(c.get("parent").split("-")[-1])
        geom = c.find("mxGeometry")
        if geom is None:
            continue
        x, y = float(geom.get("x", 0)), float(geom.get("y", 0))
        w, h = float(geom.get("width", 0)), float(geom.get("height", 0))
        cx, cy = x + w / 2, y + h / 2
        memberships = [address for address, (level, left, top, right, bottom) in slot_boxes.items()
                       if level == lod and left <= cx <= right and top <= cy <= bottom]
        if memberships:
            geom.set("y", str(y + ROW_INSERTION))
            moved_ids.add(element.get("id") or c.get("id"))

    # Move the shared overview controls from every LOD into the inserted row.
    dx, dy = NEW_OVERVIEW[0] - OLD_OVERVIEW[0], NEW_OVERVIEW[1] - OLD_OVERVIEW[1]
    old_x, old_y = OLD_OVERVIEW
    overview_ids: set[str] = set()
    for element in root:
        c = cell(element)
        if c is None or c.get("parent") not in {"base", *(f"layer-{i}" for i in range(6))}:
            continue
        geom = c.find("mxGeometry")
        if geom is None:
            continue
        x, y = float(geom.get("x", 0)), float(geom.get("y", 0))
        w, h = float(geom.get("width", 0)), float(geom.get("height", 0))
        if x >= old_x and y >= old_y and x + w <= old_x + GRID["width"] and y + h <= old_y + GRID["height"]:
            geom.set("x", str(x + dx))
            geom.set("y", str(y + dy))
            overview_ids.add(element.get("id") or c.get("id"))
    sheet_geo.set("x", str(NEW_OVERVIEW[0]))
    sheet_geo.set("y", str(NEW_OVERVIEW[1]))

    # Translate route waypoints for both overview controls and the inserted row.
    shifted_edge_points = overview_edge_points = 0
    for c in root.iter("mxCell"):
        if c.get("edge") != "1":
            continue
        geom = c.find("mxGeometry")
        points = geom.find("Array[@as='points']") if geom is not None else None
        for point in points.findall("mxPoint") if points is not None else ():
            if point.get("x") is None or point.get("y") is None:
                continue
            px, py = float(point.get("x")), float(point.get("y"))
            if old_x <= px <= old_x + GRID["width"] and old_y <= py <= old_y + GRID["height"]:
                point.set("x", str(px + dx))
                point.set("y", str(py + dy))
                overview_edge_points += 1
            elif py >= INSERTION_Y:
                point.set("y", str(py + ROW_INSERTION))
                shifted_edge_points += 1

    # Keep the L2 host-to-NUMA relationship outside the central overview card.
    arch_after_move = Architecture(ET.tostring(tree, encoding="utf-8", xml_declaration=True))
    bypassed_edges = 0
    for c in root.iter("mxCell"):
        if c.get("edge") != "1" or (c.get("source"), c.get("target")) != ("host-physical", "hardware-placement-numa"):
            continue
        _, sy = _center("host-physical", arch_after_move)
        _, ty = _center("hardware-placement-numa", arch_after_move)
        geom = c.find("mxGeometry")
        points = geom.find("Array[@as='points']") if geom is not None else None
        if points is None:
            if geom is None:
                continue
            points = ET.SubElement(geom, "Array", {"as": "points"})
        else:
            points.clear()
        lane = NEW_OVERVIEW[0] + GRID["width"] + 55
        ET.SubElement(points, "mxPoint", {"x": str(lane), "y": str(sy)})
        ET.SubElement(points, "mxPoint", {"x": str(lane), "y": str(ty)})
        bypassed_edges += 1

    # Update all deep links, overview returns, and whole-layer view extents.
    moved_links = overview_links = 0
    for element in tree.iter("object"):
        box = viewbox(element)
        if not box:
            continue
        bx, by = float(box.get("x", 0)), float(box.get("y", 0))
        if (bx, by) == OLD_OVERVIEW:
            box["x"], box["y"] = NEW_OVERVIEW
            overview_links += 1
            set_viewbox(element, box)
            continue
        matched = next((address for address, (lod, left, top, right, bottom) in slot_boxes.items()
                        if abs(bx - left) <= 1 and abs(by - top) <= 1 and box.get("atlasLod") == f"lod-{lod}"), None)
        if matched:
            box["y"] = by + ROW_INSERTION
            moved_links += 1
            set_viewbox(element, box)
            continue
    for address, (_column, row) in list(slots.items()):
        if row >= 2:
            slots[address][1] = row + 1
    extent = elements.get("atlas-extent")
    extent_geo = cell(extent).find("mxGeometry") if extent is not None else None
    if extent_geo is not None:
        extent_geo.set("y", str(float(extent_geo.get("y", 0)) + ROW_INSERTION))

    # Fit the union of full registered frames and the overview; the UI border is pixels.
    by_lod = {lod: [(NEW_OVERVIEW[0], NEW_OVERVIEW[1],
                     NEW_OVERVIEW[0] + GRID["width"], NEW_OVERVIEW[1] + GRID["height"])]
              for lod in range(6)}
    layout = compact.get("layout", {})
    origin_x, origin_y = layout.get("origin", (GRID["x"], GRID["y"]))
    column_step = layout.get("columnStep", GRID["column"])
    row_step = layout.get("rowStep", GRID["row"])
    frame_width = layout.get("width", GRID["width"])
    frame_height = layout.get("height", GRID["height"])
    for address, (column, row) in slots.items():
        lod = int(address.split("/", 1)[0].rsplit(".", 1)[1])
        x, y = origin_x + column * column_step, origin_y + row * row_step
        by_lod[lod].append((x, y, x + frame_width, y + frame_height))
    extent_links = 0
    max_right = max(rect[2] for boxes in by_lod.values() for rect in boxes)
    max_bottom = max(rect[3] for boxes in by_lod.values() for rect in boxes)
    for lod, rectangles in by_lod.items():
        fit_id = "atlas-map-fit" if lod == 0 else f"atlas-map-fit-{lod}"
        fit = elements.get(fit_id)
        box = viewbox(fit) if fit is not None else None
        if not box or not rectangles:
            continue
        left = min(rect[0] for rect in rectangles)
        top = min(rect[1] for rect in rectangles)
        right = max(rect[2] for rect in rectangles)
        bottom = max(rect[3] for rect in rectangles)
        box["x"], box["y"] = left, top
        box["width"], box["height"] = right - left, bottom - top
        box["border"] = FIT_BORDER
        set_viewbox(fit, box)
        extent_links += 1
    if extent_geo is not None:
        extent_geo.set("x", str(max(float(extent_geo.get("x", 0)), max_right + 200)))
        extent_geo.set("y", str(max(float(extent_geo.get("y", 0)), max_bottom + 200)))

    migrated = ET.tostring(tree, encoding="utf-8", xml_declaration=True)
    if map_path.read_bytes() != original or geo_path.read_bytes() != geo_original:
        raise SystemExit("Working copy changed during migration")
    map_path.write_bytes(migrated)
    geo_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n")
    return {"lesson": LESSON, "overviewCenter": [3072, 3020], "shiftedObjects": len(moved_ids),
            "movedOverviewObjects": len(overview_ids),
            "updatedFrameLinks": moved_links, "overviewReturns": overview_links,
            "shiftedEdgePoints": shifted_edge_points, "overviewEdgePoints": overview_edge_points,
            "bypassedOverviewEdges": bypassed_edges,
            "wholeLayerBounds": extent_links, "shiftedSlots": sum(1 for _, r in slots.values() if r >= 3),
            "before": digest(original), "after": digest(migrated)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lesson", default=LESSON)
    args = parser.parse_args()
    if args.lesson != LESSON:
        raise SystemExit("This migration is scoped to atlas-work/geo06-b")
    folder = ROOT / "atlas-work" / LESSON
    print(json.dumps(migrate(folder), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
