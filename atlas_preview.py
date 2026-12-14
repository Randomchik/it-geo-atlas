#!/usr/bin/env python3
"""Validate a local Draw.io atlas and print a native Lightbox URL on demand."""

import argparse
import base64
import json
import math
from pathlib import Path
import sys
from urllib.parse import quote, unquote_to_bytes
import xml.etree.ElementTree as ET
import zlib


VIEWER = "https://viewer.diagrams.net/?lightbox=1&nav=1&layers=1&p=props&tooltip-icons=1"
ACTION_LINK = "data:action/json,"
PAGE_LINK = "data:page/id,"


def validate(xml):
    document = ET.fromstring(xml)
    pages = document.findall("diagram")
    if document.tag != "mxfile" or not pages:
        raise ValueError("Expected a Draw.io mxfile with at least one page")

    page_ids = [page.get("id") for page in pages]
    if not all(page_ids) or len(set(page_ids)) != len(page_ids):
        raise ValueError("Missing or duplicate page ID")

    for page in pages:
        page_id = page.get("id")
        root = page.find("mxGraphModel/root")
        if root is None:
            raise ValueError(f"{page_id}: expected an uncompressed mxGraphModel")
        cells = {}
        for item in root:
            cell = item if item.tag == "mxCell" else item.find("mxCell")
            if cell is None:
                continue
            cell_id = item.get("id") or cell.get("id")
            if not cell_id or cell_id in cells:
                raise ValueError(f"{page_id}: missing or duplicate cell ID {cell_id!r}")
            cells[cell_id] = (item, cell)

        for cell_id, (item, cell) in cells.items():
            context = f"{page_id}/{cell_id}"
            for field in ("parent", "source", "target"):
                target = cell.get(field)
                if target is not None and target not in cells:
                    raise ValueError(f"{context}: missing {field} cell {target!r}")
            ancestors = {cell_id}
            parent = cell.get("parent")
            while parent is not None and parent in cells:
                if parent in ancestors:
                    raise ValueError(f"{context}: cyclic containment")
                ancestors.add(parent)
                parent = cells[parent][1].get("parent")
            for geometry in cell.iter():
                if geometry.tag in ("mxGeometry", "mxRectangle", "mxPoint"):
                    for field in ("x", "y", "width", "height"):
                        value = geometry.get(field)
                        if value is not None and not math.isfinite(float(value)):
                            raise ValueError(f"{context}: invalid geometry {field}={value!r}")
            link = item.get("link", "")
            if link.startswith(PAGE_LINK) and link[len(PAGE_LINK):] not in page_ids:
                raise ValueError(f"{context}: missing page for {link!r}")
            if link.startswith(ACTION_LINK):
                try:
                    payload = json.loads(link[len(ACTION_LINK):])
                except json.JSONDecodeError as error:
                    raise ValueError(f"{context}: malformed custom action: {error.msg}") from error
                if not isinstance(payload, dict) or not isinstance(payload.get("actions"), list):
                    raise ValueError(f"{context}: custom link must contain an actions array")
                for action in payload["actions"]:
                    if isinstance(action, (int, float)) and not isinstance(action, bool):
                        continue  # Legacy draw.io links allow numeric delays.
                    if not isinstance(action, dict) or not action:
                        raise ValueError(f"{context}: invalid custom action step")
    return page_ids


def viewer_url(xml, page_id):
    encoded = quote(xml, safe="!'()*~").encode("ascii")
    compressor = zlib.compressobj(9, zlib.DEFLATED, -15)
    packed = base64.b64encode(compressor.compress(encoded) + compressor.flush())
    if unquote_to_bytes(zlib.decompress(base64.b64decode(packed), -15)) != xml:
        raise ValueError("Lightbox URL failed the XML round-trip check")
    page_hash = "#" + quote(json.dumps({"pageId": page_id}, separators=(",", ":")), safe="")
    return VIEWER + "#R" + packed.decode("ascii") + page_hash


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--url", action="store_true", help="print only the full Lightbox URL")
    parser.add_argument("--page", help="open this page ID (requires --url)")
    args = parser.parse_args()
    if args.page and not args.url:
        parser.error("--page requires --url")
    try:
        xml = args.file.read_bytes()
        pages = validate(xml)
        if args.page and args.page not in pages:
            raise ValueError(f"Unknown page ID {args.page!r}")
        if args.url:
            print(viewer_url(xml, args.page or pages[0]))
        else:
            print(f"OK {args.file}: {', '.join(pages)}")
    except (OSError, ET.ParseError, ValueError) as error:
        print(f"{args.file}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
