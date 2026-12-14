"""Generate draw.io XML fragments from the V2 legend without editing a map."""
from __future__ import annotations

import argparse
from copy import deepcopy
from html import escape
from pathlib import Path
import re
import xml.etree.ElementTree as ET


TEMPLATES = {
    "client": ("client", "client-titlebar", "client-control-1", "client-control-2", "client-control-3", "client-app"),
    "balancer": ("gateway",), "api": ("orders", "orders-port"), "interface": ("orders-port",),
    "cache": ("cache",),
    "queue": ("queue", "queue-segment-1", "queue-segment-2", "queue-segment-3", "queue-label"),
    "database": ("storage",), "process": ("api-process",), "program": ("artifact",),
    "host": ("host", "host-title"), "container": ("isolation", "isolation-title"),
    "environment": ("env",), "team": ("team",), "security": ("access",),
    "command": ("command",), "switch": ("switch",),
}

LEGEND = Path("atlas-visual-key-v2.drawio")
ID_RE = re.compile(r"[a-zA-Z0-9_.:-]+\Z")


def _samples(legend=LEGEND):
    root = ET.parse(legend).getroot()
    return {o.get("id"): o for o in root.findall("diagram/mxGraphModel/root/object")}


def _fragment(objects):
    return "\n".join(ET.tostring(o, encoding="unicode").strip() for o in objects)


def _label(title, detail):
    return f"<b>{escape(title)}</b><br><span style=\"font-size:15px\">{escape(detail)}</span>"


def add_details(xml_fragment, *, note=None, note_title=None, sidebar=None,
                sidebar_title=None, tooltip=None):
    """Attach independent viewer properties to the first (root) object in a fragment.

    note/sidebar are HTML, like the map's existing properties. tooltip is plain text.
    Unspecified values do not overwrite existing attributes.
    """
    wrapper = ET.fromstring("<fragment>" + xml_fragment + "</fragment>")
    root = wrapper.find("object")
    if root is None:
        raise ValueError("Фрагмент не содержит корневого object")
    for key, value in (("note", note), ("noteTitle", note_title),
                       ("sidebar", sidebar), ("sidebarTitle", sidebar_title),
                       ("tooltip", tooltip)):
        if value is not None:
            root.set(key, value)
    return _fragment(list(wrapper))


def fragment(role, uid, parent, x, y, title, detail, *, note=None,
             note_title=None, sidebar=None, sidebar_title=None, tooltip=None):
    """Return a legend-shaped object fragment; coordinates are relative to parent."""
    if role not in TEMPLATES:
        raise ValueError(f"Неизвестная роль: {role}")
    ids = TEMPLATES[role]
    samples = _samples()
    parts = [deepcopy(samples[key]) for key in ids]
    names = {key: uid + key[len(ids[0]):] for key in ids}
    if any(not ID_RE.fullmatch(v) for v in (uid, parent)):
        raise ValueError("Для ID используй латиницу, цифры и знаки . _ : -")
    if len(set(names.values())) != len(names) or parent in names.values():
        raise ValueError("ID частей фигуры совпадают между собой или с родителем")
    main = parts[0]
    for key, obj in zip(ids, parts):
        obj.set("id", names[key])
        # Legend examples may carry explanatory copy; only keep values supplied by caller.
        for attr in ("tooltip", "note", "noteTitle", "sidebar", "sidebarTitle"):
            obj.attrib.pop(attr, None)
        cell = obj.find("mxCell")
        source_parent = cell.get("parent")
        cell.set("parent", parent if obj is main else names.get(source_parent, parent))
    main.set("atlasRole", role)
    main.attrib.pop("role", None)
    geo = main.find("mxCell/mxGeometry")
    geo.set("x", str(x)); geo.set("y", str(y))
    label = _label(title, detail)
    if role == "process":
        main.set("label", label)
    elif role == "balancer":
        main.set("label", _label("LB · " + title, detail + " ↗ ↘"))
    elif role == "cache":
        main.set("label", _label("◈ " + title, detail))
    elif role == "client":
        parts[1].set("label", f"<b>{escape(title)}</b>")
        parts[-1].set("label", escape(detail))
    elif role in ("queue", "host"):
        parts[-1].set("label", f"<b>{escape(title)}</b> · {escape(detail)}")
    elif role == "container":
        parts[-1].set("label", label)
    elif role == "interface":
        main.set("tooltip", f"{title} · {detail}")
    else:
        main.set("label", label)
    if role == "api":
        parts[1].set("tooltip", f"Вход API · {title}")
    # Root tooltip is caller-owned; the API port's tooltip remains on its child.
    if tooltip is not None:
        main.set("tooltip", tooltip)
    for key, value in (("note", note), ("noteTitle", note_title),
                       ("sidebar", sidebar), ("sidebarTitle", sidebar_title)):
        if value is not None:
            main.set(key, value)
    return _fragment(parts)


def relation(uid, parent, source, target, label, kind="data"):
    """Create a labeled directed connection using the shared relation grammar."""
    if kind not in ("data", "control", "cause", "branch", "related"):
        raise ValueError("kind должен быть data, control, cause, branch или related")
    if not all(ID_RE.fullmatch(v) for v in (uid, parent, source, target)):
        raise ValueError("Недопустимый ID")
    style = "edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;strokeWidth=2;"
    styles = {
        "data": "strokeColor=#245daa;",
        "control": "dashed=1;dashPattern=6 4;strokeColor=#72529a;",
        "cause": "strokeColor=#b54736;startArrow=oval;startFill=0;",
        "branch": "dashed=1;dashPattern=2 3;strokeColor=#16836f;",
        "related": "dashed=1;dashPattern=8 3 2 3;strokeColor=#6b7280;endArrow=open;endFill=0;",
    }
    style += styles[kind]
    obj = ET.Element("object", {"id": uid, "label": label, "kind": "relation", "relationType": kind, "relationKind": kind})
    ET.SubElement(obj, "mxCell", {"edge": "1", "parent": parent, "source": source, "target": target, "relationKind": kind, "style": style})
    ET.SubElement(obj.find("mxCell"), "mxGeometry", {"relative": "1", "as": "geometry"})
    return ET.tostring(obj, encoding="unicode")


def topic(uid, parent, x, y, anchor_id, question, origin, source_ref, status="open"):
    """Create a pending topic card with its required provenance metadata."""
    if origin not in ("mentioned", "suggested") or status not in ("open", "partial", "covered"):
        raise ValueError("origin: mentioned|suggested; status: open|partial|covered")
    if not all(ID_RE.fullmatch(v) for v in (uid, parent, anchor_id)):
        raise ValueError("Недопустимый ID")
    obj = deepcopy(_samples()["learn-lb"])
    obj.set("id", uid); obj.set("anchorId", anchor_id); obj.set("origin", origin)
    obj.set("topicStatus", status); obj.set("question", question); obj.set("sourceRef", source_ref)
    obj.find("mxCell").set("parent", parent)
    geo = obj.find("mxCell/mxGeometry"); geo.set("x", str(x)); geo.set("y", str(y))
    heading = "… Упомянули" if origin == "mentioned" else "＋ Рядом по смыслу"
    obj.set("label", f"<b>{heading}</b><br><span style=\"font-size:15px\">{escape(question)}</span>")
    return ET.tostring(obj, encoding="unicode")


def comparison(uid, parent, x, y, title, left_title, left_detail, right_title, right_detail, width=520):
    """Create a local side-by-side comparison with kind metadata, not a legend role."""
    if not all(ID_RE.fullmatch(v) for v in (uid, parent)):
        raise ValueError("Недопустимый ID")
    body = (f'<div style="font-family:Helvetica,Arial,sans-serif;color:#17283b;font-size:18px;width:{int(width)}px">'
            f"<b>{escape(title)}</b><table style=\"width:100%;border-spacing:8px 6px;text-align:left\"><tr>"
            f"<th>{escape(left_title)}</th><th>{escape(right_title)}</th></tr><tr>"
            f"<td>{escape(left_detail)}</td><td>{escape(right_detail)}</td></tr></table></div>")
    obj = ET.Element("object", {"id": uid, "label": body, "kind": "comparison", "comparisonMode": "local-pair"})
    cell = ET.SubElement(obj, "mxCell", {"vertex": "1", "parent": parent, "style": "html=1;whiteSpace=wrap;align=left;verticalAlign=middle;rounded=1;spacing=8;fillColor=#f8fafc;strokeColor=#9aabbc;"})
    ET.SubElement(cell, "mxGeometry", {"x": str(x), "y": str(y), "width": str(int(width)), "height": "112", "as": "geometry"})
    return ET.tostring(obj, encoding="unicode")


def explanation(uid, parent, x, y, title, detail):
    """Create a separate explanatory card; details stay outside the comparison."""
    if not all(ID_RE.fullmatch(v) for v in (uid, parent)):
        raise ValueError("Недопустимый ID")
    obj = ET.Element("object", {"id": uid, "label": _label(title, detail), "kind": "explanation"})
    cell = ET.SubElement(obj, "mxCell", {"vertex": "1", "parent": parent, "style": "html=1;whiteSpace=wrap;align=left;verticalAlign=middle;rounded=1;spacing=8;fillColor=#fffdf5;strokeColor=#d7c58f;"})
    ET.SubElement(cell, "mxGeometry", {"x": str(x), "y": str(y), "width": "300", "height": "84", "as": "geometry"})
    return ET.tostring(obj, encoding="unicode")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("fragment", help="Фигура из легенды V2")
    p.add_argument("role", choices=TEMPLATES); p.add_argument("uid"); p.add_argument("parent")
    p.add_argument("x", type=int); p.add_argument("y", type=int); p.add_argument("title"); p.add_argument("detail")
    p.add_argument("--note"); p.add_argument("--note-title"); p.add_argument("--sidebar"); p.add_argument("--sidebar-title"); p.add_argument("--tooltip")
    e = sub.add_parser("relation", help="Связь данных или управления")
    e.add_argument("uid"); e.add_argument("parent"); e.add_argument("source"); e.add_argument("target"); e.add_argument("label"); e.add_argument("--kind", choices=("data", "control", "cause", "branch", "related"), default="data")
    t = sub.add_parser("topic", help="Открытая тема с источником и якорем")
    t.add_argument("uid"); t.add_argument("parent"); t.add_argument("x", type=int); t.add_argument("y", type=int); t.add_argument("anchor_id"); t.add_argument("question"); t.add_argument("origin", choices=("mentioned", "suggested")); t.add_argument("source_ref")
    c = sub.add_parser("comparison", help="Локальная пара сравнения")
    for arg in ("uid", "parent"): c.add_argument(arg)
    c.add_argument("x", type=int); c.add_argument("y", type=int)
    for arg in ("title", "left_title", "left_detail", "right_title", "right_detail"): c.add_argument(arg)
    c.add_argument("--width", type=int, default=520)
    x = sub.add_parser("explanation", help="Отдельное пояснение")
    for arg in ("uid", "parent"): x.add_argument(arg)
    x.add_argument("x", type=int); x.add_argument("y", type=int); x.add_argument("title"); x.add_argument("detail")
    args = parser.parse_args()
    if args.command is None:
        parser.print_help(); return
    try:
        if args.command == "fragment":
            result = fragment(args.role, args.uid, args.parent, args.x, args.y, args.title, args.detail,
                              note=args.note, note_title=args.note_title, sidebar=args.sidebar,
                              sidebar_title=args.sidebar_title, tooltip=args.tooltip)
        elif args.command == "relation": result = relation(args.uid, args.parent, args.source, args.target, args.label, args.kind)
        elif args.command == "topic": result = topic(args.uid, args.parent, args.x, args.y, args.anchor_id, args.question, args.origin, args.source_ref)
        elif args.command == "comparison": result = comparison(args.uid, args.parent, args.x, args.y, args.title, args.left_title, args.left_detail, args.right_title, args.right_detail, args.width)
        else: result = explanation(args.uid, args.parent, args.x, args.y, args.title, args.detail)
        print(result)
    except (OSError, ET.ParseError, KeyError, ValueError) as exc:
        parser.error(f"Проверь легенду и параметры. {exc}")


if __name__ == "__main__":
    main()
