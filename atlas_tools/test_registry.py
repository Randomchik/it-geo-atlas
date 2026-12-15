"""Regression cases from authoring trials, isolated from the permanent map."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from xml.etree import ElementTree as ET

from atlas_tools.__main__ import (ROOT, TARGET, check_geography, coverage, digest,
                                  dump, run, start)
from atlas_tools.geography import inspect_map, locate
from atlas_tools.registry import load_registry, migration_base
from atlas_tools.hook import evaluate
from atlas_tools.test_geography import fixture, registry
from atlas_tools.topology import Architecture


class Routes(unittest.TestCase):
    def test_titles_and_navigation_are_not_flow(self):
        tree = ET.fromstring(fixture())
        for edge in ("ab", "bc"):
            tree.find(f".//object[@id='{edge}']").set("relationKind", "data")
        routes = registry([{"from": "a", "to": "c", "kind": k} for k in ("walk", "flow", "data")])
        def checks():
            return [row["ok"] for row in inspect_map(ET.tostring(tree), routes)["paths"]]
        self.assertEqual(checks(), [True, True, True])
        tree.find(".//object[@id='b']").set("kind", "caption")
        self.assertEqual(checks(), [True, False, False])
        tree.find(".//object[@id='b']").set("kind", "application")
        tree.find(".//object[@id='bc']").set("relationKind", "related")
        self.assertEqual(checks(), [True, False, False])

    def test_explicit_edge_and_multistep_path(self):
        rows = [{"from":"a", "to":"c"}, {"from":"a", "to":"c", "edge":"ab"},
                {"from":"a", "to":"b", "edge":"ab"}, {"from":"a", "to":"b", "edge":"bc"}]
        results = inspect_map(fixture(), registry(rows))["paths"]
        self.assertEqual([True,False,True,False], [r["ok"] for r in results])
        self.assertEqual(["a","b","c"], results[0]["route"]["nodes"])

    def test_cause_start_circle_does_not_reverse_arrow(self):
        tree = ET.fromstring(fixture())
        tree.find(".//object[@id='ab']/mxCell").set("style", "startArrow=oval;endArrow=block")
        r = inspect_map(ET.tostring(tree), registry([{"from": "b", "to": "a"}]))
        self.assertFalse(r["paths"][0]["ok"])

    def test_typed_button_free_entry(self):
        a = Architecture(fixture())
        self.assertEqual([2], a.trace(dict(lod=2, via=[], entry="@path", targets=["a","c"])))
        with self.assertRaisesRegex(ValueError, "пару"):
            a.trace(dict(lod=2, via=[], entry="@path", targets=["a"]))


class Registry(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / TARGET).parent.mkdir()
        legacy = ROOT / "atlas_tools/fixtures/master-03/before.drawio"
        registry = ROOT / "atlas_tools/fixtures/master-03/before.json"
        shutil.copyfile(legacy, self.root / TARGET)
        shutil.copyfile(ROOT / "atlas-visual-key-v2.drawio", self.root / "atlas-visual-key-v2.drawio")
        shutil.copyfile(registry, self.root / "atlas-domains.json")
        self.before = (self.root / TARGET).read_bytes()
        self.folder = start(self.root, "test")
        self.geo = self.folder / "geography.json"
        self.reg = json.loads(self.geo.read_bytes())
        self.network = next(d for d in self.reg["domains"] if d["id"] == "network")
        self.plan = json.loads((ROOT / "atlas_tools/evals/socket.lesson.json").read_bytes())
        self.plan["scenarios"] = [dict(entry="network-receive-entry", via=[],
                                         targets=["network-receive-parser", "network-receive-asgi"], lod=3)]
        self.draft = self.folder / "draft.drawio"

    def check(self, data=None):
        self.geo.write_bytes(dump(self.reg))
        check_geography(self.folder, self.before, data or self.before, self.plan["scenarios"])

    def test_locate_real_centers_including_parent(self):
        rows = locate(self.before, ["cpu-quota","cpu-view","host-process"])
        self.assertEqual([r["x"] for r in rows], [885.5,902,1482.5])
        self.assertEqual(self.network["axisX"], 2815)
        self.check()

    def test_compact_v1_to_v2_migration_preserves_addresses_and_slot_keys(self):
        before = (ROOT / "atlas_tools/fixtures/master-03/draft.drawio").read_bytes()
        base = json.loads((ROOT / "atlas_tools/fixtures/master-03/after.json").read_bytes())
        registry = json.loads(json.dumps(base))
        old = registry["compact"]
        slots = {key: [-position[0], -position[1]] for key, position in old["slots"].items()}
        directions = {domain["id"]: float(i*20) for i, domain in enumerate(registry["domains"])}
        registry["compact"] = {"version": 2, "layout": {"origin": [104, 100], "columnStep": 2048,
            "rowStep": 1200, "width": 1840, "height": 1040, "center": [2, 2], "maxLod": 5},
            "directions": directions, "slots": slots, "addresses": dict(old["addresses"])}
        geography = dump(registry)
        participants = {uid for domain in base["domains"] for anchor in domain["anchors"]
                        for uid in [anchor["id"], *anchor.get("members", [])]}
        root = self.root
        migration_root = root / "atlas-domains/migrations"
        migration_root.mkdir(parents=True)
        destination = digest(before)
        hashes = {"source": digest(before), "sourceRegistry": digest(dump(base)),
                  "destination": destination, "destinationRegistry": digest(geography)}
        migration = {"hashes": hashes, "participants": {uid: old["addresses"][uid] for uid in participants}}
        (migration_root / f"{destination}.json").write_bytes(dump(migration))
        migrated = migration_base(root, base, before, before, geography)
        self.assertEqual(registry["compact"], migrated["compact"])

        changed = json.loads(json.dumps(registry))
        uid = next(iter(old["addresses"]))
        alternate = next(key for key in old["slots"] if key != old["addresses"][uid])
        changed["compact"]["addresses"][uid] = alternate
        changed_bytes = dump(changed)
        migration["hashes"]["destinationRegistry"] = digest(changed_bytes)
        (migration_root / f"{destination}.json").write_bytes(dump(migration))
        with self.assertRaisesRegex(ValueError, "compact.addresses"):
            migration_base(root, base, before, before, changed_bytes)

    def test_inventory_loss(self):
        self.plan["inventory"].append({"fragment":"first","outcome":"Понять первый пример"})
        with self.assertRaisesRegex(ValueError, "first"):
            coverage(self.plan, self.before, self.before)

    def test_deleting_files_and_anchors(self):
        self.geo.unlink()
        with self.assertRaisesRegex(ValueError, "geography.json"):
            check_geography(self.folder, self.before, self.before)
        self.network["anchors"].pop()
        with self.assertRaisesRegex(ValueError, "потеряна"):
            self.check()

    def test_remote_content_without_anchor_shift(self):
        tree = ET.fromstring(self.before)
        tree.find(".//*[@id='network-packet-physical']//mxGeometry").set("x", "9000")
        with self.assertRaisesRegex(ValueError, "вне области"):
            self.check(ET.tostring(tree, encoding="utf-8"))

    def test_axis_shift_rejected_even_across_non_adjacent_levels(self):
        self.network["anchors"].append({"lod": 0, "id": "product", "members": ["quota-setup"]})
        with self.assertRaisesRegex(ValueError, "ось X"):
            self.check()

    def test_shifted_anchor_and_changed_axis(self):
        tree = ET.fromstring(self.before)
        for mark in self.network["anchors"]:
            g = tree.find(f".//*[@id='{mark['id']}']//mxGeometry")
            g.set("x", str(float(g.get("x"))+25))
        self.network["axisX"] += 25
        with self.assertRaisesRegex(ValueError, "оси|ось"):
            self.check(ET.tostring(tree, encoding="utf-8"))

    def test_deleted_link_without_paths(self):
        tree = ET.fromstring(self.before)
        tree.find(".//mxCell[@id='network-packet-socket-tcp']").set("visible","0")
        with self.assertRaisesRegex(ValueError,"Нет пути"):
            self.check(ET.tostring(tree, encoding="utf-8"))

    def test_orphan_branch(self):
        tree = ET.fromstring(self.before)
        root = tree.find("diagram/mxGraphModel/root")
        for uid in ("new-a","new-b"):
            c = ET.SubElement(root, "mxCell", id=uid, parent="layer-3", vertex="1")
            ET.SubElement(c, "mxGeometry", width="55", height="35", **{"as":"geometry"})
        edge = ET.SubElement(root, "mxCell", id="path", source="new-a", target="new-b",
                             parent="layer-3", edge="1", relationKind="data")
        ET.SubElement(edge,"mxGeometry", relative="1", **{"as":"geometry"})
        self.reg["paths"] = [{"from":"new-a","to":"new-b","kind":"flow"}]
        with self.assertRaisesRegex(ValueError,"прежней фигурой"):
            self.check(ET.tostring(tree, encoding="utf-8"))

    def test_wrapper_relation_kind_requires_typed_path(self):
        tree = ET.fromstring(self.before)
        root = tree.find("diagram/mxGraphModel/root")
        c = root.find("mxCell[@id='network-packet-socket-tcp']")
        root.remove(c)
        wrapper = ET.SubElement(root, "object", id=c.attrib.pop("id"), relationKind="data")
        wrapper.append(c)
        self.reg["paths"] = [{"from":"network-packet-socket", "to":"network-packet-tcp"}]
        with self.assertRaisesRegex(ValueError, "Проверь путь механизма"):
            self.check(ET.tostring(tree,encoding="utf-8"))
        self.reg["paths"][0]["kind"] = "data"
        self.check(ET.tostring(tree,encoding="utf-8"))

    def test_patch_feedback_after_geography_change(self):
        self.draft.write_bytes(self.before.replace(b'value="complete request"', b'value="scope"', 1))
        self.network["anchors"].pop()
        self.geo.write_bytes(dump(self.reg))
        event = dict(cwd=str(self.root),tool_name="apply_patch",hook_event_name="PostToolUse",
                     tool_input=dict(command="*** Update File: atlas-work/test/geography.json"))
        reply = evaluate(event,self.root)["hookSpecificOutput"]
        self.assertIn("потеряна опора",reply["additionalContext"])

    def test_frames_require_different_levels(self):
        self.reg["frames"] = [{"domain": "network", "entries": ["packet-detail", "network-receive-entry"]}]
        self.plan["scenarios"].append(dict(lod=3, entry="packet-detail", via=[], targets=["network-packet-nic"]))
        with self.assertRaisesRegex(ValueError,"минимум двух LOD"):
            self.check()

    def test_unregistered_path_scenario(self):
        self.plan["scenarios"] = [dict(lod=3, entry="@path", via=[],
                                       targets=["network-packet-socket","network-packet-nic"])]
        with self.assertRaisesRegex(ValueError, "@path"):
            self.check()

    def test_roundtrip_exact_revision_and_stale_spatial_evidence(self):
        route = {"from":"network-packet-socket","to":"network-packet-nic","kind":"walk"}
        self.reg["paths"].append(route)
        self.geo.write_bytes(dump(self.reg))
        self.draft.write_bytes(self.before.replace(b'value="complete request"', b'value="app(scope, receive, send)"', 1))
        (self.folder / "lesson.json").write_bytes(dump(self.plan))
        token = run(self.root, "check", "test")["fingerprint"]
        (self.folder / "viewer").mkdir()
        report = dict(sha256=digest(self.draft.read_bytes()),scenariosSha256=digest(dump(self.plan["scenarios"])),
                      results=[dict(**self.plan["scenarios"][0],width=1920,height=1080,scenario=0,passed=True)],
                      passed=True,spatial=dict(passed=True),geographySha256="old")
        path = self.folder / "viewer/viewer.json"
        path.write_bytes(dump(report))
        with self.assertRaisesRegex(ValueError,"географией"):
            run(self.root,"ready","test")
        report["geographySha256"] = digest(self.geo.read_bytes())
        path.write_bytes(dump(report))
        (self.folder / "review.json").write_bytes(dump(dict(
            fingerprint=token,verdict="pass",problems=[],observations="Изолированный тест",
            answers=[dict(question=self.plan["mechanisms"][0]["question"],
                          answer="Достаточно заголовков", ids=["network-receive-data-5"])])))
        run(self.root, "apply", "test", token)
        following = start(self.root,"next")
        snapshot = json.loads((following/"geography.json").read_bytes())
        self.assertEqual(snapshot["inheritedPaths"],[route])
        self.assertEqual(snapshot["paths"],[])
        self.assertEqual(snapshot["base"],digest(self.draft.read_bytes()))
        self.assertEqual(load_registry(self.root,self.before)["inheritedPaths"],[])
        changed = ET.fromstring(self.draft.read_bytes())
        changed.find(".//mxCell[@id='network-packet-route-nic']").set("visible","0")
        with self.assertRaisesRegex(ValueError,"прежние пути"):
            check_geography(following,self.draft.read_bytes(),ET.tostring(changed,encoding="utf-8"))

    def test_compact_base_registry_simulation_in_temporary_root(self):
        compact = ROOT / "atlas_tools/fixtures/master-03/draft.drawio"
        registered = ROOT / "atlas_tools/fixtures/master-03/after.json"
        data = compact.read_bytes()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        (root / TARGET).parent.mkdir(parents=True)
        shutil.copyfile(compact, root / TARGET)
        shutil.copyfile(ROOT / "atlas-visual-key-v2.drawio", root / "atlas-visual-key-v2.drawio")
        shutil.copyfile(registered, root / "atlas-domains.json")
        self.assertEqual(digest(data), json.loads(registered.read_bytes())["base"])
        self.assertEqual(digest(data), load_registry(root, data)["base"])
        workspace = start(root, "compact-simulation")
        geography = json.loads((workspace / "geography.json").read_bytes())
        self.assertEqual(330, len(geography["inheritedPaths"]))
        check_geography(workspace, data, data, [])
