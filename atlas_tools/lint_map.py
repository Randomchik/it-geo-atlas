"""Diff-aware checks for Engineering Atlas Draw.io drafts."""
import importlib.util
import json
import math
from html import unescape
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas_preview import validate


_ROOT = Path(__file__).resolve().parents[1]
_COMPONENTS = _ROOT / ".agents/skills/atlas-author/scripts/component.py"
_SPEC = importlib.util.spec_from_file_location("atlas_author_component", _COMPONENTS)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError(f"Cannot load atlas author component script: {_COMPONENTS}")
_COMPONENT = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_COMPONENT)
TEMPLATES = _COMPONENT.TEMPLATES


def _objects(path):
    root = ET.parse(path).getroot()
    result = {}
    for page in root.findall("diagram"):
        for item in page.findall("mxGraphModel/root/*"):
            if item.tag == "mxCell":
                if item.get("vertex") == "1" or item.get("link") or item.get("relationKind"):
                    wrapper = ET.Element("object", id=item.get("id"), label=item.get("value",""))
                    for name in ("link", "kind", "roleReason", "atlasRole", "anchorId", "origin", "relationKind",
                                 "topicStatus", "question", "sourceRef", "tooltip", "sidebar", "note"):
                        if name in item.attrib:
                            wrapper.set(name, item.get(name))
                    wrapper.append(item)
                    result[(page.get("id"), item.get("id"))] = wrapper
                continue
            cell = item.find("mxCell")
            if cell is not None:
                result[(page.get("id"), item.get("id"))] = item
    return root, result


def _plain(value):
    value = unescape(value or "")
    value = re.sub(r"<br\s*/?>", " ", value, flags=re.I)
    value = re.sub(r"<[^>]*>", " ", value)
    return " ".join(value.split()).casefold()


def _cell(obj):
    return obj.find("mxCell")


def _sig(obj):
    return ET.tostring(obj, encoding="unicode").rstrip()


def _diagram_ids(root):
    return {d.get("id") for d in root.findall("diagram")}


def _shape(obj):
    cell = _cell(obj)
    style = cell.get("style", "") if cell is not None else ""
    m = re.search(r"(?:^|;)shape=([^;]+)", style)
    return m.group(1) if m else ""


def _style(obj):
    cell = _cell(obj)
    return dict(re.findall(r"(?:^|;)([A-Za-z][A-Za-z0-9]*)=([^;]+)", cell.get("style", "") if cell is not None else ""))


def _cells(root):
    result = {}
    for page in root.findall("diagram"):
        for item in page.findall("mxGraphModel/root/*"):
            cell = item if item.tag == "mxCell" else item.find("mxCell")
            if cell is not None:
                ident = item.get("id") or cell.get("id")
                if ident:
                    result[(page.get("id"), ident)] = cell
    return result


def _sample_expected_parent(sample_obj, role_ids, ident, root_parent):
    parent = _cell(sample_obj).get("parent")
    by_sample_id = {part: ident + part[len(role_ids[0]):] for part in role_ids}
    return by_sample_id.get(parent, root_parent)


def _button_rect(obj):
    cell = _cell(obj)
    if not obj.get("link", "").startswith("data:action/json,") or cell.get("vertex") != "1":
        return None
    geometry = cell.find("mxGeometry")
    if geometry is None or geometry.get("relative") == "1":
        return None
    x, y, w, h = (float(geometry.get(k, "0")) for k in ("x", "y", "width", "height"))
    if w > 0 and h > 0:
        return (x, y, x + w, y + h)


def _button_collisions(before, after):
    groups = {}
    for key, obj in after.items():
        rect = _button_rect(obj)
        if not rect:
            continue
        parent = _cell(obj).get("parent")
        changed = (key not in before or _button_rect(before[key]) != rect or
                   _cell(before[key]).get("parent") != parent)
        siblings = groups.setdefault((key[0], parent), [])
        x, y, right, bottom = rect
        for other, (a, b, end, low), moved in siblings:
            if not (changed or moved):
                continue
            overlap = max(0, min(right, end) - max(x, a)) * max(0, min(bottom, low) - max(y, b))
            if overlap > min((right-x)*(bottom-y), (end-a)*(low-b)) / 2:
                yield (key[1], other) if changed else (other, key[1])
        siblings.append((key[1], rect, changed))


def check(base: Path, draft: Path, legend: Path) -> list[dict]:
    """Return {severity,id,message} findings for changes relative to base."""
    findings = []
    seen_findings = set()
    def add(severity, ident, message):
        key = (severity, ident, message)
        if key not in seen_findings:
            seen_findings.add(key)
            findings.append({"severity": severity, "id": ident, "message": message})
    try:
        bxml, dxml = base.read_bytes(), draft.read_bytes()
        validate(bxml); validate(dxml)
        broot, before = _objects(base); droot, after = _objects(draft)
        lroot = ET.parse(legend).getroot()
    except (OSError, ET.ParseError, ValueError) as e:
        add("error", "xml-invalid", f"Draw.io XML validation failed: {e}")
        return findings
    expected_pages = {"minion-atlas", "minion-recall"}
    for uid, other in _button_collisions(before, after):
        add("error", uid, f"Кнопки перекрываются больше чем наполовину: {uid} и {other}")
    if _diagram_ids(droot) - _diagram_ids(broot):
        add("error", "unexpected-page", "Use one architecture sheet. Review any change of sheet structure separately")
    for missing in expected_pages - _diagram_ids(droot):
        add("error", "required-page", f"Missing required page {missing}")
    samples = {o.get("id"): o for o in lroot.findall("diagram/mxGraphModel/root/object")}
    # The legend's exact silhouettes are keyed by component template IDs.
    changed = {key: obj for key, obj in after.items() if key not in before or _sig(obj) != _sig(before[key])}
    for key, obj in list(changed.items()):
        parent = (key[0], _cell(obj).get("parent"))
        previous = before.get(key)
        previous_parent = (key[0], _cell(previous).get("parent")) if previous is not None else None
        for ref in (parent, previous_parent):
            if ref in after and after[ref].get("atlasRole") in TEMPLATES:
                changed[ref] = after[ref]
    cells = _cells(droot)
    atlas_page = next((p for p in droot.findall("diagram") if p.get("id") == "minion-atlas"), None)
    atlas_cell_ids = {c.get("id") for c in atlas_page.findall("mxGraphModel/root/mxCell")} if atlas_page is not None else set()
    for (page, ident), obj in changed.items():
        link = obj.get("link", "")
        if link.startswith("data:page/id,"):
            target_page = link.split(",", 1)[1]
            if target_page not in _diagram_ids(droot):
                add("error", ident, f"Page navigation targets missing page {target_page}")
        if link.startswith("data:action/json,"):
            try:
                payload = json.loads(link[len("data:action/json,"):])
                actions = payload.get("actions", [])
                viewboxes = []
                for action in actions:
                    viewbox = action.get("viewbox") if isinstance(action, dict) else None
                    if viewbox is None:
                        continue
                    viewboxes.append(viewbox)
                    if not isinstance(viewbox, dict):
                        add("error", ident, "Invalid viewbox")
                        continue
                    target = viewbox.get("atlasLod")
                    if not isinstance(target, str) or not re.fullmatch(r"current|lod-\d+", target):
                        add("error", ident, "Changed action viewbox has no valid atlasLod")
                    elif target != "current" and "layer-" + target.removeprefix("lod-") not in atlas_cell_ids:
                        add("error", ident, f"LOD target {target!r} has no matching layer-N mxCell")
                    try:
                        width, height = float(viewbox["width"]), float(viewbox["height"])
                        if min(width, height) <= 0 or not all(math.isfinite(float(viewbox[k])) for k in ("x","y","width","height")):
                            add("error", ident, "Viewbox width and height must be positive")
                    except (KeyError, TypeError, ValueError):
                        add("error", ident, "Viewbox must have numeric width and height")
                if ident.startswith(("nav-", "link-")) and not viewboxes:
                    add("error", ident, "LOD navigation action has no viewbox")
            except (json.JSONDecodeError, AttributeError, TypeError):
                pass  # atlas_preview.validate reports malformed custom actions
        if page != "minion-atlas":
            continue
        cell = _cell(obj)
        if cell is None:
            continue
        if cell.get("edge") == "1" and (obj.get("kind") == "relation" or cell.get("relationKind") or obj.get("relationKind")):
            relation_kind = obj.get("relationKind") or cell.get("relationKind") or obj.get("relationType")
            valid_kinds = {"data", "control", "cause", "branch", "related"}
            if relation_kind not in valid_kinds:
                add("error", ident, f"Relation has invalid or missing relationKind: {relation_kind!r}")
            elif (page, ident) in changed:
                if obj.get("relationKind") and cell.get("relationKind") and obj.get("relationKind") != cell.get("relationKind"):
                    add("error", ident, "relationKind differs between object and mxCell")
                style = _style(obj)
                if relation_kind in {"data", "cause"} and style.get("dashed") == "1":
                    add("error", ident, f"Relation {relation_kind!r} requires a solid line")
                if relation_kind in {"control", "branch", "related"} and style.get("dashed") != "1":
                    add("error", ident, f"Relation {relation_kind!r} must use a dashed trace")
                if relation_kind == "related" and style.get("endArrow") != "open":
                    add("error", ident, "Relation 'related' must use an open arrowhead")
                if relation_kind == "cause" and style.get("startArrow") != "oval":
                    add("error", ident, "Relation 'cause' must use a cause marker at the start")
        role = obj.get("atlasRole")
        label = obj.get("label", "")
        shape = _shape(obj)
        detail_id = re.search(r"(?:-titlebar|-control-\d+|-app|-port|-segment-\d+|-label|-title)$", ident)
        if cell.get("vertex") == "1" and role is None and (label or shape) and ident not in {"atlas-sheet"} and not detail_id and not ident.startswith(("nav-", "link-", "learn-")):
            if not link and obj.get("kind") not in {"topic", "comparison", "explanation", "caption", "navigation"}:
                new = (page, ident) not in before
                reason = obj.get("roleReason", "").strip()
                visible_or_linked = bool(_plain(label)) or bool(link)
                severity = "error" if new and (not reason or not visible_or_linked) else "warning"
                add(severity, ident, "Changed/new semantic figure has no explicit atlasRole. Use a legend role or explain a local notation with roleReason")
            if obj.get("roleReason", "").strip() and not detail_id and not (_plain(label) or link):
                add("error", ident, "Local roleReason needs a visible caption or a link to its notation legend")
        if (page, ident) in before and before[(page, ident)].get("atlasRole") and not role:
            add("error", ident, "Removed atlasRole from existing component")
        if role:
            if role not in TEMPLATES:
                add("error", ident, f"Unknown atlasRole {role!r}")
            else:
                sample = samples.get(TEMPLATES[role][0])
                expected = _shape(sample) if sample is not None else ""
                if shape != expected:
                    add("error", ident, f"atlasRole {role!r} silhouette differs from legend ({shape or 'no named shape'}; expected {expected or 'no named shape'})")
                if sample is not None:
                    actual_style, legend_style = _style(obj), _style(sample)
                    for attribute in ("fillColor", "strokeColor", "rounded", "arcSize"):
                        if attribute in legend_style and actual_style.get(attribute) != legend_style[attribute]:
                            add("error", ident, f"atlasRole {role!r} visual style {attribute} differs from legend")
                # composite roles require companion cells whose IDs use the same suffix convention
                ids = TEMPLATES[role]
                if len(ids) > 1:
                    companions = {ident + part[len(ids[0]):]: part for part in ids[1:]}
                    missing = {name for name in companions if (page, name) not in after}
                    if missing:
                        add("error", ident, f"Composite role {role!r} is missing legend parts: {', '.join(sorted(missing))}")
                    for child_id, sample_id in companions.items():
                        child_obj, sample_part = after.get((page, child_id)), samples.get(sample_id)
                        if child_obj is None or sample_part is None:
                            continue
                        expected_parent = _sample_expected_parent(sample_part, ids, ident, cell.get("parent"))
                        actual_parent = _cell(child_obj).get("parent")
                        if actual_parent != expected_parent:
                            add("error", child_id, f"Composite part parent is {actual_parent!r}; expected {expected_parent!r}")
                        # Compare each child independently so edits to a child alone are checked.
                        if (page, child_id) in changed:
                            expected_child_shape = _shape(sample_part)
                            if _shape(child_obj) != expected_child_shape:
                                add("error", child_id, f"Composite part silhouette differs from legend part {sample_id!r}")
                            expected_child_style, actual_child_style = _style(sample_part), _style(child_obj)
                            for attribute in ("fillColor", "strokeColor", "rounded", "arcSize"):
                                if attribute in expected_child_style and actual_child_style.get(attribute) != expected_child_style[attribute]:
                                    add("error", child_id, f"Composite part visual style {attribute} differs from legend part {sample_id!r}")
        geo = cell.find("mxGeometry")
        if geo is not None and cell.get("vertex") == "1":
            try:
                w, h = float(geo.get("width", "0")), float(geo.get("height", "0"))
                if not detail_id and (w < 12 or h < 12 or w > 2400 or h > 1600):
                    add("warning", ident, f"Unusual figure dimensions {w:g}×{h:g}")
            except ValueError:
                pass  # validate() reports nonnumeric geometry as an error
        style = cell.get("style", "")
        visual = [k for k in ("fillColor", "strokeColor") if f"{k}=" in style]
        if not visual and cell.get("vertex") == "1" and ident != "atlas-sheet":
            add("warning", ident, "Figure has no explicit fillColor or strokeColor")
        surfaces = ("label", "tooltip", "note", "sidebar")
        populated = {surface: _plain(obj.get(surface, "")) for surface in surfaces}
        names = [name for name in surfaces if populated[name]]
        for index, one in enumerate(names):
            for other in names[index + 1:]:
                if populated[one] == populated[other]:
                    add("error", ident, f"Duplicate content across {one} and {other}")
        if ident.startswith(("nav-", "link-")) and link and not link.startswith("data:action/json,"):
            add("warning", ident, "LOD navigation link is not a custom action")
        if ident.startswith("nav-") and not link:
            add("warning", ident, "Navigation control has no link")
    # A composite can be damaged by deleting a child while leaving its parent byte-for-byte intact.
    deleted = {(page, ident) for page, ident in before if (page, ident) not in after}
    for (page, ident), obj in after.items():
        role = obj.get("atlasRole")
        if page != "minion-atlas" or role not in TEMPLATES or len(TEMPLATES[role]) < 2:
            continue
        ids = TEMPLATES[role]
        lost = [ident + part[len(ids[0]):] for part in ids[1:]
                if (page, ident + part[len(ids[0]):]) in deleted]
        if lost:
            add("error", ident, f"Composite role {role!r} lost legend parts: {', '.join(lost)}")
    base_cells = _cells(broot)
    for (page, ident), obj in after.items():
        if obj.get("kind") != "topic":
            continue
        anchor = obj.get("anchorId", "").strip()
        if not anchor:
            add("error", ident, "Topic is missing anchorId")
        elif (page, anchor) not in cells:
            suffix = " (anchor was removed)" if (page, anchor) in base_cells else ""
            add("error", ident, f"Topic anchor {anchor!r} does not exist{suffix}")
        if (page, ident) in changed:
            if not _plain(obj.get("question", "")):
                add("error", ident, "Topic is missing question")
            if not _plain(obj.get("sourceRef", "")):
                add("error", ident, "Topic is missing sourceRef")
            if obj.get("origin") not in {"mentioned", "suggested"}:
                add("error", ident, f"Invalid topic origin {obj.get('origin')!r}")
            if obj.get("topicStatus") not in {"open", "partial", "deferred", "covered"}:
                add("error", ident, f"Invalid topicStatus {obj.get('topicStatus')!r}")
    return findings
