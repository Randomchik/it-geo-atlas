"""Project the registered lesson frames into native draw.io overview layers."""
from collections import defaultdict
from html import unescape
import json
import re
import xml.etree.ElementTree as ET

from scripts.geo08.contour import territories

PREFIX = 'data:action/json,'
NAMES = {
    'client':'Клиент', 'identity':'Доступ', 'edge':'Вход', 'network':'Сеть',
    'application':'Приложение', 'storage':'Хранение', 'runtime':'Runtime языка',
    'isolation':'Изоляция', 'execution':'Ресурсы ОС', 'hardware':'Устройства',
    'infrastructure':'Площадка', 'orchestration':'Оркестрация', 'capacity':'Бюджеты', 'build':'Поставка',
    'concurrency':'Конкурентность', 'messaging':'Сообщения', 'processing':'Обработка', 'telemetry':'Наблюдаемость'
}
COLORS = {
    'network':('#bce4de','#7ec3ba','#11695f'), 'application':('#c9d5f2','#95aadd','#3c568e'),
    'runtime':('#e1d1ef','#b59bce','#664481'), 'execution':('#f5dfb9','#deba7a','#845222'),
    'hardware':('#cbddec','#92b1cb','#345778'), 'storage':('#f5d6be','#d79977','#804729'),
    'identity':('#ead5e2','#c594b6','#80355f'), 'orchestration':('#d5e6bc','#9abb7a','#43632e'),
    'infrastructure':('#f3e4b9','#ceb470','#765215'), 'capacity':('#e1d1ef','#b59bce','#664481'),
    'isolation':('#f4d0cf','#d59899','#8a3d40'), 'build':('#cce0e8','#90b5c3','#32576d')
}
PINS = {
    'application.0/1':'rep-a','application.1/1':'vm-a','application.2/1':'host-container',
    'application.3/1':'code-a','application.3/2':'network-receive-parser','network.3/1':'osi-l7',
    'network.4/1':'network-receive-buffer','network.4/3':'network-packet-hooks','network.4/4':'tcp-state',
    'runtime.4/1':'network-receive-loop','execution.4/1':'cpu-quota','execution.4/2':'memory-max',
    'execution.4/3':'cleanup-exit','execution.4/5':'throttle-window','execution.4/6':'linux-controls-limits',
    'network.5/1':'network-receive-nic','hardware.5/2':'machine-execution-dma'
}
SHARED = {'application.0/1':('Заказ 42','Браузер → LB → API → БД'),
          'application.1/1':('Балансировка запросов','LB и реплики A и B')}


def cell(o):
    return o if o.tag=='mxCell' else o.find('mxCell')


def pack(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'))


def link(o):
    raw=o.get('link','')
    if raw.startswith(PREFIX):
        return json.loads(raw[len(PREFIX):])


def origin(slot):
    col,row=slot
    return 104+2048*col+1024*(row%2),100+1200*row


def go(addr):
    return 'go-'+re.sub('[./]','-',addr)


def label(node):
    return unescape(re.sub('<[^>]+>','',re.split(r'<br\s*/?>',node.get('label',''))[-1])).strip()


def boxes_for_contour(boxes):
    bands=[]
    for box in sorted(boxes,key=lambda b:(b['y'],b['x'])):
        if bands and bands[-1]['y']==box['y'] and bands[-1]['x']+bands[-1]['width']+208==box['x']:
            bands[-1]['width']+=2048
        else:
            bands.append(box.copy())
    yield from bands
    for a in bands:
        for b in bands:
            left,right=max(a['x'],b['x']),min(a['x']+a['width'],b['x']+b['width'])
            if b['y']-a['y']==1200 and right>left:
                yield dict(x=left,y=a['y']+1030,width=right-left,height=180)


def vertex(root,layer,uid,rect,style,title='',**attrs):
    o=ET.SubElement(root,'object',id=uid,label=title,kind='navigation',**attrs)
    c=ET.SubElement(o,'mxCell',vertex='1',parent=layer,style=style)
    ET.SubElement(c,'mxGeometry',{'as':'geometry',**dict(zip(('x','y','width','height'),map(str,rect)))})
    return o


def topic_list(n,layout,nodes):
    frames=defaultdict(list)
    for address,slot in layout['slots'].items():
        if int(address.split('.')[1].split('/')[0])==n:
            frames[origin(slot)].append(address)
    topics=[]
    for (x,y),addresses in sorted(frames.items(),key=lambda item:item[0][::-1]):
        addr=next((a for a in addresses if a in SHARED),addresses[0])
        domain=addr.split('.')[0]
        items=[dict(id=go(a),label=label(nodes[go(a)]),address=a) for a in addresses]
        title,hint=SHARED.get(addr,(items[0]['label'],NAMES.get(domain,domain)))
        candidates={}
        for uid,a in layout['addresses'].items():
            if a not in addresses or uid not in nodes: continue
            c=cell(nodes[uid])
            if c.get('parent')!='layer-'+str(n) or not c.get('vertex'): continue
            g=c.find('mxGeometry')
            point=[float(g.get(k,0))+float(g.get(d))/2 for k,d in [('x','width'),('y','height')]]
            candidates[uid]=point
        def cost(uid):
            px,py=candidates[uid]
            return (px-x-920)**2+(py-y-400)**2+2e6*bool(re.search('title|context|heading',uid))
        pin=nodes[go(addr)].get('atlasLandmark',PINS.get(addr))
        if nodes[go(addr)].get('atlasLandmark') and pin not in candidates:
            raise ValueError(f'{addr}: atlasLandmark должен указывать на участника этого кадра на layer-{n}')
        if pin not in candidates:
            pin=min(candidates,key=cost) if candidates else None
        topics.append(dict(address=addr,domain=domain,box=dict(x=x,y=y,width=1840,height=1040),
                           point=candidates.get(pin,[x+920,y+420]),landmark=pin,label=title,hint=hint,items=items))
    return topics


def connections(topics,layout,nodes):
    grouped=defaultdict(list)
    owner={a['address']:t['address'] for t in topics for a in t['items']}
    for uid,o in nodes.items():
        c=cell(o)
        if not c.get('edge'): continue
        src,dst=(owner.get(layout['addresses'].get(c.get(k))) for k in ('source','target'))
        if not src or not dst or src==dst: continue
        kind=o.get('relationKind') or c.get('relationKind','related')
        text=label(o) or c.get('value','')
        grouped[src,dst,kind,text].append(uid)
    result=[]
    names={t['address']:t['label'] for t in topics}
    for (src,dst,kind,text),ids in grouped.items():
        result.append(dict(source=src,target=dst,kind=kind,ids=ids,
                           label=text or names[src]+' → '+names[dst]))
    return result


def draw(root,n,topics,relations):
    layer='map-'+str(n)
    groups=defaultdict(list)
    points={}
    for t in topics:
        groups[t['domain']].append(t['box'])
        points[t['address']]=t['point']
    def palette(domain):
        return COLORS.get(domain,('#d4e4ed','#98b7cc','#2d506a'))
    for domain,boxes in groups.items():
        fill,stroke,_=palette(domain)
        for i,(bounds,style) in enumerate(territories(list(boxes_for_contour(boxes)),fill,stroke)):
            vertex(root,layer,f'land-{n}-{domain}-{i}',bounds,style+'pointerEvents=0;',domain=domain)
    for t in topics:
        address,b=t['address'],t['box']
        action=PREFIX+pack({'actions':[{'viewbox':dict(**b,atlasLod='lod-'+str(n),smooth=False)}]})
        vertex(root,layer,'spot-'+address,b.values(),
               'rounded=1;arcSize=10;fillColor=#ffffff;fillOpacity=0;strokeColor=none;',link=action)
    for r in relations:
        a,b,kind=r['source'],r['target'],r['kind']
        colour,pattern,marker={
            'data':('#245daa',None,'endArrow=block;endSize=45;'),
            'control':('#72529a','4 3','endArrow=block;endSize=45;'),
            'cause':('#b54736',None,'startArrow=oval;startFill=0;startSize=22;endArrow=block;endSize=45;'),
            'branch':('#16836f','1 3','endArrow=block;endSize=45;'),
            'related':('#6b7280','4 2 1 2','endArrow=open;endFill=0;endSize=45;')
        }.get(kind,('#6b7280','4 2 1 2','endArrow=open;endFill=0;endSize=45;'))
        style=f'edgeStyle=none;noEdgeStyle=1;strokeWidth=13;strokeColor={colour};{marker}pointerEvents=0;'
        if pattern: style+=f'dashed=1;dashPattern={pattern};'
        e=ET.SubElement(root,'mxCell',id='overview-edge-'+r['ids'][0],parent=layer,edge='1',
                        source='pin-'+a,target='pin-'+b,relationKind=kind,style=style)
        geo=ET.SubElement(e,'mxGeometry',relative='1',**{'as':'geometry'})
        peers=[v for v in relations if {v['source'],v['target']}=={a,b}]
        if len(peers)>1:
            x,y=points[a]
            u,v=points[b]
            offset=(peers.index(r)-(len(peers)-1)/2)*.23*(1 if a<b else -1)
            bend=ET.SubElement(geo,'Array',{'as':'points'})
            ET.SubElement(bend,'mxPoint',x=str((x+u)/2+(y-v)*offset),y=str((y+v)/2+(u-x)*offset))
            e.set('style',style+'curved=1;')
    for t in topics:
        addr,b=t['address'],t['box']
        x,y=b['x'],b['y']
        px,py=t['point']
        fill,_,ink=palette(t['domain'])
        vertex(root,layer,'pin-'+addr,(px-78,py-78,156,156),
               f'ellipse;fillColor={ink};strokeColor=#ffffff;strokeWidth=21;')
        title=t['label']
        size=min(124,max(92,round(2660/max(1,len(title)))))
        common='text;html=1;align=center;verticalAlign=middle;fontFamily=Helvetica;fontStyle=1;whiteSpace=wrap;pointerEvents=0;'
        domain=t['domain']
        if groups[domain][0] is b:
            tag=f'region-title-{n}-{domain}'
            pos=x+45
            top=y+4 if py-y>200 else y+884
            vertex(root,layer,tag,(pos,top,1750,133),common+
                   f'fontSize=88;fontColor={ink};labelBackgroundColor={fill};',NAMES.get(domain,domain).upper())
        base=y+(165 if py-y>565 else 652)
        if py-y<200:
            base=y+475
        vertex(root,layer,'title-'+addr,(x+45,base,1750,245),common+
               f'fontSize={size};fontColor=#153344;labelBackgroundColor={fill};',title)
        if addr in SHARED:
            vertex(root,layer,'hint-'+addr,(x+45,base+221,1750,125),common+
                   f'fontSize=76;fontColor={ink};labelBackgroundColor={fill};',t['hint'])


def overview_ids(root):
    children=defaultdict(list)
    layers={f'map-{n}' for n in range(6)}
    for o in root:
        uid=o.get('id')
        parent=cell(o).get('parent')
        if uid in layers and (parent!='0' or o.tag!='mxCell'):
            raise ValueError(f'Конфликт ID слоя обзора: {uid}')
        children[parent].append(uid)
    pending=list(layers)
    while pending:
        for uid in children[pending.pop()]:
            if uid not in layers:
                layers.add(uid)
                pending.append(uid)
    return layers


def rebuild(tree,registry):
    root=tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
    layout=registry['compact']
    seen=set()
    for o in root:
        uid=o.get('id')
        if uid in seen: raise ValueError(f'Конфликт ID в карте: {uid}')
        seen.add(uid)
    doomed=overview_ids(root)
    for o in list(root):
        if o.get('id') in doomed: root.remove(o)
    nodes={o.get('id'):o for o in root}
    bounds=[]
    for n in range(6):
        layer=nodes[f'layer-{n}']
        title=layer.get('value').split('·')[-1].strip()
        overview=ET.Element('mxCell',id='map-'+str(n),parent='0',visible='0',value=f'map-{n} · {title}')
        root.insert(list(root).index(layer),overview)
        topics=topic_list(n,layout,nodes)
        relations=connections(topics,layout,nodes)
        xs=[t['box']['x'] for t in topics]
        ys=[t['box']['y'] for t in topics]
        box=dict(x=min(xs)-115,y=min(ys)-95,width=max(xs)-min(xs)+2070,height=max(ys)-min(ys)+1230)
        bounds.append(box)
        home=layout['homes'][n]
        if not any(t['address']==home for t in topics):
            raise ValueError(f'Центр {home} не найден на L{n}')
        draw(root,n,topics,relations)
        first=next(o for o in root if cell(o).get('parent')=='map-'+str(n))
        first.set('atlasIndex',pack(dict(map='map-'+str(n),lod=n,detail=n,title=title,home=home,
                                       topics=topics,relations=relations,bounds=box,question=label(nodes['overview-title-'+str(n)]))))
        fit=nodes.get('atlas-map-fit-'+str(n) if n else 'atlas-map-fit')
        if fit is not None:
            payload=link(fit)
            payload['actions'][0]['viewbox'].update(box)
            fit.set('link',PREFIX+pack(payload))
    ids=[o.get('id') for o in root if o.get('id') is not None]
    if len(ids)!=len(set(ids)):
        duplicate=next(uid for uid in ids if ids.count(uid)>1)
        raise ValueError(f'Конфликт ID после сборки обзора: {duplicate}')
    for uid,sign in [('atlas-margin',-1),('atlas-extent',1)]:
        geo=cell(nodes[uid]).find('mxGeometry')
        for k,d in [('x','width'),('y','height')]:
            coord=min(-1800,min(b[k] for b in bounds))-4200 if sign<0 else max(b[k]+b[d] for b in bounds)+4200
            geo.set(k,str(coord))
    return bounds


def verify_projection(data,registry):
    tree=ET.ElementTree(ET.fromstring(data))
    def projection():
        root=tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
        selected=overview_ids(root)
        result={}
        for node in root:
            uid=node.get('id')
            if uid in selected:
                node.tail=None
                result[uid]=ET.tostring(node,encoding='unicode')
        return result
    actual=projection()
    rebuild(tree,registry)
    if actual!=projection():
        raise ValueError('Обзор не совпадает со схемами. Выполните python3 -B -m scripts.geo10.refresh <имя>')
