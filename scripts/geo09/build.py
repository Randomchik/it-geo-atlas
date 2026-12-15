"""Reposition complete frames, then project their geometry onto the two maps."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'geo08'))
from world import build, DOMAINS, inner, PREFIX, territories, vertex

SRC = Path('atlas-work/08/atlas')
OUT = Path('atlas-work/09/atlas')
SLOTS = {
    'network.3/1': (-.5, -1), 'application.3/1': (.5, -1),
    'network.3/2': (-1, 0), 'application.3/2': (0, 0), 'application.3/6': (1, 0),
    'network.3/3': (-.5, 1), 'application.3/5': (.5, 1),
    'network.4/4': (-.5, -1), 'execution.4/1': (.5, -1), 'execution.4/5': (1.5, -1),
    'network.4/2': (-1, 0), 'network.4/1': (0, 0), 'execution.4/6': (1, 0), 'execution.4/2': (2, 0),
    'network.4/3': (-.5, 1), 'runtime.4/1': (.5, 1), 'execution.4/3': (1.5, 1),
}


def save(path, xml, pairs):
    xml.write(path.with_suffix('.drawio'), encoding='utf-8', xml_declaration=True)
    path.with_suffix('.json').write_text(json.dumps(pairs, ensure_ascii=False, indent=2))


def place(xml, pairs, links):
    root = xml.find("diagram[@id='minion-atlas']/mxGraphModel/root")
    topics = {t['address']:t for p in pairs for t in p['topics']}
    assert set(topics) == SLOTS.keys()
    owners, targets = {}, {}
    for p in pairs:
        p['portals'] = []
        for node in list(root):
            cell = inner(node)
            if cell.get('parent') != 'layer-'+str(p['detail']) or not cell.get('vertex'):
                continue
            uid = node.get('id')
            g = cell.find('mxGeometry')
            x, y = (float(g.get(k, 0)) for k in ('x', 'y'))
            cx, cy = x+float(g.get('width'))/2, y+float(g.get('height'))/2
            t, = (t for t in p['topics'] if (b:=t['box'])['x'] <= cx <= b['x']+b['width']
                  and b['y'] <= cy <= b['y']+b['height'])
            owners[uid] = t['address']
            col, row = SLOTS[t['address']]
            g.set('x', str(x+2152+2048*col-t['box']['x']))
            g.set('y', str(y+1300+1200*row-t['box']['y']))
    nodes = {o.get('id'):o for o in root}

    def owner(uid):
        while uid not in owners:
            uid = inner(nodes[uid]).get('parent')
        return owners[uid]

    for uid,node in nodes.items():
        if not node.get('link','').startswith(PREFIX):
            continue
        action = json.loads(node.get('link')[len(PREFIX):])['actions'][0]
        if 'viewbox' not in action or inner(node).get('parent') in ('layer-1','layer-3'):
            continue
        root.remove(node)
        box = action['viewbox']
        if box['atlasLod'] in ('lod-1','lod-3'):
            continue
        dest, = (q for q in pairs if 'lod-'+str(q['detail']) == box['atlasLod'])
        goal, = (v for v in dest['topics'] if all(box[k]==n for k,n in v['box'].items()))
        origin = owner(uid)
        p, = (q for q in pairs if topics[origin] in q['topics'])
        targets[uid] = p, origin, goal, dest['detail']
    assert set(targets) == {a['button'] for a in links} and len(targets)==len(links)
    routes = {}
    for a in links:
        p, origin, goal, layer = targets[a['button']]
        assert owner(a['source']) == origin, a
        key = origin, goal['address']
        if key in routes:
            assert routes[key]['source'] == a['source'] and routes[key]['why'] == a['why']
            routes[key]['buttons'].append(a['button'])
            continue
        route = dict(buttons=[a['button']],source=a['source'],why=a['why'],origin=origin,
                     address=goal['address'],label=goal['label'],layer=layer)
        routes[key] = route
        p['portals'].append(route)
    for addr,t in topics.items():
        col, row = SLOTS[addr]
        t.update(col=col, row=row)
        t['box'].update(x=int(2152+2048*col), y=1300+1200*row)


def joined(boxes):
    bands = []
    for box in sorted(boxes, key=lambda b:(b['y'],b['x'])):
        if bands and bands[-1]['y']==box['y'] and bands[-1]['x']+bands[-1]['width']+208==box['x']:
            bands[-1]['width']+=2048
        else:
            bands.append(box.copy())
    yield from bands
    for a in bands:
        for b in bands:
            left, right = max(a['x'],b['x']), min(a['x']+a['width'],b['x']+b['width'])
            if b['y']-a['y']==1200 and right>left:
                yield dict(x=left, y=a['y']+1030, width=right-left, height=180)


def place_labels(nodes):
    offsets = {
        'network.3/1': (340,0), 'application.3/1': (270,130),
        'network.3/2': (-340,135), 'network.4/1': (-445,100),
        'execution.4/2': (280,130), 'network.4/4': (110,0),
    }
    for addr,(dx,dy) in offsets.items():
        for name in ('title-','hint-'):
            cell = inner(nodes[name+addr])
            g = cell.find('mxGeometry')
            g.set('x',str(float(g.get('x'))+dx))
            g.set('y',str(float(g.get('y'))+dy))
            if addr=='network.3/2' and name=='title-':
                cell.set('style',cell.get('style')+'fontSize=96;')
    cell = inner(nodes['region-title-3-runtime'])
    g = cell.find('mxGeometry')
    g.set('x',str(float(g.get('x'))+425))
    cell.set('style',cell.get('style')+'fontSize=85;')


def finish(xml, pairs):
    root = xml.find("diagram[@id='minion-atlas']/mxGraphModel/root")
    for o in list(root):
        if o.get('id','').startswith('land-'):
            root.remove(o)
    for p in pairs:
        layer = 'layer-'+str(p['map'])
        first = next(i for i,o in enumerate(root) if inner(o).get('parent')==layer)
        for domain in sorted({t['domain'] for t in p['topics']}):
            boxes = [t['box'] for t in p['topics'] if t['domain']==domain]
            _, fill, stroke, _ = DOMAINS[domain]
            areas = territories(list(joined(boxes)), fill, stroke)
            assert len(areas)==1, domain
            (box, style), = areas
            o = vertex(root,layer,f'land-{p["map"]}-{domain}-0',box,style+'pointerEvents=0;',domain=domain)
            root.remove(o)
            root.insert(first,o)
    by_id = {o.get('id'):o for o in root}
    place_labels(by_id)
    for uid,node in by_id.items():
        c = inner(node)
        if not c.get('edge'):
            continue
        style = [s for s in c.get('style','').split(';') if s and not s.startswith(
            ('entry','exit','edgeStyle=', 'elbow=', 'orthogonal', 'noEdgeStyle=', 'curved='))]
        style += ['edgeStyle=none','noEdgeStyle=1']
        geo = c.find('mxGeometry')
        for a in geo.findall("Array[@as='points']"):
            geo.remove(a)
        if uid.startswith('overview-network-receive-control-'):
            def point(k):
                g = inner(by_id[c.get(k)]).find('mxGeometry')
                return float(g.get('x'))+74, float(g.get('y'))+74
            (x,y),(u,v) = point('source'),point('target')
            bend = ET.SubElement(geo,'Array',{'as':'points'})
            ET.SubElement(bend,'mxPoint',x=str((x+u)/2+(y-v)*.14),y=str((y+v)/2+(u-x)*.14))
            style.append('curved=1')
        c.set('style',';'.join(style)+';')
    inter = {uid for p in pairs for r in p['relations'] for uid in r['ids']}
    for p in pairs:
        layer = 'layer-'+str(p['detail'])
        start = next(i for i,o in enumerate(root) if inner(o).get('parent')==layer)
        for node in list(root):
            if node.get('id') in inter and inner(node).get('parent')==layer:
                root.remove(node)
                root.insert(start,node)
                start+=1
    return xml


if __name__ == '__main__':
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pairs = json.loads(SRC.with_suffix('.json').read_text())
    graph = ET.parse(SRC.with_suffix('.drawio'))
    place(graph, pairs, json.loads(Path(__file__).with_name('links.json').read_text()))
    with TemporaryDirectory() as scratch:
        tmp = Path(scratch)/'frames'
        save(tmp, graph, pairs)
        build(tmp, OUT)
    pairs = json.loads(OUT.with_suffix('.json').read_text())
    save(OUT, finish(ET.parse(OUT.with_suffix('.drawio')), pairs), pairs)
