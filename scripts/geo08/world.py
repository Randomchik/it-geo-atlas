"""Generate the scale overview from the same topic rectangles as the native diagrams."""
from collections import defaultdict
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from contour import territories

OUT = Path('atlas-work/08')
RELATIONS = json.loads(Path(__file__).with_name('relations.json').read_text())
PREFIX = 'data:action/json,'
DOMAINS = {
    'network': ('Сеть', '#bce4de', '#7ec3ba', '#11695f'),
    'application': ('Приложение', '#c9d5f2', '#95aadd', '#3c568e'),
    'runtime': ('Runtime языка', '#e1d1ef', '#b59bce', '#664481'),
    'execution': ('Ресурсы ОС', '#f5dfb9', '#deba7a', '#845222')
}
# Optional landmarks use the original diagram IDs. Other topics use the nearest participant.
LANDMARKS = {
    'network.3/1': ('osi-l7','Уровни сетевой модели'),
    'network.3/2': ('pv-http','HTTP/1.1, HTTP/2 и HTTP/3'),
    'network.3/3': ('pv-tls','Прокси и граница шифрования'),
    'application.3/1': ('code-a','От объекта к ответу'),
    'application.3/2': ('network-receive-parser','HTTP parser и вызов приложения'),
    'application.3/5': ('pv-app','Два интерфейса сервера'),
    'application.3/6': ('http-parser-2-of-5','Content-Length и ранний EOF'),
    'network.4/1': ('network-receive-buffer','Буфер сокета и recv()'),
    'network.4/2': ('pv-stack','Доставка и потери'),
    'network.4/3': ('network-packet-hooks','Путь пакета в ядре'),
    'network.4/4': ('tcp-state','Состояние соединения'),
    'runtime.4/1': ('network-receive-loop','Событие готовности и чтение'),
    'execution.4/1': ('cpu-quota','Квота и время процессора'),
    'execution.4/2': ('memory-max','Предел памяти и выбор жертвы'),
    'execution.4/3': ('cleanup-exit','Остановка и очистка'),
    'execution.4/5': ('throttle-window','Ожидание новой квоты'),
    'execution.4/6': ('linux-controls-limits','Классы нагрузки')
}


def inner(o):
    return o if o.tag=='mxCell' else o.find('mxCell')


def vertex(root, layer, uid, rect, style, title='', link=None, **attrs):
    o=ET.SubElement(root,'object',id=uid,label=title,**attrs)
    if link:
        o.set('link',link)
    c=ET.SubElement(o,'mxCell',vertex='1',parent=layer,style=style)
    ET.SubElement(c,'mxGeometry',{'as':'geometry',**{k:str(v) for k,v in zip(('x','y','width','height'),rect)}})
    return o


def edge(root,layer,uid,src,dst,points,kind):
    colour={'study':'#47677c','control':'#186456','cause':'#9a5930'}[kind]
    style=('edgeStyle=none;rounded=1;arcSize=40;strokeWidth=14;endArrow=block;endFill=1;'
           f'endSize=48;strokeColor={colour};pointerEvents=0;')
    if kind=='study':
        style+='dashed=1;dashPattern=4 3;endArrow=open;endFill=0;'
    e=ET.SubElement(root,'mxCell',id='overview-'+uid,parent=layer,edge='1',
                    source=src,target=dst,style=style)
    geom=ET.SubElement(e,'mxGeometry',relative='1',**{'as':'geometry'})
    if points:
        way=ET.SubElement(geom,'Array',**{'as':'points'})
        for x,y in points:
            ET.SubElement(way,'mxPoint',x=str(x),y=str(y))


def build(source,output):
    pairs=json.loads(source.with_suffix('.json').read_text())
    xml=ET.parse(source.with_suffix('.drawio'))
    root=xml.find("diagram[@id='minion-atlas']/mxGraphModel/root")
    cells={o.get('id'):inner(o) for o in root}
    def rect(uid):
        c=cells[uid]
        g=c.find('mxGeometry')
        if g is None:
            return (0,0,0,0)
        x,y,_,_=rect(c.get('parent'))
        return (x+float(g.get('x',0)),y+float(g.get('y',0)),float(g.get('width',0)),float(g.get('height',0)))

    for p in pairs:
        layer='layer-'+str(p['map'])
        detail='layer-'+str(p['detail'])
        p.pop('steps',None)
        for node in list(root):
            if inner(node).get('parent')==layer:
                root.remove(node)
        topics=p['topics']
        groups=defaultdict(list)
        for t in topics:
            groups[t['domain']].append(t['box'])
        for domain,boxes in groups.items():
            name,fill,stroke,ink=DOMAINS[domain]
            for j,(box,style) in enumerate(territories(boxes,fill,stroke)):
                vertex(root,layer,f'land-{p["map"]}-{domain}-{j}',box,
                       style+'pointerEvents=0;',domain=domain)
            top=min(boxes,key=lambda b:b['y'])
            vertex(root,layer,f'region-title-{p["map"]}-{domain}',
                   (top['x']+40,top['y']-12,top['width']-80,160),
                   f'text;align=center;verticalAlign=middle;fontSize=99;fontStyle=1;fontColor={ink};fontFamily=Helvetica;pointerEvents=0;',
                   name.upper())
        x=min(t['box']['x'] for t in topics)
        y=min(t['box']['y'] for t in topics)
        width=max(t['box']['x']+t['box']['width'] for t in topics)-x
        height=max(t['box']['y']+t['box']['height'] for t in topics)-y
        p['bounds']=dict(x=x-115,y=y-95,width=width+230,height=height+190)
        left_edge=x
        owner={}
        labels=[]
        for t in topics:
            addr=t['address']
            box=t['box']
            x,y,w,h=(box[k] for k in ['x','y','width','height'])
            t.pop('group',None)
            t.update(hit=[x,y,w,h],entry='spot-'+addr)
            for uid,c in cells.items():
                if c.get('parent')!=detail or not c.get('vertex'):
                    continue
                a,b,d,e=rect(uid)
                if x<=a+d/2<=x+w and y<=b+e/2<=y+h:
                    owner[uid]=t
            candidates=[uid for uid,v in owner.items() if v==t and not uid.startswith(('section-','link-'))]
            def distance(uid):
                a,b,d,e=rect(uid)
                return (a+d/2-x-w/2)**2+(b+e/2-y-h*.36)**2
            if addr in LANDMARKS:
                landmark,hint=LANDMARKS[addr]
            else:
                landmark,hint=min(candidates,key=distance),''
            assert owner.get(landmark)==t, (addr,landmark)
            a,b,d,e=rect(landmark)
            t.update(landmark=landmark,point=[a+d/2,b+e/2])
            target=PREFIX+json.dumps({'actions':[{'viewbox':{**box,'atlasLod':f'lod-{p["detail"]}','smooth':False}}]},separators=(',',':'))
            name,fill,stroke,ink=DOMAINS[t['domain']]
            vertex(root,layer,t['entry'],(x,y,w,h),
                   'rounded=1;arcSize=10;fillColor=#ffffff;fillOpacity=0;strokeColor=none;',link=target,topic=addr)
            size=min(124,round(2460/max(1,len(t['label']))))
            if addr=='execution.4/2':
                size=102
            labels.append((t,hint,target,size,ink))
        relations=defaultdict(list)
        for uid,c in cells.items():
            if c.get('parent')!=detail or not c.get('edge'):
                continue
            a,b=owner.get(c.get('source')),owner.get(c.get('target'))
            if a and b and a!=b:
                relations[a['address'],b['address']].append(uid)
        by_address={t['address']:t for t in topics}
        p['relations']=[]
        for (a,b),ids in relations.items():
            u,v=by_address[a],by_address[b]
            px,py=u['point']
            qx,qy=v['point']
            points=[]
            if u['col']==v['col']:
                lane_side=1 if py<qy else -1
                if (p['map']==1 and u['col']==0) or a=='execution.4/2':
                    lane_side=-1
                offset=75 if abs(u['row']-v['row'])>1 else 125
                if len(topics)>8 and a.startswith('network.') and b.startswith('network.'):
                    offset=205
                lane=u['box']['x']+(u['box']['width']-offset if lane_side>0 else offset)
                start_y=py
                if a=='network.3/2' or (a=='application.3/2' and py>qy):
                    start_y+=125 if py<qy else -155
                points=[(lane,start_y),(lane,qy)]
            elif u['row']!=v['row']:
                lane=left_edge+width/2
                points=[(lane,py),(lane,qy)]
            kind,label=RELATIONS.get(ids[0],('study','Как связаны эти темы?'))
            edge(root,layer,ids[0],'pin-'+a,'pin-'+b,points,kind)
            p['relations'].append(dict(source=a,target=b,ids=ids,kind=kind,label=label))
        for t,hint,target,size,ink in labels:
            addr=t['address']
            x,y,w,h=t['hit']
            px,py=t['point']
            vertex(root,layer,'pin-'+addr,(px-74,py-74,148,148),
                   f'ellipse;fillColor={ink};strokeColor=#ffffff;strokeWidth=21;',link=target,anchor=t['landmark'])
            shift=max(0,min(55,py-y-510))
            vertex(root,layer,'title-'+addr,(x+146,y+580+shift,w-292,190),
                   f'text;html=1;align=center;verticalAlign=middle;fontColor=#153344;fontSize={size};fontStyle=1;fontFamily=Helvetica;whiteSpace=wrap;',
                   t['label'],target)
            if hint:
                vertex(root,layer,'hint-'+addr,(x+147,y+764+shift,w-294,174),
                       f'text;html=1;align=center;verticalAlign=middle;fontColor={ink};fontSize=80;fontFamily=Helvetica;whiteSpace=wrap;',
                       hint,target)
        print(layer,len(groups),'domains,',len(topics),'topics,',len(relations),'relations')
    sheet=cells['atlas-sheet'].find('mxGeometry')
    for axis,length in [('x','width'),('y','height')]:
        lo=min(p['bounds'][axis] for p in pairs)
        hi=max(p['bounds'][axis]+p['bounds'][length] for p in pairs)
        sheet.set(axis,str(lo))
        sheet.set(length,str(hi-lo))
    # Store land below detail for the native editor as well as the viewer.
    order={k:i for i,k in enumerate(['base','layer-1','layer-2','layer-3','layer-4'])}
    def key(o):
        parent=inner(o).get('parent')
        if parent in (None,'0'):
            return -1
        while parent not in order:
            parent=cells[parent].get('parent')
        return order[parent]
    root[:]=sorted(root,key=key)
    assert len({o.get('id') for o in root})==len(root)
    output.with_suffix('.drawio').write_bytes(ET.tostring(xml.getroot(),encoding='utf-8',xml_declaration=True))
    output.with_suffix('.json').write_text(json.dumps(pairs,ensure_ascii=False,indent=2))


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    for name in ('atlas','base','growth'):
        build(Path('atlas-work/07')/name,OUT/name)
