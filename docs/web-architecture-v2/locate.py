"""Read a proposed lesson allocation. Never mutate a source map or registry."""
import argparse, hashlib, json, math, sys
import handbook as guide
from functools import lru_cache
import xml.etree.ElementTree as ET
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def load():
    plan=json.loads((HERE/'plan.json').read_bytes())
    for src in plan['sources'].values():
        if hashlib.sha256((ROOT/src['path']).read_bytes()).hexdigest()!=src['sha256']:
            raise ValueError('Основа изменилась, сначала сверь '+src['path'])
    return guide.attach(plan)

@lru_cache(maxsize=3)
def graph(path):
    root=ET.parse(path).find("diagram[@id='minion-atlas']/mxGraphModel/root")
    edges={}
    for node in root:
        c=node if node.tag=='mxCell' else node.find('mxCell')
        if c is None or c.get('edge')!='1' or not c.get('source') or not c.get('target'):continue
        link={'id':node.get('id'),'from':c.get('source'),'to':c.get('target'),
              'kind':node.get('relationKind') or c.get('relationKind') or node.get('relationType') or c.get('relationType') or 'untyped'}
        for uid in (link['from'],link['to']):edges.setdefault(uid,[]).append(link)
    return edges

def connections(plan,branches):
    found={}
    for branch in branches:
        for ref in branch['refs']:
            src=ref['source']
            for edge in graph(ROOT/plan['sources'][src]['path']).get(ref['id'],[]):
                found[src,edge['id']]=dict(source=src,**edge)
    return list(found.values())

def overlaps(box,other):
    l,x,y,w,h=box
    k,a,b,c,d=other
    return l==k and x<a+c and y<b+d and a<x+w and b<y+h

def card(plan,key,busy=(),occupied=(),branch=None):
    areas={a['id']:a for a in plan['areas']}
    domains={d['id']:d for d in plan['domains']}
    d=domains.get(key.split('.')[0])
    if key not in areas:
        return dict(id=key,gap=plan['absent'].get(key,'Нет области. Уточни владельца или передай пробел.'),
                    neighbors=d['neighbors'] if d else [], vertical=guide.bounds(plan,key))
    a=areas[key]
    slots=a['slots']
    if branch is not None and (type(branch)!=int or not 1<=branch<=len(slots) or not slots[branch-1]['label']):
        raise ValueError(f'{key}/{branch} не является именованной ветвью')
    def point(k):
        return dict(area=k,entry=areas[k]['entry']) if k else None
    def refs(k):
        return list(dict.fromkeys(i['source']+'/'+i['id']+'@L'+str(i['lod']) for s in areas[k]['slots'] for i in s['refs']))
    free=None
    reserves=[]
    for i,s in enumerate(slots,1):
        box=[a['lod'],a['x'],s['y'],a['w'],plan['slotHeight']]
        if not s['label'] and f'{key}/{i}' not in busy and not any(overlaps(box,r) for r in occupied):
            reserve=dict(slot=i,y=s['y'],box=box)
            reserves.append(reserve)
            if free is None:free=dict(slot=i,box=box)
    r=dict(id=key,reason=d['owner']+' · '+plan['levels'][a['lod']]['unit'],boundary=d['boundary'],
           axisX=d['axisX'],entry=a['entry'],limitY=a['y']+a['h'],up=point(a['up']),down=point(a['down']),
           neighbors=[dict(**point(k),landmarks=refs(k)[:2]) for k in a['neighbors']],
           reserves=reserves,
           branches=[dict(slot=i,label=s['label'],y=s['y'],refs=s['refs']) for i,s in enumerate(slots,1) if s['label']],
           free=free)
    r['bounds'] = dict(x=[a['x'],a['x']+a['w']], y=[a['y'],a['y']+a['h']])
    r['vertical'] = guide.bounds(plan,key)
    info=plan.get('guide',{}).get(key)
    for item in r['branches']:
        item['endY']=item['y']+plan['slotHeight']
        if info:
            item.update(info['branches'][item['slot']-1])
    if info:
        r.update({k:info[k] for k in ('scope','borders')})
        r['transitions']={k:info[k] for k in ('up','down')}
    if branch:r['selected']=r['branches'][branch-1]
    r['links']=connections(plan,[r['selected']] if branch else r['branches'])
    if not free:r['growth']='Резерв исчерпан. Новую ветвь передать на разбор, сохранить ось.'
    return r

def allocate(plan,rows,busy,occupied):
    out=[]
    used=set(busy)
    for row in rows:
        if not all(isinstance(row.get(k),str) and row[k].strip() for k in ('outcome','actor','change','area')):
            raise ValueError('Нужны outcome, actor, change, area')
        result=card(plan,row['area'],used,occupied,row.get('branch'))
        if not row.get('branch') and result.get('free'):
            used.add(row['area']+'/'+str(result['free']['slot']))
        out.append(dict(input=row,placement=result))
    return out

def expand(plan,keys,busy,occupied):
    """A bare domain selects every planned LOD; domain.lod remains exact."""
    domains={d['id'] for d in plan['domains']}
    selected=[]
    for key in keys:
        if key in domains:
            selected.extend(f'{key}.{lod}' for lod in range(len(plan['levels'])))
        else:
            selected.append(key)
    # Preserve request order while avoiding duplicate cards from mixed requests.
    rows=[]
    for address in dict.fromkeys(selected):
        key,sep,num=address.partition('/')
        if sep and (not num.isdigit() or key not in {a['id'] for a in plan['areas']}):
            raise ValueError(f'Нет ветви {address}')
        rows.append(card(plan,key,busy,occupied,int(num) if sep else None))
    return rows

def address_table(plan):
    by_domain={d['id']:{a['lod']:a for a in plan['areas'] if a['domain']==d['id']} for d in plan['domains']}
    rows=[]
    for d in plan['domains']:
        cells=[]
        for lod in range(len(plan['levels'])):
            a=by_domain[d['id']].get(lod)
            if a is None:
                cells.append('gap')
            else:
                open_slots=sum(not s['label'] for s in a['slots'])
                cells.append(a['id']+(f' · reserve {open_slots}' if open_slots else ''))
        rows.append((d['id'],cells))
    return rows

def print_card(c):
    print('\n'+c['id'], c.get('scope') or c.get('gap') or c.get('reason'))
    if c['vertical']:
        v=c['vertical']
        print('Уровни домена', ' · '.join(f'L{i}' for i in v['levels']))
    if 'gap' in c:
        print('Соседи', *c['neighbors'])
        return
    print('Владелец ·',c['reason'])
    print('Граница домена ·',c['boundary'])
    print('X',guide.interval(*c['bounds']['x']), 'Y',guide.interval(*c['bounds']['y']),
          '· ось',c['axisX'],'· вход',c['entry'])
    for direction,arrow,stop in [('up','↑','Верхняя граница'),('down','↓','Нижняя граница')]:
        other=c[direction]
        label=f"{other['area']} {other['entry']}" if other else stop
        print(arrow, label, '·', c['transitions'][direction])
    for s in [c['selected']] if c.get('selected') else c['branches']:
        print(f"{c['id']}/{s['slot']}",s['label'],'· Y', guide.interval(s['y'],s['endY']))
        print('   Темы ·', ' · '.join(s['topics']))
        print('   Пример ·', s['example'])
        print('   Ориентиры ·',*['%s/%s@L%s'%(i['source'],i['id'],i['lod']) for i in s['refs']] or ['нет исходных ID'])
    for border in c['borders']:
        print('ГРАНИЦА ·',border['here'],'→',border['to'],'·',border['there'])
    for e in c['links'][:4]:
        print('   ',e['from'],'→',e['to'],e['kind'],e['source']+'/'+e['id'])
    if len(c['links'])>4:print('   Все связи в --json ·',len(c['links']))
    if c['reserves']:
        print('Резервы',*['%s/%s %s'%(c['id'],s['slot'],s['box']) for s in c['reserves']])
    print('Новая ветвь [LOD, X, Y, W, H]',c['free'] or c['growth'])
    for n in c['neighbors']:print('↔',n['area'],n['entry'],*n['landmarks'])


def main():
    p=argparse.ArgumentParser(description='География v2 · границы, примеры, координаты и свободные места')
    p.add_argument('areas',nargs='*',help='домен, область либо адрес ветви, например storage.3/3')
    p.add_argument('--busy',action='append',default=[],help='занятый резерв domain.lod/N')
    p.add_argument('--occupied',type=Path,help='JSON со списком [LOD, X, Y, W, H]')
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--lesson',type=Path)
    mode.add_argument('--find',metavar='ТЕМА',help='ищет в именованных ветвях, темах и примерах')
    mode.add_argument('--between',nargs=2,metavar=('ДОМЕН_А','ДОМЕН_Б'),help='сравнить две ответственности')
    mode.add_argument('--at',nargs=3,type=int,metavar=('LOD','X','Y'),help='область и полоса в проектных координатах')
    p.add_argument('--json',action='store_true')
    args=p.parse_args()
    if args.areas and (args.lesson or args.find is not None or args.between or args.at):
        p.error('Выбери один способ поиска')
    if (args.occupied or args.busy) and not (args.areas or args.lesson):
        p.error('Для занятых участков укажи адрес или --lesson')
    plan=load()
    occupied=json.loads(args.occupied.read_bytes()) if args.occupied else []
    valid={a['id']+'/'+str(i) for a in plan['areas'] for i,s in enumerate(a['slots'],1) if not s['label']}
    if set(args.busy)-valid:raise ValueError('Проверь номер свободной полосы')
    if not isinstance(occupied,list) or any(not isinstance(b,list) or len(b)!=5 or
        not all(type(x) in (int,float) and math.isfinite(x) for x in b) or type(b[0]) is not int or
        b[0] not in range(len(plan['levels'])) or min(b[3:])<=0 for b in occupied):
        raise ValueError('Ожидаются прямоугольники [lod,x,y,w,h]')
    payload={k:plan[k] for k in ('version','status','sources')}
    if args.lesson:
        payload['results']=allocate(plan,json.loads(args.lesson.read_bytes()),args.busy,occupied)
    elif args.find is not None:
        payload['matches']=guide.find(plan,args.find)
    elif args.between:
        payload['borders']=list(guide.border_rows(plan,*args.between))
    elif args.at:
        payload['position']=guide.position(plan,*args.at)
    elif args.areas:
        payload['results']=expand(plan,args.areas,args.busy,occupied)
    else:
        payload.update(domains=plan['domains'],levels=plan['levels'])
    if args.json or args.lesson:
        print(json.dumps(payload,indent=2,ensure_ascii=False))
        return
    print('План',plan['version'],plan['status'],'· основа',plan['sources']['base']['sha256'])
    if 'matches' in payload:
        if not payload['matches']:print('Нет совпадений. Уточни термин или проверь владельца состояния.')
        for m in payload['matches']:print(m['address'],m['label'],'·',m['example'])
    elif 'borders' in payload:
        if not payload['borders']:print('Прямой границы в справочнике нет. Сверь владельцев через отдельные карточки.')
        for b in payload['borders']:print('ГРАНИЦА',b['left'],b['first'],'↔',b['right'],b['second'])
    elif 'position' in payload:
        r=payload['position']
        kind={'outside':'Вне областей','corridor':'Коридор связей','branch':'Именованная ветвь','reserve':'Резерв плана'}
        print(kind[r['kind']],r.get('area','')+('/'+str(r['slot']) if 'slot' in r else ''),
              r.get('label') or '', 'Y '+guide.interval(*r['y']) if 'y' in r else '')
    elif 'results' in payload:
        for c in payload['results']:print_card(c)
    else:
        for i,l in enumerate(plan['levels']):print(f"L{i} {l['name']} · {l['unit']}")
        print('Домен'.ljust(17),' '.join(f'L{i}' for i in range(len(plan['levels']))),' · ● есть область')
        for domain,cells in address_table(plan):
            print(domain.ljust(17),'  '.join('·' if c=='gap' else '●' for c in cells))
        for d in plan['domains']:print('  ',d['id'],'·',d['owner'],'·',d['boundary'])


if __name__=='__main__':
    try:main()
    except (ValueError,OSError,TypeError,AttributeError) as e:
        sys.exit(str(e))
