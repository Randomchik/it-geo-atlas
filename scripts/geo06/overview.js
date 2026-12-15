// Loaded only in the two local comparison exports.
function geographyOverview(ui, variant, maps, responsibilities) {
    const graph = ui.editor.graph;
    const canvas = graph.container;
    const model = graph.getModel();
    const style = document.createElement('style');
    style.textContent = `
        #geo06 {position:fixed; z-index:3; color:#143b44; background:#fafbf8; overflow:auto;
            font:15px/1.4 system-ui,sans-serif; container-type:inline-size; overscroll-behavior:contain}
        #geo06 * {box-sizing:border-box}
        #geo06 .body {padding:18px 24px 74px; margin:auto; max-width:1850px}
        #geo06 .top,#geo06 .key,#geo06 .links {display:flex;align-items:center;gap:8px;flex-wrap:wrap}
        #geo06 .top {justify-content:space-between; padding:0 5px}
        #geo06 .key {color:#48666b; font-weight:500; font-size:14px}
        #geo06 button {background:white;color:#164957; border:1px solid #bed1d3; border-radius:9px;
            padding:8px 13px; font:600 14px/1.4 system-ui; cursor:pointer;text-align:left}
        #geo06 button:hover,#geo06 button:focus-visible {background:#d6eee8}
        #geo06 .chart {overflow:auto}
        #geo06 svg {display:block; width:100%; min-width:1000px; height:auto; max-height:67vh; margin:0 auto}
        #geo06 g[role=button] {cursor:pointer}
        #geo06 g[role=button] circle:first-of-type {stroke-width:4;stroke:#096559;fill:white}
        #geo06 g[role=button] circle:last-of-type {fill:#006956;r:10px}
        #geo06 g[role=button]:is(:hover,:focus-visible,[aria-pressed=true]) circle:first-of-type {stroke:#f29123; r:20px}
        #geo06 g[aria-disabled] {opacity:.57}
        #geo06 .choices {padding:12px 16px;border-radius:12px;background:#eaf1f0;min-height:90px}
        #geo06 .links {margin-top:9px}
        #geo06 .route {display:flex;gap:10px;align-items:center;justify-content:center;
            flex-wrap:wrap;margin-top:12px;font-size:14px}
        #geo06 .route strong {padding:7px 10px;background:#e0ece8;border-radius:6px}
        #geo06 .route span {text-align:center;font-size:13px}
        #geo06 .question,#geo06 .compact {display:none}
        body:has(#geo06:not([hidden])) :is(#atlas-controls,[aria-label="Auto LOD"]) {visibility:hidden}
        @container (max-width:1050px) {
            #geo06 .body {padding:12px 10px 78px}
            #geo06 .question {display:block;margin:12px 0;font-size:18px;font-weight:bold}
            #geo06 .chart svg {max-height:none;min-width:0}
            #geo06 .compact {display:flex;flex-wrap:wrap;gap:6px;margin:9px 0}
            #geo06 .key {font-size:13px}
            #geo06 button {font-size:13px;padding:6px 9px}
        }
        body:has(#geo06:not([hidden])) [data-atlas-topic][aria-current=true] {background:transparent}
        body:has(#geo06:not([hidden])) [data-atlas-topic] .atlas-side-topic-mark {background:none;border-color:#8493a3}
        body:has(#geo06:not([hidden])) .atlas-side-buttons {visibility:hidden}
    `;
    document.head.append(style);
    const panel = document.createElement('section');
    panel.id = 'geo06';
    panel.hidden = true;
    panel.setAttribute('aria-label','Карта доменов');
    document.body.append(panel);
    function position() {
        const {left,top} = canvas.getBoundingClientRect();
        Object.assign(panel.style, {left:left+'px',top:top+'px',width:canvas.clientWidth+'px',height:canvas.clientHeight+'px'});
    }
    new ResizeObserver(position).observe(canvas);
    const hide = () => { panel.hidden = true; };
    const action = (name, run) => {
        const node = document.createElement('button');
        node.type = 'button';
        node.textContent = name;
        node.onclick = run;
        return node;
    };
    function show() {
        const n = document.querySelector('[data-atlas-sidebar] [data-atlas-lod][aria-current=true]')?.dataset.atlasLod;
        const sheet = model.getCell('atlas-sheet')?.geometry;
        if (!sheet || !n) return hide();
        const topics = [...document.querySelectorAll('[data-atlas-sidebar] [data-atlas-topic]')].map(node => {
            const id = node.dataset.atlasTopic;
            const link = graph.getLinkForCell(model.getCell(id));
            return {domain:id.split('-')[1], node, box:JSON.parse(link.slice('data:action/json,'.length)).actions[0].viewbox};
        });
        const mid = axis => {
            const coords = topics.map(t => t.box[axis]);
            return (Math.min(...coords) + Math.max(...coords)) / 2;
        };
        const frame = variant === 'A' ? new mxRectangle(mid('x'),mid('y'),sheet.width,sheet.height) : sheet;
        graph.fitWindow(frame,60);
        position();
        panel.innerHTML = `<div class="body"><div class="top"><div class="key">
            <b>${variant === 'A' ? 'A　 Центр слоя' : 'B　 Общий центр'}</b>　● Есть темы　○ Пока нет тем　─ Соседство доменов</div>
            <div class="links"></div></div><div class="question"></div><div class="chart"></div>
            <div class="compact"></div><div class="choices" aria-live="polite"></div></div>`;
        panel.querySelector('.top .links').append(
            action('Схема уровня', () => { hide(); graph.fitWindow(sheet,60); }),
            action('На полотно', hide));
        const chart = panel.querySelector('.chart');
        chart.innerHTML = maps[n];
        const svg = chart.querySelector('svg');
        const headings = [...svg.querySelectorAll(':scope > text')];
        panel.querySelector('.question').textContent = headings[2].textContent;
        const groups = [...svg.querySelectorAll('g[id]')].filter(g => g.querySelector('text.domain'));
        const count = new Set(topics.map(t => t.domain)).size;
        headings[3].textContent = 'С темами ' + count + ' из ' + groups.length;
        for (const item of headings.slice(4)) item.remove();
        svg.setAttribute('viewBox','0 0 1920 938');
        const choices = panel.querySelector('.choices');
        choices.textContent = 'Выберите точку с заливкой, чтобы увидеть темы и направление от центра.';
        for (const group of groups) {
            const domain = group.id;
            const entries = topics.filter(t => t.domain === domain);
            const title = group.querySelector('title');
            if (!entries.length) {
                group.setAttribute('aria-disabled','true');
                group.querySelector('circle:last-of-type').remove();
                title.textContent += ' · Тем пока нет';
                continue;
            }
            title.textContent = responsibilities[domain];
            group.setAttribute('role','button');
            group.setAttribute('tabindex','0');
            group.setAttribute('aria-label',group.querySelector('.domain').textContent);
            group.onclick = () => {
                for (const other of groups) other.removeAttribute('aria-pressed');
                group.setAttribute('aria-pressed','true');
                choices.textContent = responsibilities[domain];
                const links = document.createElement('div');
                links.className = 'links';
                for (const {node,box} of entries) {
                    const dx = box.x - frame.x, dy = box.y - frame.y;
                    const arrow = !dx && !dy ? '◎' : '→↘↓↙←↖↑↗'[(Math.round(Math.atan2(dy,dx)*4/Math.PI)+8)%8];
                    links.append(action(arrow + '　' + node.textContent, () => node.click()));
                }
                choices.append(links);
                if (choices.getBoundingClientRect().bottom > panel.getBoundingClientRect().bottom - 75) {
                    panel.scrollTop = panel.scrollHeight;
                }
            };
            panel.querySelector('.compact').append(action(group.getAttribute('aria-label'), () => group.onclick()));
            group.onkeydown = e => {
                if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); group.onclick(); }
            };
        }
        if (n === '0') {
            const route = document.createElement('div');
            route.className = 'route';
            route.innerHTML = '<strong>Браузер</strong><span>HTTPS · GET /orders/42 →<br>← 200 + JSON</span>' +
                '<strong>LB · TLS</strong><span>HTTP · запрос →<br>← HTTP · ответ</span><strong>API · A или B</strong>' +
                '<span>MISS · SELECT →<br>← заказ 42</span><strong>БД заказов</strong>';
            panel.querySelector('.body').append(route);
        }
        panel.hidden = false;
        panel.scrollTop = 0;
    }
    const fit = ui.lightboxFit;
    ui.lightboxFit = function (...args) {
        fit.apply(this,args);
        show();
    };
    const run = graph.executeCustomActions;
    graph.executeCustomActions = function (actions,done,cell) {
        hide();
        const box = actions[0]?.viewbox;
        const sheet = model.getCell('atlas-sheet')?.geometry;
        if (sheet && box && ['x','y','width','height'].every(k => box[k] === sheet[k])) {
            const active = document.querySelector('[data-atlas-lod][aria-current=true]')?.dataset.atlasLod;
            if (box.atlasLod === 'current' || box.atlasLod === 'lod-' + active) {
                show();
                done?.();
                return;
            }
            return run.call(this,actions,() => {requestAnimationFrame(show); done?.();},cell);
        }
        return run.apply(this,arguments);
    };
    ui.editor.addListener('pageSelected',hide);
    document.addEventListener('keydown', e => { if (e.key === 'Escape') hide(); });
    document.addEventListener('click', e => {
        if (e.target.closest('#atlas-controls button,[aria-label="Auto LOD"]')) hide();
    },true);
}
