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
async function settle(page) {
    await page.waitForTimeout(450);
    await page.waitForFunction(() => !window.atlasTest.editor.graph.executingCustomActions &&
        !document.documentElement.classList.contains('atlas-lod-motion'));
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

async function checkUnified(page) {
    await viewerUrl(page);
    assert.match(await lod(page).innerText(), /Auto LOD · lod-0/);
    const initial = await page.evaluate(() => {
        const g = window.atlasTest?.editor?.graph;
        const c = document.querySelector('.geDiagramContainer');
        return { x: c.clientWidth * .8, y: c.clientHeight * .8,
            sheet: Boolean(g?.getModel().getCell('atlas-sheet')) };
    });
    assert.equal(initial.sheet, true, 'unified atlas has atlas-sheet');

    const scale = () => page.evaluate(() => window.atlasTest.editor.graph.view.scale);
    const baseline = await scale();
    await lod(page).click();
    await page.waitForFunction(() => document.querySelector('[aria-label="Auto LOD"]')?.textContent === 'Manual LOD');
    await wheel(page, initial.x, initial.y, -70, 8);
    assert.ok(await scale() > 2.7, 'Manual crosses the Auto threshold');
    assert.equal(await lod(page).innerText(), 'Manual LOD');
    await wheel(page, initial.x, initial.y, 70, 8);
    await lod(page).click();
    assert.match(await lod(page).innerText(), /lod-0/);

    // Fit the active level's whole canvas, then follow its overview link.
    await page.locator('[data-atlas-sidebar] [data-atlas-action="fit"]').click();
    await settle(page);
    assert.match(await lod(page).innerText(), /Auto LOD · lod-0/);
    assert.ok(await scale() < baseline, 'whole canvas fits at a smaller scale');
    await page.locator('[data-atlas-sidebar] [data-atlas-action="overview"]').click();
    await settle(page);
    assert.match(await lod(page).innerText(), /Auto LOD · lod-0/);

    assert.ok(Math.abs(await scale() - baseline) < .02, 'overview restores the initial scale');
    await wheel(page, initial.x, initial.y, -70, 20);
    assert.match(await lod(page).innerText(), /lod-1/);
    const beforePan = await lod(page).innerText();
    const position = () => page.evaluate(() => {
        const graph = window.atlasTest.editor.graph;
        const view = graph.getView();
        return { x: view.translate.x * view.scale - graph.container.scrollLeft,
            y: view.translate.y * view.scale - graph.container.scrollTop };
    });
    const cameraBeforePan = await position();
    const canvas = page.locator('.geDiagramContainer');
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

    // Zoom outward at L0 and inward at L5: neither edge may wrap or overshoot.
    await page.locator('[data-atlas-sidebar] [data-atlas-action="overview"]').click();
    await settle(page);
    assert.match(await lod(page).innerText(), /lod-1/, 'overview action preserves the current LOD');
    await wheel(page, initial.x, initial.y, 70, 22);
    assert.match(await lod(page).innerText(), /Auto LOD · lod-0/);
    await page.locator('[data-atlas-sidebar] [data-atlas-action="overview"]').click();
    await settle(page);
    await wheel(page, initial.x, initial.y, 70, 80);
    assert.match(await lod(page).innerText(), /lod-0/, 'L0 outward edge stays at L0');
    for (let level = 1; level <= 5; level++) {
        await wheel(page, initial.x, initial.y, -70, 32);
    }
    assert.match(await lod(page).innerText(), /lod-5/);
    await wheel(page, initial.x, initial.y, -70, 80);
    assert.match(await lod(page).innerText(), /lod-5/, 'L5 inward edge stays at L5');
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
    const box = await page.locator('.geDiagramContainer').boundingBox();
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
    const secondPage = await page.locator('.geDiagramContainer').boundingBox();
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
        console.log('zoom controls: Manual, Весь слой, Обзор, pan, L0/L5 edges, demo without atlas-sheet passed');
    } finally {
        await browser.close();
    }
})().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
