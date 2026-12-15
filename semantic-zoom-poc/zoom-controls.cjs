const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const origin = require('../viewer-origin.cjs');
const viewerUrl = async (page, map = 'minion') => {
    await page.goto(origin + '/atlas/open.html?atlas=' + map);
    const href = await page.locator('#viewer').getAttribute('href');
    await page.route('**/plugins/semantic-zoom.js', async route => {
        const response = await route.fetch();
        const source = await response.text();
        await route.fulfill({ response, body: source + '\nDraw.loadPlugin(ui => window.atlasTest = ui);' });
    });
    await page.goto(new URL(href, page.url()).href);
    await page.waitForFunction(() => window.atlasTest?.currentPage &&
        document.querySelector('[aria-label="Auto LOD"]')?.textContent.includes('lod-0'));
    await page.waitForTimeout(500);
};
const lod = page => page.locator('[aria-label="Auto LOD"]');
const world = page => page.locator('.atlas-world');
async function settle(page) {
    await page.waitForTimeout(450);
    await page.waitForFunction(() => !window.atlasTest.editor.graph.executingCustomActions &&
        !document.documentElement.classList.contains('atlas-lod-motion'));
}

async function checkFiveHundredPercentAtL5(page) {
    assert.match(await lod(page).innerText(), /Auto LOD · lod-5/);
    await world(page).waitFor();
    await page.locator('[data-atlas-sidebar] [data-atlas-topic="go-network-5-1"]').click();
    await page.waitForFunction(() => document.querySelector('.atlas-world')?.dataset.hit === 'detail');
    await settle(page);
    const point = await page.evaluate(() => {
        const g = window.atlasTest.editor.graph;
        const state = g.getView().getState(g.getModel().getCell('network-receive-nic'));
        const box = state?.shape?.node?.getBoundingClientRect();
        if (!box || box.width < 2 || box.height < 2) throw new Error('L5 NIC cell is not visible');
        return {x: box.left + box.width / 2, y: box.top + box.height / 2};
    });
    const worldAtPoint = () => page.evaluate(point => {
        const g = window.atlasTest.editor.graph, v = g.getView(), c = g.container, r = c.getBoundingClientRect();
        return {x: (point.x - r.left + c.scrollLeft) / v.scale - v.translate.x,
            y: (point.y - r.top + c.scrollTop) / v.scale - v.translate.y};
    }, point);
    await wheel(page, point.x, point.y, -70, 80);
    const cap = await page.evaluate(() => window.atlasTest.editor.graph.view.scale);
    assert.ok(cap <= 5.0001, 'L5 content zoom is capped at 500%');
    assert.ok(cap >= 4.99, 'L5 content can reach 500%');
    assert.match(await lod(page).innerText(), /lod-5/, 'L5 content zoom does not change LOD');
    assert.equal(await world(page).getAttribute('data-hit'), 'detail');
    const anchor = await worldAtPoint();
    await wheel(page, point.x, point.y, -70, 20);
    const repeated = await page.evaluate(() => window.atlasTest.editor.graph.view.scale);
    assert.ok(repeated <= 5.0001 && Math.abs(repeated - cap) < 1e-4,
        'repeated L5 zoom-in stays at the 500% ceiling');
    const repeatedAnchor = await worldAtPoint();
    assert.ok(Math.hypot(anchor.x - repeatedAnchor.x, anchor.y - repeatedAnchor.y) < 1,
        'L5 zoom anchor stays stable at the ceiling');
    await wheelRaw(page, point.x, point.y, 70, 1, 180);
    const reversed = await page.evaluate(() => window.atlasTest.editor.graph.view.scale);
    assert.ok(reversed < repeated, 'first L5 reverse gesture immediately zooms out');
    assert.ok(reversed <= 5.0001, 'L5 reverse remains at or below 500%');
    assert.match(await lod(page).innerText(), /lod-5/, 'reverse gesture keeps L5 active');
    assert.equal(await world(page).getAttribute('data-hit'), 'detail', 'reverse zoom stays in L5 detail');
    return {point, cap, repeated, reversed};
}

async function emptyWorldPoint(page, level) {
    return page.evaluate(level => {
        const g = window.atlasTest.editor.graph, v = g.getView(), c = g.container;
        const map = g.getModel().getCell('map-' + level);
        const index = map?.children.find(cell => cell.getAttribute('atlasIndex'));
        if (!index) throw new Error('Missing atlas-world index for L' + level);
        const p = JSON.parse(index.getAttribute('atlasIndex'));
        const r = c.getBoundingClientRect();
        for (let y = p.bounds.y + 120; y < p.bounds.y + p.bounds.height - 120; y += 90) {
            for (let x = p.bounds.x + 120; x < p.bounds.x + p.bounds.width - 120; x += 90) {
                if (p.topics.some(t => x >= t.box.x && x <= t.box.x + t.box.width &&
                    y >= t.box.y && y <= t.box.y + t.box.height)) continue;
                const point = {x:r.left + (x + v.translate.x) * v.scale - c.scrollLeft,
                    y:r.top + (y + v.translate.y) * v.scale - c.scrollTop};
                if (point.x >= r.left + 8 && point.x <= r.right - 8 &&
                    point.y >= r.top + 8 && point.y <= r.bottom - 8) return point;
            }
        }
        throw new Error('No empty in-bounds point found on L' + level);
    }, level);
}

async function cellCenter(page, id) {
    return page.evaluate(id => {
        const g = window.atlasTest.editor.graph;
        const state = g.getView().getState(g.getModel().getCell(id));
        const box = (state?.shape?.node || state?.text?.node)?.getBoundingClientRect();
        if (!box || box.width < 2 || box.height < 2) throw new Error(id + ' has no visible geometry');
        return {x:box.left+box.width/2,y:box.top+box.height/2};
    }, id);
}

async function checkEmptyFieldCap(page) {
    await page.locator('[data-atlas-sidebar] [data-atlas-lod="5"]').click();
    await page.waitForFunction(() => document.querySelector('[aria-label="Auto LOD"]')?.textContent === 'Auto LOD · lod-5' &&
        document.querySelector('.atlas-world')?.dataset.hit === 'map');
    await settle(page);
    const point = await emptyWorldPoint(page, 5);
    const before = await page.evaluate(() => window.atlasTest.editor.graph.view.scale);
    await wheel(page, point.x, point.y, -70, 8);
    const detailScale = await page.evaluate(() => window.atlasTest.editor.graph.view.scale);
    assert.ok(detailScale > before, 'empty world zoom reaches the detail scale');
    assert.equal(await world(page).getAttribute('data-hit'), 'detail', 'first gesture stops at L5 detail');
    assert.equal(await lod(page).innerText(), 'Auto LOD · lod-5', 'map-to-detail keeps L5 selected');
    await wheel(page, point.x, point.y, -70, 80);
    const capped = await page.evaluate(() => window.atlasTest.editor.graph.view.scale);
    assert.ok(capped > detailScale, 'a second gesture continues zooming in empty detail space');
    assert.ok(capped >= 4.99 && capped <= 5.0001,
        `empty world space reaches but does not exceed 500% (${before.toFixed(3)} → ${capped.toFixed(3)})`);
    assert.equal(await lod(page).innerText(), 'Auto LOD · lod-5', 'empty world zoom does not cross levels');
    const hit = await world(page).getAttribute('data-hit');
    assert.ok(hit === 'map' || hit === 'detail', 'empty world zoom keeps a valid hit mode');
    await wheelRaw(page, point.x, point.y, 70, 1, 180);
    const reverse = await page.evaluate(() => window.atlasTest.editor.graph.view.scale);
    assert.ok(reverse < capped, 'first reverse input immediately leaves the empty-field ceiling');
    assert.equal(await lod(page).innerText(), 'Auto LOD · lod-5');
    return {point, before, capped, reverse};
}

async function wheel(page, x, y, delta, count = 18) {
    await page.mouse.move(x, y);
    await page.keyboard.down('Control');
    try {
        for (let i = 0; i < count; i++) {
            await page.mouse.wheel(0, delta);
            await page.waitForTimeout(8);
        }
    } finally {
        await page.keyboard.up('Control');
    }
    await settle(page);
}

async function wheelRaw(page, x, y, delta, count = 1, settleMs = 180) {
    await page.mouse.move(x, y);
    await page.keyboard.down('Control');
    try {
        for (let i = 0; i < count; i++) {
            await page.mouse.wheel(0, delta);
            await page.waitForTimeout(8);
        }
    } finally {
        await page.keyboard.up('Control');
    }
    await page.waitForTimeout(settleMs);
}

async function checkUnified(page) {
    await viewerUrl(page);
    assert.match(await lod(page).innerText(), /Auto LOD · lod-0/);
    await world(page).waitFor();
    const initial = await page.evaluate(() => {
        const g = window.atlasTest?.editor?.graph;
        const c = document.querySelector('.atlas-world');
        const r = c.getBoundingClientRect();
        return { x: r.left + r.width * .8, y: r.top + r.height * .8,
            sheet: Boolean(g?.getModel().getCell('atlas-sheet')) };
    });
    assert.equal(initial.sheet, true, 'unified atlas has atlas-sheet');

    const scale = () => page.evaluate(() => window.atlasTest.editor.graph.view.scale);
    const baseline = await scale();
    await lod(page).click();
    await page.waitForFunction(() => document.querySelector('[aria-label="Auto LOD"]')?.textContent === 'Manual LOD');
    await page.waitForFunction(() => !document.querySelector('.atlas-world'));
    await wheel(page, initial.x, initial.y, -70, 8);
    const manualScale = await scale();
    assert.ok(manualScale > baseline * 2.5,
        `Manual zoom keeps scaling past the Auto threshold (${baseline.toFixed(3)} → ${manualScale.toFixed(3)})`);
    assert.equal(await lod(page).innerText(), 'Manual LOD');
    await wheel(page, initial.x, initial.y, 70, 8);
    await lod(page).click();
    await page.waitForFunction(() => document.querySelector('.atlas-world')?.dataset.hit === 'map' &&
        document.querySelector('[aria-label="Auto LOD"]')?.textContent === 'Auto LOD · lod-0');
    await settle(page);

    // Fit opens the remembered topic detail; overview returns to its level map.
    await page.locator('[data-atlas-sidebar] [data-atlas-action="fit"]').click();
    await page.waitForFunction(() => document.querySelector('.atlas-world')?.dataset.hit === 'detail');
    assert.match(await lod(page).innerText(), /Auto LOD · lod-0/);
    await page.locator('[data-atlas-sidebar] [data-atlas-action="overview"]').click();
    await page.waitForFunction(() => document.querySelector('.atlas-world')?.dataset.hit === 'map');
    await settle(page);
    assert.equal((await lod(page).innerText()), 'Auto LOD · lod-0');
    assert.ok(Math.abs(await scale() - baseline) < .02, 'overview restores the initial scale');

    await wheel(page,initial.x,initial.y,70,80);
    assert.equal(await lod(page).innerText(),'Auto LOD · lod-0','L0 outward edge stays at L0');
    assert.equal(await world(page).getAttribute('data-hit'),'map');
    assert.ok(Math.abs(await scale()-baseline)<.02,'L0 outward edge does not undershoot its fit scale');

    const overviewSpot = await cellCenter(page, 'pin-application.0/1');
    await wheel(page, overviewSpot.x, overviewSpot.y, -70, 8);
    assert.equal(await lod(page).innerText(), 'Auto LOD · lod-0', 'first zoom stays on L0 while map resolves into detail');
    assert.equal(await world(page).getAttribute('data-hit'), 'detail');
    await wheel(page, overviewSpot.x, overviewSpot.y, -70, 8);
    assert.equal(await lod(page).innerText(), 'Auto LOD · lod-1', 'next zoom opens L1 map');
    assert.equal(await world(page).getAttribute('data-hit'), 'map');
    const beforePan = await lod(page).innerText();
    const position = () => page.evaluate(() => {
        const graph = window.atlasTest.editor.graph;
        const view = graph.getView();
        return { x: view.translate.x * view.scale - graph.container.scrollLeft,
            y: view.translate.y * view.scale - graph.container.scrollTop };
    });
    const cameraBeforePan = await position();
    const canvas = world(page);
    const box = await canvas.boundingBox();
    const px = box.x + box.width * .48;
    const py = box.y + box.height * .20;
    await page.mouse.move(px, py);
    await page.mouse.down({ button: 'middle' });
    await page.mouse.move(px - 110, py - 70, { steps: 6 });
    await page.mouse.up({ button: 'middle' });
    await settle(page);
    assert.equal(await lod(page).innerText(), beforePan, 'panning does not change LOD');
    const cameraAfterPan = await position();
    assert.ok(Math.abs(cameraAfterPan.x - cameraBeforePan.x) + Math.abs(cameraAfterPan.y - cameraBeforePan.y) > 1,
        'middle-button drag pans the canvas');

    await page.locator('[data-atlas-sidebar] [data-atlas-lod="5"]').click();
    await page.waitForFunction(() => document.querySelector('.atlas-world')?.dataset.hit === 'map' &&
        document.querySelector('[aria-label="Auto LOD"]')?.textContent === 'Auto LOD · lod-5');
    await checkEmptyFieldCap(page);
    await page.locator('[data-atlas-sidebar] [data-atlas-lod="5"]').click();
    await page.waitForFunction(() => document.querySelector('.atlas-world')?.dataset.hit === 'map');
    assert.match(await lod(page).innerText(), /lod-5/);
    await checkFiveHundredPercentAtL5(page);
}

async function checkDemo(page) {
    await viewerUrl(page, 'demo');
    const state = await page.evaluate(() => {
        const g = window.atlasTest?.editor?.graph;
        return { hasSheet: Boolean(g?.getModel().getCell('atlas-sheet')),
            levels: Array.from({ length: g?.getModel().getChildCount(g.getModel().getRoot()) || 0 }, (_, i) =>
                g.getModel().getChildAt(g.getModel().getRoot(), i)?.value).filter(v => /^lod-/.test(v || '')) };
    });
    assert.equal(state.hasSheet, false, 'demo intentionally has no atlas-sheet');
    assert.ok(state.levels.length >= 2, 'demo provides multiple LOD levels');
    assert.match(await lod(page).innerText(), /Auto LOD · lod-0/);
    const box = await page.evaluate(() => {
        const r=window.atlasTest.editor.graph.container.getBoundingClientRect();
        return {x:r.x,y:r.y,width:r.width,height:r.height};
    });
    await wheel(page, box.x + box.width * .8, box.y + box.height * .8, -70, 18);
    const firstDemoLevel = (await lod(page).innerText()).match(/lod-\d+/)?.[0];
    assert.ok(state.levels.includes(firstDemoLevel) && firstDemoLevel !== 'lod-0',
        'LOD works without atlas-sheet and stays on an available layer');

    await page.evaluate(() => window.atlasTest.editor.graph.executeCustomActions([
        { open: 'data:page/id,page-check' }
    ]));
    await page.waitForFunction(() => window.atlasTest.currentPage?.getId() === 'page-check');
    const skipped = await page.evaluate(() => {
        const g = window.atlasTest.editor.graph;
        return {
            hasSheet: Boolean(g.getModel().getCell('atlas-sheet')),
            levels: Array.from({ length: g.getModel().getChildCount(g.getModel().getRoot()) }, (_, i) =>
                g.getModel().getChildAt(g.getModel().getRoot(), i)?.value).filter(v => /^lod-/.test(v || ''))
        };
    });
    assert.equal(skipped.hasSheet, false, 'second demo page also lacks atlas-sheet');
    assert.deepEqual(skipped.levels.sort(), ['lod-0', 'lod-2'], 'second demo page intentionally skips LOD 1');
    assert.match(await lod(page).innerText(), /lod-0/);
    const secondPage = await page.evaluate(() => {
        const r=window.atlasTest.editor.graph.container.getBoundingClientRect();
        return {x:r.x,y:r.y,width:r.width,height:r.height};
    });
    await wheel(page, secondPage.x + secondPage.width * .8, secondPage.y + secondPage.height * .8, -70, 24);
    assert.match(await lod(page).innerText(), /lod-2/, 'navigation skips absent LOD 1');
}

(async () => {
    const browser = await chromium.launch({ channel: 'chrome' });
    try {
        const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
        await checkUnified(page);
        await checkDemo(page);
        await page.close();
        console.log('zoom controls: Manual, fit/overview, L0 edge, map/detail, empty-space and NIC 500% limits, fast reverse, demo passed');
    } finally {
        await browser.close();
    }
})().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
