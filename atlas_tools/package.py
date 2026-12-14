"""Build an optional workspace skill package, without installing or publishing it."""
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents/skills/atlas-author"
NAME = "engineering-atlas"
MANIFEST = {"$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
            "name": NAME, "version": "0.2.0",
            "description": "Автор Semantic Zoom для рабочей папки Engineering Atlas с atlas_tools и легендой V2"}


def build(output):
    entries = [p for p in SKILL.rglob("*") if p.is_file() and p.suffix in (".py", ".md", ".yaml")]
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("plugin.json", json.dumps(MANIFEST, ensure_ascii=False, indent=2))
        for src in sorted(entries):
            archive.write(src, "skills/atlas-author/" + src.relative_to(SKILL).as_posix())
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
        assert json.loads(archive.read("plugin.json")) == MANIFEST
        for path in ("SKILL.md", "scripts/component.py", "references/components.md", "references/domains.md", "references/model.md",
                     "references/patterns.md", "references/review.md", "agents/openai.yaml"):
            assert archive.read(f"skills/atlas-author/{path}") == (SKILL / path).read_bytes()
    return output


if __name__ == "__main__":
    print(build(ROOT / "atlas-work/packages" / f"{NAME}-{MANIFEST['version']}.zip"))
