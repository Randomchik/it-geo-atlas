"""Refresh generated maps and optionally attach a contextual link to a lesson component."""
import argparse
import json
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET

from atlas_tools.__main__ import prepare
from atlas_tools.compact import validate
from scripts.geo10.overview import cell, go, link, rebuild, PREFIX, pack, vertex


def add_portal(tree,registry,uid,source,address,question):
    layout=registry['compact']
    root=tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
    nodes={o.get('id'):o for o in root}
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9._-]*',uid) or uid in nodes:
        raise ValueError('Выберите свободный ID перехода')
    origin=layout['addresses'].get(source)
    if not origin or address not in layout['slots'] or not question.strip().endswith('?'):
        raise ValueError('Нужны зарегистрированные участник, адрес цели и вопрос')
    if layout['slots'][address]==layout['slots'][origin] and address.split('.')[1].split('/')[0]==origin.split('.')[1].split('/')[0]:
        raise ValueError('Источник и цель в одном кадре')
    target=link(nodes[go(address)])
    for node in nodes.values():
        if node.get('atlasSource')!=source: continue
        old=link(node)['actions'][-1]['viewbox']
        new=target['actions'][-1]['viewbox']
        if all(old.get(k)==new.get(k) for k in ('x','y','atlasLod')):
            raise ValueError('У фигуры уже есть переход в этот кадр')
    source_box=link(nodes[go(origin)])['actions'][0]['viewbox']
    parent='layer-'+source_box['atlasLod'][4:]
    g=cell(nodes[source]).find('mxGeometry')
    x,y=(float(g.get(k,0)) for k in ('x','y'))
    width=float(g.get('width',0))
    height=float(g.get('height',0))
    p=cell(nodes[source]).get('parent')
    while p!=parent:
        g=cell(nodes[p]).find('mxGeometry')
        x+=float(g.get('x',0))
        y+=float(g.get('y',0))
        p=cell(nodes[p]).get('parent')
    candidates=[]
    for dx in (width+4,-20):
        px=x+dx
        for dy in range(-16, max(1,int(height)+1), 20):
            py=y+dy
            if (source_box['x']<=px and py>=source_box['y'] and
                px+16<=source_box['x']+source_box['width'] and
                py+16<=source_box['y']+source_box['height']):
                candidates.append((px,py))
    occupied=[]
    for node in nodes.values():
        if node.get('atlasSource')!=source: continue
        pg=cell(node).find('mxGeometry')
        occupied.append((float(pg.get('x',0)),float(pg.get('y',0))))
    position=next((p for p in candidates if all(abs(p[0]-q[0])>=16 or abs(p[1]-q[1])>=16 for q in occupied)),None)
    if position is None:
        raise ValueError('В кадре нет места для непересекающегося маркера перехода')
    vertex(root,parent,uid,(*position,16,16),'text;html=1;fillColor=none;strokeColor=none;fontSize=14;',
           '↗',link=PREFIX+pack(target),atlasSource=source,atlasWhy=question.strip())


def refresh(folder,portal=None):
    if (folder/'applied.json').exists():
        raise ValueError('Эта копия уже применена. Создайте новую через start')
    path=folder/'draft.drawio'
    geo=folder/'geography.json'
    if path.is_symlink() or geo.is_symlink():
        raise ValueError('Используйте обычные файлы черновика')
    data,geography=path.read_bytes(),geo.read_bytes()
    tree=ET.ElementTree(ET.fromstring(data))
    registry=json.loads(geography)
    if registry.get('compact',{}).get('version')!=2:
        raise ValueError('Требуется копия с концентрической географией')
    if portal: add_portal(tree,registry,*portal)
    rebuild(tree,registry)
    result=ET.tostring(tree.getroot(),encoding='utf-8',xml_declaration=True)
    validate(result,registry)
    if result==data: return False
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as output:
        output.write(result)
    tmp=Path(output.name)
    try:
        if data!=path.read_bytes() or geo.read_bytes()!=geography:
            raise ValueError('Копия изменилась во время сборки')
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return True


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lesson')
    parser.add_argument('--portal',nargs=4,metavar=('ID','SOURCE','ADDRESS','QUESTION'))
    args=parser.parse_args()
    folder=prepare(Path(__file__).resolve().parents[2],args.lesson)
    print('Обзор обновлён' if refresh(folder,args.portal) else 'Изменений нет')
