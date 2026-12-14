"""Smoke checks for component fragments against the real map in memory."""
from pathlib import Path
import subprocess
import sys
import unittest
from copy import deepcopy
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".agents/skills/atlas-author/scripts"))
import component


class ComponentTests(unittest.TestCase):
    def test_legend_shapes_nested_ids_and_real_map_non_mutation(self):
        map_path = ROOT / "semantic-zoom-poc/minion-runner-atlas.drawio"
        before = map_path.read_bytes()
        graph = ET.parse(map_path).getroot().find("diagram/mxGraphModel/root")
        existing = {o.get("id") for o in graph.iter("object")}
        sample_xml = ET.fromstring("<root>" + component.fragment("client", "demo-client", "layer-3", 20, 30, "Клиент", "GET /jobs") + "</root>")
        sample = sample_xml.find("object")
        sample_ids = {o.get("id") for o in sample_xml.findall("object")}
        self.assertTrue({"demo-client", "demo-client-titlebar", "demo-client-control-1", "demo-client-control-2", "demo-client-control-3", "demo-client-app"} <= sample_ids)
        self.assertFalse(sample_ids & existing)
        self.assertEqual(sample.get("atlasRole"), "client")
        self.assertIsNone(sample.get("role"))
        # Insert the emitted sibling objects into a copy of the real map root and
        # ensure the complete draw.io document remains well-formed.
        in_memory_map = ET.fromstring(before)
        real_root = in_memory_map.find("diagram/mxGraphModel/root")
        for obj in sample_xml.findall("object"):
            real_root.append(deepcopy(obj))
        reparsed = ET.fromstring(ET.tostring(in_memory_map, encoding="utf-8"))
        all_ids = [o.get("id") for o in reparsed.findall(".//object")]
        self.assertEqual(len(all_ids), len(set(all_ids)))
        self.assertEqual(map_path.read_bytes(), before)

    def test_api_port_keeps_nested_parent_and_expected_id(self):
        wrapper = ET.fromstring("<root>" + component.fragment("api", "demo-api", "layer-3", 5, 6, "Jobs", "GET /jobs") + "</root>")
        objects = wrapper.findall("object")
        root, port = objects
        self.assertEqual(root.get("atlasRole"), "api")
        self.assertEqual(port.get("id"), "demo-api-port")
        self.assertEqual(port.find("mxCell").get("parent"), "demo-api")
        self.assertIsNone(port.get("atlasRole"))

    def test_data_control_topic_comparison_and_explanation_kinds(self):
        data = ET.fromstring(component.relation("e1", "layer-3", "a", "b", "request"))
        control = ET.fromstring(component.relation("e2", "layer-3", "a", "b", "schedule", "control"))
        self.assertEqual(data.get("relationType"), "data")
        self.assertEqual((data.get("relationKind"), data.find("mxCell").get("relationKind")), ("data", "data"))
        self.assertIn("dashed=1", control.find("mxCell").get("style"))
        for kind in ("cause", "branch", "related"):
            edge = ET.fromstring(component.relation("edge-" + kind, "layer-3", "a", "b", "meaning", kind))
            self.assertEqual(edge.get("relationKind"), kind)
            self.assertEqual(edge.find("mxCell").get("relationKind"), kind)
            self.assertIn("strokeColor=", edge.find("mxCell").get("style"))
        with self.assertRaises(ValueError):
            component.relation("bad", "layer-3", "a", "b", "meaning", "ownership")
        topic = ET.fromstring(component.topic("t1", "layer-3", 1, 2, "api", "Что при timeout?", "mentioned", "чат:42"))
        self.assertEqual((topic.get("kind"), topic.get("anchorId"), topic.get("origin"), topic.get("topicStatus")), ("topic", "api", "mentioned", "open"))
        comp = ET.fromstring(component.comparison("c1", "layer-3", 1, 2, "Сравнение", "A", "одно", "B", "другое"))
        note = ET.fromstring(component.explanation("x1", "layer-3", 1, 2, "Причина", "Пояснение"))
        self.assertEqual(comp.get("kind"), "comparison")
        self.assertEqual(comp.get("comparisonMode"), "local-pair")
        self.assertEqual(note.get("kind"), "explanation")
        for obj in (topic, comp, note):
            self.assertIsNone(obj.get("atlasRole"))

    def test_user_properties_are_independent_and_xml_round_trip(self):
        fragment = component.fragment("api", "detail-api", "layer-3", 1, 2, "T<&", "D<&",
                                      note="<p>N<&</p>", note_title="Note<&",
                                      sidebar="<b>S<&</b>", sidebar_title="Side<&",
                                      tooltip="Tip<&")
        objects = ET.fromstring("<root>" + fragment + "</root>").findall("object")
        root, port = objects
        self.assertEqual((root.get("noteTitle"), root.get("note")), ("Note<&", "<p>N<&</p>"))
        self.assertEqual((root.get("sidebarTitle"), root.get("sidebar")), ("Side<&", "<b>S<&</b>"))
        self.assertEqual(root.get("tooltip"), "Tip<&")
        self.assertEqual(port.get("tooltip"), "Вход API · T<&")
        self.assertIn("T&lt;&amp;", root.get("label"))
        self.assertIn("D&lt;&amp;", root.get("label"))

        decorated = component.add_details(component.fragment("process", "detail-process", "layer-3", 1, 2, "P", "runs"),
                                          note="<p>hello &amp; goodbye</p>", note_title="Why",
                                          sidebar="<p>facts</p>", sidebar_title="Properties", tooltip="tip")
        process = ET.fromstring(decorated)
        self.assertEqual(process.get("note"), "<p>hello &amp; goodbye</p>")
        self.assertEqual(process.get("sidebarTitle"), "Properties")
        self.assertEqual(process.get("tooltip"), "tip")

    def test_cli_properties_and_parent_id_collision(self):
        output = subprocess.check_output([
            sys.executable, str(ROOT / ".agents/skills/atlas-author/scripts/component.py"),
            "fragment", "queue", "cli-queue", "layer-3", "3", "4", "Queue", "tasks",
            "--note", "<p>A & B</p>", "--note-title", "Details", "--sidebar", "<b>Facts</b>",
            "--sidebar-title", "Properties", "--tooltip", "Tip <&>"
        ], text=True)
        objects = ET.fromstring("<root>" + output + "</root>").findall("object")
        self.assertEqual(objects[0].get("note"), "<p>A & B</p>")
        self.assertEqual(objects[0].get("sidebarTitle"), "Properties")
        self.assertEqual(objects[0].get("tooltip"), "Tip <&>")
        with self.assertRaises(ValueError):
            component.fragment("client", "same", "same-app", 0, 0, "x", "y")

    def test_client_queue_process_labels_and_no_legend_example_copy(self):
        expected = {
            "client": ("Тест-клиент", "GET /x"),
            "queue": ("Тест-очередь", "event-x"),
            "process": ("Тест-процесс", "PID 7"),
        }
        for role, (title, detail) in expected.items():
            xml = component.fragment(role, "clean-" + role, "layer-3", 7, 9, title, detail)
            objects = ET.fromstring("<root>" + xml + "</root>").findall("object")
            self.assertFalse(any(any(sample in str(o.attrib) for sample in ("Учебный пример", "orders.bin", "машина A", "orders-1", "приложение", "PID 412")) for o in objects), role)
            root = objects[0]
            self.assertEqual(root.get("atlasRole"), role)
            if role == "client":
                self.assertIn(title, objects[1].get("label"))
                self.assertEqual(objects[-1].get("label"), detail)
            elif role == "queue":
                self.assertIn(title, objects[-1].get("label"))
                self.assertIn(detail, objects[-1].get("label"))
            else:
                self.assertIn(title, root.get("label"))
                self.assertIn(detail, root.get("label"))


if __name__ == "__main__":
    unittest.main()
