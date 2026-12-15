"""Build native draw.io stencil contours around groups of world rectangles."""

from __future__ import annotations

import base64
import zlib
from collections import defaultdict
from math import hypot
from xml.etree import ElementTree as ET


X_PAD = 85
Y_PAD = 65
CORNER = 210


def _components(boxes):
    """Return groups whose padded rectangles touch or overlap."""
    rects = []
    frames = []
    for box in boxes:
        x, y, w, h = (float(box[k]) for k in ('x', 'y', 'width', 'height'))
        if w <= 0 or h <= 0:
            raise ValueError('box width and height must be positive')
        frames.append((x,y,x+w,y+h))
        rects.append((x-X_PAD, y-Y_PAD, x+w+X_PAD, y+h+Y_PAD))
    # Bridge the narrow gaps between directly aligned neighboring frames. The
    # bridges run along the shared edge and stay inside the advertised margins.
    for i,a in enumerate(frames):
        for b in frames[i+1:]:
            y_overlap=min(a[3],b[3])-max(a[1],b[1])
            x_overlap=min(a[2],b[2])-max(a[0],b[0])
            if 2*X_PAD < b[0]-a[2] <= 208 and y_overlap >= min(a[3]-a[1],b[3]-b[1])*.7:
                cy=(max(a[1],b[1])+min(a[3],b[3]))/2
                half=y_overlap*.42
                rects.append((a[2]+X_PAD,cy-half,b[0]-X_PAD,cy+half))
            elif 2*X_PAD < a[0]-b[2] <= 208 and y_overlap >= min(a[3]-a[1],b[3]-b[1])*.7:
                cy=(max(a[1],b[1])+min(a[3],b[3]))/2
                half=y_overlap*.42
                rects.append((b[2]+X_PAD,cy-half,a[0]-X_PAD,cy+half))
            if 2*Y_PAD < b[1]-a[3] <= 160 and x_overlap >= min(a[2]-a[0],b[2]-b[0])*.7:
                cx=(max(a[0],b[0])+min(a[2],b[2]))/2
                half=x_overlap*.42
                rects.append((cx-half,a[3]+Y_PAD,cx+half,b[1]-Y_PAD))
            elif 2*Y_PAD < a[1]-b[3] <= 160 and x_overlap >= min(a[2]-a[0],b[2]-b[0])*.7:
                cx=(max(a[0],b[0])+min(a[2],b[2]))/2
                half=x_overlap*.42
                rects.append((cx-half,b[3]+Y_PAD,cx+half,a[1]-Y_PAD))
    remaining = set(range(len(rects)))
    groups = []
    while remaining:
        seed = remaining.pop()
        group, queue = {seed}, [seed]
        while queue:
            i = queue.pop()
            a = rects[i]
            linked = [j for j in remaining if not (
                rects[j][0] > a[2] or rects[j][2] < a[0] or
                rects[j][1] > a[3] or rects[j][3] < a[1])]
            for j in linked:
                remaining.remove(j)
                group.add(j)
                queue.append(j)
        groups.append([rects[i] for i in group])
    return groups


def _loops(rects):
    """Trace the exact orthogonal union boundary using coordinate compression."""
    xs = sorted({v for r in rects for v in (r[0], r[2])})
    ys = sorted({v for r in rects for v in (r[1], r[3])})
    xi, yi = {v:i for i,v in enumerate(xs)}, {v:i for i,v in enumerate(ys)}
    occupied = set()
    for x0,y0,x1,y1 in rects:
        for x in range(xi[x0], xi[x1]):
            for y in range(yi[y0], yi[y1]):
                occupied.add((x,y))
    edges = set()
    for x,y in occupied:
        # Clockwise-oriented exposed edges, represented as integer grid points.
        if (x,y-1) not in occupied: edges.add(((x,y),(x+1,y)))
        if (x+1,y) not in occupied: edges.add(((x+1,y),(x+1,y+1)))
        if (x,y+1) not in occupied: edges.add(((x+1,y+1),(x,y+1)))
        if (x-1,y) not in occupied: edges.add(((x,y+1),(x,y)))
    outgoing = defaultdict(list)
    for a,b in edges: outgoing[a].append(b)
    loops=[]
    while edges:
        first=next(iter(edges)); start, point=first
        loop=[start]
        edge=first
        while edge in edges:
            edges.remove(edge)
            _, point=edge
            if point==start: break
            loop.append(point)
            candidates=[(point,n) for n in outgoing[point] if (point,n) in edges]
            if not candidates: break
            # At diagonal contacts, prefer the strongest right turn to keep borders separate.
            prev=edge[1][0]-edge[0][0], edge[1][1]-edge[0][1]
            def turn(candidate):
                v=(candidate[1][0]-point[0],candidate[1][1]-point[1])
                return ((prev[0]*v[1]-prev[1]*v[0], prev[0]*v[0]+prev[1]*v[1]))
            edge=max(candidates,key=turn)
        if len(loop)>=4:
            loops.append([(xs[x],ys[y]) for x,y in loop])
    return loops


def _simplify(points):
    result=[]
    for i,p in enumerate(points):
        prev,nxt=points[i-1],points[(i+1)%len(points)]
        if (p[0]-prev[0])*(nxt[1]-p[1]) != (p[1]-prev[1])*(nxt[0]-p[0]):
            result.append(p)
    return result


def _stencil(loops, bounds):
    x0,y0,x1,y1=bounds
    w,h=x1-x0,y1-y0
    root=ET.Element('shape',name='territory',w='100',h='100',aspect='variable',strokewidth='inherit')
    fg=ET.SubElement(root,'foreground')

    def toward(a,b):
        dx,dy=b[0]-a[0],b[1]-a[1]
        t=min(.46,CORNER/hypot(dx,dy))
        return a[0]+t*dx,a[1]+t*dy

    def coord(pt, suffix=''):
        return {'x'+suffix:f'{100*(pt[0]-x0)/w:.5f}', 'y'+suffix:f'{100*(pt[1]-y0)/h:.5f}'}

    path=ET.SubElement(fg,'path')
    for raw in loops:
        pts=_simplify(raw)
        for i,pt in enumerate(pts):
            start=toward(pt,pts[i-1])
            end=toward(pt,pts[(i+1)%len(pts)])
            ET.SubElement(path,'move' if i==0 else 'line',coord(start))
            ET.SubElement(path,'quad',{**coord(pt,'1'),**coord(end,'2')})
        ET.SubElement(path,'close')
    ET.SubElement(fg,'fillstroke')
    raw=ET.tostring(root,encoding='unicode')
    comp=zlib.compressobj(wbits=-15)
    packed=base64.b64encode(comp.compress(raw.encode())+comp.flush()).decode()
    return f'stencil({packed})'


def territories(boxes, fill, stroke):
    """Return ``((x, y, width, height), style)`` native stencil vertices.

    Each input is a world-coordinate frame rectangle. Nearby frames are joined
    when their padded regions touch; every frame receives at most 85 units of
    horizontal and 65 units of vertical clearance.
    """
    if not boxes:
        return []
    result=[]
    for rects in _components(boxes):
        loops=_loops(rects)
        if not loops:
            continue
        x0=min(r[0] for r in rects); y0=min(r[1] for r in rects)
        x1=max(r[2] for r in rects); y1=max(r[3] for r in rects)
        shape=_stencil(loops,(x0,y0,x1,y1))
        style=(f'shape={shape};fillColor={fill};strokeColor={stroke};strokeWidth=9;'
               'rounded=0;html=1;whiteSpace=wrap;')
        result.append(((x0,y0,x1-x0,y1-y0),style))
    return result
