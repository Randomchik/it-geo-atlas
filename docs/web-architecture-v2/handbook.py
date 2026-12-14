"""Authoring decisions for v2. Coordinates and links always come from plan.json."""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARTS = ('web', 'data', 'infra')


def require(ok, where):
    if not ok:
        raise ValueError('Проверь справочник · ' + where)


def load_guide(plan):
    areas = {a['id']: a for a in plan['areas']}
    guide = {}
    for name in PARTS:
        part = json.loads((HERE / 'guide' / (name + '.json')).read_bytes())
        require(not guide.keys() & part.keys(), name + ' · повтор области')
        guide.update(part)
    require(guide.keys() == areas.keys(), str(guide.keys() ^ areas.keys()))
    for key, g in guide.items():
        require(all(isinstance(g.get(k), str) and g[k].strip() for k in ('scope','up','down')), key)
        n = sum(bool(s['label']) for s in areas[key]['slots'])
        require(len(g['branches']) == n, key + ' · число ветвей')
        for j,b in enumerate(g['branches'],1):
            require(b['example'].strip() and isinstance(b['topics'], list) and len(b['topics'])>=3
                    and all(t.strip() for t in b['topics']), f'{key}/{j}')
        require(g['borders'], key + ' · нет границы')
        for b in g['borders']:
            other, _, number = b['to'].partition('/')
            require(other in areas and number.isdigit() and 1<=int(number)<=len(guide[other]['branches'])
                    and areas[key]['domain']!=areas[other]['domain'] and b['here'].strip()
                    and b['there'].strip(), key + ' → ' + b['to'])
    return guide


def read_pairs(plan):
    pairs = []
    areas = {a['id']:a for a in plan['areas']}
    for line in (HERE/'guide'/'pairs.tsv').read_text().splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        left, first, right, second = line.split('\t')
        for key in (left, right):
            k, _, n = key.partition('/')
            require(k in areas and n.isdigit() and 1<=int(n)<=len(areas[k]['slots'])
                    and areas[k]['slots'][int(n)-1]['label'], key)
        pairs.append(dict(left=left, first=first, right=right, second=second))
    return pairs


def attach(plan):
    plan['guide'] = load_guide(plan)
    plan['pairs'] = read_pairs(plan)
    return plan


def bounds(plan, key):
    domain = key.split('.')[0]
    group = [a for a in plan['areas'] if a['domain']==domain]
    if not group:
        return {}
    levels = sorted(a['lod'] for a in group)
    return dict(levels=levels, top=levels[0], bottom=levels[-1],
                skipped=[n for n in range(levels[0]+1, levels[-1]) if n not in levels])


def border_rows(plan, left, right):
    names = {d['id'] for d in plan['domains']}
    if left not in names or right not in names or left == right:
        raise ValueError('Нужны два разных ID доменов из таблицы locate.py')
    def domain(k):
        return k.split('.')[0]
    for r in plan['pairs']:
        sides = (domain(r['left']),domain(r['right']))
        if sides==(left,right):
            yield r
        if sides==(right,left):
            yield dict(left=r['right'],first=r['second'],right=r['left'],second=r['first'])
    for k,g in plan['guide'].items():
        for r in g['borders']:
            sides = (domain(k),domain(r['to']))
            if sides==(left,right):
                yield dict(left=k,first=r['here'],right=r['to'],second=r['there'])
            if sides==(right,left):
                yield dict(left=r['to'],first=r['there'],right=k,second=r['here'])


def normalize(t):
    return ' '.join(re.findall(r'[a-zа-я0-9]+',t.casefold().replace('ё','е')))


def find(plan, query):
    phrase = normalize(query)
    if not phrase:
        raise ValueError('Введите тему или термин')
    results = []
    for a in plan['areas']:
        key = a['id']
        info = plan['guide'][key]
        for i,branch in enumerate(info['branches']):
            label = a['slots'][i]['label']
            terms = [normalize(t) for t in [label,*branch['topics']]]
            body = ' '.join(terms+[normalize(branch['example']), normalize(info['scope'])])
            if ('.' in query and phrase not in body) or not all((' '+w) in (' '+body) for w in phrase.split()):
                continue
            score = 4 if phrase in terms else 3 if any(phrase in t for t in terms) else 2 if phrase in body else 1
            results.append((score,dict(address=f'{key}/{i+1}', label=label,
                                       example=branch['example'], topics=branch['topics'])))
    results.sort(key=lambda item:-item[0])
    return [hit for _,hit in results]


def position(plan, level, x, y):
    if not 0<=level<len(plan['levels']):
        raise ValueError('Уровень отсутствует в плане')
    for a in plan['areas']:
        if a['lod']!=level or not a['x']<=x<a['x']+a['w'] or not a['y']<=y<a['y']+a['h']:
            continue
        for i,s in enumerate(a['slots'],1):
            if s['y']<=y<s['y']+plan['slotHeight']:
                return dict(area=a['id'], slot=i, kind='branch' if s['label'] else 'reserve',
                            label=s['label'], y=[s['y'], s['y']+plan['slotHeight']])
        return dict(area=a['id'],kind='corridor')
    return dict(kind='outside')


def interval(x, end):
    return f'[{x}, {end})'
