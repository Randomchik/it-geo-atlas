"""Return selected map elements and the canonical records behind compact aliases."""
import argparse
from collections import deque
from html import unescape
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET


def records(path, requested):
    nodes = {}
    for page in ET.parse(path).findall("diagram"):
        for obj in page.findall("mxGraphModel/root/*"):
            cell = obj if obj.tag == "mxCell" else obj.find("mxCell")
            if cell is None:
                continue
            uid = obj.get("id") or cell.get("id")
            if uid:
                nodes.setdefault(uid, []).append((page.get("id"), obj, cell))
    queue = deque(requested)
    found = {}
    while queue:
        uid = queue.popleft()
        if uid in found:
            continue
        if uid not in nodes:
            raise ValueError(f"В {path} нет ID {uid}")
        found[uid] = []
        for page, obj, cell in nodes[uid]:
            row = {"page": page}
            for attr in ("label", "value", "tooltip", "description", "note", "sidebar", "canonicalId", "sourceRef"):
                if obj.get(attr):
                    row[attr] = " ".join(unescape(re.sub("<[^>]*>", " ", obj.get(attr))).split())
            for attr in ("source","target","parent"):
                if cell.get(attr):
                    row[attr] = cell.get(attr)
            queue.extend(k.strip() for k in obj.get("canonicalId","").split(";") if k.strip())
            found[uid].append(row)
    return found


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("ids", nargs="+")
    opts = parser.parse_args()
    print(json.dumps(records(opts.file, opts.ids), ensure_ascii=False, indent=2))
