import json
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch
import unittest
from xml.etree import ElementTree as ET

from atlas_tools import schema
from atlas_tools.__main__ import ROOT, TARGET, start, run, dump, digest, coverage
from atlas_tools.hook import evaluate
from atlas_tools.geography import inspect_map
from atlas_tools.topology import Architecture


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.live = self.root / TARGET
        self.live.parent.mkdir()
        shutil.copyfile(ROOT / "atlas_tools/fixtures/master-03/before.drawio", self.live)
        shutil.copyfile(ROOT / "atlas-visual-key-v2.drawio", self.root / "atlas-visual-key-v2.drawio")
        shutil.copyfile(ROOT / "atlas_tools/fixtures/master-03/before.json", self.root / "atlas-domains.json")
        self.folder = start(self.root, "pilot")
        self.draft = self.folder / "draft.drawio"
        self.plan = json.loads((ROOT / "atlas_tools/evals/socket.lesson.json").read_bytes())
        self.plan["scenarios"] = [dict(entry="network-receive-entry", via=[],
                                         targets=["network-receive-parser", "network-receive-asgi"], lod=3)]
        self.before = self.live.read_bytes()
        self.draft.write_bytes(self.before.replace(b'value="complete request"', b'value="app(scope, receive, send)"', 1))
        self.save_plan()

    def save_plan(self):
        (self.folder / "lesson.json").write_bytes(dump(self.plan))

    def setup_evidence(self):
        fingerprint = run(self.root, "check", "pilot")["fingerprint"]
        route = self.plan["scenarios"][0]
        report = dict(sha256=digest(self.draft.read_bytes()), scenariosSha256=digest((self.folder / "scenarios.json").read_bytes()),
                      geographySha256=digest((self.folder / "geography.json").read_bytes()),
                      spatial=dict(passed=True), passed=True,
                      results=[dict(**route, width=1920, height=1080, passed=True, scenario=0)])
        (self.folder / "viewer").mkdir()
        (self.folder / "viewer/viewer.json").write_bytes(dump(report))
        review = dict(fingerprint=fingerprint, answers=[dict(question=self.plan["mechanisms"][0]["question"],
                      answer="Нет, тело доступно событиями через receive.", ids=["network-receive-data-5"])],
                      observations="Тестовая запись", problems=[], verdict="pass")
        (self.folder / "review.json").write_bytes(dump(review))
        return fingerprint

    def test_apply_only_verified(self):
        version = self.setup_evidence()
        run(self.root, "ready", "pilot")
        self.assertEqual(self.live.read_bytes(), self.before)
        with self.assertRaises(ValueError):
            run(self.root, "apply", "pilot", "stale")
        run(self.root, "apply", "pilot", version)
        self.assertEqual(self.live.read_bytes(), self.draft.read_bytes())
        self.assertNotEqual(self.live.read_bytes(), self.before)
        with self.assertRaises(ValueError):
            run(self.root, "apply", "pilot", version)

    def test_draft_changed_after_acceptance(self):
        version = self.setup_evidence()
        self.draft.write_bytes(self.draft.read_bytes()+b"\n")
        with self.assertRaisesRegex(ValueError,"Изменились"):
            run(self.root, "apply", "pilot", version)
        self.assertEqual(self.live.read_bytes(), self.before)

    def test_changed_source_or_route(self):
        version = self.setup_evidence()
        self.plan["through"] += "..."
        self.save_plan()
        with self.assertRaisesRegex(ValueError,"Заключение"):
            run(self.root,"apply","pilot",version)
        self.plan["scenarios"][0]["targets"].pop()
        self.save_plan()
        with self.assertRaisesRegex(ValueError,"маршрут"):
            run(self.root,"apply","pilot",version)
        self.live.write_bytes(self.before+b"\n")
        with self.assertRaisesRegex(ValueError,"Основа"):
            run(self.root,"apply","pilot",version)

    def test_invalid_evidence(self):
        self.plan["mechanisms"][0]["evidence"][0]["ids"] = ["bad-id"]
        self.save_plan()
        with self.assertRaisesRegex(ValueError,"ID"):
            run(self.root,"check","pilot")

    def test_no_overwrite(self):
        with self.assertRaises(FileExistsError):
            start(self.root, "pilot")
        with self.assertRaises(ValueError):
            start(self.root, "../bogus")
        with self.assertRaises(FileNotFoundError):
            run(self.root, "apply", "pilot", "bad")
        self.assertEqual(self.live.read_bytes(), self.before)

    def test_hooks(self):
        def hook(stage, name):
            return evaluate(dict(cwd=str(self.root), tool_name="apply_patch", hook_event_name=stage,
                tool_input=dict(command=f"*** Begin Patch\n*** Update File: {name}\n*** End Patch")), self.root)
        self.assertEqual(hook("PreToolUse",TARGET)["hookSpecificOutput"]["permissionDecision"],"deny")
        self.assertEqual(hook("PreToolUse","AGENTS.md"),{})
        self.draft.write_bytes(b"bad")
        result=hook("PostToolUse","atlas-work/pilot/draft.drawio")
        self.assertIn("xml-invalid",result["hookSpecificOutput"]["additionalContext"])
        self.draft.write_bytes(self.before + b"\n")
        with patch("atlas_tools.__main__.check_geography", side_effect=ValueError("compact v2 directions invalid")):
            result = hook("PostToolUse", "atlas-work/pilot/draft.drawio")
        self.assertIn("compact v2 directions invalid", result["hookSpecificOutput"]["additionalContext"])

    def test_coverage_ignores_map_layer_cells(self):
        before_tree = ET.fromstring(self.before)
        root = before_tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
        ET.SubElement(root, "mxCell", id="map-3", parent="0", vertex="1", value="map-3 · old")
        before = ET.tostring(before_tree, encoding="utf-8")
        after_tree = ET.fromstring(before)
        after_tree.find(".//mxCell[@id='map-3']").set("value", "map-3 · revised")
        questions, changed, removed = coverage(
            self.plan, before, ET.tostring(after_tree, encoding="utf-8").replace(
                b'value="complete request"', b'value="app(scope, receive, send)"', 1))
        self.assertTrue(questions)
        self.assertEqual(["network-receive-data-5"], changed)
        self.assertEqual([], removed)

    def test_json_schemas(self):
        for name in ("lesson","review"):
            self.assertEqual(getattr(schema,name), json.loads((ROOT / "atlas_tools" / (name + ".schema.json")).read_bytes()))

    def test_fingerprint_includes_geography_revision(self):
        result = run(self.root, "check", "pilot")
        geography = self.folder / "geography.json"
        self.assertEqual(digest(dump([digest(self.before), digest(self.draft.read_bytes()), self.plan,
                                      digest(geography.read_bytes())])), result["fingerprint"])
        geography.write_bytes(geography.read_bytes() + b" ")
        changed = run(self.root, "check", "pilot")
        self.assertNotEqual(result["fingerprint"], changed["fingerprint"])

    def test_geography_must_register_new_anchor_and_is_in_fingerprint(self):
        uid = "network-receive-asgi"
        doc = ET.fromstring(self.draft.read_bytes())
        obj = doc.find(f".//object[@id='{uid}']")
        self.assertIsNotNone(obj)
        obj.set("domainAnchor", "1")
        obj.set("domainId", "transport")
        self.draft.write_bytes(ET.tostring(doc, encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, "domainId"):
            run(self.root, "check", "pilot")

        arch = Architecture(self.draft.read_bytes())
        probe = inspect_map(self.draft.read_bytes(), {"domains": [{"id": "transport", "axisX": 0,
            "anchors": [{"id": uid, "lod": arch.levels[uid]}]}], "paths": []})
        x = probe["anchors"][0]["x"]
        geography = json.loads((ROOT / "atlas_tools/fixtures/master-03/before.json").read_bytes())
        geography["domains"].append({"id": "transport", "name": "Transport", "reason": "Тестовая область",
            "responsibility": "test", "boundary": "test", "growth": "test", "neighbors": ["network"],
            "axisX": x, "anchors": [{"id": uid, "lod": arch.levels[uid], "members": ["network-receive-parser"]}]})
        geo_path = self.folder / "geography.json"
        geo_path.write_bytes(dump(geography))
        first = run(self.root, "check", "pilot")["fingerprint"]
        expected = digest(dump([digest(self.before), digest(self.draft.read_bytes()), self.plan, digest(geo_path.read_bytes())]))
        self.assertEqual(expected, first)
        geo_path.write_bytes(dump(geography) + b" ")
        second = run(self.root, "check", "pilot")["fingerprint"]
        self.assertNotEqual(first, second)

    def test_geography_must_cover_domain_anchor_under_its_domain(self):
        uid = "network-receive-asgi"
        doc = ET.fromstring(self.draft.read_bytes())
        obj = doc.find(f".//object[@id='{uid}']")
        obj.set("domainAnchor", "1")
        obj.set("domainId", "transport")
        self.draft.write_bytes(ET.tostring(doc, encoding="utf-8"))
        arch = Architecture(self.draft.read_bytes())
        probe = inspect_map(self.draft.read_bytes(), {"domains": [{"id": "other", "axisX": 0,
            "anchors": [{"id": uid, "lod": arch.levels[uid]}]}], "paths": []})
        geo = json.loads((ROOT / "atlas_tools/fixtures/master-03/before.json").read_bytes())
        geo["domains"].append({"id": "other", "name": "Other", "reason": "Тестовая область",
            "responsibility": "test", "boundary": "test", "growth": "test", "neighbors": ["network"],
            "axisX": probe["anchors"][0]["x"],
            "anchors": [{"id": uid, "lod": arch.levels[uid], "members": ["network-receive-parser"]}]})
        (self.folder / "geography.json").write_bytes(dump(geo))
        with self.assertRaisesRegex(ValueError, "domainId"):
            run(self.root, "check", "pilot")

    def test_ready_requires_fhd_and_rejects_legacy_viewer_dimensions(self):
        self.setup_evidence()
        report_path = self.folder / "viewer/viewer.json"
        report = json.loads(report_path.read_bytes())
        report["results"][0]["width"] = 1380
        report["results"][0].pop("height")
        report_path.write_bytes(dump(report))
        with self.assertRaisesRegex(ValueError, "FHD"):
            run(self.root, "ready", "pilot")
