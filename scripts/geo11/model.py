"""One-shot edits in frame coordinates, preserving original IDs and parent groups."""
from pathlib import Path
import json
import xml.etree.ElementTree as ET
from atlas_tools.lint_map import _COMPONENT as legend
from scripts.geo10.overview import cell, topic_list

WORK = Path('atlas-work/canon-11')
SAMPLES = legend._samples()
STYLES = {
    'step': 'rounded=1;arcSize=14;fillColor=#e7f0ff;strokeColor=#92b3e4;fontColor=#193f71;',
    'result': 'rounded=1;arcSize=14;fillColor=#dff4ee;strokeColor=#7cc7af;fontColor=#134e45;',
    'loss': 'rounded=1;arcSize=14;fillColor=#ffeae7;strokeColor=#e59b8d;fontColor=#9c3525;',
    'caption': 'fillColor=none;strokeColor=none;fontColor=#26415a;',
}


class Map:
    def __init__(self):
        self.tree = ET.parse(WORK/'before.drawio')
        self.root = self.tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
        self.nodes = {o.get('id'):o for o in self.root}
        self.registry = json.loads(Path('atlas-domains', (WORK/'base.sha256').read_text().strip()+'.json').read_bytes())
        self.layout = self.registry['compact']
        self.address = self.layout['addresses']
        self.frames = [t for n in range(6) for t in topic_list(n,self.layout,self.nodes)]
        self.numbers = {a['address']:i for i,t in enumerate(self.frames) for a in t['items']}

    def c(self, uid):
        return cell(self.nodes[uid])

    def box(self, uid):
        c = self.c(uid)
        g = c.find('mxGeometry')
        if g is None:
            return (0,0,0,0)
        x,y,w,h = (float(g.get(k,0)) for k in ('x','y','width','height'))
        if c.get('parent') in self.nodes:
            px,py,_,_ = self.box(c.get('parent'))
            x,y = x+px,y+py
        return x,y,w,h

    def move(self, uid, x, y, w=None, h=None):
        frame = self.frames[self.numbers[self.address[uid]]]['box']
        g = self.c(uid).find('mxGeometry')
        px,py,_,_ = self.box(self.c(uid).get('parent'))
        for key,v in zip(('x','y','width','height'),(x+frame['x']-px,y+frame['y']-py,w,h)):
            if v is not None:
                g.set(key, f'{v:g}')

    def label(self, uid, text):
        o = self.nodes[uid]
        o.set('value' if o.tag=='mxCell' else 'label',text)

    def role(self, uid, role):
        o = self.nodes[uid]
        if role in STYLES:
            o.attrib.pop('atlasRole',None)
            style = 'html=1;whiteSpace=wrap;align=center;verticalAlign=middle;fontFamily=Helvetica;fontSize=19;spacing=4;strokeWidth=1.5;'+STYLES[role]
            o.set('kind','caption' if role=='caption' else 'comparison')
        else:
            sample, = legend.TEMPLATES[role]
            style = cell(SAMPLES[sample]).get('style')
            o.set('atlasRole',role)
            o.attrib.pop('roleReason',None)
        self.c(uid).set('style',style)

    def add(self, i, uid, x, y, w, h, text, role='step'):
        assert uid not in self.nodes,uid
        addr = self.frames[i]['address']
        o = ET.SubElement(self.root,'object',id=uid,label=text)
        c = ET.SubElement(o,'mxCell',vertex='1',parent='layer-'+addr.split('.')[1][0])
        ET.SubElement(c,'mxGeometry',{'as':'geometry'})
        self.nodes[uid]=o
        self.address[uid]=addr
        self.role(uid,role)
        self.move(uid,x,y,w,h)

    def edge(self, src, dst, text, kind='control'):
        uid='via-'+src+'--'+dst
        assert uid not in self.nodes,uid
        layer='layer-'+self.address[src].split('.')[1][0]
        assert self.address[dst].split('.')[1][0]==layer[-1]
        o=ET.fromstring(legend.relation(uid,layer,src,dst,text,kind))
        self.nodes[uid]=o
        self.root.append(o)

    def reference(self,uid,title,text):
        c=self.c(uid)
        assert c.tag=='mxCell' and uid==c.get('id')
        pos=list(self.root).index(c)
        self.root.remove(c)
        obj=ET.Element('object',id=c.attrib.pop('id'),sidebar=c.attrib.pop('value'),
                       sidebarTitle=title,label=text,kind='comparison')
        obj.append(c)
        self.root.insert(pos,obj)
        self.nodes[uid]=obj
        self.role(uid,'step')
