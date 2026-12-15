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
        render(levelList, topicTitle, topicList);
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
