"""Draw geographic layer backgrounds. Entry labels and actions are native draw.io cells."""
from html import escape

INK = '#153d46'
LEFT = ('M-40,110 H405 Q449,183 525,202 T586,309 Q570,359 603,410 '
        'T574,537 Q532,601 585,670 T541,796 Q488,819 510,884 T398,1015 H-40 Z')
RIGHT = ('M1880,100 H1480 Q1442,160 1353,205 T1269,326 Q1291,394 1252,466 '
         'T1282,599 Q1321,648 1260,725 T1318,855 Q1380,885 1350,920 T1415,1010 H1880 Z')


def overview(recipe,topics):
    program = len(recipe['domains'])==2
    svg = ['''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1840 1040" width="1840" height="1040"
    font-family="Helvetica,Arial,sans-serif" fill="#153d46">
    <defs>
      <pattern id="sea" width="28" height="28" patternUnits="userSpaceOnUse">
        <circle cx="14" cy="14" r="1.25" fill="#a1c4c7" opacity=".5"/>
      </pattern>
      <clipPath id="coast"><rect x="8" y="136" width="1824" height="828" rx="32"/></clipPath>
      <marker id="arrow" markerWidth="11" markerHeight="9" refX="9" refY="4" orient="auto"><path d="M0 0L9 4L0 8" fill="none" stroke="#336b73" stroke-width="1.5"/></marker>
    </defs>
    <rect x="8" y="136" width="1824" height="828" rx="32" fill="#e7f2f3"/>
    <g clip-path="url(#coast)"><rect width="1840" height="1000" fill="url(#sea)"/>''']
    entries=[]
    def text(x,y,message,size,weight=500,color=INK,anchor='start',space=0):
        svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{color}" letter-spacing="{space}">{escape(message)}</text>')
    def line(path,stroke='#497785',width=3,extra=''):
        svg.append(f'<path d="{path}" fill="none" stroke="{stroke}" stroke-width="{width}" stroke-linecap="round" {extra}/>')
    def region(path,fill,stroke):
        for w,op in [(42,.14),(25,.22),(11,.32)]:
            line(path,stroke,w,f'opacity="{op}"')
        svg.append(f'<path d="{path}" fill="{fill}" stroke="#ffffff" stroke-width="5"/>')
    region(LEFT,'#b5ddd7','#68afaa')
    region(RIGHT,'#c8d1ef' if program else '#f4d9a5','#909fcf' if program else '#d4ae67')
    if not program:
        region('M-28,730 Q48,765 165,741 T397,760 Q527,790 564,887 T680,1010 H-28Z','#dccfeb','#b1a2ca')
    svg.append('</g>')
    text(10,42,'ИНЖЕНЕРНЫЙ АТЛАС     /     '+recipe['title'].upper(),20,700,'#507579',space=2)
    text(10,103,recipe['question'],48,700)
    text(1820,101,f'{len(topics)} тем' + ('ы' if len(topics)<5 else '') + '   ·   '+('2 домена' if program else '3 домена'),23,500,'#43666b','end')
    # Cartographic contours, clipped to the sheet.
    svg.append('<g clip-path="url(#coast)" opacity=".3">')
    for offset in (0,28,56,84):
        line(f'M{-150+offset},120 Q{220+offset},177 {119+offset},273 T{-83+offset},480','#87beb6',2)
        line(f'M{1705+offset},105 Q{1560+offset},217 {1680+offset},289 T{1860+offset},462','#869bae',2)
        line(f'M{1730+offset},1014 Q{1530+offset},906 {1660+offset},834 T{1870+offset},733','#8799aa',2)
    svg.append('</g>')
    if program:
        positions=[(275,264,403,802,'#116f68'),(1540,264,394,803,'#495a97')]
    else:
        positions=[(275,225,339,659,'#116f68'),(275,824,910,910,'#674d83'),(1540,235,365,846,'#805317')]
    for (domain,(title,subtitle)),(x,y,y0,y1,tint) in zip(recipe['domains'].items(),positions,strict=True):
        cells=[t for t in topics.values() if t['domain']==domain]
        if any(t['col'] != int(x>920) for t in cells):
            raise ValueError(f'{domain}: ось отличается от колонки в реестре')
        capacity=1+int((y1-y0)/76)
        if not cells:
            raise ValueError(f'В области {domain} нет входов')
        if len(cells)>capacity:
            count=len(cells)-capacity+1
            group={'address':'group:'+domain, 'label':f'Выбрать тему ({count}) ↗'}
            cells=cells[:capacity-1]+[group]
        text(x,y,title,38 if domain!='runtime' else 33,700,INK,'middle')
        text(x,y+36,subtitle,22,500,'#35555b','middle')
        left=x-193
        if len(cells)>1:
            line(f'M{left},{y0}V{y1}',tint,2,'opacity=".55" stroke-dasharray="4 9"')
        for j,t in enumerate(cells):
            cy=round(y0+(y1-y0)*j/max(1,len(cells)-1))
            addr=t['address']
            svg.append(f'<circle cx="{left}" cy="{cy}" r="16" fill="white" stroke="{tint}" stroke-width="3"/><circle cx="{left}" cy="{cy}" r="8" fill="{tint}"/>')
            entries.append(('topic-'+addr,addr,[left-23,cy-34,465,68],t['label'],25 if len(t['label'])<26 else 21,INK))
    steps,links=recipe['steps'],recipe['arrows']
    if len(steps)!=4 or len(links)!=3:
        raise ValueError('Центральная схема в пилоте рассчитана на четыре шага')
    text(920,207,recipe['route'].upper(),19,700,'#436971','middle',3)
    for i,(addr,label,sub) in enumerate(steps):
        cy=295+171*i
        if i<3:
            line(f'M920,{cy+51}v67','#336b73',2.5,'marker-end="url(#arrow)"')
            text(941,cy+92,links[i],19,500,'#38656c')
        svg.append(f'<rect x="705" y="{cy-51}" width="430" height="102" rx="22" fill="#fcfdf9" stroke="#7aa4a6" stroke-width="2.5"/>')
        entries.append((f'step-{i}',addr,[705,cy-51,430,102],label,29,INK))
        text(920,cy+27,sub,21,500,'#43646a','middle')
    text(920,922,'Приблизьте точку или нажмите на тему',22,500,'#3b656a','middle')
    text(12,1015,'●   Вход в схему',22,600,'#38656c')
    text(284,1015,'┄   Темы одного домена',22,500,'#38656c')
    text(650,1015,'→   Порядок действий',22,500,'#38656c')
    text(1824,1015,'01   /   04' if program else '03   /   04',23,600,'#38656c','end',2)
    svg.append('</svg>')
    return ''.join(svg),entries
