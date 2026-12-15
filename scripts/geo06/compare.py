"""Build a local visual report from the measured export cameras and current registry."""
import html
import json
import math
from pathlib import Path

ROOT = Path('atlas-work/06')
MODES = {'before': 'Исходная карта', 'A': 'A · Центр слоя', 'B': 'B · Общий центр'}
DATA = {mode: json.loads((ROOT / f'{mode}.json').read_text()) for mode in MODES}
GEO = {mode: json.loads(Path(f'atlas-work/geo06-{key}/geography.json').read_text())
       for mode, key in [('before','a'), ('A','a'), ('B','b')]}
AXES = {d['id']: d['axisX'] for d in GEO['before']['domains']}
assert AXES == {d['id']: d['axisX'] for d in GEO['B']['domains']}
LEVELS = ['Система', 'Облако', 'Хост', 'Программа', 'Runtime и ОС', 'Оборудование']


def analyze(mode, level):
    shot = DATA[mode][f'L{level}']
    cx, cy = shot['center']
    frames = {}
    topics = []
    for topic in shot['topics']:
        _, domain, lod, number = topic['id'].split('-')
        address = f'{domain}.{lod}/{number}'
        col, row = GEO[mode]['compact']['slots'][address]
        x,y = topic['x'],topic['y']
        assert x == 104+col*2048 and y == 100+row*1200 and (topic['width'],topic['height']) == (1840,1040)
        frames.setdefault((x,y), []).append(address)
        dx,dy = x+920-cx,y+520-cy
        direction = ('↑' if dy < -1 else '↓' if dy > 1 else '') + ('←' if dx < -1 else '→' if dx > 1 else '')
        topics.append(dict(address=address,name=topic['name'],dx=round(dx),dy=round(dy),
                           distance=round(math.hypot(dx,dy)),direction=direction or '◎'))
    xs,ys = zip(*frames)
    xmin,xmax,ymin,ymax = min(xs),max(xs)+1840,min(ys),max(ys)+1040
    sx,sy,sw,sh = shot['sheet']
    assert not any(x<sx+sw and x+1840>sx and y<sy+sh and y+1040>sy for x,y in frames)
    assert all(abs(x-a)>=1840 or abs(y-b)>=1040 for x,y in frames for a,b in frames if (x,y)!=(a,b))
    delta = (cx-(xmin+xmax)/2,cy-(ymin+ymax)/2)
    distances = [math.hypot(x+920-cx,y+520-cy) for x,y in frames]
    mean = sum(distances)/len(frames)
    empty = 1-len(frames)*1840*1040/((xmax-xmin)*(ymax-ymin))
    counts = [sum(sign*(f[i]+offset-c)>1 for f in frames) for i,c,offset in [(0,cx,920),(1,cy,520)] for sign in [-1,1]]
    return dict(center=[round(cx),round(cy)], offset=round(math.hypot(*delta)), mean=round(mean), maximum=round(max(distances)),
                count=len(frames), empty=round(empty*100,1), directions=counts, topics=topics,
                screens={key:round(mean*shot['scale']/DATA[mode][key]['width'],2) for key in ('start','properties','rail','narrow','narrow-properties')}), frames


def sketch(mode,level,frames):
    shot = DATA[mode][f'L{level}']
    cx,cy = shot['center']
    x,y,w,h = shot['sheet']
    vw,vh = shot['width']/shot['scale'],shot['height']/shot['scale']
    lines = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#ffe6ab" stroke="#c08c29" stroke-width="28"/>']
    for (x,y),addresses in frames.items():
        lines.append(f'<rect x="{x}" y="{y}" width="1840" height="1040" rx="86" fill="#c8e6df" stroke="#5a978d" stroke-width="22"><title>{", ".join(addresses)}</title></rect>')
        for axis in sorted({AXES[a.split(".")[0]] for a in addresses}):
            lines.append(f'<path d="M{axis} {y}v1040" stroke="#458b82" stroke-width="22" stroke-dasharray="64 54"/>')
        caption = ' + '.join(a.split('.')[0] for a in addresses)
        if len(caption)>16:
            caption = f'{len(addresses)} адреса'
        lines.append(f'<text x="{x+920}" y="{y+600}" text-anchor="middle" font-size="210" fill="#153e41" stroke="#c8e6df" stroke-width="55" paint-order="stroke">{caption}</text>')
    lines.append(f'<rect x="{cx-vw/2}" y="{cy-vh/2}" width="{vw}" height="{vh}" rx="40" fill="none" stroke="#b73153" stroke-width="57"/>')
    lines.append(f'<circle cx="{cx}" cy="{cy}" r="98" fill="#b73153" stroke="white" stroke-width="25"/>')
    return ''.join(lines)


def gallery(mode, level):
    def shot(name,label):
        return f'<a href="{mode}-{name}.png">{label}</a>'
    return ' · '.join([shot(f'L{level}','Обзор'),shot(f'fit-{level}','Весь слой')] +
                      ([] if mode=='before' else [shot(f'canvas-{level}','Полотно')]))


svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 3190" style="font-family:Arial,sans-serif;background:#f6f8f6">',
       '<rect width="1500" height="3190" fill="#f6f8f6"/>',
       '<text x="35" y="51" font-weight="bold" font-size="34" fill="#143c43">Где начинается каждый уровень</text>',
       '<text x="36" y="88" font-size="19" fill="#416266">Бирюзовый — кадр, пунктир — ось X, жёлтый — atlas-sheet, красный — окно и его центр. Масштаб один для всех.</text>']
report = ['''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Сравнение географии · Engineering Atlas</title><style>
body{font:16px/1.5 system-ui;color:#173943;margin:3vw auto;max-width:1440px;padding:0 20px;background:#f5f8f7}
a{color:#076f6a;text-underline-offset:3px}h1,h2{letter-spacing:-.025em}h2{margin:0 0 14px}h3{margin:6px 0}
section{border-top:1px solid #b4c9c8;margin:24px 0;padding-top:22px}
.cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
article{background:white;border-radius:12px;padding:14px}article svg,img{width:100%;display:block}p{max-width:100ch}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{text-align:left;padding:5px;border-bottom:1px solid #dde8e6}
small{color:#45656b}summary{cursor:pointer;margin:12px 0;color:#076f6a}
@media(max-width:840px){.cols{grid-template-columns:1fr}section{overflow:auto}}
</style><h1>Где начинается каждый уровень</h1>
<p>Откройте <a href="A.html">A · центр слоя</a> или <a href="B.html">B · общий центр</a>. Выберите заполненную точку, затем тему.
«На полотно» открывает вид под картой доменов. «Схема уровня» показывает оригинальную схему draw.io.</p>
<p><a href="geography.svg">Все шесть уровней на одном листе</a>　<a href="metrics.json">Замеры</a>　
<a href="before.html">Исходная география</a></p>
<p>Бирюзовые прямоугольники — уникальные кадры, пунктир — оси X из реестра, жёлтый — atlas-sheet. Красная рамка показывает фактическое окно при 1920 × 1080 с панелью 248 px. Масштаб одинаков. На L0 в кадре заказа четыре адреса.</p>
<p>Смещение измерено до центра прямоугольника, охватывающего все кадры. Среднее и максимум — прямые расстояния до центров разных кадров в единицах карты. Пустота — доля площади этого прямоугольника вне кадров. Направления по горизонтали и вертикали считаются отдельно.</p>''']
metrics = {}
for i,(mode,name) in enumerate(MODES.items()):
    svg.append(f'<text x="{38+i*490}" y="140" font-size="23" fill="#153e41" font-weight="bold">{name}</text>')
for level,title in enumerate(LEVELS):
    metrics[level]={}
    top=175+level*500
    svg.append(f'<text x="38" y="{top}" font-size="21" font-weight="bold" fill="#153e41">L{level} · {title}</text>')
    report.append(f'<section><h2>L{level}　{title}</h2><div class="cols">')
    for i,(mode,name) in enumerate(MODES.items()):
        m,frames=analyze(mode,level)
        metrics[level][mode]=m
        picture=sketch(mode,level,frames)
        svg.append(f'<g transform="translate({42+i*490},{top+90}) scale(.05)">{picture}</g>')
        svg.append(f'<text x="{38+i*490}" y="{top+477}" font-size="17" fill="#395560">Смещение {m["offset"]}　Средний путь {m["mean"]}　Пустота {m["empty"]}%</text>')
        report.append(f'''<article><h3>{name}</h3><svg viewBox="-230 -1550 8720 8970">{picture}</svg>
        <b>Центр {tuple(m["center"])}</b> · {m["count"]} кадров<br>Смещение {m["offset"]} · Пустота {m["empty"]}%<br>
        Среднее {m["mean"]} · Макс. {m["maximum"]}<br>
        {"　".join(f'{arrow} {count}' for arrow,count in zip('←→↑↓', m['directions']))}<p>{gallery(mode,level)}</p>
        <a href="{mode}-L{level}.png"><img loading="lazy" src="{mode}-L{level}.png" alt="Обзор L{level}"></a></article>''')
    report.append('</div><details><summary>Адреса, направление и расстояние до темы</summary><table><tr><th>Адрес</th><th>Тема</th><th>До</th><th>A</th><th>B</th></tr>')
    for t in metrics[level]['before']['topics']:
        row = [next(v for v in metrics[level][mode]['topics'] if v['address']==t['address']) for mode in MODES]
        report.append(f'<tr><td>{t["address"]}</td><td>{html.escape(t["name"])}</td>'+''.join(f'<td>{v["direction"]} {v["distance"]}</td>' for v in row)+'</tr>')
    report.append('</table></details></section>')
report.append('<h2>Маршрут и окно</h2><div class="cols">')
for mode,name in MODES.items():
    report.append(f'<article><h3>{name}</h3>')
    for key,label in [('start','Старт'),('http','Потоки HTTP'),('neighbor','Сосед справа'),('socket','Сокет'),('return','Возврат к парсеру'),('properties','Properties'),('rail','Узкая панель'),('recall','Самопроверка'),('recall-back','К схеме'),('narrow','610 px'),('narrow-properties','610 px + Properties')]:
        w = DATA[mode].get(key,{}).get('width')
        report.append(f'<a href="{mode}-{key}.png">{label}</a>　{str(w)+" px" if w else ""}<br>')
    report.append('</article>')
report.append('</div></html>')
(ROOT/'metrics.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2))
(ROOT/'geography.svg').write_text('\n'.join(svg)+'</svg>')
(ROOT/'index.html').write_text('\n'.join(report))
for mode in MODES:
    counts = [metrics[n][mode] for n in metrics]
    print(mode, sum(m['count'] for m in counts),round(sum(m['mean']*m['count'] for m in counts)/sum(m['count'] for m in counts)),
          [(m['offset'],m['mean'],m['maximum'],m['empty']) for m in counts])
