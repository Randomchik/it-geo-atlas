"""Compile the two teaching layers and their geographic indexes into a draw.io demo."""
import argparse
import base64
from copy import deepcopy
from html import escape, unescape
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from atlas_tools.compact import validate
from artwork import overview

OUT = Path('atlas-work/07')
PREFIX = 'data:action/json,'
SHEET = dict(x=0, y=0, width=1840, height=1040)
LEVELS = [json.loads(Path(__file__).with_name(name+'.json').read_text()) for name in ('program','os')]

def cell(item):
    return item if item.tag == 'mxCell' else item.find('mxCell')


def frame(item):
    link = item.get('link', '')
    if link.startswith(PREFIX):
        return json.loads(link[len(PREFIX):])['actions'][-1].get('viewbox')


def link(box, n):
    return PREFIX + json.dumps({'actions':[{'viewbox':{**box, 'atlasLod':f'lod-{n}', 'smooth':False}}]},
                               separators=(',',':'))


def vertex(root, uid, n, box, style, title='', target=None):
    node = ET.SubElement(root,'object',id=uid,label=title)
    if target:
        node.set('link',target)
    shape = ET.SubElement(node,'mxCell',vertex='1',parent=f'layer-{n}' if n else 'base',style=style)
    ET.SubElement(shape,'mxGeometry',{'as':'geometry',**{k:str(v) for k,v in zip(SHEET,box)}})
    return node


def clean(title):
    return unescape(re.sub('<[^>]+>', '', re.split(r'<br\s*/?>',title,flags=re.I)[-1])).strip()


def read_topics(items, registry, lod, domains):
    found = []
    for addr, slot in registry['compact']['slots'].items():
        domain, level, num = re.split('[./]',addr)
        if int(level) != lod:
            continue
        if domain not in domains:
            raise ValueError(f'Для {domain} ещё нет области на карте {lod}')
        go = items[f'go-{domain}-{level}-{num}']
        rect = frame(go)
        if (rect['x'], rect['y']) != (104+2048*slot[0],100+1200*slot[1]):
            raise ValueError(f'Вход и реестр расходятся для {addr}')
        found.append(dict(address=addr,domain=domain, label=clean(go.get('label')),
                          box={k:rect[k] for k in SHEET}, row=slot[1], col=slot[0]))
    found.sort(key=lambda t:(t['col'],t['row']))
    return found


def populate(root, old, model, registry):
    items = {e.get('id'):e for e in old}
    pages = []
    for i,recipe in enumerate(LEVELS):
        lod,title,domains,home = (recipe[k] for k in ('source','title','domains','home'))
        n = 1+2*i
        topics = read_topics(items,registry,lod,domains)
        if not any(t['address'] == home for t in topics):
            raise ValueError('Нет стартовой темы '+home)
        for j,kind in enumerate(['Карта','Схемы']):
            ET.SubElement(root,'mxCell',id=f'layer-{n+j}',parent='0',visible=str(int(n+j==1)),
                          value=f'lod-{n+j} · {title} / {kind}')
        pages.append(dict(map=n, detail=n+1, title=title, lod=lod, topics=topics, home=home))
    vertex(root,'atlas-sheet',0,SHEET.values(),'opacity=0;strokeColor=none;fillColor=none;pointerEvents=0;atlasOverview=1;')
    for id_,coords in [('margin',(-4800,-3500,1,1)),('extent',(8500,9200,1,1))]:
        vertex(root,'atlas-'+id_,0,coords,'opacity=0;strokeColor=none;fillColor=none;pointerEvents=0;')
    by_lod={p['lod']:p for p in pages}
    for p in pages:
        n,lod = p['map'],p['lod']
        topics = {t['address']:t for t in p['topics']}
        art, entries = overview(LEVELS[(n-1)//2],topics)
        image = base64.b64encode(art.encode()).decode()
        vertex(root,f'regions-{n}',n,SHEET.values(),
               'shape=image;aspect=fixed;imageAspect=0;image=data:image/svg+xml,'+image+';pointerEvents=0;')
        (OUT/f'{model}-{n}.svg').write_text(art)
        for key,addr,box,text,size,colour in entries:
            grouped=addr.startswith('group:')
            if not grouped and addr not in topics:
                raise ValueError('Отсутствует адрес '+addr)
            style = ('rounded=1;arcSize=12;html=1;fillColor=#ffffff;fillOpacity=0;strokeColor=none;'
                     'align=center;verticalAlign=middle;spacing=0;fontFamily=Helvetica;fontStyle=1;'
                     f'fontSize={size};fontColor={colour};whiteSpace=wrap;')
            if key.startswith('topic'):
                style += 'align=left;spacingLeft=62;'
            else:
                style += 'spacingBottom=39;'
            uid = f'entry-{n}-{key}'
            if grouped:
                action=PREFIX+json.dumps({'actions':[{'atlasGroup':addr}]})
                members=[t for t in topics.values() if t['domain']==addr[6:] and 'entry' not in t]
                for t in members:
                    t.update(entry=uid,hit=box,group=addr)
            else:
                action=link(topics[addr]['box'],n+1)
            vertex(root,uid,n,box,style,escape(text),action)
            if key.startswith('topic'):
                if not grouped:
                    topics[addr].update(entry=uid,hit=box)
            else:
                p.setdefault('steps',[]).append(dict(address=addr,hit=box))
        if not all('hit' in t for t in topics.values()):
            raise ValueError('Нужны входы для всех тем')
        hidden = set()
        for item in old:
            c=cell(item)
            if c.get('parent') != f'layer-{lod}':
                continue
            uid=item.get('id','')
            if uid.startswith(('go-','overview-','atlas-map-fit','link-recall-')):
                hidden.add(uid)
                continue
            box=frame(item)
            if box and int(box['atlasLod'].split('-')[-1]) not in by_lod:
                hidden.add(uid)
        keep={f'layer-{lod}'}
        while True:
            more={e.get('id') for e in old if cell(e).get('parent') in keep and e.get('id') not in hidden}
            if more <= keep:
                break
            keep.update(more)
        for item in old:
            uid=item.get('id')
            if uid not in keep or uid==f'layer-{lod}':
                continue
            node=deepcopy(item)
            c=cell(node)
            if c.get('parent')==f'layer-{lod}':
                c.set('parent',f'layer-{n+1}')
            box=frame(node)
            if box:
                target=by_lod[int(box['atlasLod'].split('-')[-1])]
                if box['y'] < 0:
                    node.set('link',link(SHEET,target['map']))
                    node.set('label','↖  Карта')
                else:
                    node.set('link',link({k:box[k] for k in SHEET},target['detail']))
                    if not any(t['box']=={k:box[k] for k in SHEET} for t in target['topics']):
                        raise ValueError('Ссылка вне кадра '+uid)
                    if target is not p:
                        g=c.find('mxGeometry')
                        px,py=float(g.get('x',0)),float(g.get('y',0))
                        for src in p['topics']:
                            r=src['box']
                            if r['x'] <= px < r['x']+r['width'] and r['y'] <= py < r['y']+r['height']:
                                to=next(t['address'] for t in target['topics'] if t['box']=={k:box[k] for k in SHEET})
                                src.setdefault('links',[]).append(to)
            if node.get('label') and (box or uid.startswith('section-')):
                label=re.sub(r'\bL([34])\b', lambda m:f"{by_lod[int(m[1])]['detail']:02d}",node.get('label'))
                node.set('label',label)
            root.append(node)
    return pages


def build(name, source):
    folder=Path('atlas-work')/source
    doc=ET.parse(folder/'draft.drawio')
    registry=json.loads((folder/'geography.json').read_text())
    validate((folder/'draft.drawio').read_bytes(),registry)
    old=doc.find("diagram[@id='minion-atlas']/mxGraphModel/root")
    tree=ET.Element('mxfile',host='draw.io')
    diagram=ET.SubElement(tree,'diagram',id='minion-atlas',name='Инженерный атлас')
    model=ET.SubElement(diagram,'mxGraphModel',grid='0',page='0',connect='1',tooltips='1',
                        background='#f6f8f7',pageWidth='1840',pageHeight='1040',pageScale='1')
    root=ET.SubElement(model,'root')
    ET.SubElement(root,'mxCell',id='0')
    ET.SubElement(root,'mxCell',id='base',parent='0',value='base')
    pages=populate(root,old,name,registry)
    ids={o.get('id') for o in root}
    assert len(ids)==len(root)
    for node in root:
        for key in ('parent','source','target'):
            ref=cell(node).get(key)
            if ref and ref not in ids:
                raise ValueError((node.get('id'),key,ref))
    xml=ET.tostring(tree,encoding='utf-8',xml_declaration=True)
    (OUT/f'{name}.drawio').write_bytes(xml)
    (OUT/f'{name}.json').write_text(json.dumps(pages,ensure_ascii=False,indent=2))
    print(name,len(ids),'objects',sum(len(p['topics']) for p in pages),'topics',hashlib.sha256(xml).hexdigest())
    return {o.get('id'):ET.tostring(o) for o in root}


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--author',action='store_true')
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    before=build('base','geo07-base')
    if args.author:
        after=build('atlas','geo07-author')
        delta=[k for k in sorted(before.keys()|after.keys()) if before.get(k)!=after.get(k)]
        (OUT/'diff.json').write_text(json.dumps(delta,ensure_ascii=False,indent=2))
        print('Changed or new XML nodes:',len(delta))
