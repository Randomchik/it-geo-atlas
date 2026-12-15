import json
from pathlib import Path
import subprocess
from unittest import TestCase
from xml.etree import ElementTree as ET

from atlas_tools.__main__ import ROOT, TARGET, coverage, validate_review
from atlas_tools.source import records


class Acceptance(TestCase):
    def test_alias_expands_across_pages(self):
        data = records(ROOT / "ItAtlas.drawio", ["d-asgi", "d-parser"])
        self.assertEqual(set(data), {"d-asgi","d-parser","asgi","fastapi","uvicorn"})
        self.assertIn("Middleware", data["fastapi"][0]["label"])
        self.assertNotEqual(data["fastapi"][0]["page"],data["d-asgi"][0]["page"])

    def test_matrix_rejects_unreported_change(self):
        raw=(ROOT / TARGET).read_bytes()
        plan=json.loads((ROOT / "atlas_tools/evals/socket.lesson.json").read_bytes())
        tree=ET.fromstring(raw)
        for uid in ("network-receive-data-5","network-receive-data-3"):
            node=tree.find(f".//*[@id='{uid}']")
            node.set("value" if node.tag=="mxCell" else "label","test")
        with self.assertRaisesRegex(ValueError,"network-receive-data-3"):
            coverage(plan,raw,ET.tostring(tree,encoding="utf-8"))

    def test_review_rejects_unresolved_issue(self):
        review=dict(fingerprint="v",answers=[],problems=["обрезка"],observations="640",verdict="pass")
        with self.assertRaisesRegex(ValueError,"замечания"):
            validate_review(review,"v",{"Почему?":{"a"}})
        review["problems"]=[]
        with self.assertRaisesRegex(ValueError,"без проверенного ответа"):
            validate_review(review,"v",{"Почему?":{"a"}})

    def test_installed_hook_command(self):
        spec=json.loads((ROOT / ".codex/hooks.json").read_bytes())
        for stage in ("PreToolUse","PostToolUse"):
            config=spec["hooks"][stage][0]["hooks"][0]
            event={"tool_name":"apply_patch","cwd":str(ROOT),"hook_event_name":stage,
                   "tool_input":{"command":f"*** Begin Patch\n*** Update File: {TARGET}\n*** End Patch"}}
            result = subprocess.run(config["command"], input=json.dumps(event), shell=True,
                                    capture_output=True, text=True, cwd=ROOT, timeout=8, check=True)
            response=json.loads(result.stdout)
            if stage=="PreToolUse":
                self.assertEqual(response["hookSpecificOutput"]["permissionDecision"],"deny")
            else:
                self.assertEqual(response,{})
