"""Audit legacy navigation coverage and exact semantic frame membership."""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = ROOT / "atlas-work/concentric-10/before.drawio"
REGISTRY = ROOT / "atlas-domains/d60c23603d6ed35dd68c485184f04e80941e2378b4403ca2c6feef67d2bedd8e.json"
OUTPUT = Path(__file__).with_name("links.json")
PREFIX = "data:action/json,"
SPECIAL_ORIGINS = {
    "link-host": "infrastructure.2/1",
    "link-host-linux": "application.2/1",
    "network-relocation-linked-packet": "network.2/2",
    "network-relocation-linked-receive": "network.2/2",
    "protocol-compare-branch-read": "network.3/2",
    "protocol-compare-branch-osi": "network.3/2",
    "pv-http-to-stack": "network.3/2",
    "pv-http-to-tls": "network.3/2",
    "pv-http-to-app": "network.3/2",
    "pv-app-to-http": "application.3/5",
    "pv-app-to-stack": "application.3/5",
    "pv-app-to-tls": "application.3/5",
    "pv-app-read": "application.3/5",
    "pv-app-osi": "application.3/5",
    "pv-stack-to-http": "network.4/2",
    "pv-stack-to-tls": "network.4/2",
    "pv-stack-to-app": "network.4/2",
    "pv-stack-read": "network.4/2",
    "pv-stack-osi": "network.4/2",
    "pv-tls-to-http": "network.3/3",
    "pv-tls-to-stack": "network.3/3",
    "pv-tls-to-app": "network.3/3",
    "pv-tls-read": "network.3/3",
    "pv-tls-osi": "network.3/3",
}


def level_of(address: str) -> int:
    return int(address.split(".", 1)[1].split("/", 1)[0])


def read_source(source: Path):
    diagram = ET.parse(source).getroot().find("diagram[@id='minion-atlas']/mxGraphModel/root")
    if diagram is None:
        raise ValueError(f"Не найден minion-atlas: {source}")
    nodes = {node.get("id"): node for node in diagram if node.get("id")}
    cells = {}
    objects = {}
    for node in diagram:
        cell = node.find("mxCell") if node.tag == "object" else node
        if cell is not None:
            uid = node.get("id") if node.tag == "object" else cell.get("id")
            if uid:
                cells[uid] = cell
        if node.tag == "object":
            objects[node.get("id")] = node
    return nodes, cells, objects


def absolute_center(uid: str, cells: dict[str, ET.Element]) -> tuple[float, float]:
    cell = cells[uid]
    geometry = cell.find("mxGeometry")
    x = float(geometry.get("x", 0)) if geometry is not None else 0.0
    y = float(geometry.get("y", 0)) if geometry is not None else 0.0
    parent = cell.get("parent")
    seen = {uid}
    while parent and parent not in seen:
        seen.add(parent)
        parent_cell = cells.get(parent)
        if parent_cell is None:
            break
        parent_geometry = parent_cell.find("mxGeometry")
        if parent_geometry is not None:
            x += float(parent_geometry.get("x", 0))
            y += float(parent_geometry.get("y", 0))
        parent = parent_cell.get("parent")
    width = float(geometry.get("width", 0)) if geometry is not None else 0.0
    height = float(geometry.get("height", 0)) if geometry is not None else 0.0
    return x + width / 2, y + height / 2


def owner_layer(uid: str, cells: dict[str, ET.Element]) -> int | None:
    cell = cells.get(uid)
    seen = set()
    while cell is not None:
        if cell.get("id", "").startswith("layer-"):
            return int(cell.get("id").split("-", 1)[1])
        parent = cell.get("parent")
        if not parent or parent in seen:
            return None
        seen.add(parent)
        cell = cells.get(parent)
    return None


def target_action(node: ET.Element) -> dict:
    link = node.get("link", "")
    if link.startswith(PREFIX):
        return json.loads(link[len(PREFIX):])["actions"][0]
    if link.startswith("data:page/id,"):
        return {"page": link.split(",", 1)[1]}
    raise ValueError(f"Неизвестный адрес ссылки у {node.get('id')}: {link[:80]}")


def kind_for(uid: str, action: dict) -> str:
    if "atlasScenario" in action:
        return "scenario"
    if "page" in action:
        return "exercise"
    if uid.startswith("nav-") or uid.startswith("go-"):
        return "menu"
    if uid.endswith("-back") or uid.endswith("-linked-back"):
        return "back"
    view = action.get("viewbox", {})
    if (uid == "atlas-overview" or uid.startswith("atlas-map-fit") or
            uid.startswith("link-home-") or uid.endswith("-overview") or
            view.get("x") == 0 and view.get("y") == -1300):
        return "overview"
    return "portal"


def target_address(action: dict, slots: dict[str, list[int]]) -> str:
    view = action["viewbox"]
    lod = int(view["atlasLod"].removeprefix("lod-"))
    matches = [address for address, (col, row) in slots.items()
               if level_of(address) == lod and
               view["x"] == 104 + 2048 * col and view["y"] == 100 + 1200 * row]
    if not matches:
        raise ValueError(f"Не найден compact.slots для адреса {view}")
    return sorted(matches)[0]


def origin_address(uid: str, slots: dict[str, list[int]]) -> str:
    if uid in SPECIAL_ORIGINS:
        return SPECIAL_ORIGINS[uid]
    matches = [address for address in slots
               if uid.startswith("link-" + address.replace(".", "-", 1).replace("/", "-") + "--")]
    if len(matches) != 1:
        raise ValueError(f"Не найден однозначный origin slot в ID кнопки {uid}: {matches}")
    return matches[0]


def check_slot_geometry(uid: str, address: str, slots: dict[str, list[int]],
                        cells: dict[str, ET.Element]) -> None:
    col, row = slots[address]
    x, y = absolute_center(uid, cells)
    left, top = 104 + 2048 * col, 100 + 1200 * row
    if not (left <= x <= left + 1840 and top <= y <= top + 1040):
        raise ValueError(f"Геометрия {uid} ({x:.1f}, {y:.1f}) вне origin slot {address}")


def audit(links: list[dict], source_path: Path) -> dict:
    registry = json.loads(REGISTRY.read_text())
    slots = registry["compact"]["slots"]
    addresses = registry["compact"]["addresses"]
    nodes, cells, objects = read_source(source_path)
    expected = {uid for uid, node in objects.items() if node.get("link")}
    actual = [record["button"] for record in links]
    if len(actual) != len(set(actual)):
        raise ValueError("ID кнопки повторяется в links.json")
    if set(actual) != expected:
        raise ValueError(f"Покрытие исходных кнопок расходится: missing={sorted(expected-set(actual))[:8]}, extra={sorted(set(actual)-expected)[:8]}")
    counts = {}
    for record in links:
        uid, kind = record["button"], record["kind"]
        counts[kind] = counts.get(kind, 0) + 1
        action = target_action(objects[uid])
        expected_kind = kind_for(uid, action)
        if kind != expected_kind:
            raise ValueError(f"Неверный kind у {uid}: {kind} != {expected_kind}")
        if kind == "portal":
            source = record.get("source")
            if source not in addresses or source not in nodes:
                raise ValueError(f"Нет зарегистрированного source у {uid}: {source}")
            owner = owner_layer(uid, cells)
            origin = origin_address(uid, slots)
            if level_of(origin) != owner:
                raise ValueError(f"Origin slot не принадлежит кадру L{owner}: {uid} → {origin}")
            check_slot_geometry(uid, origin, slots, cells)
            if addresses[source] != origin:
                raise ValueError(f"Source в другом slot: {uid} → {source} ({addresses[source]}), ожидался {origin}")
            check_slot_geometry(source, origin, slots, cells)
            if owner_layer(source, cells) != owner:
                raise ValueError(f"Source физически находится вне кадра L{owner}: {uid} → {source}")
            if nodes[source].tag == "object" and nodes[source].get("link"):
                raise ValueError(f"Source сам является кнопкой: {uid} → {source}")
            if cells[source].get("vertex") != "1":
                raise ValueError(f"Source не является смысловой фигурой: {uid} → {source}")
            target = record.get("target")
            if target not in slots:
                raise ValueError(f"Portal target отсутствует в compact.slots: {uid} → {target}")
            if target_address(action, slots) != target:
                raise ValueError(f"Portal target не соответствует исходному адресу: {uid} → {target}")
            if not record.get("why", "").endswith("?"):
                raise ValueError(f"Нет короткого вопроса у {uid}")
        elif record.get("source") is not None or record.get("why") is not None:
            raise ValueError(f"Системная кнопка {uid} не должна иметь смысловую привязку")
        elif record.get("target") != action:
            raise ValueError(f"Потерян исходный payload у системной кнопки {uid}")
    return {"buttons": len(links), "kinds": dict(sorted(counts.items())), "portals": counts.get("portal", 0)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE,
                        help="карта для сверки; после применения можно передать before.drawio")
    args = parser.parse_args()
    links = json.loads(OUTPUT.read_text())
    print(json.dumps(audit(links, args.source), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
