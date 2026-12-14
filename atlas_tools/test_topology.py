import tempfile
from copy import deepcopy
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from atlas_tools.__main__ import ROOT, TARGET
from atlas_tools.lint_map import check
from atlas_tools.topology import Architecture


def route_fixture():
    return b'''<mxfile><diagram id="minion-atlas"><mxGraphModel><root>
    <mxCell id="0"/><mxCell id="1" parent="0"/>
    <mxCell id="layer-2" parent="1"/><mxCell id="layer-3" parent="1"/>
    <object id="overview"><mxCell parent="layer-2" vertex="1"/></object>
    <object id="detail"><mxCell parent="layer-3" vertex="1"/></object>
    <object id="menu" link='data:action/json,{"actions":[{"viewbox":{"atlasLod":"lod-2"}}]}'><mxCell parent="1" vertex="1"/></object>
    <object id="to-detail" link='data:action/json,{"actions":[{"viewbox":{"atlasLod":"lod-3"}}]}'><mxCell parent="layer-2" vertex="1"/></object>
    <object id="back" link='data:action/json,{"actions":[{"viewbox":{"atlasLod":"lod-2"}}]}'><mxCell parent="layer-3" vertex="1"/></object>
    <object id="stay" link='data:action/json,{"actions":[{"viewbox":{"atlasLod":"current"}}]}'><mxCell parent="layer-3" vertex="1"/></object>
    </root></mxGraphModel></diagram></mxfile>'''


class RouteChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = ROOT / TARGET
        cls.arch = Architecture(route_fixture())
        cls.forward = dict(lod=2, via=["menu"], entry="to-detail", targets=["detail"])
        cls.back = dict(lod=2, via=["menu", "to-detail"], entry="back", targets=["overview"])
        cls.questions = {"Путь пакета": {"overview", "detail"}}

    def test_forward_and_back(self):
        self.assertEqual([2, 2, 3], self.arch.trace(self.forward))
        self.assertEqual([2, 2, 3, 2], self.arch.trace(self.back))
        self.arch.check_connections(self.questions, [self.forward, self.back])

    def test_one_way_and_menu_are_not_enough(self):
        with self.assertRaisesRegex(ValueError, "опоре на L2"):
            self.arch.check_connections(self.questions, [self.forward])
        menu = dict(lod=3, via=["menu"], entry="to-detail", targets=["detail"])
        with self.assertRaisesRegex(ValueError, "опоре на L2"):
            self.arch.check_connections(self.questions, [self.forward, menu])

    def test_local_explanation_can_stay_local(self):
        route = dict(lod=3, via=[], entry="stay", targets=["detail"])
        self.arch.check_connections({"Одна роль": {"detail"}}, [route])
        self.assertEqual([3, 3], self.arch.trace(route))

    def test_incorrect_route_or_anchor(self):
        for change in [dict(entry="overview"), dict(lod=4, via=["to-detail"]), dict(targets=["network-relocation-bgp"] )]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.arch.trace({**self.forward, **change})

    def test_current_and_tail_whitespace(self):
        route = dict(lod=3, entry="stay", via=[], targets=["detail"])
        self.assertEqual([3, 3], self.arch.trace(route))
        doc = ET.parse(self.base)
        obj = doc.find(".//object[@id='atlas-map-fit']")
        obj.tail = "\n"
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / "case.drawio"
            doc.write(draft, encoding="utf-8")
            self.assertEqual([], check(self.base, draft, ROOT / "atlas-visual-key-v2.drawio"))
            obj.set("label", "Весь активный слой")
            doc.write(draft, encoding="utf-8")
            self.assertFalse([i for i in check(self.base, draft, ROOT / "atlas-visual-key-v2.drawio")
                              if i["severity"] == "error"])

    def test_button_collision_only_for_siblings(self):
        doc = ET.parse(self.base)
        root = doc.find("diagram/mxGraphModel/root")
        button = deepcopy(root.find("object[@id='go-network-4-1']"))
        button.set("id", "unrelated-return")
        root.append(button)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "case.drawio"
            for level, collision in (("layer-4", True), ("layer-3", False)):
                button.find("mxCell").set("parent", level)
                doc.write(path, encoding="utf-8")
                issues = check(self.base, path, ROOT / "atlas-visual-key-v2.drawio")
                self.assertEqual(collision, any("go-network-4-1" in i["message"] for i in issues))

    def test_nested_vertex_inherits_level(self):
        doc = ET.parse(self.base)
        graph = doc.find("diagram/mxGraphModel/root")
        obj = ET.SubElement(graph, "object", id="inside-app")
        ET.SubElement(obj, "mxCell", parent="network-receive-asgi", vertex="1")
        arch = Architecture(ET.tostring(doc.getroot(), encoding="utf-8"))
        self.assertEqual(3, arch.levels["inside-app"])
        self.assertEqual(["inside-app"], arch.summary(Architecture(self.base.read_bytes()))["nested_in_existing"])

    def test_plain_caption_retains_classification(self):
        doc = ET.parse(self.base)
        graph = doc.find("diagram/mxGraphModel/root")
        cell = ET.SubElement(graph, "mxCell", id="local-key", parent="layer-2", vertex="1",
                             value="A", roleReason="Состояние на шкале времени")
        ET.SubElement(cell, "mxGeometry", width="60", height="40", **{"as":"geometry"})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "case.drawio"
            doc.write(path, encoding="utf-8")
            issues = check(self.base, path, ROOT / "atlas-visual-key-v2.drawio")
            self.assertFalse([finding for finding in issues if finding["severity"] == "error"])
