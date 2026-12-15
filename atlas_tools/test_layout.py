import unittest
from xml.etree import ElementTree as ET

from atlas_tools.__main__ import TARGET
from atlas_tools.layout import collisions, rectangles, space
from atlas_tools.topology import Architecture
from atlas_tools.test_geography import fixture


class PlacementChecks(unittest.TestCase):
    def test_occupied_compact_area_moves_the_entire_new_branch(self):
        data = TARGET.read_bytes()
        stack = next(box for box in rectangles(Architecture(data)) if box.uid == "pv-stack")
        x, y = stack.left, stack.top
        candidate = space(data, 4, x, y, 1600, 980)
        self.assertGreater(candidate["y"], y)
        self.assertIn("pv-stack", candidate["blockers"])
        self.assertEqual(x, candidate["x"])
        for row in rectangles(Architecture(data)):
            if row.lod == 4 and row.left < x+1640 and row.right > x-40:
                self.assertTrue(row.bottom + 40 <= candidate["y"] or
                                row.top >= candidate["y"] + 1020)

    def test_negative_positions_and_sizes(self):
        self.assertEqual(-200, space(fixture(), 2, -200, 25, 50, 50)["x"])
        with self.assertRaises(ValueError):
            space(fixture(), 2, 1, 1, -2, 1)
        with self.assertRaises(ValueError):
            space(fixture(), 9, 0, 0, 1, 1)

    def test_report_only_changed_siblings(self):
        before = Architecture(fixture())
        self.assertEqual([], list(collisions(before, before)))
        doc = ET.fromstring(fixture())
        g = doc.find(".//object[@id='c']/mxCell/mxGeometry")
        g.set("x", "198")
        issues = list(collisions(before, Architecture(ET.tostring(doc))))
        self.assertTrue(any("c × b" in row for row in issues))
        self.assertFalse(any("c × a" in row for row in issues))
