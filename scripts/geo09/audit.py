"""Compare retained lesson objects and resolved links with the approved draft."""
import json
import xml.etree.ElementTree as ET
from build import SRC, OUT, inner, PREFIX


def details(path):
    root = ET.parse(path.with_suffix('.drawio')).find("diagram[@id='minion-atlas']/mxGraphModel/root")
    all_nodes = {node.get('id'):node for node in root}
    assert len(root)==len(all_nodes)
    def layer(node):
        parent = inner(node).get('parent')
        while parent and parent!='0' and not parent.startswith('layer-'):
            parent = inner(all_nodes[parent]).get('parent')
        return parent
    return {k:v for k,v in all_nodes.items() if layer(v) in ('layer-2','layer-4')}


def target(o):
    if o.get('link','').startswith(PREFIX):
        return json.loads(o.get('link')[len(PREFIX):])['actions'][0].get('viewbox')


before, after = details(SRC), details(OUT)
removed = {k for k,v in before.items() if target(v)}
assert before.keys()-removed == after.keys()
pairs = json.loads(OUT.with_suffix('.json').read_text())
portals = [r for p in pairs for r in p['portals']]
buttons = {b for r in portals for b in r['buttons']}
assert buttons=={k for k in removed if target(before[k])['atlasLod'] in ('lod-2','lod-4')}
edges = 0
for k,o in after.items():
    prev = before[k]
    assert not target(o)
    assert {a:v for a,v in prev.attrib.items() if a!='style'} == {a:v for a,v in o.attrib.items() if a!='style'}, k
    cell, old = inner(o), inner(prev)
    if cell.get('edge'):
        assert cell.get('source') in after and cell.get('target') in after
        assert all(cell.get(a)==old.get(a) for a in ('source','target','value','relationKind'))
        assert cell.find("mxGeometry/Array[@as='points']") is None
        edges+=1
    else:
        assert cell.attrib==old.attrib
        g, g0 = cell.find('mxGeometry'),old.find('mxGeometry')
        if cell.get('parent') not in ('layer-2','layer-4'):
            assert g.attrib==g0.attrib
        else:
            assert all(g.get(a)==g0.get(a) for a in ('width','height'))
for p in pairs:
    for t in p['topics']:
        a = t['box']
        assert t['hit']==[a[k] for k in ('x','y','width','height')]
        for u in p['topics']:
            if u==t:
                continue
            b = u['box']
            assert abs(a['x']-b['x'])>=a['width'] or abs(a['y']-b['y'])>=a['height']
counts = dict(retained=len(after),edges=edges,headers=sum(k.startswith('section-') for k in after),
              home=len(removed-buttons),links=len(buttons),routes=len(portals),sources=len({r['source'] for r in portals}),
              map_edges=sum(len(p['relations']) for p in pairs))
print(counts)
OUT.with_name('audit.json').write_text(json.dumps(counts,indent=2))
