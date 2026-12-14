import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from atlas_tools.geography import inspect_map, main


def fixture():
    root = ET.Element("mxfile")
    diagram = ET.SubElement(root, "diagram", id="minion-atlas")
    graph = ET.SubElement(diagram, "mxGraphModel")
    cells = ET.SubElement(graph, "root")
    ET.SubElement(cells, "mxCell", id="0")
    ET.SubElement(cells, "mxCell", id="1", parent="0")
    for lod in (2, 3):
        ET.SubElement(cells, "mxCell", id=f"layer-{lod}", parent="1", vertex="1")

    def vertex(uid, parent, x, y=10, width=20, height=10, value=""):
        obj = ET.SubElement(cells, "object", id=uid, sidebar="<table><tr></tr></table>")
        cell = ET.SubElement(obj, "mxCell", parent=parent, vertex="1", value=value)
        ET.SubElement(cell, "mxGeometry", x=str(x), y=str(y), width=str(width), height=str(height), **{"as": "geometry"})
        return cell

    def edge(uid, source, target, parent="layer-2", style="endArrow=block"):
        obj = ET.SubElement(cells, "object", id=uid)
        cell = ET.SubElement(obj, "mxCell", parent=parent, edge="1", source=source, target=target, style=style)
        ET.SubElement(cell, "mxGeometry", relative="1", **{"as": "geometry"})
        return cell

    ET.SubElement(cells, "mxCell", id="container", parent="layer-2", vertex="1")
    container_geom = ET.SubElement(cells[-1], "mxGeometry", x="200", y="50", width="300", height="200", **{"as": "geometry"})
    a = vertex("a", "container", 0, value="<table><tr><td>A</td></tr></table>")
    cells[-1].set("label", "<table><tr><td>Rendered label</td></tr></table>")
    b = vertex("b", "layer-2", 190, 60)
    c = vertex("c", "layer-2", 240, 60)
    vertex("d", "layer-3", 190, 60)
    edge("ab", "a", "b")
    edge("bc", "b", "c")
    # Hidden and arrowless edges must not create routes.
    hidden = edge("hidden", "a", "c", style="endArrow=block;opacity=0")
    arrowless = edge("arrowless", "c", "b", style="endArrow=none")
    button = ET.SubElement(cells, "object", id="button", link='data:action/json,{"actions":[{"viewbox":{"atlasLod":"lod-3"}}]}')
    ET.SubElement(button, "mxCell", parent="layer-2", vertex="1")
    ET.SubElement(button.find("mxCell"), "mxGeometry", x="0", y="0", width="20", height="10", **{"as": "geometry"})
    return ET.tostring(root, encoding="utf-8")


def registry(paths=None):
    return {"domains": [{"id": "net", "axisX": 210, "anchors": [{"lod": 2, "id": "a"}]}],
            "paths": paths or []}


class GeographyChecks(unittest.TestCase):
    def setUp(self):
        self.data = fixture()

    def test_parent_coordinates_axis_and_y_diagnostic(self):
        result = inspect_map(self.data, {"domains": [{"id": "net", "axisX": 210, "anchors": [{"lod": 2, "id": "a"}]}], "paths": []})
        self.assertFalse(result["errors"])
        self.assertEqual(210, result["anchors"][0]["x"])
        self.assertEqual(65, result["anchors"][0]["y"])
        # Y is reported as data and never gates success.
        self.assertIn("y", result["anchors"][0])

    def test_axis_mismatch_and_wrong_lod_fail(self):
        result = inspect_map(self.data, {"domains": [{"id": "net", "axisX": 0, "anchors": [{"lod": 2, "id": "a"}]}], "paths": []})
        self.assertEqual(1, len(result["errors"]))
        wrong_lod = inspect_map(self.data, {"domains": [{"id": "net", "axisX": 210, "anchors": [{"lod": 3, "id": "a"}]}], "paths": []})
        self.assertEqual(1, len(wrong_lod["errors"]))

    def test_oriented_native_path_and_reverse_failure(self):
        result = inspect_map(self.data, registry([{"from": "a", "to": "c"}, {"from": "c", "to": "b"}]))
        self.assertTrue(result["paths"][0]["ok"])
        self.assertEqual(["ab", "bc"], result["paths"][0]["route"]["edges"])
        self.assertFalse(result["paths"][1]["ok"])
        self.assertEqual(1, len(result["errors"]))

    def test_hidden_arrowless_cross_lod_and_button_endpoints_fail(self):
        result = inspect_map(self.data, registry([
            {"from": "a", "to": "button"}, {"from": "a", "to": "d"},
            {"from": "a", "to": "c"}, {"from": "b", "to": "c"},
        ]))
        self.assertEqual([False, False, True, True], [p["ok"] for p in result["paths"]])
        self.assertEqual(2, len(result["errors"]))

    def test_canvas_tables_counted_by_lod_not_sidebar(self):
        result = inspect_map(self.data, {"domains": [], "paths": []})
        self.assertEqual({"L2": {"tables": 1, "figures": 1}}, result["tables"])

    def test_hidden_terminal_or_container_blocks_routes_but_layer_state_does_not(self):
        doc = ET.fromstring(self.data)
        doc.find(".//object[@id='c']/mxCell").set("visible", "0")
        result = inspect_map(ET.tostring(doc), registry([{"from": "a", "to": "c"}]))
        self.assertFalse(result["paths"][0]["ok"])
        doc = ET.fromstring(self.data)
        doc.find(".//mxCell[@id='container']").set("style", "opacity=0")
        result = inspect_map(ET.tostring(doc), registry([{"from": "a", "to": "c"}]))
        self.assertFalse(result["paths"][0]["ok"])
        doc = ET.fromstring(self.data)
        doc.find(".//mxCell[@id='layer-2']").set("visible", "0")
        result = inspect_map(ET.tostring(doc), registry([{"from": "a", "to": "c"}]))
        self.assertTrue(result["paths"][0]["ok"])

    def test_navigation_cannot_replace_middle_node_or_anchor(self):
        doc = ET.fromstring(self.data)
        doc.find(".//object[@id='b']").set("kind", "navigation")
        rules = registry([{"from": "a", "to": "c"}])
        rules["domains"][0]["anchors"].append({"id": "b", "lod": 2})
        result = inspect_map(ET.tostring(doc), rules)
        self.assertFalse(result["paths"][0]["ok"])
        self.assertTrue(any("Кнопка" in message for message in result["errors"]))

    def test_zero_length_paths_and_malformed_registry_are_rejected(self):
        same = inspect_map(self.data, registry([{"from": "a", "to": "a"}]))
        self.assertFalse(same["paths"][0]["ok"])
        cases = [None, {}, {"domains": [{"id": "net", "axisX": "210", "anchors": [{"id": "a", "lod": 2}]}], "paths": []},
                 {"domains": [{"id": "net", "axisX": float("nan"), "anchors": [{"id": "a", "lod": 2}]}], "paths": []},
                 {"domains": [{"id": "net", "axisX": 1, "anchors": "bad"}], "paths": ["bad"]},
                 {"domains": [{"id": ["bad"], "axisX": 210, "anchors": [{"id": ["a"], "lod": 2}]}],
                  "paths": [{"from": ["a"], "to": "b"}]}]
        for bad_registry in cases:
            with self.subTest(registry=bad_registry):
                self.assertTrue(inspect_map(self.data, bad_registry)["errors"])

    def test_real_map_like_wrapper_label_and_plain_cell(self):
        # Mirrors the atlas mix: an object.label carries rendered HTML while
        # an independent top-level mxCell carries an ordinary anchor.
        result = inspect_map(self.data, {"domains": [{"id": "net", "axisX": 210, "anchors": [{"id": "a", "lod": 2}]}], "paths": []})
        self.assertFalse(result["errors"])
        self.assertEqual({"L2": {"tables": 1, "figures": 1}}, result["tables"])

    def test_cli_prints_json_and_returns_failure_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            map_path, registry_path = Path(tmp) / "map.drawio", Path(tmp) / "registry.json"
            map_path.write_bytes(self.data)
            registry_path.write_text(json.dumps(registry([{"from": "missing", "to": "b"}])))
            # Capture stdout without adding a CLI-specific dependency.
            import contextlib
            import io
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = main([str(map_path), str(registry_path)])
            self.assertEqual(1, status)
            self.assertIn("Нет ориентированного", json.loads(output.getvalue())["errors"][0])


if __name__ == "__main__":
    unittest.main()
