"""Check that the projection preserves every native teaching object and frame."""
import html
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from world import OUT, inner


def read(source):
    return {e.get('id'):e for e in ET.parse(source).find('diagram/mxGraphModel/root')}


def teaching_objects(nodes):
    def belongs(e):
        parent=inner(e).get('parent')
        while parent and not parent.startswith('layer-') and parent!='0':
            parent=inner(nodes[parent]).get('parent')
        return parent in ('layer-2','layer-4')
    return {uid:ET.tostring(e,encoding='unicode').strip() for uid,e in nodes.items() if belongs(e)}


def verify(name):
    path=OUT/name
    old=Path('atlas-work/07')/name
    before=teaching_objects(read(old.with_suffix('.drawio')))
    doc=read(path.with_suffix('.drawio'))
    after=teaching_objects(doc)
    assert before==after, 'Detailed cells differ from the author copy'
    text=path.with_suffix('.html').read_text()
    raw=text.split('<textarea hidden id="atlas-xml">',1)[1].split('</textarea>',1)[0]
    assert html.unescape(raw)==path.with_suffix('.drawio').read_text()
    source=json.loads(old.with_suffix('.json').read_text())
    pages=json.loads(path.with_suffix('.json').read_text())
    assert all('image=data:' not in inner(e).get('style','') for e in doc.values()
               if inner(e).get('parent') in ('layer-1','layer-3'))
    for p,original in zip(pages,source,strict=True):
        assert len(p['topics'])==len(original['topics'])
        for t,v in zip(p['topics'],original['topics'],strict=True):
            assert t['address']==v['address'] and t['box']==v['box']
            g=inner(doc[t['entry']]).find('mxGeometry')
            assert all(float(g.get(k))==n for k,n in v['box'].items())
            pin=inner(doc['pin-'+t['address']]).find('mxGeometry')
            anchor=inner(doc[t['landmark']]).find('mxGeometry')
            for coord,length in [('x','width'),('y','height')]:
                assert float(pin.get(coord))+float(pin.get(length))/2==float(anchor.get(coord))+float(anchor.get(length))/2
        for r in p['relations']:
            edge=inner(doc['overview-'+r['ids'][0]])
            assert edge.get('source')=='pin-'+r['source'] and edge.get('target')=='pin-'+r['target']
            assert all(inner(doc[uid]).get('edge')=='1' for uid in r['ids'])
    return dict(unchanged=len(after),topics=sum(len(p['topics']) for p in pages),
                territories=sum(k.startswith('land-') for k in doc),
                links=sum(len(p['relations']) for p in pages))


if __name__=='__main__':
    counts={name:verify(name) for name in ('base','atlas','growth')}
    (OUT/'audit.json').write_text(json.dumps(counts,indent=2))
    print(counts)
