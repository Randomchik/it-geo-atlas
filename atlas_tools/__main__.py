"""Prepare, check and apply a reviewed Atlas lesson from the project root."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET

from atlas_tools import schema, compact
from atlas_tools.geography import inspect_map, locate
from atlas_tools.registry import check_registry, load_registry, save_snapshot, migration_base
from atlas_tools.lint_map import check
from atlas_tools.layout import collisions, space
from atlas_tools.topology import Architecture

ROOT = Path(__file__).resolve().parents[1]
TARGET = Path("semantic-zoom-poc/minion-runner-atlas.drawio")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dump(payload):
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def index(data):
    cells = {}
    for page in ET.fromstring(data).findall("diagram"):
        for element in page.find("mxGraphModel/root"):
            key = (page.get("id"), element.get("id"))
            element.tail = None
            cells[key] = ET.tostring(element, encoding="unicode")
    return cells


def prepare(root, key):
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}", key), "Укажи короткое имя урока без пути")
    folder = root / "atlas-work" / key
    require(folder.resolve() == folder, "Каталог урока не должен быть символической ссылкой")
    return folder


def start(root, key):
    folder = prepare(root, key)
    data = (root / TARGET).read_bytes()
    registry = load_registry(root, data)
    folder.mkdir(parents=True, exist_ok=False)
    if registry:
        (folder / "geography.json").write_bytes(dump(registry))
        (folder / "registry.sha256").write_text(digest(dump(registry)) + "\n")
    (folder / "base.sha256").write_text(digest(data) + "\n")
    (folder / "draft.drawio").write_bytes(data)
    (folder / "lesson.json").write_bytes(dump(dict(source="", through="", unavailable=[], inventory=[], mechanisms=[], scenarios=[])))
    return folder


def coverage(plan, before, after):
    schema.validate(plan, schema.lesson if "inventory" in plan else schema.legacy_lesson)
    if "inventory" in plan:
        items = [row["fragment"] for row in plan["inventory"]]
        require(items and len(items) == len(set(items)), "inventory требует непустые уникальные fragment")
        evidence = {r["fragment"] for m in plan["mechanisms"] for r in m["evidence"]}
        require(set(items) <= evidence, f"Вне матрицы остались результаты {sorted(set(items)-evidence)}")
    require(plan["mechanisms"], "Нужен хотя бы один учебный вопрос")
    current, previous = index(after), index(before)
    paired = b"atlasIndex=" in before
    def generated(key, value):
        if key[0] != "minion-atlas":
            return False
        if re.fullmatch(r"map-\d+", key[1] or ""):
            return True
        return paired and re.search(r' parent="map-\d+"',value) is not None

    ids = {uid for _, uid in current}
    removed = {uid for page, uid in previous.keys() - current.keys()
               if not generated((page,uid), previous[page,uid])}
    changed = {uid for (page, uid), value in current.items() if previous.get((page, uid)) != value and not generated((page,uid),value)}
    covered, deletions = set(), set()
    questions = {}
    for item in plan["mechanisms"]:
        q = item["question"]
        require(q not in questions and item["evidence"], f"Повтор вопроса или нет основания для {q}")
        questions[q] = set()
        for row in item["evidence"]:
            refs = set(row["ids"])
            choice = row["decision"]
            if choice == "removed":
                require(refs and refs <= removed, "Указаны неверные ID удалённых фигур")
                deletions.update(refs)
            elif choice != "deferred":
                require(refs and refs <= ids, f"Проверь ID в {q} {refs - ids}")
                if choice in ("changed", "linked"):
                    require(refs & changed, f"Нет указанных изменений в {q}")
                    covered.update(refs)
                questions[q].update(refs)
    require(deletions == removed, f"Необъяснённое удаление {sorted(removed - deletions)}")
    require(not changed - covered, f"Вне матрицы остались ID {sorted(changed - covered)}")
    arch = Architecture(after)
    for route in plan["scenarios"]:
        require(0 <= route["lod"] <= 5 and route["targets"], "Проверь LOD и цели сценария")
        arch.trace(route)
    return questions, sorted(changed), sorted(removed)


def domain_anchors(data):
    arch = Architecture(data)
    page = ET.fromstring(data).find("diagram[@id='minion-atlas']/mxGraphModel/root")
    found = {}
    if page is None:
        return found
    for obj in page.findall("object"):
        if obj.get("domainAnchor") != "1":
            continue
        uid = obj.get("id")
        if uid:
            found[uid] = {"id": uid, "domainId": obj.get("domainId"), "lod": arch.levels.get(uid)}
    return found


def check_geography(folder, before, after, scenarios=()):
    """Validate an adjacent spatial plan when present, requiring it for changed anchors."""
    geography_file = folder / "geography.json"
    marker = folder / "registry.sha256"
    if marker.exists():
        require(geography_file.exists(), "Восстанови унаследованный geography.json")
    if b"domainAnchor" not in after and b"domainAnchor" not in before and not geography_file.exists():
        return None
    new_anchors = domain_anchors(after)
    for uid, anchor in domain_anchors(before).items():
        require(new_anchors.get(uid) == anchor, f"Потеряна опора {uid} или её domainId")
    old_index, new_index = index(before), index(after)
    changed = [uid for uid in new_anchors
               if old_index.get(("minion-atlas", uid)) != new_index.get(("minion-atlas", uid))]
    if not geography_file.exists():
        require(not changed, "Для новых или изменённых domainAnchor нужен geography.json")
        return None
    require(not geography_file.is_symlink(), "geography.json должен быть обычным файлом")
    geography_data = geography_file.read_bytes()
    try:
        registry = json.loads(geography_data)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError(f"Некорректный geography.json: {error}") from error
    result = inspect_map(after, registry)
    require(not result["errors"], "Ошибки geography.json: " + "; ".join(result["errors"]))
    domains = {domain.get("id"): domain for domain in registry.get("domains", [])}
    for item in new_anchors.values():
        domain_id = item["domainId"]
        require(isinstance(domain_id, str) and domain_id in domains,
                f"Опора {item['id']} ссылается на неизвестный domainId {domain_id!r}")
        domain = domains[domain_id]
        require(any(anchor.get("id") == item["id"] and anchor.get("lod") == item["lod"]
                    for anchor in domain.get("anchors", [])),
                f"Опора {item['id']} не проверена в geography.json для domainId {domain_id}")
    if marker.exists() or registry.get("version") == 2:
        base = load_registry(folder.parent.parent, before)
        require(base and marker.exists() and marker.read_text().strip() == digest(dump(base)),
                "Изменился исходный реестр. Сверь рабочую копию")
        old_compact_version = base.get("compact", {}).get("version")
        new_compact_version = registry.get("compact", {}).get("version")
        if ((new_compact_version == 1 and old_compact_version is None) or
                (new_compact_version == 2 and old_compact_version in (None, 1))):
            base = migration_base(folder.parent.parent, base, before, after, geography_data)
        check_registry(base, registry, before, after, result, scenarios)
        compact.validate(after, registry)
        if registry.get("compact", {}).get("homes"):
            from scripts.geo10.overview import verify_projection
            verify_projection(after, registry)
    return geography_data


def verify_viewer(folder, draft, routes, geography=None):
    report = json.loads((folder / "viewer/viewer.json").read_bytes())
    require(report.get("sha256") == digest(draft) and report.get("scenariosSha256") == digest(dump(routes)),
            "Изменились черновик или маршрут. Повтори просмотр")
    if geography and json.loads(geography).get("version") == 2:
        require(report.get("geographySha256") == digest(geography) and
                report.get("spatial", {}).get("passed") is True,
                "Пересними FHD с актуальной географией и проверь пути и опоры")
    results = report.get("results", [])
    require(routes and report.get("passed") is True and len(results) == len(routes),
            "Проверка просмотра FHD не завершена или устарела; пересними 1920×1080")
    for i, route in enumerate(routes):
        matches = [r for r in results if r.get("scenario") == i]
        require(len(matches) == 1 and matches[0].get("width") == 1920 and matches[0].get("height") == 1080
                and matches[0].get("passed") is True
                and all(matches[0].get(k) == v for k, v in route.items()),
                f"Нет единственного успешного маршрута {i} в FHD 1920×1080")


def validate_review(review, fingerprint, questions):
    schema.validate(review, schema.review)
    require(review["fingerprint"] == fingerprint, "Заключение относится к другой версии")
    require(review["verdict"] == "pass" and not review["problems"], "Есть нерешённые замечания")
    seen = set()
    for answer in review["answers"]:
        key = answer["question"]
        require(key in questions and key not in seen, "Ответ не соответствует вопросу")
        require(set(answer["ids"]) and set(answer["ids"]) <= questions[key], f"Нет оснований ответа по карте для {key}")
        seen.add(key)
    require(seen == {q for q in questions if questions[q]}, "Есть вопросы без проверенного ответа")


def run(root, action, key, accepted=None):
    folder = prepare(root, key)
    target = root / TARGET
    before = target.read_bytes()
    draft = folder / "draft.drawio"
    require(not draft.is_symlink() and not target.is_symlink(), "Нужны обычные файлы")
    after = draft.read_bytes()
    require(digest(before) == (folder / "base.sha256").read_text().strip(), "Основа изменилась, нужна повторная сверка")
    problems = check(target, draft, root / "atlas-visual-key-v2.drawio")
    for finding in problems:
        print(f"{finding['severity']} {finding['id']} {finding['message']}", file=sys.stderr)
    require(not any(p["id"] == "xml-invalid" for p in problems), "Исправь XML карты")
    plan = json.loads((folder / "lesson.json").read_bytes())
    current = (folder / "registry.sha256").is_file()
    if current:
        overlaps = list(collisions(Architecture(before), Architecture(after)))
        for issue in overlaps:
            print("warning Перекрытие " + issue, file=sys.stderr)
    else:
        overlaps = []
    failures = ["Исправь ошибки карты"] if any(p["severity"] == "error" for p in problems) else []
    try:
        if isinstance(plan, dict) and "inventory" in plan and (root / "atlas-domains.json").exists():
            require(current, "Отсутствует registry.sha256. Восстанови реестр нового урока")
        if current:
            require(isinstance(plan, dict) and "inventory" in plan, "Заполни inventory до XML")
        questions, changed, removed = coverage(plan, before, after)
        if current:
            Architecture(after).check_connections(questions, plan["scenarios"])
    except ValueError as error:
        failures.append(str(error))
    try:
        scenarios = plan.get("scenarios") if isinstance(plan, dict) else None
        if isinstance(scenarios, list):
            schema.validate(scenarios, schema.lesson["properties"]["scenarios"])
            geography_data = check_geography(folder, before, after, scenarios)
    except ValueError as error:
        if str(error) not in failures:
            failures.append(str(error))
    require(not failures, "\n".join(failures))
    fingerprint_payload = [digest(before), digest(after), plan]
    if geography_data is not None:
        fingerprint_payload.append(digest(geography_data))
    fingerprint = digest(dump(fingerprint_payload))
    summary = dict(fingerprint=fingerprint, changed=changed, removed=removed, warnings=len(problems) + len(overlaps))
    if action == "check":
        (folder / "scenarios.json").write_bytes(dump(plan["scenarios"]))
        return summary
    require(changed or removed, "Нет изменений фигур для применения")
    require(any(questions.values()), "Нужно указать проверяемое объяснение на карте")
    tested = {uid for route in plan["scenarios"] for uid in route["targets"]}
    for question, refs in questions.items():
        if refs & set(changed):
            require(refs & tested, f"Нет визуальной цели для {question}")
    if not current:
        Architecture(after).check_connections(questions, plan["scenarios"])
    verify_viewer(folder, after, plan["scenarios"], geography_data)
    review = json.loads((folder / "review.json").read_bytes())
    validate_review(review, fingerprint, questions)
    if not current and (root / "atlas-domains.json").exists():
        print("Старый формат. Для записи нужна повторная сверка на копии с реестром.", file=sys.stderr)
    if action == "apply":
        require(accepted == fingerprint, "Укажи проверенный fingerprint после явной команды пользователя")
        if (root / "atlas-domains.json").exists():
            require((folder / "registry.sha256").exists() and geography_data,
                    "Для применения старой копии перенеси изменения в новый start с реестром")
            require((folder / "geography.json").read_bytes() == geography_data, "География изменилась")
            save_snapshot(root, after, json.loads(geography_data))
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
            path = Path(temp.name)
            temp.write(after)
        try:
            shutil.copymode(target, path)
            require(target.read_bytes() == before and draft.read_bytes() == after, "Файлы изменились во время проверки")
            os.replace(path, target)
        finally:
            path.unlink(missing_ok=True)
        require(target.read_bytes() == after, "Не совпали записанные байты")
        summary["applied"] = digest(after)
        (folder / "applied.json").write_bytes(dump(dict(sha256=digest(after), through=plan["through"], fingerprint=fingerprint)))
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cmds = cli.add_subparsers(required=True, dest="action")
    vacancy = cmds.add_parser("space")
    vacancy.add_argument("lesson")
    vacancy.add_argument("lod", type=int)
    for parameter in ("x", "y", "width", "height"):
        vacancy.add_argument(parameter, type=float)
    vacancy.add_argument("--gap", type=float, default=40)
    vacancy.add_argument("--base", action="store_true")
    positions = cmds.add_parser("locate")
    positions.add_argument("lesson")
    positions.add_argument("ids", nargs="*")
    for action in ("start", "check", "ready", "apply"):
        cmd = cmds.add_parser(action)
        cmd.add_argument("lesson")
        if action == "apply":
            cmd.add_argument("--accepted", required=True, help="fingerprint согласованной версии")
    args = cli.parse_args()
    try:
        if args.action == "space":
            source = ROOT / TARGET if args.base else prepare(ROOT, args.lesson) / "draft.drawio"
            print(json.dumps(space(source.read_bytes(), args.lod, args.x, args.y,
                                   args.width, args.height, args.gap), ensure_ascii=False))
        elif args.action == "locate":
            data = (prepare(ROOT, args.lesson) / "draft.drawio").read_bytes()
            if args.ids:
                result = locate(data, args.ids)
            else:
                registry = json.loads((prepare(ROOT, args.lesson) / "geography.json").read_bytes())
                ids = [uid for domain in registry["domains"] for anchor in domain["anchors"]
                       for uid in [anchor["id"], *anchor.get("members", [])]]
                positions = {row["id"]: row for row in locate(data, ids)}
                result = []
                for domain in registry["domains"]:
                    for mark in domain["anchors"]:
                        boxes = [positions[u]["bounds"] for u in [mark["id"], *mark.get("members", [])]]
                        bounds = [func(b[i] for b in boxes) for i, func in enumerate((min,min,max,max))]
                        item = dict(domain=domain["id"], lod=mark["lod"], anchor=mark["id"], occupied=bounds)
                        if registry.get("compact", {}).get("version") == 2:
                            item["direction"] = registry["compact"]["directions"][domain["id"]]
                        else:
                            item["axisX"] = domain.get("axisX")
                        if "compact" in registry:
                            prefix = f"{domain['id']}.{mark['lod']}/"
                            item["slots"] = {k: v for k, v in registry["compact"]["slots"].items()
                                             if k.startswith(prefix)}
                        result.append(item)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.action == "start":
            print(start(ROOT, args.lesson))
        else:
            print(json.dumps(run(ROOT, args.action, args.lesson, getattr(args,"accepted",None)), ensure_ascii=False))
    except (ValueError, OSError, ET.ParseError) as exc:
        cli.exit(1, f"Atlas: {exc}\n")


if __name__ == "__main__":
    main()
