Draw.loadPlugin(function (ui) {
    'use strict';

    const styleId = 'atlas-sidebar-style';
    const actions = { overview: 'Обзор', fit: 'Весь слой', recall: 'Самопроверка' };
    let root;
    let graph;
    let state = { levels: [], active: null, topics: [] };
    let callbacks = {};
    let collapsed = false;
    let timer;
    let observers = [];
    let originalMargins;
    let buttons = {};

    function addStyle() {
        if (document.getElementById(styleId)) return;
        const style = document.createElement('style');
        style.id = styleId;
        style.textContent = `
            [data-atlas-sidebar][hidden] { display: none !important; }
            [data-atlas-sidebar] { position: fixed; z-index: 10002; inset: 0 auto 0 0; width: 248px;
                box-sizing: border-box; display: flex; flex-direction: column; overflow: hidden;
                color: #e8edf4; background: #202833; border-right: 1px solid #394553;
                font: 13px/1.35 system-ui, sans-serif; transition: width 160ms ease; }
            [data-atlas-sidebar] * { box-sizing: border-box; }
            [data-atlas-sidebar][data-collapsed="true"] { width: 54px; }
            [data-atlas-sidebar] button { color: inherit; font: inherit; cursor: pointer; }
            [data-atlas-sidebar] button:focus-visible { outline: 2px solid #7ec8ff; outline-offset: -2px; }
            [data-atlas-sidebar] .atlas-side-head { min-height: 48px; display: flex; align-items: center;
                justify-content: space-between; padding: 0 10px 0 14px; border-bottom: 1px solid #394553; }
            [data-atlas-sidebar] .atlas-side-brand { font-weight: 650; white-space: nowrap; }
            [data-atlas-sidebar] .atlas-side-icon { width: 34px; height: 34px; border: 0; border-radius: 5px;
                background: transparent; font-size: 20px; }
            [data-atlas-sidebar] .atlas-side-scroll { overflow: auto; overscroll-behavior: contain; flex: 1; }
            [data-atlas-sidebar] .atlas-side-section { padding: 12px 8px 6px; }
            [data-atlas-sidebar] .atlas-side-section h2 { margin: 0 6px 7px; color: #aeb9c5; font-size: 11px;
                font-weight: 650; letter-spacing: .04em; text-transform: uppercase; }
            [data-atlas-sidebar] .atlas-side-section-top { display: flex; align-items: center; justify-content: space-between; }
            [data-atlas-sidebar] .atlas-side-buttons { display: flex; gap: 2px; }
            [data-atlas-sidebar] .atlas-side-buttons button { border: 0; border-radius: 4px; background: transparent;
                min-width: 30px; min-height: 30px; }
            [data-atlas-sidebar] .atlas-side-buttons button:disabled { opacity: .35; cursor: default; }
            [data-atlas-sidebar] .atlas-side-item { width: 100%; min-height: 36px; padding: 6px 8px; display: flex;
                gap: 10px; align-items: center; text-align: left; border: 0; border-radius: 5px; background: transparent; }
            [data-atlas-sidebar] .atlas-side-item:hover, [data-atlas-sidebar] .atlas-side-buttons button:hover:not(:disabled),
            [data-atlas-sidebar] .atlas-side-icon:hover { background: #303c49; }
            [data-atlas-sidebar] .atlas-side-item[aria-current="true"] { color: white; background: #354b60; }
            [data-atlas-sidebar] [aria-current="true"] .atlas-side-level { background: #0f746d; color: white; }
            [data-atlas-sidebar] [aria-current="true"] .atlas-side-topic-mark { background: #7cdac7; border-color: #7cdac7; }
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-section:last-child { display: none; }
            [data-atlas-sidebar] .atlas-side-level { flex: none; width: 28px; height: 24px; display: grid; place-items: center;
                border-radius: 4px; background: #303c49; font-weight: 700; }
            [data-atlas-sidebar] .atlas-side-topic-mark { width: 8px; height: 8px; margin: 0 10px; flex: none;
                border: 1px solid #8493a3; border-radius: 50%; }
            [data-atlas-sidebar] .atlas-side-footer { padding: 8px; border-top: 1px solid #394553; }
            [data-atlas-sidebar] .atlas-side-action { width: 100%; min-height: 36px; padding: 6px 9px; text-align: left;
                border: 0; border-radius: 5px; background: transparent; }
            [data-atlas-sidebar] .atlas-side-action:hover { background: #303c49; }
            [data-atlas-legend][hidden] { display: none !important; }
            [data-atlas-legend] { position: fixed; z-index: 10003; top: 10px; left: 262px; right: 12px;
                max-height: min(48vh, 390px); overflow: auto; padding: 12px 16px 14px; border: 1px solid #c8d3df;
                border-radius: 10px; color: #17283b; background: Canvas; box-shadow: 0 8px 28px #15283d38;
                font: 13px/1.35 system-ui,sans-serif; pointer-events:auto; }
            [data-atlas-legend] header { position:sticky; top:0; background:Canvas; display:flex; align-items:center; justify-content:space-between; margin-bottom:8px; }
            [data-atlas-legend] h2 { margin:0; font-size:16px; }
            [data-atlas-legend] button { color:inherit; background:transparent; border:0; border-radius:4px; font:inherit; cursor:pointer; pointer-events:auto; }
            [data-atlas-legend] button:focus-visible { outline:2px solid #2582bd; }
            [data-atlas-legend] .atlas-legend-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:5px 16px; }
            [data-atlas-legend] .atlas-legend-item { min-width:0; display:flex; align-items:center; gap:8px; }
            [data-atlas-legend] .atlas-legend-sample { width:46px; height:30px; flex:none; display:grid; place-items:center; }
            [data-atlas-legend] .atlas-legend-sample svg { width:44px; height:28px; overflow:visible; }
            [data-atlas-legend] .atlas-legend-line svg { width:46px; height:16px; }
            [data-atlas-legend] .atlas-legend-item { min-height:30px; }
            @media(max-width:850px) { [data-atlas-legend] { left:66px; right:8px; max-height:55vh; } [data-atlas-legend] .atlas-legend-grid { grid-template-columns:repeat(2,minmax(0,1fr)); } }
            @media(max-width:520px) { [data-atlas-legend] { left:62px; top:6px; right:6px; padding:10px; } [data-atlas-legend] .atlas-legend-grid { grid-template-columns:1fr; } }
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-brand,
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-section h2,
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-copy,
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-topic-mark,
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-buttons,
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-action-label { display: none; }
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-head { justify-content: center; padding: 0; }
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-section { padding: 9px 7px 2px; }
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-item { justify-content: center; padding: 5px 2px; }
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-level { width: 34px; height: 30px; }
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-action { text-align: center; padding: 6px 0; }
            [data-atlas-sidebar][data-collapsed="true"] .atlas-side-action-icon { display: inline; }
            [data-atlas-sidebar][data-collapsed="true"] [data-atlas-action="legend"] .atlas-side-action-icon { display: inline; }
            .atlas-side-action-icon { display: none; }
            @media (prefers-reduced-motion: reduce) { [data-atlas-sidebar] { transition: none; } }
        `;
        document.head.appendChild(style);
    }

    function makeButton(label, attrs = {}, className) {
        const node = document.createElement('button');
        node.type = 'button';
        node.setAttribute('aria-label', label);
        if (className) node.className = className;
        Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
        return node;
    }

    function setCollapsed(value) {
        collapsed = value;
        root.dataset.collapsed = String(value);
        const button = root.querySelector('[data-atlas-action="collapse"]');
        button.setAttribute('aria-expanded', String(!value));
        button.setAttribute('aria-label', value ? 'Развернуть панель' : 'Свернуть панель');
        button.textContent = value ? '»' : '«';
    }

    function layoutCanvas() {
        if (!graph?.container || !root) return;
        const canvas = graph.container;
        const width = canvas.clientWidth;
        const properties = document.querySelector('.atlas-details-panel:not([hidden])');
        if (properties && !collapsed && window.innerWidth < 900) {
            setCollapsed(true);
        }
        const left = collapsed ? 54 : 248;
        const right = properties ? properties.getBoundingClientRect().width : 0;
        canvas.style.marginInlineStart = left + 'px';
        canvas.style.marginInlineEnd = right + 'px';
        if (width !== canvas.clientWidth && originalMargins) callbacks.onResize(width);
        updateSelection();
    }

    function selectedFrame() {
        if (!graph?.container || !state.active) return null;
        const canvas = graph.container;
        const view = graph.getView();
        const x = (canvas.scrollLeft + canvas.clientWidth / 2) / view.scale - view.translate.x;
        const y = (canvas.scrollTop + canvas.clientHeight / 2) / view.scale - view.translate.y;
        const matches = state.topics.filter(topic => topic.viewbox?.atlasLod === state.active &&
            Math.max(topic.viewbox.width * view.scale / canvas.clientWidth,
                topic.viewbox.height * view.scale / canvas.clientHeight) > 0.35 &&
            x >= topic.viewbox.x && x <= topic.viewbox.x + topic.viewbox.width &&
            y >= topic.viewbox.y && y <= topic.viewbox.y + topic.viewbox.height);
        const frames = new Map(matches.map(topic => {
            const box = topic.viewbox;
            return [`${box.x}:${box.y}:${box.width}:${box.height}`, box];
        }));
        return frames.size === 1 ? { box: [...frames.values()][0], topics: matches } : null;
    }

    function neighbor(direction) {
        const frame = selectedFrame()?.box;
        if (!frame) return null;
        const sameRow = state.topics.filter(topic => topic.viewbox?.atlasLod === state.active &&
            Math.abs((topic.viewbox.y + topic.viewbox.height / 2) - (frame.y + frame.height / 2)) <=
            Math.max(24, Math.min(topic.viewbox.height, frame.height) * 0.25));
        const candidates = sameRow.filter(topic => direction < 0
            ? topic.viewbox.x + topic.viewbox.width / 2 < frame.x + frame.width / 2
            : topic.viewbox.x + topic.viewbox.width / 2 > frame.x + frame.width / 2);
        candidates.sort((a, b) => direction < 0
            ? b.viewbox.x - a.viewbox.x : a.viewbox.x - b.viewbox.x);
        return candidates[0];
    }

    function updateSelection() {
        if (!root) return;
        const selected = selectedFrame();
        const selectedId = selected?.topics.length === 1 ? selected.topics[0].id : null;
        root.querySelectorAll('[data-atlas-topic]').forEach(node => {
            node.setAttribute('aria-current', String(node.dataset.atlasTopic === selectedId));
        });
        buttons.previous.disabled = !neighbor(-1);
        buttons.next.disabled = !neighbor(1);
    }

    function scheduleSelection() {
        clearTimeout(timer);
        timer = setTimeout(updateSelection, 180);
    }

    function build() {
        addStyle();
        root = document.createElement('nav');
        root.setAttribute('data-atlas-sidebar', '');
        root.setAttribute('aria-label', 'Навигация по атласу');
        root.dataset.collapsed = 'false';

        const header = document.createElement('div');
        header.className = 'atlas-side-head';
        const brand = document.createElement('span');
        brand.className = 'atlas-side-brand';
        brand.textContent = 'Атлас';
        const collapse = makeButton('Свернуть панель', { 'data-atlas-action': 'collapse', 'aria-expanded': 'true' }, 'atlas-side-icon');
        collapse.textContent = '«';
        collapse.addEventListener('click', () => {
            if (collapsed && window.innerWidth < 900) document.querySelector('.atlas-details-panel:not([hidden]) button')?.click();
            setCollapsed(!collapsed);
            layoutCanvas();
        });
        header.append(brand, collapse);

        const scroll = document.createElement('div');
        scroll.className = 'atlas-side-scroll';
        const levelSection = document.createElement('section');
        levelSection.className = 'atlas-side-section';
        const levelHeading = document.createElement('h2');
        levelHeading.textContent = 'Уровни';
        const levelList = document.createElement('div');
        levelSection.append(levelHeading, levelList);

        const topicSection = document.createElement('section');
        topicSection.className = 'atlas-side-section';
        const topicHeading = document.createElement('div');
        topicHeading.className = 'atlas-side-section-top';
        const topicTitle = document.createElement('h2');
        const arrows = document.createElement('div');
        arrows.className = 'atlas-side-buttons';
        buttons.previous = makeButton('Предыдущая тема в строке', { 'data-atlas-action': 'previous' });
        buttons.previous.textContent = '←';
        buttons.next = makeButton('Следующая тема в строке', { 'data-atlas-action': 'next' });
        buttons.next.textContent = '→';
        buttons.previous.addEventListener('click', () => { const topic = neighbor(-1); if (topic) callbacks.onTopic?.(topic.id); });
        buttons.next.addEventListener('click', () => { const topic = neighbor(1); if (topic) callbacks.onTopic?.(topic.id); });
        arrows.append(buttons.previous, buttons.next);
        topicHeading.append(topicTitle, arrows);
        const topicList = document.createElement('div');
        topicSection.append(topicHeading, topicList);
        scroll.append(levelSection, topicSection);

        const footer = document.createElement('div');
        footer.className = 'atlas-side-footer';
        const legendButton = makeButton('Легенда', { 'data-atlas-action': 'legend', 'aria-expanded': 'false' }, 'atlas-side-action');
        const legendIcon = document.createElement('span'); legendIcon.className = 'atlas-side-action-icon'; legendIcon.setAttribute('aria-hidden', 'true'); legendIcon.textContent = 'ⓘ';
        const legendLabel = document.createElement('span'); legendLabel.className = 'atlas-side-action-label'; legendLabel.textContent = 'Легенда';
        legendButton.append(legendIcon, legendLabel);
        legendButton.addEventListener('click', toggleLegend);
        footer.appendChild(legendButton);
        const icons = { back: '↩', overview: '⌂', fit: '▧', recall: '✓' };
        const menu = state.world ? { overview: 'Карта уровня', fit: 'Вместить схему', back: 'Назад', recall: actions.recall } : actions;
        for (const [action, label] of Object.entries(menu)) {
            const node = makeButton(label, { 'data-atlas-action': action }, 'atlas-side-action');
            const icon = document.createElement('span');
            icon.className = 'atlas-side-action-icon';
            icon.setAttribute('aria-hidden', 'true');
            icon.textContent = icons[action];
            const caption = document.createElement('span');
            caption.className = 'atlas-side-action-label';
            caption.textContent = label;
            node.append(icon, caption);
            node.addEventListener('click', () => callbacks['on' + action[0].toUpperCase() + action.slice(1)]?.());
            footer.appendChild(node);
        }
        root.append(header, scroll, footer);
        document.body.appendChild(root);
        buildLegend();
        render(levelList, topicTitle, topicList);
    }

    function buildLegend() {
        const panel = document.createElement('section');
        panel.dataset.atlasLegend = '';
        panel.hidden = true;
        panel.setAttribute('aria-label', 'Условные обозначения');
        const samples = [
            ['client','Клиент · окно приложения'], ['balancer','Балансировщик · LB и развилка'], ['api','Сервис · API'],
            ['interface','Интерфейс · порт на границе'], ['cache','Кэш · ключ и значение'], ['queue','Очередь сообщений'],
            ['storage','Хранилище · долговременное состояние'], ['program','Программа · артефакт'], ['process','Процесс · PID'],
            ['host','Хост · физическая машина'], ['container','Контейнер · граница исполнения'], ['environment','Среда · контекст'],
            ['switch','Сетевой узел · свитч'], ['team','Команда людей · владелец'], ['command','CLI · команда'],
            ['security','Правило · политика доступа'], ['trust','Граница доверия · зона'],
            ['mentioned','Тема · упомянута'], ['suggested','Тема · предложена'], ['verify','Проверить реализацию'], ['portal','Переход к связанному разбору']
        ];
        const shapes = {
            client:'<rect x="4" y="3" width="36" height="22" rx="2" fill="#fff" stroke="#176b5a" stroke-width="2"/><path d="M4 9h36" stroke="#176b5a" stroke-width="5"/><circle cx="9" cy="6" r="1" fill="#fff"/><circle cx="13" cy="6" r="1" fill="#fff"/><circle cx="17" cy="6" r="1" fill="#fff"/>',
            balancer:'<path d="M12 3h20l8 11-8 11H12L4 14z" fill="#f2eafb" stroke="#72529a" stroke-width="2"/><path d="M15 14h9m0 0-4-4m4 4-4 4m4-4h6" fill="none" stroke="#72529a" stroke-width="2"/>',
            api:'<rect x="5" y="4" width="34" height="20" rx="3" fill="#e7f0fb" stroke="#245daa" stroke-width="2"/><path d="M16 14h13" stroke="#245daa" stroke-width="2"/>',
            interface:'<rect x="4" y="4" width="36" height="20" rx="3" fill="#e7f0fb" stroke="#245daa" stroke-width="2"/><rect x="1" y="10" width="7" height="7" fill="#fff" stroke="#245daa" stroke-width="2"/>',
            cache:'<rect x="4" y="4" width="36" height="20" rx="5" fill="#fff3d5" stroke="#a87416" stroke-width="2"/><path d="m18 9 5 5-5 5-5-5z" fill="none" stroke="#926317" stroke-width="2"/>',
            queue:'<rect x="4" y="4" width="36" height="20" rx="2" fill="#fff7fb" stroke="#974870" stroke-width="2"/><path d="M6 13h10v6H6zm11 0h10v6H17zm11 0h10v6H28z" fill="#f7dfec" stroke="#974870"/>',
            storage:'<path d="M5 7c0-5 34-5 34 0v14c0 5-34 5-34 0z" fill="#edf0f3" stroke="#687789" stroke-width="2"/><path d="M5 7c0 5 34 5 34 0M5 14c0 5 34 5 34 0" fill="none" stroke="#687789" stroke-width="2"/>',
            program:'<path d="M5 4h34v20H5z" fill="#e1f4ed" stroke="#146b59" stroke-width="2"/><path d="M10 4v20M34 4v20" stroke="#146b59" stroke-width="2"/>',
            process:'<ellipse cx="22" cy="14" rx="19" ry="10" fill="#e1f4ed" stroke="#146b59" stroke-width="2"/><text x="22" y="17" text-anchor="middle" font-size="8" fill="#146b59">PID</text>',
            host:'<rect x="5" y="4" width="34" height="21" rx="1" fill="#edf0f3" stroke="#526880" stroke-width="3"/><path d="M12 9h20M12 14h20M12 19h20" stroke="#526880" stroke-width="2"/>',
            container:'<rect x="4" y="4" width="36" height="21" rx="4" fill="#fff" stroke="#146b59" stroke-width="2"/><path d="M7 9h30" stroke="#146b59" stroke-width="1" stroke-dasharray="3 2"/>',
            environment:'<rect x="4" y="4" width="36" height="20" rx="3" fill="#f8fafc" stroke="#526880" stroke-width="2" stroke-dasharray="5 3"/>',
            switch:'<path d="M12 3h20l8 11-8 11H12L4 14z" fill="#f2eafb" stroke="#72529a" stroke-width="2"/>',
            team:'<circle cx="14" cy="8" r="4" fill="#fff" stroke="#526880" stroke-width="2"/><circle cx="29" cy="8" r="4" fill="#fff" stroke="#526880" stroke-width="2"/><path d="M5 24v-5c0-6 18-6 18 0v5m0-5c0-6 16-6 16 0v5" fill="none" stroke="#526880" stroke-width="2"/>',
            command:'<path d="M9 4h31l-7 20H2z" fill="#fff3d5" stroke="#926317" stroke-width="2"/><path d="m12 11 4 3-4 3m7 0h8" fill="none" stroke="#926317" stroke-width="2"/>',
            security:'<path d="M7 4h22l7 7v13H7zM29 4v7h7" fill="#fff3d5" stroke="#926317" stroke-width="2"/><path d="M12 10h17m-17 5h13" stroke="#926317" stroke-width="2"/>',
            trust:'<rect x="3" y="3" width="38" height="23" rx="3" fill="#f8fafc" fill-opacity=".65" stroke="#526880" stroke-width="2" stroke-dasharray="5 3"/>',
            mentioned:'<path d="M5 5h34v19H18l-8 5v-5H5z" fill="#fff" stroke="#526880" stroke-width="2"/><circle cx="15" cy="14" r="1.5" fill="#526880"/><circle cx="22" cy="14" r="1.5" fill="#526880"/><circle cx="29" cy="14" r="1.5" fill="#526880"/>',
            suggested:'<path d="M5 5h34v19H18l-8 5v-5H5z" fill="#f2eafb" stroke="#72529a" stroke-width="2"/><path d="M22 9v10m-5-5h10" stroke="#72529a" stroke-width="2"/>',
            verify:'<path d="M22 3 41 25H3z" fill="#fffbef" stroke="#aa7822" stroke-width="2"/><text x="22" y="20" text-anchor="middle" font-size="14" font-weight="bold" fill="#82530b">?</text>',
            portal:'<path d="M12 21 31 5m0 0H18m13 0v13" fill="none" stroke="#245daa" stroke-width="3"/>'
        };
        const svg = body => `<svg viewBox="0 0 44 30" aria-hidden="true" focusable="false">${body}</svg>`;
        const relation = (kind) => {
            const color = {data:'#245daa',control:'#72529a',cause:'#b54736',branch:'#16836f',related:'#6b7280'}[kind];
            const dash = {data:'',control:'6 4',cause:'',branch:'2 3',related:'8 3 2 3'}[kind];
            const marker = kind === 'cause' ? `<circle cx="5" cy="8" r="4" fill="white" stroke="${color}" stroke-width="2"/>` : '';
            const end = kind === 'related' ? `<path d="m36 3 7 5-7 5" fill="none" stroke="${color}" stroke-width="2"/>` : `<path d="m35 3 8 5-8 5z" fill="${color}"/>`;
            return `<svg viewBox="0 0 46 16" aria-hidden="true"><path d="M${kind === 'cause' ? 9 : 2} 8H37" fill="none" stroke="${color}" stroke-width="2" ${dash ? `stroke-dasharray="${dash}"` : ''}/>${marker}${end}</svg>`;
        };
        panel.innerHTML = `<header><h2>Условные обозначения</h2><button type="button" aria-label="Закрыть легенду" data-legend-close>×</button></header><div class="atlas-legend-grid"></div>`;
        const grid = panel.querySelector('.atlas-legend-grid');
        for (const [key, label] of samples) {
            const item = document.createElement('div'); item.className = 'atlas-legend-item';
            const mark = document.createElement('span'); mark.className = 'atlas-legend-sample'; mark.innerHTML = svg(shapes[key]);
            const text = document.createElement('span'); text.textContent = label;
            item.append(mark, text); grid.append(item);
        }
        for (const [kind, label] of [['data','Данные · сплошная стрелка'],['control','Управление · штрих'],['cause','Причина · круг в начале, стрелка в конце'],['branch','Ветвление · мелкий пунктир'],['related','Связанный разбор · штрих-точка и открытая стрелка']]) {
            const item = document.createElement('div'); item.className = 'atlas-legend-item';
            const mark = document.createElement('span'); mark.className = 'atlas-legend-sample atlas-legend-line'; mark.innerHTML = relation(kind);
            const text = document.createElement('span'); text.textContent = label;
            item.append(mark, text); grid.append(item);
        }
        panel.querySelector('[data-legend-close]').addEventListener('click', closeLegend);
        document.body.appendChild(panel);
        observers.push(() => panel.remove());
    }

    function toggleLegend() {
        const panel = document.querySelector('[data-atlas-legend]');
        if (!panel) return;
        if (!panel.hidden) return closeLegend();
        panel.hidden = false;
        root.querySelector('[data-atlas-action="legend"]').setAttribute('aria-expanded', 'true');
        panel.querySelector('[data-legend-close]').focus();
    }

    function closeLegend() {
        const panel = document.querySelector('[data-atlas-legend]');
        if (!panel || panel.hidden) return;
        panel.hidden = true;
        const button = root.querySelector('[data-atlas-action="legend"]');
        button.setAttribute('aria-expanded', 'false');
        button.focus();
    }

    function render(levelList, topicTitle, topicList) {
        if (!root) return;
        const focused = root.contains(document.activeElement) ? document.activeElement : null;
        const focusKey = focused && ['data-atlas-topic', 'data-atlas-lod', 'data-atlas-action']
            .find(key => focused.hasAttribute(key));
        const focusValue = focusKey && focused.getAttribute(focusKey);
        if (!levelList) {
            levelList = root.querySelector('.atlas-side-section');
            levelList = levelList.lastElementChild;
            topicTitle = root.querySelector('.atlas-side-section-top h2');
            topicList = root.querySelectorAll('.atlas-side-section')[1].lastElementChild;
        }
        topicTitle.textContent = 'Темы ' + (state.active || '').replace('lod-', 'L');
        levelList.replaceChildren();
        for (const level of state.levels) {
            const id = typeof level === 'string' ? level : level.id;
            const label = typeof level === 'string' ? level : level.label;
            const number = id.match(/\d+$/)?.[0] ?? id;
            const node = makeButton('Открыть обзор уровня ' + number + (label ? ': ' + label : ''),
                { 'data-atlas-lod': number, 'aria-current': String(id === state.active) }, 'atlas-side-item');
            const badge = document.createElement('span');
            badge.className = 'atlas-side-level';
            badge.textContent = 'L' + number;
            const copy = document.createElement('span');
            copy.className = 'atlas-side-copy';
            copy.textContent = label || id;
            node.append(badge, copy);
            node.addEventListener('click', () => callbacks.onLevel?.(id));
            levelList.appendChild(node);
        }
        topicList.replaceChildren();
        for (const topic of state.topics) {
            const node = makeButton(topic.label || topic.id,
                { 'data-atlas-topic': topic.id, 'aria-current': String(topic.selected === true) }, 'atlas-side-item');
            const mark = document.createElement('span');
            mark.className = 'atlas-side-topic-mark';
            const copy = document.createElement('span');
            copy.className = 'atlas-side-copy';
            copy.textContent = topic.label || topic.id;
            node.append(mark, copy);
            node.addEventListener('click', () => callbacks.onTopic?.(topic.id));
            topicList.appendChild(node);
        }
        updateSelection();
        if (focusKey) root.querySelector(`[${focusKey}="${CSS.escape(focusValue)}"]`)?.focus({ preventScroll: true });
    }

    function mount(options) {
        destroy();
        state = { levels: [], active: null, topics: [], ...options };
        graph = options.graph;
        callbacks = options;
        collapsed = false;
        document.addEventListener('keydown', onLegendKey);
        observers.push(() => document.removeEventListener('keydown', onLegendKey));
        build();
        if (graph?.container) {
            const canvas = graph.container;
            const initial = { start: canvas.style.marginInlineStart, end: canvas.style.marginInlineEnd };
            const cameraChanged = () => scheduleSelection();
            canvas.addEventListener('scroll', cameraChanged, { passive: true });
            observers.push(() => canvas.removeEventListener('scroll', cameraChanged));
            const view = graph.getView();
            for (const eventName of [mxEvent.SCALE, mxEvent.TRANSLATE, mxEvent.SCALE_AND_TRANSLATE]) {
                view.addListener(eventName, cameraChanged);
                observers.push(() => view.removeListener(cameraChanged));
            }
            canvas.addEventListener('atlas-properties', layoutCanvas);
            observers.push(() => canvas.removeEventListener('atlas-properties', layoutCanvas));
            window.addEventListener('resize', layoutCanvas);
            observers.push(() => window.removeEventListener('resize', layoutCanvas));
            layoutCanvas();
            originalMargins = initial;
        }
        return api;
    }

    function onLegendKey(event) { if (event.key === 'Escape') closeLegend(); }

    function update(next) {
        state = { ...state, ...next };
        callbacks = { ...callbacks, ...next };
        render();
    }

    function destroy() {
        clearTimeout(timer);
        observers.splice(0).forEach(remove => remove());
        if (graph?.container && originalMargins) {
            graph.container.style.marginInlineStart = originalMargins.start;
            graph.container.style.marginInlineEnd = originalMargins.end;
        }
        originalMargins = undefined;
        root?.remove();
        root = undefined;
        graph = undefined;
    }

    const api = { mount, update, updateSelection, destroy };
    ui.atlasSidebar = api;
});
