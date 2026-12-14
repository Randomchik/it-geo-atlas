const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const origin = require('../viewer-origin.cjs');
const sourcePath = path.join(__dirname, 'semantic-zoom.js');
const artifactDir = path.join(__dirname, '..', 'atlas-work', '05');

async function open(page, fixed) {
    await page.route('**/plugins/semantic-zoom.js', async route => {
        const response = await route.fetch();
        const delivered = await response.text();
        if (fixed) assert.ok(delivered === fs.readFileSync(sourcePath, 'utf8'), 'Rebuild the viewer before testing');
        const original = !fixed && process.env.ATLAS_BASELINE_SOURCE
            ? fs.readFileSync(process.env.ATLAS_BASELINE_SOURCE, 'utf8') : delivered;
        const marker = 'if (remote && !(zoomAnchor?.hit ?? onLayer(source))) {';
        const js = original.replace(marker, `const traceHit = zoomAnchor?.hit ?? onLayer(source);
            window.__atlasZoomTrace.push({
                lod: active, scale, settled, focus, source, world, remote, hit: traceHit,
                anchor: zoomAnchor && {world: zoomAnchor.world, hit: zoomAnchor.hit},
                preview: preview?.level ?? null, consumed: !!wheelGesture?.consumed,
                scroll: [graph.container.scrollLeft, graph.container.scrollTop],
                translate: [view.translate.x, view.translate.y],
                result: remote && !traceHit ? 'remote-unhit' : 'eligible'
            });
            if (remote && !traceHit) {`);
        assert.ok(js !== original, 'zoom rejection branch is traceable');
        await route.fulfill({response, body: js + '\nDraw.loadPlugin(ui => window.atlasTest = ui);'});
    });
    await page.addInitScript(() => { window.__atlasZoomTrace = []; });
    await page.goto(origin + '/atlas/open.html?atlas=minion&sidebar=0');
    await page.locator('#viewer').click();
    await page.waitForFunction(() => window.atlasTest?.currentPage?.getId() === 'minion-atlas');
    await page.waitForFunction(() => document.querySelector('[aria-label="Auto LOD"]')?.textContent === 'Auto LOD · lod-0');
}

async function clickCell(page, id) {
    const handle = await page.evaluateHandle(cellId => {
        const g = window.atlasTest.editor.graph;
        const s = g.getView().getState(g.getModel().getCell(cellId));
        return s?.text?.node?.querySelector('foreignObject div div div') || s?.shape?.node;
    }, id);
    assert.ok(handle.asElement(), id);
    await handle.asElement().click();
    await handle.dispose();
    await page.waitForTimeout(450);
}

async function horizontalOnlyToApplication(page, targetId = 'go-application-3-2') {
    return page.evaluate(targetId => {
        const g = window.atlasTest.editor.graph, c = g.container, before = {left: c.scrollLeft, top: c.scrollTop};
        c.scrollLeft += 2048 * g.getView().scale;
        const cell = g.getModel().getCell(targetId), link = g.getLinkForCell(cell);
        const box = JSON.parse(link.slice('data:action/json,'.length)).actions[0].viewbox;
        const v = g.getView(), rect = c.getBoundingClientRect();
        const left = rect.left + (box.x + v.translate.x) * v.scale - c.scrollLeft;
        const top = rect.top + (box.y + v.translate.y) * v.scale - c.scrollTop;
        return {before, after: {left: c.scrollLeft, top: c.scrollTop}, targetVisible:
            left < rect.right && left + box.width * v.scale > rect.left &&
            top < rect.bottom && top + box.height * v.scale > rect.top};
    }, targetId);
}

async function horizontalWheelOnly(page) {
    const before = await page.evaluate(() => {
        const c = window.atlasTest.editor.graph.container;
        const r = c.getBoundingClientRect();
        return {left: c.scrollLeft, top: c.scrollTop, point: {x: r.left + r.width / 2, y: r.top + r.height / 2}};
    });
    await page.mouse.move(before.point.x, before.point.y);
    await page.mouse.wheel(2048, 0);
    await page.waitForTimeout(80);
    const after = await page.evaluate(() => {
        const g = window.atlasTest.editor.graph, c = g.container, v = g.getView();
        const box = {x: 2152, y: 1300, width: 1840, height: 1040}, r = c.getBoundingClientRect();
        const left = r.left + (box.x + v.translate.x) * v.scale - c.scrollLeft;
        const top = r.top + (box.y + v.translate.y) * v.scale - c.scrollTop;
        return {left: c.scrollLeft, top: c.scrollTop, targetVisible:
            left < r.right && left + box.width * v.scale > r.left &&
            top < r.bottom && top + box.height * v.scale > r.top};
    });
    return {before, after, point: before.point, targetVisible: after.targetVisible};
}

async function panBetweenZooms(page, point) {
    await page.mouse.move(point.x, point.y);
    const before = await page.evaluate(() => ({left: window.atlasTest.editor.graph.container.scrollLeft,
        top: window.atlasTest.editor.graph.container.scrollTop,
        lod: document.querySelector('[aria-label="Auto LOD"]').textContent}));
    await page.mouse.wheel(120, 0);
    await page.waitForTimeout(40);
    const after = await page.evaluate(() => ({left: window.atlasTest.editor.graph.container.scrollLeft,
        top: window.atlasTest.editor.graph.container.scrollTop,
        lod: document.querySelector('[aria-label="Auto LOD"]').textContent}));
    assert.notEqual(after.left, before.left, 'ordinary horizontal wheel between zoom gestures moved the canvas');
    assert.equal(after.top, before.top, 'horizontal wheel between zoom gestures kept scrollTop');
    assert.equal(after.lod, before.lod, 'ordinary horizontal wheel did not change LOD');
    return {before, after};
}

async function focusFor(page, kind) {
    return page.evaluate(kind => {
        const g = window.atlasTest.editor.graph, v = g.getView(), c = g.container;
        const level = kind === 'right-limit' ? 0 : 3;
        const frame = kind === 'right-limit' ? {x: 6248, y: 100, width: 1840, height: 1040}
            : {x: 2152, y: 1300, width: 1840, height: 1040};
        const container = c.getBoundingClientRect();
        const layer = g.getModel().getCell('layer-' + level);
        const worldAt = point => ({x: (point.x - container.left + c.scrollLeft) / v.scale - v.translate.x,
            y: (point.y - container.top + c.scrollTop) / v.scale - v.translate.y});
        const hitAt = p => g.getCellAt((p.x + v.translate.x) * v.scale,
            (p.y + v.translate.y) * v.scale, layer) != null;
        if (kind === 'right-limit') {
            const maxScroll = Math.max(0, c.scrollWidth - c.clientWidth);
            const rect = c.getBoundingClientRect();
            const visible = (layer.children || []).filter(cell => cell.vertex && cell.geometry &&
                !/^(?:go|link|nav|section)-/.test(cell.id || '') &&
                cell.geometry.x + cell.geometry.width / 2 >= frame.x &&
                cell.geometry.x + cell.geometry.width / 2 <= frame.x + frame.width &&
                cell.geometry.y + cell.geometry.height / 2 >= frame.y &&
                cell.geometry.y + cell.geometry.height / 2 <= frame.y + frame.height).map(cell => {
                const state = v.getState(cell), box = state?.shape?.node?.getBoundingClientRect();
                return {cell, box};
            }).filter(({box}) => box && box.right > rect.left && box.left < rect.right &&
                box.bottom > rect.top && box.top < rect.bottom)
                .sort((a,b) => b.cell.geometry.x - a.cell.geometry.x);
            const target = visible[0];
            if (!target) throw new Error('No visible filled vertex in the rightmost L0 capacity frame');
            const point = {x: Math.max(rect.left + 5, Math.min(rect.right - 5, target.box.left + target.box.width / 2)),
                y: Math.max(rect.top + 5, Math.min(rect.bottom - 5, target.box.top + target.box.height / 2))};
            const world = worldAt(point);
            return {world, point, scale: v.scale, translate: {x: v.translate.x, y: v.translate.y},
                scroll: {left: c.scrollLeft, top: c.scrollTop}, hit: hitAt(world),
                cellId: target.cell.id, maxScroll, frame};
        }
        let point;
        if (kind === 'parser') {
            const rect = g.getView().getState(g.getModel().getCell('network-receive-parser')).shape.node.getBoundingClientRect();
            point = {x: rect.left + rect.width / 2, y: rect.top + rect.height / 2};
        } else {
            const minX = kind === 'outside' ? frame.x + frame.width + 1 :
                kind === 'edge' ? frame.x + frame.width - 60 : frame.x + 60;
            const maxX = kind === 'outside' ? frame.x + frame.width + 90 :
                kind === 'edge' ? frame.x + frame.width - 1 : frame.x + frame.width - 60;
            const minY = kind === 'edge' ? frame.y + 420 : frame.y + 60;
            const maxY = kind === 'edge' ? frame.y + 620 : frame.y + frame.height - 60;
            let bestDistance = Infinity;
            for (let y = Math.ceil(container.top + 25); y < Math.min(innerHeight, container.bottom) - 25; y += 8) {
                for (let x = Math.ceil(container.left + 25); x < Math.min(innerWidth, container.right) - 25; x += 8) {
                    const candidate = {x, y}, world = worldAt(candidate);
                    const inSearch = world.x >= minX && world.x <= maxX && world.y >= minY && world.y <= maxY;
                    const distance = Math.hypot(x - innerWidth / 2, y - innerHeight / 2);
                    if (inSearch && !hitAt(world) && distance < bestDistance) {
                        point = candidate;
                        bestDistance = distance;
                    }
                }
            }
        }
        if (!point) throw new Error('No visible candidate for ' + kind);
        const world = worldAt(point);
        return {world, point, scale: v.scale, translate: {x: v.translate.x, y: v.translate.y},
            scroll: {left: c.scrollLeft, top: c.scrollTop}, hit: hitAt(world), frame};
    }, kind);
}

async function zoom(page, point, direction, input) {
    await page.mouse.move(point.x, point.y);
    if (input === 'CDP pinch') {
        const initial = (await camera(page)).lod;
        const cdp = await page.context().newCDPSession(page);
        try {
            for (let i = 0; i < 6; i++) {
                await cdp.send('Input.synthesizePinchGesture', {x: point.x, y: point.y,
                    scaleFactor: direction === 'in' ? 1.85 : 0.54, relativeSpeed: 370, gestureSourceType: 'mouse'});
                await page.waitForTimeout(720);
                const lod = await page.locator('[aria-label="Auto LOD"]').textContent();
                if (initial !== lod) break;
            }
        } finally { await cdp.detach(); }
        await page.waitForTimeout(380);
        return;
    }
    await page.keyboard.down('Control');
    try {
        for (let i = 0; i < 22; i++) {
            await page.mouse.wheel(0, direction === 'in' ? -80 : 80);
            await page.waitForTimeout(12);
        }
    } finally { await page.keyboard.up('Control'); }
    await page.waitForTimeout(500);
}

async function camera(page) {
    return page.evaluate(() => {
        const g = window.atlasTest.editor.graph, v = g.getView(), c = g.container;
        return {lod: document.querySelector('[aria-label="Auto LOD"]').textContent,
            scale: v.scale, translate: {x: v.translate.x, y: v.translate.y},
            scroll: {left: c.scrollLeft, top: c.scrollTop}};
    });
}

async function runCase(browser, fixed, kind, input) {
    const page = await browser.newPage({viewport: {width: 1920, height: 1080}, reducedMotion: 'reduce'});
    try {
        await open(page, fixed);
        await clickCell(page, 'nav-3');
        await clickCell(page, 'go-network-3-2');
        const horizontal = input === 'Horizontal wheel + Ctrl+wheel'
            ? await horizontalWheelOnly(page) : await horizontalOnlyToApplication(page);
        assert.notEqual(horizontal.after.left, horizontal.before.left, 'scrollLeft changed');
        assert.equal(horizontal.after.top, horizontal.before.top, 'scrollTop stable');
        assert.ok(horizontal.targetVisible, 'target frame intersects the viewport after horizontal-only scroll');
        if (kind === 'outside') {
            await page.evaluate(() => { const c = window.atlasTest.editor.graph.container; c.scrollLeft += 240; });
        }
        const focus = input === 'Horizontal wheel + Ctrl+wheel'
            ? await page.evaluate(point => {
                const g = window.atlasTest.editor.graph, v = g.getView(), c = g.container, r = c.getBoundingClientRect();
                const world = {x: (point.x - r.left + c.scrollLeft) / v.scale - v.translate.x,
                    y: (point.y - r.top + c.scrollTop) / v.scale - v.translate.y};
                return {point, world, hit: g.getCellAt((world.x + v.translate.x) * v.scale,
                    (world.y + v.translate.y) * v.scale, g.getModel().getCell('layer-3')) != null,
                    scale: v.scale, scroll: {left: c.scrollLeft, top: c.scrollTop},
                    translate: {x: v.translate.x, y: v.translate.y}};
            }, horizontal.point)
            : await focusFor(page, kind);
        assert.equal((await camera(page)).lod, 'Auto LOD · lod-3', 'horizontal pan alone does not change LOD');
        const before = await camera(page);
        if (kind === 'gap' && input === 'Ctrl+wheel') {
            const suffix = fixed ? 'fixed' : 'baseline';
            await page.screenshot({path: path.join(artifactDir, 'zoom-horizontal-' + suffix + '-before.png')});
        }
        await zoom(page, focus.point, 'in', input);
        const lod = await page.locator('[aria-label="Auto LOD"]').textContent();
        if (kind === 'gap' && input === 'Ctrl+wheel') {
            const suffix = fixed ? 'fixed' : 'baseline';
            await page.screenshot({path: path.join(artifactDir, 'zoom-horizontal-' + suffix + '-after.png')});
        }
        assert.equal(lod, fixed && kind !== 'outside' ? 'Auto LOD · lod-4' : 'Auto LOD · lod-3',
            kind + '/' + input + ' first zoom');
        const cycles = [{direction: 'in', lod}];
        let between;
        if (fixed && kind !== 'outside') {
            await zoom(page, focus.point, 'out', input);
            cycles.push({direction: 'out', lod: (await camera(page)).lod});
            assert.equal(cycles[1].lod, 'Auto LOD · lod-3', kind + '/' + input + ' reverse gesture returns to L3');
            if (kind === 'gap' && input !== 'Horizontal wheel + Ctrl+wheel') {
                between = await panBetweenZooms(page, focus.point);
                cycles.push({direction: 'horizontal-wheel-between-series', lod: between.after.lod});
            }
            await zoom(page, focus.point, 'in', input);
            cycles.push({direction: 'in-repeat', lod: (await camera(page)).lod});
            assert.equal(cycles.at(-1).lod, 'Auto LOD · lod-4', kind + '/' + input + ' second cycle reaches L4');
        }
        return {fixed, kind, input, scroll: horizontal, between, focus,
            before, after: await camera(page), finalLod: (await camera(page)).lod, cycles,
            trace: await page.evaluate(() => window.__atlasZoomTrace)};
    } finally { await page.close(); }
}

async function runRightLimit(browser, input) {
    const page = await browser.newPage({viewport: {width: 1920, height: 1080}, reducedMotion: 'reduce'});
    try {
        await open(page, true);
        await clickCell(page, 'nav-0');
        await clickCell(page, 'go-orchestration-0-1');
        const horizontal = await horizontalOnlyToApplication(page, 'go-capacity-0-1');
        assert.notEqual(horizontal.after.left, horizontal.before.left);
        assert.equal(horizontal.after.top, horizontal.before.top);
        assert.ok(horizontal.targetVisible, 'rightmost capacity frame intersects the viewport');
        const focus = await focusFor(page, 'right-limit');
        const before = await camera(page);
        assert.equal(before.lod, 'Auto LOD · lod-0');
        await zoom(page, focus.point, 'in', input);
        const deeper = await camera(page);
        assert.equal(deeper.lod, 'Auto LOD · lod-1', 'filled rightmost frame transitions L0→L1');
        await zoom(page, focus.point, 'out', input);
        const returned = await camera(page);
        assert.equal(returned.lod, 'Auto LOD · lod-0', 'reverse zoom returns from the rightmost frame');
        await zoom(page, focus.point, 'in', input);
        const repeated = await camera(page);
        assert.equal(repeated.lod, 'Auto LOD · lod-1', 'second rightmost-frame cycle reaches L1');
        return {fixed: true, kind: 'right-limit-L0', input, scroll: horizontal, focus,
            before, after: repeated, finalLod: repeated.lod,
            cycles: [{direction: 'in', lod: deeper.lod}, {direction: 'out', lod: returned.lod},
                {direction: 'in-repeat', lod: repeated.lod}], trace: await page.evaluate(() => window.__atlasZoomTrace)};
    } finally { await page.close(); }
}

(async () => {
    fs.mkdirSync(artifactDir, {recursive: true});
    const browser = await chromium.launch({channel: 'chrome'});
    try {
        const rows = [];
        const baselineOnly = process.env.ATLAS_BASELINE_REPRO === '1';
        const matrix = baselineOnly ? [['gap', 'Ctrl+wheel']] : [
            ['parser', 'Ctrl+wheel'], ['gap', 'Ctrl+wheel'], ['edge', 'Ctrl+wheel'],
            ['parser', 'CDP pinch'], ['gap', 'CDP pinch'], ['edge', 'CDP pinch'], ['outside', 'Ctrl+wheel'], ['outside', 'CDP pinch']
        ];
        if (!baselineOnly) matrix.push(['gap', 'Horizontal wheel + Ctrl+wheel']);
        for (const [kind, input] of matrix) {
            rows.push(await runCase(browser, !baselineOnly, kind, input));
        }
        if (!baselineOnly) {
            for (const input of ['Ctrl+wheel', 'CDP pinch']) rows.push(await runRightLimit(browser, input));
        }
        const traceName = baselineOnly ? 'zoom-horizontal-baseline-trace.json' : 'zoom-horizontal-fixed-trace.json';
        fs.writeFileSync(path.join(artifactDir, traceName), JSON.stringify(rows, null, 2) + '\n');
        if (baselineOnly) {
            assert.equal(rows[0].finalLod, 'Auto LOD · lod-3', 'pre-fix gap behavior reproduced');
            assert.ok(rows[0].trace.some(entry => entry.remote && !entry.hit), 'pre-fix trace shows the rejection');
            console.log('baseline gap rejection reproduced');
        } else {
            for (const outside of rows.filter(row => row.kind === 'outside')) {
                assert.ok(outside.after.scale > outside.before.scale, 'empty canvas still zooms');
            }
            console.log('horizontal zoom: linked branch cases passed; gap transitioned; outside stayed free');
        }
    } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
