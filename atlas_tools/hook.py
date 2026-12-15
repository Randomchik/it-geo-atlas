"""Local feedback for apply_patch. Acceptance is enforced separately by the CLI."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def evaluate(event, root=ROOT):
    if event.get("tool_name") != "apply_patch":
        return {}
    cwd = Path(event["cwd"]).resolve()
    patch = event["tool_input"]["command"]
    paths = {(cwd / name).resolve() for name in re.findall(
        r"^\*\*\* (?:Update File|Add File|Delete File|Move to): (.+)$", patch, re.M)}
    target = root / "semantic-zoom-poc/minion-runner-atlas.drawio"
    stage = event["hook_event_name"]
    if stage == "PreToolUse" and target in paths:
        return {"hookSpecificOutput": {"hookEventName": stage, "permissionDecision": "deny",
                "permissionDecisionReason": "Правь draft.drawio. Для согласованной записи используй python3 -m atlas_tools apply."}}
    if stage == "PostToolUse":
        feedback = []
        folders = {path.parent for path in paths if path.name in {"draft.drawio", "geography.json", "lesson.json"}
                   and path.parent.parent == root / "atlas-work"}
        for folder in sorted(folders):
            draft = folder / "draft.drawio"
            if not draft.is_file() or draft.is_symlink():
                continue
            from atlas_tools.lint_map import check
            issues = check(target, draft, root / "atlas-visual-key-v2.drawio")
            feedback.extend(f"{i['severity']} {i['id']} {i['message']}" for i in issues if i["severity"] == "error")
            if not feedback and (folder / "registry.sha256").is_file():
                from atlas_tools.__main__ import check_geography, coverage
                try:
                    before, after = target.read_bytes(), draft.read_bytes()
                    plan = json.loads((folder / "lesson.json").read_bytes())
                    registry = json.loads((folder / "geography.json").read_bytes())
                    if registry.get("compact", {}).get("version") == 2:
                        from atlas_tools.compact import validate
                        validate(after, registry)
                        if draft in paths:
                            from atlas_tools.canon import audit
                            frames = audit(after, registry)
                            feedback.extend(f"{frame['address']} · {message}" for frame in frames
                                            for message in frame["findings"][:1])
                        feedback.append(f"Обновление карты после ручных правок: python3 -B -m scripts.geo10.refresh {folder.name}")
                    if before != after:
                        check_geography(folder, before, after, plan.get("scenarios", []))
                        coverage(plan, before, after)
                except (OSError, ValueError, AttributeError, KeyError, TypeError) as exc:
                    feedback.append(f"Незавершённый черновик {folder.name}: {exc}")
            feedback.extend(f"{i['severity']} {i['id']} {i['message']}" for i in issues if i["severity"] != "error")
        if feedback:
            return {"hookSpecificOutput": {"hookEventName": stage,
                    "additionalContext": "Проверка черновика атласа\n" + "\n".join(feedback[:6])[:1200]}}
    return {}


if __name__ == "__main__":
    print(json.dumps(evaluate(json.load(sys.stdin)), ensure_ascii=False))
