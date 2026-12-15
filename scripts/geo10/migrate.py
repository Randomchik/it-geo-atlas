"""Stage the reviewed compact-03 to concentric migration, never write the live XML."""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

from scripts.geo10.overview import cell, link, pack, PREFIX, origin, rebuild
from atlas_tools.__main__ import dump

WORK=Path('atlas-work/concentric-10')
HERE=Path(__file__).parent
SOURCE='d60c23603d6ed35dd68c485184f04e80941e2378b4403ca2c6feef67d2bedd8e'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def direct(c):
    g=c.find('mxGeometry')
    if g is None or not c.get('source') or not c.get('target'):
        return
    style=[s for s in c.get('style','').split(';') if s and not s.startswith(
        ('entry','exit','edgeStyle=','elbow=','orthogonal','noEdgeStyle=','curved='))]
    c.set('style',';'.join(style)+';edgeStyle=none;noEdgeStyle=1;')
    for points in g.findall("Array[@as='points']"):
        g.remove(points)


def midpoint(nodes, uid, parent):
    g=cell(nodes[uid]).find('mxGeometry')
    x,y=(float(g.get(d,0))/2 for d in ('width','height'))
    while uid!=parent:
        c=cell(nodes[uid])
        g=c.find('mxGeometry')
        x+=float(g.get('x',0))
        y+=float(g.get('y',0))
        uid=c.get('parent')
    return x,y


def migrate():
    if (WORK/'applied.json').exists():
        raise ValueError('Рабочая копия уже применена')
    old=(WORK/'before.drawio').read_bytes()
    assert digest(old)==SOURCE
    before=(WORK/'before.json').read_bytes()
    reg=json.loads(before)
    layout=reg['compact']
    plan=json.loads((HERE/'plan.json').read_text())
    actions={p['button']:p for p in json.loads((HERE/'links.json').read_text())}
    assert layout['slots'].keys()==plan['slots'].keys()
    old_positions={(int(k.split('.')[1].split('/')[0]),104+2048*c,100+1200*r):origin(plan['slots'][k])
                   for k,(c,r) in layout['slots'].items()}
    assert len(old_positions)==len({(n,*pos) for (n,x,y),pos in old_positions.items()})==57
    for k,(c,r) in layout['slots'].items():
        assert old_positions[int(k.split('.')[1].split('/')[0]),104+2048*c,100+1200*r]==origin(plan['slots'][k])
    layout.update(version=2,**plan)
    tree=ET.ElementTree(ET.fromstring(old))
    root=tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
    nodes={o.get('id'):o for o in root}
    assert {uid for uid,o in nodes.items() if o.get('link')}==set(actions)
    for o in tree.findall('diagram/mxGraphModel/root/*'):
        payload=link(o)
        if not payload: continue
        for step in payload['actions']:
            b=step.get('viewbox')
            if not b or b['atlasLod']=='current' or b['y']<0: continue
            b['x'],b['y']=old_positions[int(b['atlasLod'][4:]),b['x'],b['y']]
            o.set('link',PREFIX+pack(payload))
    counts=Counter()
    pairs=defaultdict(list)
    for o in root:
        c=cell(o)
        if c.get('edge'):
            pairs[frozenset((c.get('source'),c.get('target')))].append(c)
    for uid,o in nodes.items():
        c=cell(o)
        parent=c.get('parent','')
        act=actions.get(uid)
        if act and act['kind']=='portal':
            o.set('atlasSource',act['source'])
            o.set('atlasWhy',act['why'])
            counts['portals']+=1
        if act and act['kind']!='scenario' or uid.startswith('overview-'):
            o.set('atlasLegacy','1')
        if c.get('edge') and not uid.startswith('system-'):
            peers=pairs[frozenset((c.get('source'),c.get('target')))]
            points=c.findall('mxGeometry/Array/mxPoint')
            if len(peers)==1 or points:
                direct(c)
            counts['edges']+=1
        if not parent.startswith('layer-') or c.get('vertex')!='1': continue
        n=int(parent[6:])
        g=c.find('mxGeometry')
        x,y=(float(g.get(k,0)) for k in ('x','y'))
        cx=x+float(g.get('width'))/2
        cy=y+float(g.get('height'))/2
        if uid.startswith('system-'):
            dx,dy=origin(plan['slots']['application.0/1'])
            g.set('x',str(x+dx))
            g.set('y',str(y+dy+1392))
            continue
        if cy<0: continue
        slots=[(a,b,d,e) for (lod,a,b),(d,e) in old_positions.items() if n==lod and a<=cx<=a+1840 and b<=cy<=b+1040]
        if len(slots)!=1: raise ValueError((uid,cx,cy,slots))
        a,b,d,e=slots[0]
        g.set('x',str(x+d-a))
        g.set('y',str(y+e-b))
        counts['placed']+=1
    for peers in pairs.values():
        if len(peers)<2: continue
        for c in peers:
            if 'noEdgeStyle' not in c.get('style',''): continue
            x,y=midpoint(nodes,c.get('source'),c.get('parent'))
            u,v=midpoint(nodes,c.get('target'),c.get('parent'))
            offset=0.16
            if peers[0].get('source') in ('db-role','shared-A'):
                offset=0.48 if c.get('source')=='db-role' else 0.21
            curve=ET.SubElement(c.find('mxGeometry'),'Array',{'as':'points'})
            ET.SubElement(curve,'mxPoint',x=str((x+u)/2+(y-v)*offset),y=str((y+v)/2+(u-x)*offset))
            c.set('style',c.get('style')+'curved=1;')
    for n in range(6):
        level='layer-'+str(n)
        inter=[o for o in root if cell(o).get('parent')==level and cell(o).get('edge') and
               layout['addresses'].get(cell(o).get('source'))!=layout['addresses'].get(cell(o).get('target'))]
        first=next(i for i,o in enumerate(root) if cell(o).get('parent')==level)
        for node in inter:
            root.remove(node)
            root.insert(first,node)
            first+=1
    rebuild(tree,reg)
    reg['paths']=reg['inheritedPaths'].copy()
    after=ET.tostring(tree.getroot(),encoding='utf-8',xml_declaration=True)
    (WORK/'draft.drawio').write_bytes(after)
    geography=dump(reg)
    (WORK/'geography.json').write_bytes(geography)
    participants={uid:layout['addresses'][uid] for domain in reg['domains'] for a in domain['anchors']
                  for uid in [a['id'],*a['members']]}
    hashes=dict(source=SOURCE,sourceRegistry=digest(before),destination=digest(after),destinationRegistry=digest(geography))
    (WORK/'migration.json').write_bytes(dump(dict(hashes=hashes,participants=participants)))
    print(hashes['destination'],counts)


if __name__=='__main__':
    migrate()
