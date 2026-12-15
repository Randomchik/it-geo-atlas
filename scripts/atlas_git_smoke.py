#!/usr/bin/env python3
"""Build and verify a disposable compact-map lesson in a clean Atlas clone.

Run from the repository root after `python3 -B -m atlas_tools start git-smoke`.
The fixture lesson.json is kept separately; the map delta is deliberately tiny.
"""
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET


def run(*args):
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run(list(map(str, args)), check=True)


def main():
    fixture = Path("atlas_tools/fixtures/master-03-next/lesson.json")
    key = sys.argv[1] if len(sys.argv) > 1 else "git-smoke"
    sys.path.insert(0, str(Path.cwd()))
    from atlas_tools.__main__ import prepare
    work = prepare(Path.cwd(),key)
    if not work.is_dir() or work.is_symlink() or (work / "draft.drawio").read_bytes() != Path(
            "semantic-zoom-poc/minion-runner-atlas.drawio").read_bytes():
        raise SystemExit("Expected a fresh copy from atlas_tools start git-smoke")
    plan = subprocess.run([
        sys.executable, "-B", "-m", "atlas_tools.compact", key, "plan",
        "network", "4", "1840", "1040", "--reserve", "--title", "Проверка чтения из сокета",
    ], check=True, text=True, capture_output=True)
    print(plan.stdout, end="")
    registry_path = work / "geography.json"
    registry = json.loads(registry_path.read_text())
    address = json.loads(plan.stdout)["address"]
    if address != "network.4/5":
        raise SystemExit(f"Update the Atlas 2.0 smoke fixture for {address}")
    placement = json.loads(plan.stdout)
    x, y = placement["x"] + 736, placement["y"] + 340

    map_path = work / "draft.drawio"
    tree = ET.parse(map_path)
    page = tree.getroot().find("diagram[@id='minion-atlas']/mxGraphModel/root")
    if page is None:
        raise SystemExit("minion-atlas page is missing")
    if any(obj.get("id") in {"smoke-recv", "smoke-connection"} for obj in page.findall("object")):
        raise SystemExit("Smoke branch already exists; start a fresh git-smoke copy")
    node = ET.fromstring(
        '<object id="smoke-recv" label="&lt;b&gt;recv(3)&lt;/b&gt;&lt;br&gt;'
        '&lt;span style=&quot;font-size:15px&quot;&gt;ABC из ABCDEF&lt;/span&gt;" '
        'kind="process" atlasRole="process"><mxCell vertex="1" parent="layer-4" '
        'style="html=1;whiteSpace=wrap;align=center;verticalAlign=middle;fontFamily=Helvetica;'
        'fontSize=18;fontColor=#17283b;strokeWidth=1.8;ellipse;shape=ellipse;'
        'fillColor=#e1f4ed;strokeColor=#146b59;"><mxGeometry width="230" height="61" '
        'as="geometry" /></mxCell></object>')
    geom = node.find("mxCell/mxGeometry")
    geom.set("x", str(x))
    geom.set("y", str(y))
    edge = ET.fromstring(
        '<object id="smoke-connection" label="чтение" kind="relation" relationType="data" '
        'relationKind="data"><mxCell edge="1" parent="layer-4" source="network-receive-buffer" '
        'target="smoke-recv" relationKind="data" style="edgeStyle=none;noEdgeStyle=1;'
        'html=1;endArrow=block;endFill=1;strokeWidth=2;strokeColor=#245daa;'
        '"><mxGeometry relative="1" as="geometry" /></mxCell></object>')
    page.append(node)
    page.append(edge)
    tree.write(map_path, encoding="utf-8", xml_declaration=True)

    registry["paths"].append({"from": "network-receive-buffer", "to": "smoke-recv",
                              "kind": "data", "edge": "smoke-connection"})
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n")
    lesson = json.loads(fixture.read_bytes())
    if registry["compact"]["version"] == 2:
        target = "go-network-4-5"
        lesson["scenarios"] = [
            dict(lod=4,via=[],entry=target,targets=["smoke-recv","section-network-4-5"]),
            dict(lod=4,via=[target],entry="link-smoke-return",targets=["network-receive-buffer"]),
            dict(lod=4,via=[target],entry="map-recv-loop",targets=["network-receive-loop"]),
            dict(lod=4,via=[target],entry="atlas-overview",targets=["pin-"+address,"pin-network.4/1"]),
            dict(lod=4,via=[],entry="@path",targets=["network-receive-buffer","smoke-recv"]),
        ]
        lesson["mechanisms"][0]["evidence"][0]["ids"].extend(["link-smoke-return","map-recv-loop","atlas-margin"])
    (work / "lesson.json").write_text(json.dumps(lesson,ensure_ascii=False,indent=2))

    run(sys.executable, "-B", "-m", "atlas_tools.compact", key, "bind", address,
        "smoke-recv")
    if registry["compact"]["version"] == 2:
        run(sys.executable,"-B","-m","scripts.geo10.refresh",key,"--portal",
            "link-smoke-return","smoke-recv","network.4/1","Где ждут оставшиеся байты?")
        run(sys.executable,"-B","-m","scripts.geo10.refresh",key,"--portal",
            "map-recv-loop","smoke-recv","runtime.4/1","Что возобновит чтение сокета?")
    run(sys.executable, "-B", "-m", "atlas_tools", "check", key)
    run("node", "atlas_tools/viewer-check.cjs", work / "draft.drawio", work / "viewer",
        work / "scenarios.json")
    print(f"Verified {address} in {work}")


if __name__ == "__main__":
    main()
