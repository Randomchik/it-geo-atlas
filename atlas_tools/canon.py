"""Audit the physical frames and relation grammar of a concentric atlas."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from atlas_tools.geography import LINK_KINDS
from atlas_tools.registry import load_registry
from scripts.geo10.overview import cell


def audit(data, registry):
    root = ET.fromstring(data).find("diagram[@id='minion-atlas']/mxGraphModel/root")
    nodes = {o.get('id'): o for o in root}
    topics = {}
    relations = {}
    for o in root:
        if not o.get('atlasIndex'):
            continue
        index = json.loads(o.get('atlasIndex'))
        for t in index['topics']:
            topics[t['address']] = t
        for r in index['relations']:
            for uid in r['ids']:
                relations[uid] = r
    frames = {a['address']: t['address'] for t in topics.values() for a in t['items']}
    owner = {uid: frames[a] for uid, a in registry['compact']['addresses'].items()}
    counts = defaultdict(Counter)
    issues = defaultdict(list)
    projected = set()
    for uid, o in nodes.items():
        c = cell(o)
        if uid in owner and not o.get('link'):
            row = counts[owner[uid]]
            row['figures'] += 1
            row['roles'] += bool(o.get('atlasRole'))
            row['tables'] += bool(re.search(r'<table\b', o.get('label', c.get('value', '')), re.I))
            row['nested'] += c.get('parent') in owner
        if o.get('atlasSource'):
            address = owner[o.get('atlasSource')]
            counts[address]['portals'] += 1
            if not o.get('atlasWhy', '').strip().endswith('?'):
                issues[address].append(f'{uid} — нужен вопрос о цели перехода')
        s, t = owner.get(c.get('source')), owner.get(c.get('target'))
        if not s or not t or c.get('edge') != '1':
            continue
        row = counts[s]
        row['local' if s == t else 'outgoing'] += 1
        kind = o.get('relationKind') or c.get('relationKind')
        if kind not in LINK_KINDS:
            row['untyped'] += 1
            issues[s].append(f'{uid} — не задан тип связи')
        if not re.sub('<[^>]*>', '', o.get('label', c.get('value',''))).strip():
            row['unlabelled'] += 1
            issues[s].append(f'{uid} — нет действия или пояснения')
        if s != t:
            projected.add(uid)
            r = relations.get(uid, {})
            if (s, t, kind) != (r.get('source'), r.get('target'), r.get('kind')):
                issues[s].append(f'{uid} — проверь направление и тип на обзоре')
    for address in topics:
        if not counts[address]['local']:
            issues[address].append('Нет внутренних связей. Проверь, понятен ли механизм без соседнего кадра.')
    if projected != set(relations):
        raise ValueError('Различаются исходные и обзорные связи: '+str(sorted(projected ^ set(relations))))
    return [dict(address=a, title=t['label'], counts=dict(counts[a]), findings=issues[a])
            for a,t in topics.items()]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lesson', nargs='?')
    args = parser.parse_args()
    if args.lesson:
        from atlas_tools.__main__ import prepare
        folder = prepare(Path.cwd(), args.lesson)
        data = (folder/'draft.drawio').read_bytes()
        registry = json.loads((folder/'geography.json').read_bytes())
    else:
        from atlas_tools.__main__ import TARGET
        data = TARGET.read_bytes()
        registry = load_registry(Path.cwd(), data)
    print(json.dumps(audit(data, registry), ensure_ascii=False, indent=2))
