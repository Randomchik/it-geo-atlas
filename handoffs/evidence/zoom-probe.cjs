'use strict';
// Read-only baseline. The probe reports what happened, not a pass/fail for a future fix.
const { chromium } = require('playwright');
const { createHash } = require('node:crypto');
const assert = require('node:assert/strict');
const origin = require('../../viewer-origin.cjs');
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const viewport = { width: 1920, height: 1080 };

async function measure(browser, branch, direction) {
    const page = await browser.newPage({ viewport });
    page.setDefaultTimeout(6500);
    let plugin;
    await page.route('**/plugins/semantic-zoom.js', async route => {
        const response = await route.fetch();
        const source = await response.body();
        plugin = sha(source);
        await route.fulfill({ response, body: source.toString() + '\nDraw.loadPlugin(ui => window.atlasProbe = ui);' });
    });
    await page.goto(origin + '/atlas/open.html');
    const xml = page.waitForResponse(r => r.url() === origin + '/atlas/minion-runner-atlas.drawio');
    await page.locator('#viewer').click();
    const map = sha(await (await xml).body());
    await page.waitForFunction(() => window.atlasProbe?.currentPage?.getId() === 'minion-atlas');
    for (const id of branch ? ['nav-3', 'network-receive-entry'] : ['nav-3']) {
        const el = await page.evaluateHandle(uid => {
            const g = window.atlasProbe.editor.graph;
            const s = g.view.getState(g.model.getCell(uid));
            return s?.text?.node?.querySelector('foreignObject div div div') || s?.shape?.node;
        }, id);
        assert.ok(el.asElement(), id);
        await el.asElement().click();
        await el.dispose();
        await page.waitForTimeout(850);
    }
    const target = branch ? 'network-receive-buffer' : 'host-process';
    const focus = await page.evaluate(id => {
        const g = window.atlasProbe.editor.graph;
        const r = g.view.getState(g.model.getCell(id)).shape.node.getBoundingClientRect();
        return { x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) };
    }, target);
    assert.ok(focus.x > 0 && focus.x < viewport.width && focus.y > 0 && focus.y < viewport.height);
    async function sample() {
        return page.evaluate(({ x, y }) => {
            const g = window.atlasProbe.editor.graph, v = g.view, c = g.container;
            const r = c.getBoundingClientRect();
            const worldX = (x - r.left + c.scrollLeft) / v.scale - v.translate.x;
            const worldY = (y - r.top + c.scrollTop) / v.scale - v.translate.y;
            const overview = g.model.getGeometry(g.model.getCell('atlas-sheet'));
            const nav = v.getState(g.model.getCell('nav-3'))?.shape?.node?.getBoundingClientRect();
            return { lod: document.querySelector('[aria-label="Auto LOD"]').textContent,
                percent: Math.round(v.scale * 100), world: [Math.round(worldX), Math.round(worldY)],
                inOverview: mxUtils.contains(overview, worldX, worldY),
                navVisible: !!nav && nav.right > 0 && nav.left < innerWidth && nav.bottom > 0 && nav.top < innerHeight };
        }, focus);
    }
    const series = [await sample()];
    assert.ok(series[0].lod.endsWith('lod-3'));
    await page.mouse.move(focus.x, focus.y);
    const cdp = await page.context().newCDPSession(page);
    for (let n = 0; n < 6; n++) {
        await cdp.send('Input.synthesizePinchGesture', { ...focus, scaleFactor: direction === 'in' ? 1.85 : 0.54,
            relativeSpeed: 370, gestureSourceType: 'mouse' });
        await page.waitForTimeout(720);
        const state = await sample();
        series.push(state);
        if (state.lod !== series[0].lod || state.percent >= 390 || state.percent <= 13) break;
    }
    await page.close();
    return { target, direction, focus, map, plugin, series };
}

(async () => {
    const browser = await chromium.launch({ channel: 'chrome' });
    try {
        const cases = [];
        for (const direction of ['in', 'out']) {
            for (const branch of [false, true]) cases.push(await measure(browser, branch, direction));
        }
        console.log(JSON.stringify({ origin, viewport, gesture: 'Chrome DevTools Protocol synthetic pinch', cases }, null, 2));
    } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
