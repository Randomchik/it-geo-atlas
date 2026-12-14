"""Check the reviewed one-way transition and the protections on its successor."""
from copy import deepcopy
import json
import unittest

from atlas_tools.__main__ import ROOT, coverage
from atlas_tools.registry import migration_base, check_registry


class CompactPromotion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = ROOT / "atlas_tools/fixtures/master-03"
        cls.old = (folder / "before.drawio").read_bytes()
        cls.after = (folder / "draft.drawio").read_bytes()
        cls.registry = (folder / "geography.json").read_bytes()
        cls.base = json.loads((folder / "before.json").read_bytes())
        cls.snapshot = json.loads((folder / "after.json").read_bytes())
        cls.plan = json.loads((folder / "lesson.json").read_bytes())

    def test_transition_uses_exact_inputs(self):
        for base, old, after, registry in (
            (self.base, self.old, self.after + b" ", self.registry),
            (self.base, self.old + b" ", self.after, self.registry),
            (dict(self.base, domains=[]), self.old, self.after, self.registry),
            (self.base, self.old, self.after, self.registry + b" "),
        ):
            with self.assertRaises(ValueError):
                migration_base(ROOT, base, old, after, registry)
        projected = migration_base(ROOT, self.base, self.old, self.after, self.registry)
        self.assertEqual(projected["domains"], self.snapshot["domains"])

    def test_regular_lesson_cannot_use_another_layout(self):
        for field in ("slots", "addresses"):
            draft = deepcopy(self.snapshot)
            draft["compact"][field].popitem()
            with self.assertRaisesRegex(ValueError, "размещение"):
                check_registry(self.snapshot, draft, self.after, self.after, {}, [])
        missing = deepcopy(self.snapshot)
        del missing["compact"]
        with self.assertRaisesRegex(ValueError, "компактная"):
            check_registry(self.snapshot, missing, self.after, self.after, {}, [])

    def test_l5_and_bounds(self):
        self.assertTrue(any(r["lod"] == 5 for r in self.plan["scenarios"]))
        coverage(self.plan, self.old, self.after)
        invalid = deepcopy(self.plan)
        invalid["scenarios"][0]["lod"] = 6
        with self.assertRaisesRegex(ValueError, "LOD"):
            coverage(invalid, self.old, self.after)
