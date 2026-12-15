"""Style and route native links. Work in world coordinates until the final write."""
from collections import defaultdict
import json
from math import hypot
from pathlib import Path
import xml.etree.ElementTree as ET

from atlas_tools.lint_map import _COMPONENT as legend
from scripts.geo10.overview import cell


def center(rect):
    x,y,w,h=rect
    return x+w/2,y+h/2


def cuts(a,b,rect,pad=6):
    lo,hi=0,1
    for k,(x,y) in enumerate(zip(a,b)):
        left,right=rect[k]-pad,rect[k]+rect[k+2]+pad
        if x==y:
            if not left<x<right:
                return False
            continue
        u,v=sorted(((left-x)/(y-x),(right-x)/(y-x)))
        lo,hi=max(lo,u),min(hi,v)
    return lo<hi


def bends(a,b,offset,obstacles):
    x,y=a
    u,v=b
    length=hypot(u-x,v-y) or 1
    best=float('inf')
    route=[]
    for delta in [0,55,-55,110,-110,185,-185,280,-280,400,-400,550,-550]:
        shift=offset+delta
        if (offset and shift*offset<=0) or abs(shift)>min(650,length*.85):
            continue
        if abs(delta)>=best:
            continue
        mid=((x+u)/2+(y-v)*shift/length,(y+v)/2+(u-x)*shift/length)
        cost=abs(delta)+sum(300 for rect in obstacles if cuts(a,mid,rect) or cuts(mid,b,rect))
        if cost<best:
            best=cost
            route=[mid] if shift else []
        if cost==0:
            break
    return route


def edit(m):
    annotations=json.loads(Path(__file__).with_name('relations.json').read_bytes())
    inherited={r['edge']:r['kind'] for r in m.registry['inheritedPaths'] if 'edge' in r}
    peers=defaultdict(list)
    links={}
    boxes={u:m.box(u) for u in m.address}
    by_level=defaultdict(list)
    for u,rect in boxes.items():
        if m.nodes[u].get('link') or rect[2]<30 or rect[3]<25:
            continue
        if m.nodes[u].get('label') or m.c(u).get('value'):
            by_level[m.address[u].split('.')[1][0]].append(u)
    for uid,o in m.nodes.items():
        c=cell(o)
        if c.get('edge')!='1' or c.get('source') not in boxes:
            continue
        s,t=c.get('source'),c.get('target')
        kind,text=annotations.get(uid,(o.get('relationKind') or c.get('relationKind'),o.get('label') or c.get('value')))
        assert kind and text,(uid,kind,text)
        assert inherited.get(uid,'walk') in ('walk',kind), (uid,kind,inherited[uid])
        peers[tuple(sorted((s,t)))].append(uid)
        links[uid]=s,t,kind,text
    m.registry['paths']=[]
    for uid,(s,t,kind,text) in links.items():
        o=m.nodes[uid]
        c=cell(o)
        level=m.address[s].split('.')[1][0]
        template=ET.fromstring(legend.relation(uid,c.get('parent'),s,t,text,kind))
        style=cell(template).get('style')+'fontSize=16;fontColor=#263f58;labelBackgroundColor=#ffffff;endSize=9;'
        if o.tag=='mxCell':
            index=list(m.root).index(o)
            m.root.remove(o)
            o=ET.Element('object',id=uid)
            c.attrib.pop('id')
            c.attrib.pop('value',None)
            o.append(c)
            m.root.insert(index,o)
            m.nodes[uid]=o
        o.attrib.update(kind='relation',relationKind=kind,relationType=kind,label=text)
        c.set('relationKind',kind)
        pair=tuple(sorted((s,t)))
        group=peers[pair]
        start,end=boxes[s],boxes[t]
        a,b=center(start),center(end)
        span=hypot(b[0]-a[0],b[1]-a[1])
        dx=abs(b[0]-a[0])-(start[2]+end[2])/2
        dy=abs(b[1]-a[1])-(start[3]+end[3])/2
        remote=m.numbers[m.address[s]]!=m.numbers[m.address[t]]
        offset=(group.index(uid)-(len(group)-1)/2)*min(190,span*.44)*(1 if s<t else -1)
        obstacles=[boxes[u] for u in by_level[level] if u not in pair
                   and not cuts(a,a,boxes[u],0) and not cuts(b,b,boxes[u],0)]
        points=bends(a,b,offset,obstacles)
        g=c.find('mxGeometry')
        g.clear()
        g.attrib.update(relative='1',**{'as':'geometry'})
        if uid=='via-machine-execution-device--dma-consumer':
            points=[(a[0]-350,a[1]+115)]
        if uid.startswith(('orders-request-lb-','orders-api-json-')):
            side=-1 if uid.endswith('-a') else 1
            points=[((a[0]+b[0])/2,(a[1]+b[1])/2+side*(120 if uid.startswith('orders-request') else -48))]
        if uid=='network-receive-control-ready':
            points=[((a[0]+b[0])/2,a[1]-75)]
        if uid=='cpu-logic-remember':
            points=[((a[0]+b[0])/2,a[1]+125)]
        if uid in ('select-a','reply-a','select-b','reply-b'):
            high=uid.endswith('-a')
            side=-1 if high else 1
            outward=uid.startswith('reply')
            points=[((a[0]+b[0])/2,(a[1]+b[1])/2+side*(166 if outward else -34))]
        if points:
            style+='curved=1;'
            arr=ET.SubElement(g,'Array',{'as':'points'})
            px,py,_,_=m.box(c.get('parent'))
            for x,y in points:
                ET.SubElement(arr,'mxPoint',x=f'{x-px:.2f}',y=f'{y-py:.2f}')
        if not uid.startswith(('orders-request-lb-','orders-api-json-')) and (uid.startswith(('protocol-tls-','geo-network-relocation-identity-v-routing--','geo-geo-move-b'))
                or max(dx,dy)<55 or (dx>dy and dx<len(text)*8+36)
                or uid.startswith(('pv-app-channel','pv-wsgi-flow','protocol-http-','geo-move-'))):
            style+='noLabel=1;'
        if remote:
            style+='strokeWidth=1.8;'
            if uid in ('machine-execution-dma-irq','machine-execution-dma-request','machine-execution-memory-access'):
                style+='noLabel=1;'
            o.set('atlasCrossFrame','1')
        c.set('style',style)
        mode=kind
        if kind in ('cause','data','control') and any(m.nodes[v].get('kind') in ('caption','navigation','topic')
                    or v.endswith(('-title','-heading','-context')) for v in (s,t)):
            mode='walk'
        m.registry['paths'].append({'from':s,'to':t,'kind':mode,'edge':uid})
    assert not annotations.keys()-links.keys()
