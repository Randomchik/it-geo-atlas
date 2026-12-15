"""Carry the atlas layout forward with the exact XML revision it describes."""
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from xml.etree import ElementTree as ET

from atlas_tools.geography import inspect_map, LINK_KINDS
from atlas_tools.topology import Architecture


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_registry(root, data):
    digest = sha256(data).hexdigest()
    snapshot = root / "atlas-domains" / f"{digest}.json"
    path = snapshot if snapshot.exists() else root / "atlas-domains.json"
    if not path.exists():
        return None
    record = json.loads(path.read_bytes())
    require(record.get("base") == digest, "Нет реестра для этой основы. Сверь atlas-domains.json и версию карты")
    return record


def save_snapshot(root, data, registry):
    record = dict(registry, base=sha256(data).hexdigest(), paths=[], frames=[])
    record["inheritedPaths"] = list(registry["inheritedPaths"])
    for route in registry["paths"]:
        if route not in record["inheritedPaths"]:
            record["inheritedPaths"].append(route)
    folder = root / "atlas-domains"
    folder.mkdir(exist_ok=True)
    dest = folder / (record["base"] + ".json")
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        tmp.write((json.dumps(record, indent=2, ensure_ascii=False) + "\n").encode())
    try:
        try:
            os.link(tmp.name, dest)
        except FileExistsError:
            require(json.loads(dest.read_bytes()) == record, "Другой реестр уже привязан к этой версии XML")
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def _spatial_changes(before, after):
    def layout(arch):
        result = {}
        for uid, cell in arch.cells.items():
            lod = arch.levels[uid]
            obj = arch.objects[uid]
            if lod is None or uid in arch.links or obj.get("kind") in {"topic", "navigation"}:
                continue
            g = cell.find("mxGeometry")
            if cell.get("edge") == "1":
                if g is not None:
                    g.tail = None
                result[uid] = (lod, cell.get("parent"), cell.get("source"), cell.get("target"),
                               cell.get("visible"), cell.get("style"), arch.relations[uid],
                               ET.tostring(g) if g is not None else None)
            elif cell.get("vertex") == "1" and g is not None:
                result[uid] = (lod, cell.get("parent"), cell.get("visible"),
                               *(float(g.get(k, 0)) for k in ("x", "y", "width", "height")))
        return result
    old, new = layout(before), layout(after)
    return {uid: new.get(uid, old.get(uid))[0] for uid in old.keys() | new.keys()
            if old.get(uid) != new.get(uid)}


def check_registry(base, registry, before, after, result, scenarios):
    require(registry.get("version") == 2 and registry.get("base") == base["base"],
            "geography.json относится к другой основе или версии")
    require(registry.get("inheritedPaths") == base["inheritedPaths"],
            "Изменены унаследованные маршруты. Сверь исходный реестр")
    if "compact" in base:
        layout = registry.get("compact")
        require(isinstance(layout, dict), "Утрачена компактная география")
        old_compact = base["compact"]
        require(layout.get("version") == old_compact.get("version"),
                "Изменена версия compact без подтверждённой миграции")
        require(layout.get("layout") == old_compact.get("layout"), "Изменены параметры сетки")
        require(layout.get("homes") == old_compact.get("homes"), "Изменены принятые центры уровней")
        for field in ("slots", "addresses"):
            actual = layout.get(field)
            require(isinstance(actual, dict), f"Утрачено compact.{field}")
            for key, value in old_compact[field].items():
                require(actual.get(key) == value, f"Изменено размещение {key}. Нужна отдельная миграция")
    if base.get("compact", {}).get("version") == 2:
        old_directions = base["compact"].get("directions", {})
        require(all(registry.get("compact", {}).get("directions", {}).get(k) == v
                    for k, v in old_directions.items()), "Изменено направление принятого домена")
    if base["inheritedPaths"]:
        inherited = inspect_map(after, dict(registry, paths=base["inheritedPaths"]))
        require(not inherited["errors"], "Нарушены прежние пути: " + ", ".join(inherited["errors"]))
    domains = {d["id"]: d for d in registry["domains"]}
    old = {d["id"]: d for d in base["domains"]}
    require(old.keys() <= domains.keys(), "Пропущен существующий домен")
    arch, old_arch = Architecture(after), Architecture(before)
    if "compact" in base:
        addresses = registry["compact"]["addresses"]
        unassigned = [uid for uid, cell in arch.cells.items()
                      if uid not in old_arch.cells and arch.levels[uid] is not None
                      and cell.get("vertex") == "1" and uid not in addresses
                      and uid not in arch.links and not uid.startswith(("section-", "link-recall-"))]
        require(not unassigned, f"Привяжи новые фигуры через compact bind: {unassigned}")
        unused = set(registry["compact"]["slots"]) - set(addresses.values())
        require(not unused, f"Нет материала в кадрах {sorted(unused)}")
    touched = _spatial_changes(old_arch, arch)
    areas = set()
    added_levels = {}
    for key, domain in domains.items():
        marks = {a["lod"]: a for a in domain["anchors"]}
        require(len(marks) == len(domain["anchors"]), f"{key}: нужна одна опора на уровень")
        prior = old.get(key)
        if prior:
            if registry.get("compact", {}).get("version") != 2:
                require(domain["axisX"] == prior["axisX"], f"{key}: ось домена отличается от принятой")
            for anchor in prior["anchors"]:
                mark = marks.get(anchor["lod"])
                require(mark and mark["id"] == anchor["id"] and
                        set(anchor["members"]) <= set(mark["members"]),
                        f"{key}: потеряна опора или участник {anchor['id']}")
        else:
            require(isinstance(domain.get("reason"), str) and domain["reason"].strip(),
                    f"{key}: обоснуй новый домен, его границы и второй механизм")
        for field in ("name", "responsibility", "boundary", "growth"):
            require(isinstance(domain.get(field), str) and domain[field].strip(),
                    f"{key}: заполни {field}")
        neighbors = domain.get("neighbors")
        require(isinstance(neighbors, list) and neighbors and
                all(isinstance(n, str) and n in domains and n != key for n in neighbors),
                f"{key}: проверь ссылки на соседние домены")
        levels = {a["lod"] for a in prior["anchors"]} if prior else set()
        for lod, mark in marks.items():
            require(mark.get("members"), f"{key} L{lod}: укажи участников области в members")
            areas.add(lod)
            if lod not in levels and len(marks) > 1:
                added_levels.setdefault(key, set()).add(lod)
    require(set(touched.values()) <= areas, "Укажи опору затронутого LOD в geography.json")
    covered = set()
    explicit = set()
    for row in result["paths"]:
        route = row["route"]
        if set(touched).intersection(route["nodes"] + route["edges"]):
            covered.add(route["lod"])
            if row["kind"] in LINK_KINDS or row["kind"] == "flow":
                explicit.add(route["lod"])
    missing = set(touched.values()) - covered
    require(not missing, f"Нет пути через изменение на LOD {sorted(missing)} в geography.json")
    typed = {arch.levels[uid] for uid, c in arch.cells.items() if uid in touched and
             c.get("edge") == "1" and arch.relations[uid] in ("data", "control", "cause")}
    require(typed <= {r["route"]["lod"] for r in result["paths"] if
                      r["kind"] in ("data", "control", "cause", "flow") and
                      set(touched).intersection(r["route"]["edges"])},
            "Проверь путь механизма с kind=data, control, cause или flow отдельно от walk")
    new_edges = {arch.levels[u] for u in touched if u not in old_arch.cells and
                 u in arch.cells and arch.cells[u].get("edge") == "1"}
    require(new_edges <= explicit, "Для новых стрелок укажи в paths путь с явным kind")
    new_nodes = {uid for uid in touched if uid not in old_arch.cells and uid in arch.cells and
                 arch.cells[uid].get("vertex") == "1"}
    for lod in {arch.levels[u] for u in new_nodes}:
        if not any(arch.levels[u] == lod and arch.cells[u].get("parent") in old_arch.cells
                   and arch.cells[u].get("parent") != f"layer-{lod}" for u in new_nodes):
            require(any(row["route"]["lod"] == lod and new_nodes.intersection(row["route"]["nodes"])
                        and old_arch.cells.keys() & set(row["route"]["nodes"]) for row in result["paths"]),
                    f"L{lod}: нужен путь между новой ветвью и прежней фигурой")
    pairs = {(p["from"], p["to"]) for p in registry["paths"]}
    for scenario in scenarios:
        if scenario["entry"] == "@path":
            require(tuple(scenario["targets"]) in pairs, "@path требует пару из geography.json")
    frames = registry.get("frames", [])
    require(isinstance(frames, list), "frames должен быть списком")
    for frame in frames:
        require(isinstance(frame, dict) and isinstance(frame.get("domain"), str)
                and frame["domain"] in domains, "Неизвестный домен frames")
        tolerance = frame.get("tolerance", 8)
        require(type(tolerance) in (int, float) and 0 <= tolerance < float("inf"),
                "Допуск frames должен быть конечным числом и не меньше нуля")
        entries = frame.get("entries")
        require(isinstance(entries, list) and all(isinstance(e, str) for e in entries)
                and len(set(entries)) >= 2 and set(entries) <= {s["entry"] for s in scenarios},
                "frames требует минимум два разных entry из scenarios")
        levels = {arch.trace(s)[-1] for s in scenarios if s["entry"] in entries}
        key = frame["domain"]
        require(len(levels) >= 2 and levels <= {a["lod"] for a in domains[key]["anchors"]},
                f"{key}: нужны кадры минимум двух LOD с опорами")
        if key in added_levels:
            added_levels[key] -= levels
    require(not any(added_levels.values()), "Добавь в frames контроль общей оси при смене LOD")


def migration_base(root, base, before, after, geography_data):
    """Match one reviewed legacy-to-compact transition outside the editable lesson."""
    dest = sha256(after).hexdigest()
    path = root / "atlas-domains" / "migrations" / f"{dest}.json"
    require(path.is_file() and not path.is_symlink(), "Нет утверждённой миграции для этой карты")
    migration = json.loads(path.read_bytes())
    registry = json.loads(geography_data)
    hashes = {
        "source": sha256(before).hexdigest(),
        "sourceRegistry": sha256((json.dumps(base, ensure_ascii=False, indent=2) + "\n").encode()).hexdigest(),
        "destination": dest,
        "destinationRegistry": sha256(geography_data).hexdigest(),
    }
    require(migration.get("hashes") == hashes, "Не совпадают хеши миграции карты и реестра")
    source_version = base.get("compact", {}).get("version")
    destination_version = registry.get("compact", {}).get("version")
    require((source_version, destination_version) in ((None, 1), (None, 2), (1, 2)),
            "Неверное направление миграции")
    if source_version == 1:
        old_compact, new_compact = base["compact"], registry["compact"]
        require(old_compact.get("addresses") == new_compact.get("addresses"),
                "Переход compact v1→v2 изменил compact.addresses")
        require(set(old_compact.get("slots", {})) == set(new_compact.get("slots", {})),
                "Переход compact v1→v2 изменил состав compact.slots")
    addresses = registry["compact"]["addresses"]
    participants = {uid for domain in base["domains"] for mark in domain["anchors"]
                    for uid in [mark["id"], *mark["members"]]}
    require(participants <= addresses.keys(), "Миграция потеряла прежнего участника")
    require(migration.get("participants") == {i: addresses[i] for i in participants},
            "Изменено соответствие опор при миграции")
    require({d["id"] for d in base["domains"]} <= {d["id"] for d in registry["domains"]},
            "Миграция потеряла домен")
    return dict(base, domains=registry["domains"], compact=registry["compact"])
