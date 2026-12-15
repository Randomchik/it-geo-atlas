// Semantic zoom for the main Draw.io canvas.
Draw.loadPlugin(function (ui) {
    'use strict';

    const graph = ui.editor.graph;
    const view = graph.getView();
    const maximumScale = 5;
    const isLimitedViewer = () => graph.isLightboxView() && ui.currentPage?.getId() === 'minion-atlas';
    const limitScale = scale => scale > maximumScale && isLimitedViewer() ? maximumScale : scale;
    const limitFactor = factor => factor * view.scale > maximumScale && isLimitedViewer()
        ? maximumScale / view.scale : factor;

    const zoom = graph.zoom;
    graph.zoom = function (factor, ...args) {
        if (world) return world.zoom(factor);
        return zoom.call(this, limitFactor(factor), ...args);
    };
    let cumulativeZoomFactor = graph.cumulativeZoomFactor;
    Object.defineProperty(graph, 'cumulativeZoomFactor', {
        configurable: true,
        enumerable: true,
        get: () => cumulativeZoomFactor,
        set: factor => {
            cumulativeZoomFactor = limitFactor(factor);
        }
    });
    const setScale = view.setScale;
    view.setScale = function (scale) {
        return setScale.call(this, limitScale(scale));
    };
    const lodName = /^(lod-(?:0|[1-9]\d*))(?:\s+·\s+.+)?$/;
    const lodOrder = new Intl.Collator('en', { numeric: true });
    const pageLevels = new WeakMap();
    const pagePadding = new WeakMap();
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const deeperScale = 0.8;
    const zoomIn = { start: 1.8, end: 2.7, incomingStart: 0.7, landing: deeperScale };
    const zoomOut = { start: 0.3, end: 0.15, incomingStart: 1.28, landing: 1 };
    const duration = 320;
    const edgeDuration = 145;
    const overviewBorder = 60;

    let auto = true;
    let root;
    let active;
    let available = [];
    let layerCells = new Map();
    let visibility = new Map();
    let pointer;
    let gestureFocus;
    let wheelGesture;
    let zoomAnchor;
    let returnPoint;
    let preview;
    const previewNodes = new Set();
    let lastScale = view.scale;
    let lastZoom;
    let zoomDirection = 0;
    let zoomFrame;
    let queuedZoom;
    let handingOff = false;
    let pending;

    const style = document.createElement('style');
    style.textContent = `
        .atlas-branches { box-sizing: border-box; padding-inline: 10px; display: grid; gap: 14px 34px; height: 100%; align-items: center; }
        .atlas-branches button {
            position: relative; background: transparent; color: #204669; cursor: pointer;
            border: none; border-left: 3px solid #a1c6c7; padding: 6px 8px 6px 25px;
            text-align: left; font: 600 23px/1.24 system-ui, sans-serif;
        }
        .atlas-branches button::before {
            content: ''; position: absolute; left: -8px; top: calc(50% - 7px);
            width: 14px; height: 14px; background: #107d69; border-radius: 50%;
        }
        .atlas-branches button:hover, .atlas-branches button:focus-visible {
            color: #006854; background: #dfefef; outline-color: #107d69;
        }
        .geBtn[aria-label="Auto LOD"][hidden] { display: none; }
        [data-atlas-preview="outgoing"] { opacity: var(--atlas-preview-out); }
        [data-atlas-preview="incoming"] { opacity: var(--atlas-preview-in); }
        [data-atlas-preview="incoming"], [data-atlas-preview="shared"] {
            transform-origin: 0 0;
            transform-box: view-box;
            translate: var(--atlas-zoom-shift);
            scale: var(--atlas-zoom-scale);
        }
        [data-atlas-preview="incoming"], [data-atlas-preview="incoming"] * {
            pointer-events: none !important;
        }
        html.atlas-lod-motion::view-transition { pointer-events: none; }
        html.atlas-lod-motion::view-transition-group(root),
        html.atlas-lod-motion::view-transition-new(root) { animation: none; }
        html.atlas-lod-motion::view-transition-old(root) { display: none; }
        ::view-transition-group(atlas-canvas) { animation: none; }
        ::view-transition-image-pair(atlas-canvas) { overflow: clip; }
        ::view-transition-old(atlas-canvas),
        ::view-transition-new(atlas-canvas) {
            transform-origin: 0 0;
            mix-blend-mode: normal;
        }
        ::view-transition-old(atlas-canvas) {
            z-index: 1;
            animation: atlas-out ${duration}ms cubic-bezier(.22,.65,.28,1) both;
        }
        ::view-transition-new(atlas-canvas) {
            animation: atlas-in ${duration}ms cubic-bezier(.22,.65,.28,1) both;
        }
        @keyframes atlas-out {
            to { opacity: 0; filter: blur(4px); transform: var(--atlas-out-transform, none); }
        }
        @keyframes atlas-in {
            from { opacity: 0; transform: var(--atlas-in-transform, none); }
            to { opacity: 1; transform: none; }
        }
    `;
    document.head.appendChild(style);

    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'geBtn';
    toggle.hidden = true;
    toggle.setAttribute('aria-label', 'Auto LOD');
    Object.assign(toggle.style, {
        position: 'fixed',
        bottom: '62px',
        right: '22px',
        zIndex: '5'
    });
    document.body.appendChild(toggle);

    function rememberPointer(event) {
        const bounds = graph.container.getBoundingClientRect();
        const x = event.clientX - bounds.left;
        const y = event.clientY - bounds.top;
        pointer = x >= 0 && y >= 0 && x < bounds.width && y < bounds.height ? { x, y } : undefined;
    }

    document.addEventListener('pointermove', rememberPointer, { capture: true, passive: true });
    document.addEventListener('pointerdown', rememberPointer, { capture: true, passive: true });

    function resetAnchor() {
        zoomAnchor = undefined;
        returnPoint = undefined;
    }

    graph.container.addEventListener('pointerdown', resetAnchor, true);
    window.addEventListener('wheel', event => {
        if (!auto || !active || !event.deltaX || event.ctrlKey || event.metaKey ||
            Math.abs(event.deltaX) <= Math.abs(event.deltaY) || !graph.container.contains(event.target) ||
            !graph.isLightboxView() || !overviewBounds()) return;
        resetAnchor();
        event.stopPropagation();
    }, { capture: true, passive: true });
    graph.container.addEventListener('wheel', function (event) {
        if (!graph.isZoomWheelEvent(event)) {
            resetAnchor();
            return;
        }
        if (!auto || !active || !overviewBounds() || !event.deltaY) {
            return;
        }

        const bounds = graph.container.getBoundingClientRect();
        const focus = { x: event.clientX - bounds.left, y: event.clientY - bounds.top };
        const last = zoomAnchor?.settledCamera;
        const current = camera();
        const panned = last && last.scale === current.scale &&
            Math.hypot(last.x - current.x, last.y - current.y) > 1;
        if (!zoomAnchor || panned || Math.hypot(focus.x - zoomAnchor.focus.x, focus.y - zoomAnchor.focus.y) > 12) {
            resetAnchor();
            const world = { x: (focus.x - current.x) / current.scale, y: (focus.y - current.y) / current.scale };
            zoomAnchor = { focus, world, hit: onLayer(world) };
        }
        const direction = -Math.sign(event.deltaY);
        const repeat = direction === wheelGesture?.direction &&
            event.timeStamp - wheelGesture.time <= graph.wheelGestureDelay;
        const consumed = repeat && wheelGesture.consumed;
        wheelGesture = { direction, time: event.timeStamp, consumed };
        if (consumed) {
            event.preventDefault();
            event.stopImmediatePropagation();
        }
    }, { capture: true, passive: false });

    function cancelNavigation() {
        cancelAnimationFrame(zoomFrame);
        zoomFrame = undefined;
        queuedZoom = undefined;
        lastZoom = undefined;
        zoomDirection = 0;
        gestureFocus = undefined;
        wheelGesture = undefined;
        resetAnchor();
        pending?.animation?.skipTransition();
        pending?.edges.forEach(effect => effect.cancel());
        pending = undefined;
    }

    const frameIndex = new Map();
    let world;
    let sidebar;
    let sidebarLevel;
    const oldMenu = /^(?:atlas-header|atlas-title|nav-\d+|nav-recall|atlas-overview|atlas-map-fit(?:-\d+)?|go-.+)$/;

    function atlasFrames(level) {
        if (frameIndex.has(level)) return frameIndex.get(level);
        const topics = [];
        for (const cell of vertices(level)) {
            if (!cell.id?.startsWith('go-')) continue;
            const viewbox = branchLinks([cell], overviewBounds())[0]?.box;
            if (viewbox?.atlasLod !== level) continue;
            const text = graph.convertValueToString(cell).split(/<br\s*\/?>/i).at(-1);
            const plain = document.createElement('textarea');
            plain.innerHTML = text.replace(/<[^>]*>/g, '').replaceAll('<', '&lt;');
            const label = plain.value.trim() || cell.id;
            topics.push({ id: cell.id, label, viewbox });
        }
        frameIndex.set(level, topics);
        return topics;
    }

    function follow(id) {
        const cell = graph.getModel().getCell(id);
        const link = cell && graph.getLinkForCell(cell);
        if (link?.startsWith('data:action/json,')) {
            graph.executeCustomActions(JSON.parse(link.slice('data:action/json,'.length)).actions, null, cell);
        } else if (link && Graph.isPageLink(link)) {
            graph.executeCustomActions([{ open: link }]);
        }
    }

    let overviewMap;
    function drawOverview() {
        const topics = sidebar && atlasFrames(active);
        if (!topics?.length) {
            overviewMap?.remove();
            overviewMap = undefined;
            return;
        }
        const sheet = overviewBounds();
        if (!sheet) return;
        if (overviewMap?.topics !== topics || !overviewMap.isConnected) {
            overviewMap?.remove();
            const map = document.createElementNS('http://www.w3.org/2000/svg', 'foreignObject');
            map.topics = topics;
            map.setAttribute('width', '1620');
            map.setAttribute('height', active === 'lod-0' ? '410' : '540');
            const list = document.createElement('nav');
            list.className = 'atlas-branches';
            list.setAttribute('aria-label', 'Расположение ветвей');
            const axis = name => [...new Set(topics.map(t => t.viewbox[name]))].sort((a,b) => a-b);
            const xs = axis('x'), ys = axis('y');
            list.style.gridTemplateColumns = 'repeat(' + xs.length + ', minmax(0,1fr))';
            list.style.gridTemplateRows = 'repeat(' + ys.length + ', minmax(0,1fr))';
            const frames = new Map();
            for (const { id, label, viewbox } of topics) {
                const position = (ys.indexOf(viewbox.y) + 1) + ' / ' + (xs.indexOf(viewbox.x) + 1);
                if (!frames.has(position)) {
                    const node = document.createElement('button');
                    node.type = 'button';
                    node.style.gridArea = position;
                    node.addEventListener('pointerdown', event => { if (event.button === 0) event.stopPropagation(); });
                    node.addEventListener('mousedown', event => { if (event.button === 0) event.stopPropagation(); });
                    node.addEventListener('click', event => {
                        event.stopPropagation();
                        follow(id);
                    });
                    frames.set(position, node);
                    list.append(node);
                }
                const node = frames.get(position);
                const count = node.childElementCount;
                const marker = document.createElement('span');
                marker.dataset.atlasBranch = id;
                marker.textContent = count ? ' · ' + label : label;
                node.append(marker);
            }
            map.append(list);
            view.getDrawPane().append(map);
            overviewMap = map;
        }
        overviewMap.setAttribute('x', sheet.x + 110);
        overviewMap.setAttribute('y', sheet.y + 335);
    }

    function syncSidebar() {
        const model = graph.getModel();
        const enabled = auto && active && ui.atlasSidebar && graph.isLightboxView() &&
            ui.currentPage?.getId() === 'minion-atlas' && overviewBounds() &&
            new URLSearchParams(location.search).get('sidebar') !== '0';
        if (!enabled) {
            sidebar?.destroy();
            sidebar = sidebarLevel = undefined;
            return;
        }
        if (sidebar && sidebarLevel === active) return;
        const levels = available.map(id => ({
            id, label: graph.convertValueToString(layerCells.get(id)[0]).split('·').slice(1).join('·').trim()
        }));
        const data = { active, levels, topics: atlasFrames(active) };
        try {
            if (sidebar) sidebar.update(data);
            else sidebar = ui.atlasSidebar.mount({
                ...data, graph,
                onLevel: id => follow('nav-' + id.slice(4)),
                onTopic: follow,
                onResize: width => {
                    const c = graph.container;
                    if (!width || !c.clientWidth) return;
                    const current = camera();
                    const world = { x: (width / 2 - current.x) / current.scale,
                        y: (c.clientHeight / 2 - current.y) / current.scale };
                    resetAnchor();
                    handOff(active, current.scale * c.clientWidth / width, world,
                        { x: c.clientWidth / 2, y: c.clientHeight / 2 });
                },
                onOverview: () => follow('atlas-overview'),
                onFit: () => {
                    const id = 'atlas-map-fit-' + active.slice(4);
                    follow(model.getCell(id) ? id : 'atlas-map-fit');
                },
                onRecall: () => follow('nav-recall')
            });
            sidebarLevel = active;
        } catch (error) {
            ui.atlasSidebar.destroy();
            sidebar = undefined;
            console.warn('Atlas sidebar unavailable', error);
        }
    }

    const isCellVisible = graph.isCellVisible;
    graph.isCellVisible = function (cell) {
        if ((sidebar || world) && oldMenu.test(cell?.id)) return false;
        if (world && (cell?.getAttribute('atlasLegacy') === '1' || cell?.getAttribute('atlasSource') ||
            /^(?:link-home-|link-recall-|overview-(?:title|line|tip)-)/.test(cell?.id))) return false;
        return visibility.has(cell) ? visibility.get(cell) : isCellVisible.apply(this, arguments);
    };

    const isCellSelectable = graph.isCellSelectable;
    graph.isCellSelectable = function (cell) {
        const incoming = layerCells.get(preview?.level)?.[0];
        return (!incoming || graph.getLayerForCell(cell) !== incoming) &&
            isCellSelectable.apply(this, arguments);
    };

    const getPagePadding = graph.getPagePadding;
    graph.getPagePadding = function (scale) {
        const normal = getPagePadding.apply(this, arguments);
        const extra = pagePadding.get(root);
        const zoom = scale ?? view.scale;
        return extra ? new mxPoint(normal.x + extra.x / zoom, normal.y + extra.y / zoom) : normal;
    };

    function updateVisibility() {
        const model = graph.getModel();
        const pageRoot = model.getRoot();
        const layers = new Map();
        const pageChanged = root !== pageRoot;

        if (pageChanged) {
            cancelNavigation();
            preview = undefined;
            frameIndex.clear();
            sidebarLevel = undefined;
            root = pageRoot;
            active = pageLevels.get(root);
        }

        for (let i = 0; i < model.getChildCount(root); i++) {
            const layer = model.getChildAt(root, i);
            const label = graph.convertValueToString(layer).trim().toLowerCase();
            const name = label.match(lodName)?.[1] ?? label.match(/^(map-\d+)(?:\s+·\s+.+)?$/)?.[1] ?? label;
            if (!layers.has(name)) {
                layers.set(name, []);
            }
            layers.get(name).push(layer);
        }

        available = [...layers.keys()].filter(name => lodName.test(name)).sort(lodOrder.compare);
        layerCells = layers;
        if (!available.includes(active)) {
            active = available[0];
        }
        if (!auto || (preview && !available.includes(preview.level))) {
            preview = undefined;
        }

        const useWorld = auto && active && layers.has('map-0') && isLimitedViewer() && ui.atlasSidebar &&
            window.createAtlasWorld && new URLSearchParams(location.search).get('sidebar') !== '0';
        if (world && (!useWorld || pageChanged)) {
            world.destroy();
            world = undefined;
        }
        if (useWorld && !world) {
            sidebar?.destroy();
            sidebar = sidebarLevel = undefined;
            world = window.createAtlasWorld({ ui, graph, view, layerCells, reducedMotion, camera, contains, center,
                navigate, handOff, cancelNavigation, isPending: () => Boolean(pending), follow });
        }
        const next = new Map();
        if (auto && active) {
            for (const layer of layers.get('base') || []) {
                next.set(layer, true);
            }

            for (const level of available) {
                for (const layer of layers.get(level)) {
                    next.set(layer, (level === active || level === preview?.level) &&
                        layer === layers.get(level)[0]);
                }
            }

            for (const [name, cells] of layers) {
                if (/^map-\d+$/.test(name)) next.set(cells[0], Boolean(world) && name.slice(4) === active.slice(4));
            }
            pageLevels.set(root, active);
        }

        const label = auto ? 'Auto LOD' + (active ? ' · ' + active : '') : 'Manual LOD';
        if (toggle.textContent !== label) {
            toggle.textContent = label;
        }
        toggle.hidden = available.length === 0;
        toggle.setAttribute('aria-pressed', String(auto));
        toggle.title = auto
            ? 'Switch to Manual LOD to edit using the native Layers panel'
            : 'Resume semantic zoom at the current level';

        const wasMounted = Boolean(sidebar);
        if (!world) syncSidebar();
        const changed = wasMounted !== Boolean(sidebar) || visibility.size !== next.size ||
            Array.from(next).some(([layer, visible]) => visibility.get(layer) !== visible);
        if (changed) {
            visibility = next;
            // Incremental validation cannot infer a layer-wide visibility change.
            view.fullValidationRequired = true;
        }
        return { changed, pageChanged };
    }

    function layerNodes(layer, edgesOnly) {
        const model = graph.getModel();
        const nodes = [];
        const cells = layer?.children?.slice() || [];
        while (cells.length) {
            const cell = cells.pop();
            for (let i = 0; i < model.getChildCount(cell); i++) {
                cells.push(model.getChildAt(cell, i));
            }
            if (!edgesOnly || model.isEdge(cell)) {
                const state = view.getState(cell);
                const overlays = state?.overlays?.getValues() || [];
                for (const shape of [state?.shape, state?.text, ...overlays]) {
                    if (shape?.node?.isConnected) {
                        nodes.push(shape.node);
                    }
                }
            }
        }
        return nodes;
    }

    function levelNodes(level, edgesOnly) {
        return layerNodes(layerCells.get(level)?.[0], edgesOnly);
    }

    function clearPreviewNode(node) {
        node.removeAttribute('data-atlas-preview');
        node.style.removeProperty('--atlas-zoom-shift');
        node.style.removeProperty('--atlas-zoom-scale');
    }

    function paintPreview() {
        if (previewNodes.size === 0 && !preview) {
            return;
        }
        previewNodes.forEach(clearPreviewNode);
        previewNodes.clear();
        const style = graph.container.style;
        if (preview) {
            const { progress, focus, landing, scale, incoming } = preview;
            const bounds = graph.container.getBoundingClientRect();
            const screen = new DOMPoint(bounds.left + focus.x, bounds.top + focus.y);
            const target = new DOMPoint(bounds.left + landing.x, bounds.top + landing.y);
            const origins = new Map();

            function mark(node, role, ratio = 1) {
                if (role !== 'outgoing') {
                    const parent = node.parentNode;
                    if (!origins.has(parent)) {
                        const matrix = parent.getScreenCTM?.();
                        const inverse = matrix?.inverse();
                        origins.set(parent, inverse ? {
                            origin: screen.matrixTransform(inverse), target: target.matrixTransform(inverse)
                        } : null);
                    }
                    let points = origins.get(parent);
                    if (!points) {
                        const box = node.getBoundingClientRect();
                        points = {
                            origin: { x: screen.x - box.left, y: screen.y - box.top },
                            target: { x: target.x - box.left, y: target.y - box.top }
                        };
                    }
                    const shift = role === 'incoming' && preview.remote ? 1 : progress;
                    const dx = points.origin.x * (1 - ratio) + (points.target.x - points.origin.x) * shift;
                    const dy = points.origin.y * (1 - ratio) + (points.target.y - points.origin.y) * shift;
                    node.style.setProperty('--atlas-zoom-shift',
                        `${dx}px ${dy}px`);
                    node.style.setProperty('--atlas-zoom-scale', ratio);
                }
                node.setAttribute('data-atlas-preview', role);
                previewNodes.add(node);
            }

            style.setProperty('--atlas-preview-in', progress);
            style.setProperty('--atlas-preview-out', 1 - progress);
            const ratio = incoming / scale;
            if (overviewMap) mark(overviewMap, 'outgoing');
            levelNodes(active, false).forEach(node => mark(node, 'outgoing'));
            levelNodes(preview.level, false).forEach(node => mark(node, 'incoming', ratio));
            // The shared frame and annotations also meet the native camera
            // at the end of the overlap. They stay opaque throughout.
            const sharedRatio = 1 + progress * (ratio - 1);
            for (const [name, cells] of layerCells) {
                if (!lodName.test(name)) {
                    for (const cell of cells) {
                        layerNodes(cell, false).forEach(node => mark(node, 'shared', sharedRatio));
                    }
                }
            }
        } else {
            style.removeProperty('--atlas-preview-in');
            style.removeProperty('--atlas-preview-out');
        }
    }

    function overviewBounds() {
        const model = graph.getModel();
        const anchor = model.getCell('atlas-sheet');
        return anchor && Number(graph.getCellStyle(anchor).atlasOverview) === 1
            ? model.getGeometry(anchor) : null;
    }

    function entryScale(overview) {
        const bounds = overview || view.getModelGraphBounds();
        const { clientWidth, clientHeight } = graph.container;
        const border = overview ? overviewBorder :
            Math.min(86, Math.round(Math.min(clientWidth, clientHeight) * 0.1));
        return graph.getFitScale(Math.min((clientWidth - border) / bounds.width,
            (clientHeight - border) / bounds.height));
    }

    function camera() {
        return {
            scale: view.scale,
            x: view.translate.x * view.scale - graph.container.scrollLeft,
            y: view.translate.y * view.scale - graph.container.scrollTop
        };
    }

    function center(rect) {
        return { x: rect.x + rect.width / 2, y: rect.y + rect.height / 2 };
    }

    function contains(rect, point) {
        return mxUtils.contains(rect, point.x, point.y);
    }

    function onLayer(point) {
        const cell = graph.getCellAt((point.x + view.translate.x) * view.scale,
            (point.y + view.translate.y) * view.scale, layerCells.get(active)[0]);
        if (cell) return true;
        return atlasFrames(active).some(topic => contains(topic.viewbox, point));
    }

    function vertices(level) {
        return layerCells.get(level)[0].children?.filter(cell =>
            cell.vertex && cell.visible !== false && cell.geometry && !cell.geometry.relative) || [];
    }

    function branchLinks(cells, overview) {
        const links = [];
        const prefix = 'data:action/json,';
        for (const cell of cells) {
            const link = graph.getLinkForCell(cell);
            if (!link?.startsWith(prefix)) continue;
            try {
                const box = JSON.parse(link.slice(prefix.length)).actions?.[0]?.viewbox;
                if (box?.atlasLod && box.width > 0 && box.height > 0 && !contains(overview, center(box))) {
                    links.push({ point: center(cell.geometry), box });
                }
            } catch {
                continue;
            }
        }
        return links;
    }

    function linkedParticipant(world, next, overview) {
        const links = branchLinks(vertices(active), overview);
        const local = links.filter(link => link.box.atlasLod === active);
        const branches = local.filter(link => contains(link.box, world)).map(link => link.box);
        const neighbors = local.filter(link => branches.some(box => contains(box, link.point)))
            .map(link => link.box);
        const targets = vertices(next).filter(cell => cell.edges?.length).map(cell => center(cell.geometry));
        const distance = point => Math.hypot(point.x - world.x, point.y - world.y);
        for (const areas of [branches, neighbors]) {
            const boxes = links.filter(link => link.box.atlasLod === next &&
                areas.some(box => contains(box, link.point))).map(link => link.box);
            const candidates = targets.filter(point => boxes.some(box => contains(box, point)));
            if (candidates.length) {
                const world = candidates.sort((a, b) => distance(a) - distance(b))[0];
                return { world, bounds: boxes.find(box => contains(box, world)) };
            }
        }
    }

    function destination(next, source, overview) {
        if (!overview) return { world: source };
        if (returnPoint?.level === next) return returnPoint;
        if (contains(overview, source)) return { world: source, bounds: overview };
        const participant = linkedParticipant(source, next, overview);
        return participant || { world: center(overview), bounds: overview };
    }

    function landingFocus(world, focus, scale, overview) {
        if (!overview) return { ...focus };

        const { clientWidth, clientHeight } = graph.container;
        function clamp(pixel, position, start, length, size) {
            if (length * scale > size) return pixel;
            const margin = Math.min(14, Math.max(0, (size - length * scale) / 2));
            const min = margin + (position - start) * scale;
            const max = size - margin + (position - start - length) * scale;
            return Math.max(min, Math.min(max, pixel));
        }

        return {
            x: clamp(focus.x, world.x, overview.x, overview.width, clientWidth),
            y: clamp(focus.y, world.y, overview.y, overview.height, clientHeight)
        };
    }

    const lightboxFit = ui.lightboxFit;
    ui.lightboxFit = function () {
        if (world) return world.fit();
        const bounds = overviewBounds();
        if (!bounds) return lightboxFit.apply(this, arguments);
        graph.fitWindow(bounds, overviewBorder);
    };

    function focusIn(container) {
        return pointer || { x: container.clientWidth / 2, y: container.clientHeight / 2 };
    }

    function scaleAround(from, to, ratio) {
        return `matrix(${ratio},0,0,${ratio},${to.x - from.x * ratio},${to.y - from.y * ratio})`;
    }

    function handOff(level, scale, world, focus) {
        scale = limitScale(scale);
        const container = graph.container;

        handingOff = true;
        try {
            preview = undefined;
            active = level;
            if (mxUtils.hasScrollbars(container)) {
                view.setScale(scale);
                const scrollToFocus = () => {
                    const x = (world.x + view.translate.x) * scale - focus.x;
                    const y = (world.y + view.translate.y) * scale - focus.y;
                    container.scrollLeft = x;
                    container.scrollTop = y;
                    return { x: Math.abs(x - container.scrollLeft), y: Math.abs(y - container.scrollTop) };
                };
                const missing = scrollToFocus();
                if (missing.x > 1 || missing.y > 1) {
                    // At the very edge Draw.io's smaller canvas can clamp the
                    // scroll position. Extend the existing view-only padding
                    // in this frame so the preview's focus remains reachable.
                    const extra = pagePadding.get(root) || { x: 0, y: 0 };
                    pagePadding.set(root, { x: extra.x + Math.ceil(missing.x + 1),
                        y: extra.y + Math.ceil(missing.y + 1) });
                    view.validate();
                    graph.sizeDidChange();
                    scrollToFocus();
                }
            } else {
                view.scaleAndTranslate(scale, focus.x / scale - world.x, focus.y / scale - world.y);
            }
            view.validate();
            lastZoom = undefined;
            zoomDirection = 0;
        } finally {
            handingOff = false;
        }
    }

    function centerOverview(level, overview, scale) {
        const { clientWidth, clientHeight } = graph.container;
        const center = { x: clientWidth / 2, y: clientHeight / 2 };
        const world = { x: overview.x + overview.width / 2, y: overview.y + overview.height / 2 };
        handOff(level, entryScale(overview) * scale, world, center);
    }

    function fadeEdges(level, from, to) {
        return levelNodes(level, true).map(node => node.animate([{ opacity: from }, { opacity: to }],
            { duration: edgeDuration, easing: 'ease-out', fill: 'both' }));
    }

    async function navigate(level, move, stagger = false, anchor) {
        cancelNavigation();
        const navigation = { root, edges: [] };
        pending = navigation;
        const deeper = available.indexOf(level) >= available.indexOf(active);
        const container = graph.container;
        const focus = anchor || focusIn(container);

        function commit() {
            if (pending === navigation && root === navigation.root && auto) {
                preview = undefined;
                active = level;
                if (stagger) view.validate();
                move();
                view.validate();
            }
        }

        if (reducedMotion.matches || document.visibilityState === 'hidden') {
            try {
                commit();
            } finally {
                pending = undefined;
            }
            return;
        }

        if (stagger) {
            preview = undefined;
            view.validate();
            navigation.edges = fadeEdges(active, 1, 0);
            await Promise.allSettled(navigation.edges.map(effect => effect.finished));
            if (pending !== navigation) {
                return;
            }
        }

        if (!document.startViewTransition) {
            try {
                commit();
                const edges = new Set(stagger ? levelNodes(active, true) : []);
                navigation.edges.push(...levelNodes(active, false).map(node => {
                    const timing = edges.has(node) ? { delay: duration, duration: edgeDuration } : { duration };
                    return node.animate([{ opacity: 0 }, { opacity: 1 }], { ...timing, fill: 'both' });
                }));
                await Promise.allSettled(navigation.edges.map(effect => effect.finished));
            } finally {
                navigation.edges.forEach(effect => effect.cancel());
                if (pending === navigation) {
                    pending = undefined;
                }
            }
            return;
        }

        const host = document.documentElement;
        const oldCamera = camera();
        const modelFocus = { x: (focus.x - oldCamera.x) / oldCamera.scale,
            y: (focus.y - oldCamera.y) / oldCamera.scale };
        host.classList.add('atlas-lod-motion');
        container.style.viewTransitionName = 'atlas-canvas';

        const animation = document.startViewTransition(function () {
            if (pending !== navigation) {
                return;
            }
            commit();
            const newCamera = camera();
            const newFocus = { x: newCamera.x + modelFocus.x * newCamera.scale,
                y: newCamera.y + modelFocus.y * newCamera.scale };
            host.style.setProperty('--atlas-in-transform', scaleAround(anchor || newFocus, focus, deeper ? 0.8 : 1.24));
            host.style.setProperty('--atlas-out-transform', scaleAround(focus, focus, deeper ? 1.28 : 0.82));
            if (stagger) {
                navigation.edges.push(...fadeEdges(active, 0, 0));
            }
        });
        navigation.animation = animation;

        async function cleanup() {
            if (!pending || pending === navigation || !pending.animation) {
                host.classList.remove('atlas-lod-motion');
                container.style.viewTransitionName = '';
                host.style.removeProperty('--atlas-in-transform');
                host.style.removeProperty('--atlas-out-transform');
            }
            navigation.edges.forEach(effect => effect.cancel());
            if (pending === navigation && stagger) {
                navigation.edges = fadeEdges(active, 0, 1);
                await Promise.allSettled(navigation.edges.map(effect => effect.finished));
                navigation.edges.forEach(effect => effect.cancel());
            }
            if (pending === navigation) {
                pending = undefined;
            }
        }
        // The browser can skip a snapshot, for example if the viewport resizes.
        animation.ready.catch(() => {});
        animation.finished.then(cleanup, cleanup);
    }

    function scheduleZoom(scale, settled, focus, previousScale = view.scale) {
        if (world || !auto || !active || pending || handingOff || graph.executingCustomActions) {
            return;
        }

        queuedZoom = { scale, settled, focus, previousScale };
        if (zoomFrame !== undefined) {
            return;
        }

        zoomFrame = requestAnimationFrame(function () {
            zoomFrame = undefined;
            const zoom = queuedZoom;
            queuedZoom = undefined;
            if (!zoom || !auto || !active || pending || graph.executingCustomActions) {
                return;
            }

            const overview = overviewBounds();
            const baseline = entryScale(overview);
            if (!Number.isFinite(baseline) || baseline <= 0) {
                return;
            }

            const index = available.indexOf(active);
            const { scale, settled, focus, previousScale } = zoom;
            const current = camera();
            const world = { x: (focus.x - current.x) / current.scale,
                y: (focus.y - current.y) / current.scale };
            if (settled && zoomAnchor) zoomAnchor.settledCamera = current;
            const source = zoomAnchor?.world || world;
            const remote = overview && !contains(overview, source);
            if (remote && !(zoomAnchor?.hit ?? onLayer(source))) {
                if (preview) {
                    preview = undefined;
                    view.validate();
                }
                lastZoom = scale;
                zoomDirection = 0;
                return;
            }
            const previous = lastZoom ?? previousScale;
            lastZoom = scale;
            if (Math.abs(scale - previous) > 1e-6) {
                zoomDirection = Math.sign(scale - previous);
            }
            const zoomOutFactor = Math.min(1, baseline * deeperScale * 0.83 / zoomOut.start);
            const reverseStart = zoomOut.start * zoomOutFactor;
            let next;
            let band;
            if (scale >= zoomIn.start && (zoomDirection > 0 || preview?.level === available[index + 1])) {
                next = available[index + 1];
                band = zoomIn;
            } else if (scale <= reverseStart &&
                (zoomDirection < 0 || preview?.level === available[index - 1])) {
                next = available[index - 1];
                band = { ...zoomOut, start: reverseStart, end: zoomOut.end * zoomOutFactor };
            }
            const progress = next ? Math.min(1, (scale - band.start) / (band.end - band.start)) : 0;
            const landingScale = next && baseline * band.landing;
            const target = next && (preview?.level === next && preview.source === source
                ? preview.target : destination(next, source, overview));
            if (progress === 1 && settled) {
                if (wheelGesture?.direction === (band === zoomIn ? 1 : -1) &&
                    performance.now() - wheelGesture.time <= graph.wheelGestureDelay) {
                    wheelGesture.consumed = true;
                }
                const origin = active;
                const landing = landingFocus(target.world, focus, landingScale, target.bounds);
                handOff(next, landingScale, target.world, landing);
                if (remote || returnPoint) {
                    returnPoint = { level: origin, world: source, bounds: remote ? zoomAnchor?.bounds : overview };
                    zoomAnchor = { focus, world: target.world, bounds: target.bounds, hit: true, settledCamera: camera() };
                } else {
                    resetAnchor();
                }
            } else if (preview || (next && !reducedMotion.matches)) {
                const incoming = next && baseline * band.incomingStart * (1 - progress) + landingScale * progress;
                preview = undefined;
                if (next && !reducedMotion.matches) {
                    const landing = landingFocus(target.world, focus, incoming, target.bounds);
                    landing.x += (world.x - target.world.x) * incoming;
                    landing.y += (world.y - target.world.y) * incoming;
                    preview = { level: next, progress, focus, scale, incoming, landing,
                        source, target, remote: remote || !!returnPoint };
                }
                view.validate();
            }
        });
    }

    const validate = view.validate;
    view.validate = function (cell) {
        if (cell != null) {
            return validate.apply(this, arguments);
        }

        const { changed, pageChanged } = updateVisibility();
        const previousScale = lastScale;
        lastScale = view.scale;
        const result = validate.apply(this, arguments);
        if (world) world.paint();
        else {
            drawOverview();
            paintPreview();
        }

        if (changed && graph.getSelectionCount() > 0) {
            graph.updateSelection();
        }
        if (!pageChanged && lastScale !== previousScale) {
            scheduleZoom(lastScale, true, gestureFocus || focusIn(graph.container), previousScale);
        }
        return result;
    };

    graph.addListener('zoomPreview', function (_, event) {
        const container = graph.container;
        gestureFocus = { x: event.getProperty('x') - container.scrollLeft,
            y: event.getProperty('y') - container.scrollTop };
        scheduleZoom(view.scale * event.getProperty('factor'), false, gestureFocus);
    });
    graph.addListener('zoomPreviewComplete', function () {
        if (gestureFocus) {
            scheduleZoom(view.scale, true, gestureFocus);
            gestureFocus = undefined;
        }
    });

    const executeCustomActions = graph.executeCustomActions;
    graph.executeCustomActions = function (actions, done, cell) {
        const pageLink = actions?.length === 2 && actions[0]?.open;
        const page = auto && Graph.isPageLink(pageLink || null) && ui.getPageByLink(pageLink);
        const destination = page && actions[1]?.viewbox?.atlasLod;
        if (destination) {
            return executeCustomActions.call(this, [actions[0]], () => {
                if (ui.currentPage !== page) {
                    done?.();
                    return;
                }
                if (available.includes(destination)) {
                    active = destination;
                    view.validate();
                }
                if (world && world.action(actions[1].viewbox, true)) {
                    done?.();
                    return;
                }
                this.executeCustomActions([actions[1]], done, cell);
            }, cell);
        }

        const step = actions?.length === 1 ? actions[0] : null;
        const box = step?.viewbox;
        if (world && box?.atlasLod && world.action(box)) {
            done?.();
            return;
        }
        const overview = box && overviewBounds();
        const isOverview = overview && ['x', 'y', 'width', 'height'].every(key => box[key] === overview[key]);
        const border = isOverview ? overviewBorder : box?.border;
        if (overview && (box.atlasLod === active || box.atlasLod === 'current')) {
            cancelNavigation();
            preview = undefined;
            if (isOverview && auto && reducedMotion.matches) {
                centerOverview(active, overview, 1);
                done?.();
                return;
            }
            view.validate();
            const bounds = box.atlasCanvas === true ? view.getModelGraphBounds() : box;
            const action = { ...step, viewbox: { x: bounds.x, y: bounds.y, width: bounds.width,
                height: bounds.height, border, smooth: !reducedMotion.matches } };
            return executeCustomActions.call(this, [action], done, cell);
        }

        if (!auto || !available.includes(box?.atlasLod)) {
            return executeCustomActions.apply(this, arguments);
        }

        if (isOverview && available.indexOf(box.atlasLod) > available.indexOf(active)) {
            void navigate(box.atlasLod, () => {
                centerOverview(box.atlasLod, overview, deeperScale);
                done?.();
            }, true);
            return;
        }

        const action = { ...step, viewbox: { ...box, border, smooth: false } };
        void navigate(box.atlasLod, () => {
            executeCustomActions.call(this, [action], () => {
                if (sidebar && !isOverview && active === box.atlasLod) {
                    const c = graph.container;
                    const { x, y, scale } = camera();
                    if (x + box.x * scale < -1 || y + box.y * scale < -1 ||
                        x + (box.x + box.width) * scale > c.clientWidth + 1 ||
                        y + (box.y + box.height) * scale > c.clientHeight + 1) {
                        handOff(active, scale, center(box), { x: c.clientWidth / 2, y: c.clientHeight / 2 });
                    }
                }
                done?.();
            }, cell);
        }, true);
    };

    toggle.addEventListener('click', function () {
        cancelNavigation();
        auto = !auto;
        view.validate();
    });

    function finishPageFit() {
        cancelNavigation();
        lastScale = view.scale;
    }

    graph.getModel().addListener(mxEvent.CHANGE, () => {
        frameIndex.clear();
        sidebarLevel = undefined;
        if (sidebar) view.validate();
    });
    ui.editor.addListener('fileLoaded', finishPageFit);
    ui.editor.addListener('pageSelected', finishPageFit);
    view.validate();
});
