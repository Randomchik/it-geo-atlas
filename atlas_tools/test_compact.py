import unittest
import json
import shutil
import tempfile
import sys
import types
from unittest.mock import patch
from pathlib import Path
import xml.etree.ElementTree as ET

from atlas_tools.compact import (GRID, V2_GRID, STANDARD_DOMAINS, ROOT, _hex_neighbors,
                                 bind, density, plan, reserve, validate)
from atlas_tools.topology import Architecture


def registry():
    return {"domains": [{"id": "net", "axisX": 1024, "anchors": [{"id": "a", "lod": 1}]}],
            "paths": [], "compact": {"version": 1, "layout": dict(GRID),
                                      "slots": {"net.1/1": [0, 0]},
                                      "addresses": {"a": "net.1/1", "b": "net.1/1"}}}


def fixture():
    root = ET.Element("mxfile")
    diagram = ET.SubElement(root, "diagram", id="minion-atlas")
    graph = ET.SubElement(diagram, "mxGraphModel")
    cells = ET.SubElement(graph, "root")
    ET.SubElement(cells, "mxCell", id="0")
    ET.SubElement(cells, "mxCell", id="1", parent="0")
    ET.SubElement(cells, "mxCell", id="layer-1", parent="1", vertex="1")
    for uid, x, y, width, height in (("a", 104, 100, 100, 80), ("b", 130, 120, 80, 80)):
        obj = ET.SubElement(cells, "object", id=uid)
        ET.SubElement(obj, "mxCell", parent="layer-1", vertex="1")
        ET.SubElement(obj.find("mxCell"), "mxGeometry", x=str(x), y=str(y), width=str(width), height=str(height), **{"as": "geometry"})
    def control(uid, label="", link=None, x=0, y=0):
        attrs = {"id": uid, "label": label}
        if link:
            attrs["link"] = link
        obj = ET.SubElement(cells, "object", **attrs)
        ET.SubElement(obj, "mxCell", parent="layer-1", vertex="1")
        ET.SubElement(obj.find("mxCell"), "mxGeometry", x=str(x), y=str(y), width="100", height="34", **{"as": "geometry"})
    action = lambda x, y: "data:action/json," + json.dumps({"actions": [{"viewbox": {"x": x, "y": y, "width": 1840, "height": 1040, "atlasLod": "lod-1"}}]})
    control("go-net-1-1", "net.1/1", action(104, 100), 56, -966)
    control("section-net-1-1", "L1 / current", x=296, y=105)
    control("link-home-net-1-1", "↖ Overview", action(0, -1300), x=104, y=0)
    control("atlas-map-fit-1", "Whole layer", action(-40, -1320), x=0, y=-1227)
    control("atlas-extent", "", x=8500, y=1500)
    return ET.tostring(root, encoding="utf-8")


def v2_fixture():
    tree = ET.fromstring(fixture())
    root = tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
    for lod in range(6):
        ET.SubElement(root, "mxCell", id=f"map-{lod}", parent="0",
                      value=f"map-{lod} · Domain map")
        layer = root.find(f"mxCell[@id='layer-{lod}']")
        if layer is None:
            ET.SubElement(root, "mxCell", id=f"layer-{lod}", parent="0",
                          value=f"lod-{lod} · Semantic level")
        else:
            layer.set("parent", "0")
            layer.set("value", f"lod-{lod} · Semantic level")
    for uid in ("a", "b"):
        geometry = root.find(f".//object[@id='{uid}']/mxCell/mxGeometry")
        geometry.set("x", "4210")
        geometry.set("y", "2510")
    return ET.tostring(tree, encoding="utf-8")


def registry_v2():
    domains = [{"id": "net", "axisX": "legacy ignored", "anchors": [{"id": "a", "lod": 1}]}]
    directions = {domain: 90 for domain in STANDARD_DOMAINS | {"net"}}
    return {"domains": domains,
            "paths": [], "compact": {"version": 2, "layout": dict(V2_GRID),
                "directions": directions, "slots": {"net.1/1": [2, 2]},
                "addresses": {"a": "net.1/1"}, "reservations": {}}}


class CompactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / "atlas-work").mkdir(exist_ok=True)

    def test_validate_legacy_registry_without_compact(self):
        self.assertEqual({"enabled": False, "errors": []}, validate(fixture(), {"domains": [], "paths": []}))

    def test_validate_compact_existing_addresses_and_nested_coordinates(self):
        result = validate(fixture(), registry())
        self.assertEqual(2, result["addresses"])

    def test_validate_rejects_bad_slot_and_out_of_frame_anchor(self):
        rules = registry()
        rules["compact"]["slots"]["net.1/1"] = [1, 0]
        with self.assertRaisesRegex(ValueError, "вышла"):
            validate(fixture(), rules)
        rules = registry()
        rules["compact"]["slots"]["net.1/1"] = [5, 0]
        with self.assertRaisesRegex(ValueError, "сетк"):
            validate(fixture(), rules)

    def test_plan_appends_down_and_respects_current_occupancy(self):
        result = plan(fixture(), registry(), "net", 1, 500, 300)
        self.assertEqual("net.1/2", result["address"])
        self.assertEqual(1300, result["y"])
        self.assertEqual([], result["blockers"])
        self.assertEqual(104, result["x"])

    def test_density_unions_overlap_and_projects_whole_layer(self):
        stats = density(fixture(), registry())["layers"]["1"]
        self.assertEqual(9960, stats["occupiedArea"])
        self.assertAlmostEqual(100*9960/(106*100), stats["fillPercent"])
        self.assertGreater(stats["wholeLayer"]["height"], 1420)

    def test_registry_address_must_reference_real_vertex_at_same_lod(self):
        rules = registry()
        rules["compact"]["addresses"]["missing"] = "net.1/1"
        with self.assertRaisesRegex(ValueError, "не указывает"):
            validate(fixture(), rules)

    def test_reserve_creates_openable_go_section_back_and_expands_fit(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "atlas-work") as tmp:
            folder = Path(tmp)
            rules = registry()
            (folder / "geography.json").write_text(json.dumps(rules))
            (folder / "draft.drawio").write_bytes(fixture())
            proposal = plan(fixture(), rules, "net", 1, 500, 300)
            result = reserve(folder, proposal, "New branch")
            self.assertEqual("go-net-1-2", result["go"])
            data = (folder / "draft.drawio").read_bytes()
            root = ET.fromstring(data)
            go = root.find(".//object[@id='go-net-1-2']")
            back = root.find(".//object[@id='link-home-net-1-2']")
            self.assertEqual(1300, json.loads(go.get("link").split(",", 1)[1])["actions"][0]["viewbox"]["y"])
            self.assertIn("overview", back.get("label").lower())
            rules_after = json.loads((folder / "geography.json").read_bytes())
            self.assertIn("net.1/2", rules_after["compact"]["slots"])
            self.assertGreaterEqual(json.loads(root.find(".//object[@id='atlas-map-fit-1']").get("link").split(",", 1)[1])["actions"][0]["viewbox"]["height"], 1040)

    def test_bind_requires_real_same_lod_figures_and_keeps_addresses(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "atlas-work") as tmp:
            folder = Path(tmp)
            rules = registry()
            (folder / "geography.json").write_text(json.dumps(rules))
            (folder / "draft.drawio").write_bytes(fixture())
            proposal = plan(fixture(), rules, "net", 1, 500, 300)
            reserve(folder, proposal)
            root = ET.parse(folder / "draft.drawio").getroot()
            page = root.find("diagram[@id='minion-atlas']/mxGraphModel/root")
            obj = ET.SubElement(page, "object", id="new-figure")
            ET.SubElement(obj, "mxCell", parent="layer-1", vertex="1")
            ET.SubElement(obj.find("mxCell"), "mxGeometry", x="120", y="1320", width="100", height="80", **{"as": "geometry"})
            (folder / "draft.drawio").write_bytes(ET.tostring(root, encoding="utf-8"))
            result = bind(folder, proposal["address"], ["new-figure"])
            self.assertEqual(["new-figure"], result["bound"])
            self.assertEqual(proposal["address"], json.loads((folder / "geography.json").read_bytes())["compact"]["addresses"]["new-figure"])

    def test_v2_directional_slot_and_native_map_layers(self):
        data, rules = v2_fixture(), registry_v2()
        self.assertEqual({"enabled": True, "addresses": 1, "slots": 1}, validate(data, rules))
        proposal = plan(data, rules, "net", 1, 500, 300)
        self.assertEqual((3, 2, 6248.0, 2500.0),
                         (proposal["column"], proposal["row"], proposal["x"], proposal["y"]))
        across_lods = json.loads(json.dumps(rules))
        across_lods["compact"]["slots"]["net.5/1"] = [-10, 2]
        local = plan(data, across_lods, "net", 1, 500, 300)
        self.assertEqual((proposal["column"], proposal["row"]), (local["column"], local["row"]))
        bad = json.loads(json.dumps(rules))
        bad["compact"]["directions"]["net"] = 360
        with self.assertRaisesRegex(ValueError, "направление"):
            validate(data, bad)
        tree = ET.fromstring(data)
        tree.find(".//mxCell[@id='map-4']").set("id", "wrong-map")
        with self.assertRaisesRegex(ValueError, "map-4"):
            validate(ET.tostring(tree), rules)

    def test_hex_diagonal_neighbors_include_the_half_step_and_are_symmetric(self):
        for col, row in ((0, 0), (0, 1)):
            x = 104 + 2048*col + 1024*(row % 2)
            for other_col, other_row in _hex_neighbors(col, row):
                self.assertIn((col, row), _hex_neighbors(other_col, other_row))
                if other_row != row:
                    other_x = 104 + 2048*other_col + 1024*(other_row % 2)
                    self.assertEqual(1024, abs(other_x-x))

    def test_v2_reserve_and_bind_rebuild_overview_and_portal_source(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "atlas-work") as tmp:
            folder = Path(tmp)
            rules, data = registry_v2(), v2_fixture()
            (folder / "geography.json").write_text(json.dumps(rules))
            (folder / "draft.drawio").write_bytes(data)
            calls = []
            overview = types.ModuleType("scripts.geo10.overview")
            overview.rebuild = lambda tree, registry: calls.append((tree, registry))
            parent = types.ModuleType("scripts.geo10")
            parent.__path__ = []
            with patch.dict(sys.modules, {"scripts.geo10": parent, "scripts.geo10.overview": overview}):
                proposal = plan(data, rules, "net", 1, 500, 300)
                reserved = reserve(folder, proposal, "New branch")
                self.assertEqual(1, len(calls))
                new_data = (folder / "draft.drawio").read_bytes()
                tree = ET.fromstring(new_data)
                portal = tree.find(f".//object[@id='{reserved['go']}']")
                self.assertIsNotNone(portal)
                page = tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
                obj = ET.SubElement(page, "object", id="new-figure")
                cell = ET.SubElement(obj, "mxCell", parent="layer-1", vertex="1")
                ET.SubElement(cell, "mxGeometry", x=str(proposal["x"]+10), y=str(proposal["y"]+110),
                              width="100", height="80", **{"as": "geometry"})
                (folder / "draft.drawio").write_bytes(ET.tostring(tree, encoding="utf-8"))
                bind(folder, proposal["address"], ["new-figure"])
                self.assertEqual(2, len(calls))
                bound = ET.parse(folder / "draft.drawio").getroot().find(f".//object[@id='{reserved['go']}']")
                self.assertIsNone(bound.get("atlasSource"))
                self.assertIsNone(bound.get("atlasWhy"))
                checked = ET.parse(folder / "draft.drawio").getroot()
                page = checked.find("diagram[@id='minion-atlas']/mxGraphModel/root")
                link = "data:action/json," + json.dumps({"actions": [{"viewbox": {
                    "x": 104, "y": 100, "width": 1840, "height": 1040, "atlasLod": "lod-3"}}]})
                portal = ET.SubElement(page, "object", id="authored-transition", label="Parse HTTP",
                    atlasSource="a", atlasWhy="Где разбирается запрос?", link=link)
                cell = ET.SubElement(portal, "mxCell", parent="layer-1", vertex="1")
                ET.SubElement(cell, "mxGeometry", x="4400", y="2550", width="120", height="40", **{"as": "geometry"})
                checked_bytes = ET.tostring(checked, encoding="utf-8")
                validate(checked_bytes, json.loads((folder / "geography.json").read_bytes()))
                portal.set("atlasWhy", "Вопрос без вопросительного знака")
                with self.assertRaisesRegex(ValueError, "atlasWhy"):
                    validate(ET.tostring(checked, encoding="utf-8"),
                             json.loads((folder / "geography.json").read_bytes()))

    def test_reserve_refuses_symlinked_draft(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "atlas-work") as tmp:
            folder = Path(tmp)
            rules = registry()
            (folder / "geography.json").write_text(json.dumps(rules))
            target = folder / "target.drawio"
            target.write_bytes(fixture())
            (folder / "draft.drawio").symlink_to(target)
            proposal = plan(fixture(), rules, "net", 1, 500, 300)
            with self.assertRaisesRegex(ValueError, "обычными файлами"):
                reserve(folder, proposal)

    def test_overview_with_fourteen_and_overflowing_entries_expands(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "atlas-work") as tmp:
            folder = Path(tmp)
            rules = registry()
            data = ET.fromstring(fixture())
            page = data.find("diagram[@id='minion-atlas']/mxGraphModel/root")
            for i in range(1, 18):
                if i == 1:
                    continue
                obj = ET.SubElement(page, "object", id=f"go-extra-{i}", label=f"net.1/{i}",
                                    link="data:action/json,{\"actions\":[{\"viewbox\":{\"x\":104,\"y\":100,\"width\":1840,\"height\":1040,\"atlasLod\":\"lod-1\"}}]}")
                cell = ET.SubElement(obj, "mxCell", parent="layer-1", vertex="1")
                ET.SubElement(cell, "mxGeometry", x=str(56+((i-1)%3)*576.6667), y=str(-966+((i-1)//3)*112), width="100", height="34", **{"as": "geometry"})
            (folder / "geography.json").write_text(json.dumps(rules))
            (folder / "draft.drawio").write_bytes(ET.tostring(data, encoding="utf-8"))
            proposal = plan((folder / "draft.drawio").read_bytes(), rules, "net", 1, 500, 300)
            result = reserve(folder, proposal)
            updated = ET.parse(folder / "draft.drawio").getroot()
            go = updated.find(f".//object[@id='{result['go']}']")
            fit = json.loads(updated.find(".//object[@id='atlas-map-fit-1']").get("link").split(",", 1)[1])["actions"][0]["viewbox"]
            geo = json.loads((folder / "geography.json").read_bytes())
            pos = go.find("mxCell/mxGeometry")
            self.assertGreater(float(pos.get("y")), -500)
            self.assertGreater(fit["height"], 1040)
            self.assertIn("net.1/2", geo["compact"]["reservations"])

    def test_real_compact03_registry_reserves_after_61_slots_on_copy(self):
        source = ROOT / "atlas_tools/fixtures/compact-03"
        with tempfile.TemporaryDirectory(dir=ROOT / "atlas-work") as tmp:
            folder = Path(tmp)
            shutil.copyfile(source.parent / "master-03/draft.drawio", folder / "draft.drawio")
            rules = json.loads((source / "geography.json").read_bytes())
            rules["compact"] = {"version": 1,
                                "slots": json.loads((source / "slots.json").read_bytes()),
                                "addresses": json.loads((source / "addresses.json").read_bytes())}
            (folder / "geography.json").write_text(json.dumps(rules))
            self.assertEqual(61, len(rules["compact"]["slots"]))
            before = (folder / "draft.drawio").read_bytes()
            proposal = plan(before, rules, "network", 1, 500, 300)
            result = reserve(folder, proposal, "Temporary test")
            after = (folder / "draft.drawio").read_bytes()
            updated = json.loads((folder / "geography.json").read_bytes())
            self.assertEqual("network.1/5", result["address"])
            self.assertEqual(62, len(updated["compact"]["slots"]))
            self.assertTrue((folder / "draft.drawio").read_bytes() != (source.parent / "master-03/draft.drawio").read_bytes())
            self.assertEqual(Architecture(before).relations, Architecture(after).relations)
            self.assertEqual(62, validate((folder / "draft.drawio").read_bytes(), updated)["slots"])


    def test_shared_column_and_different_lod(self):
        rules = registry()
        rules["domains"].append({"id": "other", "axisX": 1024, "anchors": []})
        rules["compact"]["slots"]["other.1/1"] = [0, 1]
        self.assertEqual(plan(fixture(), rules, "net", 1, 500, 300)["row"], 2)
        self.assertEqual(plan(fixture(), rules, "net", 2, 500, 300)["row"], 0)
        for width, height, gap in [(500, 1041, 40), (1841, 300, 40), (500, 300, float("inf"))]:
            with self.assertRaises(ValueError):
                plan(fixture(), rules, "net", 1, width, height, gap)

    def test_failed_bind_preserves_registry(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "atlas-work") as tmp:
            folder = Path(tmp)
            rules = registry()
            rules["compact"]["slots"]["net.1/2"] = [0, 1]
            del rules["compact"]["addresses"]["b"]
            geo = folder / "geography.json"
            geo.write_text(json.dumps(rules))
            (folder / "draft.drawio").write_bytes(fixture())
            with self.assertRaisesRegex(ValueError, "вышла"):
                bind(folder, "net.1/2", ["b"])
            self.assertEqual(json.loads(geo.read_bytes()), rules)


if __name__ == "__main__":
    unittest.main()
