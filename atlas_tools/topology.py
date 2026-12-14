"""Count architectural cells, trace a learner's route and distinguish links from edges."""
import argparse
from collections import Counter
from pathlib import Path
import json
import re
from xml.etree import ElementTree as ET

from atlas_preview import validate


class Architecture:
    def __init__(self, data):
        validate(data)
        page = ET.fromstring(data).find("diagram[@id='minion-atlas']/mxGraphModel/root")
        if page is None:
            raise ValueError("Нет архитектурного листа minion-atlas")
        self.cells, self.links, self.objects, self.relations = {}, {}, {}, {}
        for obj in page:
            cell = obj if obj.tag == "mxCell" else obj.find("mxCell")
            if cell is None:
                continue
            uid = obj.get("id") or cell.get("id")
            self.cells[uid] = cell
            self.objects[uid] = obj
            if cell.get("edge") == "1":
                self.relations[uid] = (obj.get("relationKind") or cell.get("relationKind")
                                       or obj.get("relationType") or cell.get("relationType"))
            url = obj.get("link", "")
            if url.startswith("data:action/json,"):
                actions = json.loads(url.split(",", 1)[1])["actions"]
                for step in actions:
                    if isinstance(step, dict) and isinstance(step.get("viewbox"), dict):
                        self.links[uid] = step["viewbox"].get("atlasLod")
        self.levels = {key: self._level(key) for key in self.cells}

    def _level(self, uid):
        while uid in self.cells:
            match = re.fullmatch(r"layer-(\d+)", uid)
            if match:
                return int(match[1])
            uid = self.cells[uid].get("parent")
        return None

    def trace(self, route):
        level = route["lod"]
        path = [level]
        endpoint = route["entry"]
        if endpoint == "@path" and len(route["targets"]) != 2:
            raise ValueError("@path требует пару from и to в targets")
        for uid in [*route["via"], *([] if endpoint == "@path" else [endpoint])]:
            if uid not in self.links:
                raise ValueError(f"{uid} не кнопка перехода viewbox на minion-atlas")
            if self.levels[uid] not in (None, level):
                raise ValueError(f"{uid} находится на L{self.levels[uid]}, а маршрут дошёл до L{level}")
            target = self.links[uid]
            if target != "current":
                if not isinstance(target, str) or not re.fullmatch(r"lod-\d+", target):
                    raise ValueError(f"Неверный atlasLod у {uid}")
                level = int(target[4:])
            if f"layer-{level}" not in self.cells:
                raise ValueError(f"У {uid} нет целевого слоя L{level}")
            path.append(level)
        for uid in route["targets"]:
            if uid not in self.cells or self.levels[uid] not in (None, level):
                raise ValueError(f"{uid} недоступен на конечном L{level}")
        return path

    def check_connections(self, questions, routes):
        traces = [(r, self.trace(r)) for r in routes]
        for question, refs in questions.items():
            levels = {self.levels.get(uid) for uid in refs} - {None}
            if len(levels) < 2:
                continue
            arrivals = set()
            for route, path in traces:
                end = path[-1]
                if end not in levels or not any(
                    uid in refs and self.levels.get(uid) == end for uid in route["targets"]
                ):
                    continue
                steps = list(route["via"])
                if route["entry"] != "@path":
                    steps.append(route["entry"])
                # Ignore navigation before the last use of the global layer menu.
                start = max((i + 1 for i, uid in enumerate(steps) if self.levels[uid] is None), default=0)
                if (set(path[start:-1]) & levels) - {end}:
                    arrivals.add(end)
            missing = sorted(levels - arrivals)
            if missing:
                labels = ", ".join(f"L{n}" for n in missing)
                raise ValueError(f"Нет перехода по контексту с другого уровня к опоре на {labels}. "
                                 f"Проверь путь туда и обратно для вопроса «{question}»")

    def summary(self, base=None):
        added = self.cells.keys() - base.cells.keys() if base else set()
        layers = {}
        cross, joins, nested = {}, [], []
        for uid, cell in self.cells.items():
            level = self.levels[uid]
            if level is None:
                continue
            counts = layers.setdefault(f"L{level}", Counter())
            if cell.get("edge") == "1":
                counts["edges"] += 1
                ends = {cell.get("source"), cell.get("target")}
                if uid in added:
                    counts["new_edges"] += 1
                if base and ends & added and ends & base.cells.keys():
                    joins.append(uid)
            if cell.get("vertex") == "1":
                counts["figures"] += 1
                if uid in added:
                    counts["new_figures"] += 1
                    parent = cell.get("parent")
                    if parent in base.cells and base.cells[parent].get("vertex") == "1":
                        nested.append(uid)
            if uid in self.links:
                counts["buttons"] += 1
                dest = self.links[uid]
                if dest not in ("current", f"lod-{level}"):
                    cross[uid] = [level, dest]
        return dict(layers=layers, cross_level_buttons=cross, edges_to_existing=joins,
                    nested_in_existing=nested, new_buttons=sorted(added & self.links.keys()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("diagram", type=Path)
    parser.add_argument("--base", type=Path)
    parser.add_argument("--lesson", type=Path)
    args = parser.parse_args()
    arch = Architecture(args.diagram.read_bytes())
    result = arch.summary(Architecture(args.base.read_bytes()) if args.base else None)
    if args.lesson:
        result["routes"] = []
        for route in json.loads(args.lesson.read_bytes())["scenarios"]:
            try:
                result["routes"].append(dict(entry=route["entry"], levels=arch.trace(route)))
            except ValueError as error:
                result["routes"].append(dict(entry=route["entry"], error=str(error)))
    print(json.dumps(result, ensure_ascii=False, indent=2))
