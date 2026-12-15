import tempfile
import unittest
from pathlib import Path
import importlib.util
import xml.etree.ElementTree as ET

from atlas_tools.lint_map import check

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "semantic-zoom-poc/minion-runner-atlas.drawio"
LEGEND = ROOT / "atlas-visual-key-v2.drawio"


class LintMapTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "base.drawio"
        self.draft = Path(self.tmp.name) / "draft.drawio"
        self.base.write_bytes(BASE.read_bytes())
        self.draft.write_bytes(BASE.read_bytes())

    def tearDown(self):
        self.tmp.cleanup()

    def mutate(self, fn):
        tree = ET.parse(self.draft)
        fn(tree.getroot())
        tree.write(self.draft, encoding="utf-8", xml_declaration=True)

    def test_edges_have_no_vertex_size(self):
        def add(root):
            graph = root.find("diagram/mxGraphModel/root")
            obj = ET.SubElement(graph, "object", id="test-flow", kind="relation")
            edge = ET.SubElement(obj, "mxCell", parent="layer-3", edge="1",
                                 source="network-receive-parser", target="network-receive-asgi")
            ET.SubElement(edge, "mxGeometry", relative="1", **{"as": "geometry"})
            obj = ET.SubElement(graph, "object", id="tiny-box", kind="caption")
            cell = ET.SubElement(obj, "mxCell", parent="layer-3", vertex="1")
            ET.SubElement(cell, "mxGeometry", width="0", height="0", **{"as": "geometry"})
        self.mutate(add)
        findings = check(self.base, self.draft, LEGEND)
        self.assertEqual(["tiny-box"], [f["id"] for f in findings if "dimensions" in f["message"]])

    def test_typed_plain_edge(self):
        def mark(root):
            graph = root.find("diagram/mxGraphModel/root")
            edge = ET.SubElement(graph, "mxCell", id="plain-edge", parent="layer-2", edge="1",
                                 source="network-packet-socket", target="network-packet-tcp")
            ET.SubElement(edge, "mxGeometry", relative="1", **{"as": "geometry"})
            edge.set("relationKind", "data")
            edge.set("style","dashed=1;endArrow=block;strokeColor=#245daa")
        self.mutate(mark)
        findings = check(self.base, self.draft, LEGEND)
        self.assertTrue(any("solid line" in row["message"] for row in findings))

    def test_unchanged_compact_map_is_not_reported(self):
        self.assertEqual([], check(self.base, self.draft, LEGEND))

    def test_added_unclassified_figure_and_duplicate_text(self):
        def add(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            graph = page.find("mxGraphModel/root")
            obj = ET.SubElement(graph, "object", id="test-new", label="Runner", tooltip="Runner")
            ET.SubElement(obj, "mxCell", vertex="1", parent="base", style="rounded=1;fillColor=#ffffff;strokeColor=#000000")
            ET.SubElement(obj.find("mxCell"), "mxGeometry", x="20", y="20", width="120", height="50", **{"as": "geometry"})
        self.mutate(add)
        result = check(self.base, self.draft, LEGEND)
        self.assertTrue(any(x["id"] == "test-new" and "atlasRole" in x["message"] for x in result))
        duplicates = [x for x in result if "Duplicate content across label and tooltip" in x["message"]]
        self.assertEqual(1, len(duplicates))

    def test_role_shape_and_missing_composite_parts(self):
        def add(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            graph = page.find("mxGraphModel/root")
            obj = ET.SubElement(graph, "object", id="sample", atlasRole="client", label="New Client")
            cell = ET.SubElement(obj, "mxCell", vertex="1", parent="base", style="shape=ellipse;fillColor=#fff;strokeColor=#000")
            ET.SubElement(cell, "mxGeometry", x="20", y="20", width="120", height="50", **{"as": "geometry"})
        self.mutate(add)
        result = check(self.base, self.draft, LEGEND)
        self.assertTrue(any("visual style fillColor differs" in x["message"] for x in result))
        self.assertTrue(any("silhouette differs" in x["message"] for x in result))
        self.assertTrue(any("missing legend parts" in x["message"] for x in result))

    def test_invalid_xml_gets_finding(self):
        self.draft.write_text("<mxfile>")
        result = check(self.base, self.draft, LEGEND)
        self.assertEqual("error", result[0]["severity"])
        self.assertEqual("xml-invalid", result[0]["id"])

    def test_deleted_child_is_reported_even_when_parent_is_unchanged(self):
        def add(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            graph = page.find("mxGraphModel/root")
            obj = ET.SubElement(graph, "object", id="composite", atlasRole="client", label="Client")
            cell = ET.SubElement(obj, "mxCell", vertex="1", parent="base", style="fillColor=#ffffff;strokeColor=#176b5a")
            ET.SubElement(cell, "mxGeometry", x="20", y="20", width="120", height="50", **{"as": "geometry"})
            child = ET.SubElement(graph, "object", id="composite-titlebar")
            ET.SubElement(child, "mxCell", vertex="1", parent="composite", style="fillColor=#176b5a;strokeColor=#176b5a")
        self.mutate(add)
        self.base.write_bytes(self.draft.read_bytes())
        def remove(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            graph = page.find("mxGraphModel/root")
            graph.remove(next(o for o in graph.findall("object") if o.get("id") == "composite-titlebar"))
        self.mutate(remove)
        result = check(self.base, self.draft, LEGEND)
        self.assertTrue(any(x["id"] == "composite" and "lost legend parts" in x["message"] for x in result))

    def test_composite_part_parent_must_match_legend(self):
        script = ROOT / ".agents/skills/atlas-author/scripts/component.py"
        spec = importlib.util.spec_from_file_location("atlas_component_test", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        def add(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            graph = page.find("mxGraphModel/root")
            for obj in ET.fromstring("<root>" + module.fragment("client", "fixture", "base", 10, 10, "Client", "example") + "</root>"):
                graph.append(obj)
        self.mutate(add)
        def corrupt(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            child = next(o for o in page.findall("mxGraphModel/root/object") if o.get("id") == "fixture-titlebar")
            child.find("mxCell").set("parent", "base")
        self.mutate(corrupt)
        result = check(self.base, self.draft, LEGEND)
        self.assertTrue(any(x["id"] == "fixture-titlebar" and "parent" in x["message"] for x in result))

    def test_changed_composite_child_is_checked_against_legend(self):
        script = ROOT / ".agents/skills/atlas-author/scripts/component.py"
        spec = importlib.util.spec_from_file_location("atlas_component_child_test", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        def add(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            graph = page.find("mxGraphModel/root")
            for obj in ET.fromstring("<root>" + module.fragment("client", "child-check", "base", 10, 10, "Client", "example") + "</root>"):
                graph.append(obj)
        self.mutate(add)
        self.base.write_bytes(self.draft.read_bytes())
        def corrupt(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            child = next(o for o in page.findall("mxGraphModel/root/object") if o.get("id") == "child-check-titlebar")
            child.find("mxCell").set("style", "fillColor=#ff0000;strokeColor=#ff0000;shape=ellipse")
        self.mutate(corrupt)
        result = check(self.base, self.draft, LEGEND)
        self.assertTrue(any(x["id"] == "child-check-titlebar" and "differs from legend" in x["message"] for x in result))

    def test_local_role_reason_requires_visible_notation_and_relation_grammar(self):
        def add(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            graph = page.find("mxGraphModel/root")
            obj = ET.SubElement(graph, "object", id="local-hidden", roleReason="special state")
            ET.SubElement(obj, "mxCell", vertex="1", parent="base", style="shape=ellipse;fillColor=#fff;strokeColor=#000")
            ET.SubElement(obj.find("mxCell"), "mxGeometry", x="10", y="10", width="40", height="40", **{"as": "geometry"})
            rel = ET.SubElement(graph, "object", id="new-relation", label="opens", kind="relation", relationKind="branch")
            edge = ET.SubElement(rel, "mxCell", edge="1", parent="base", source="network-receive-parser", target="network-receive-asgi", relationKind="branch", style="endArrow=block;strokeColor=#16836f")
            ET.SubElement(edge, "mxGeometry", relative="1", **{"as": "geometry"})
        self.mutate(add)
        result = check(self.base, self.draft, LEGEND)
        self.assertTrue(any(x["id"] == "local-hidden" and "visible caption" in x["message"] for x in result))
        self.assertTrue(any(x["id"] == "new-relation" and "dashed trace" in x["message"] for x in result))

    def test_visible_local_role_reason_is_accepted_with_warning_only(self):
        def add(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            graph = page.find("mxGraphModel/root")
            obj = ET.SubElement(graph, "object", id="local-visible", label="Такт ожидания", roleReason="Локальное состояние временной шкалы")
            ET.SubElement(obj, "mxCell", vertex="1", parent="base", style="fillColor=#fff;strokeColor=#000")
            ET.SubElement(obj.find("mxCell"), "mxGeometry", x="10", y="10", width="40", height="40", **{"as": "geometry"})
        self.mutate(add)
        result = check(self.base, self.draft, LEGEND)
        self.assertFalse(any(x["id"] == "local-visible" and x["severity"] == "error" for x in result))

    def test_modified_viewbox_checks_lod_layer_and_positive_size(self):
        import json
        def corrupt(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            nav = next(o for o in page.findall("mxGraphModel/root/object") if o.get("id") == "nav-0")
            nav.set("link", "data:action/json," + json.dumps({"actions": [{"viewbox": {"x": 0, "y": 0, "width": 0, "height": 200, "atlasLod": "lod-99"}}]}))
        self.mutate(corrupt)
        result = check(self.base, self.draft, LEGEND)
        self.assertTrue(any("no matching layer-N" in x["message"] for x in result))
        self.assertTrue(any("must be positive" in x["message"] for x in result))

    def test_topic_metadata_and_removed_anchor(self):
        def add(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            graph = page.find("mxGraphModel/root")
            anchor = ET.SubElement(graph, "object", id="topic-anchor", label="Mechanism")
            ET.SubElement(anchor, "mxCell", vertex="1", parent="base")
            topic = ET.SubElement(graph, "object", id="topic-fixture", kind="topic", anchorId="topic-anchor", question="What changes?", sourceRef="Lesson excerpt", origin="mentioned", topicStatus="open")
            ET.SubElement(topic, "mxCell", vertex="1", parent="base")
        self.mutate(add)
        self.base.write_bytes(self.draft.read_bytes())
        def remove(root):
            page = next(p for p in root.findall("diagram") if p.get("id") == "minion-atlas")
            graph = page.find("mxGraphModel/root")
            graph.remove(next(o for o in graph.findall("object") if o.get("id") == "topic-anchor"))
            topic = next(o for o in graph.findall("object") if o.get("id") == "topic-fixture")
            topic.set("question", " "); topic.set("sourceRef", ""); topic.set("origin", "guess"); topic.set("topicStatus", "bad")
        self.mutate(remove)
        result = check(self.base, self.draft, LEGEND)
        messages = [x["message"] for x in result if x["id"] == "topic-fixture"]
        self.assertTrue(any("anchor was removed" in x for x in messages))
        self.assertTrue(any("missing question" in x for x in messages))
        self.assertTrue(any("missing sourceRef" in x for x in messages))
        self.assertTrue(any("Invalid topic origin" in x for x in messages))
        self.assertTrue(any("Invalid topicStatus" in x for x in messages))


if __name__ == "__main__":
    unittest.main()
