const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const origin = require('../viewer-origin.cjs');

async function camera(page) {
    return page.evaluate(() => {
        const graph = window.atlasTest.editor.graph;
        const container = graph.container;
        const view = graph.getView();
        const overview = view.getState(graph.getModel().getCell('atlas-sheet'));
        const viewport = container.getBoundingClientRect();
        return {
            lod: document.querySelector('[aria-label="Auto LOD"]').textContent,
            scale: view.scale,
            left: viewport.left + overview.x - container.scrollLeft,
            top: viewport.top + overview.y - container.scrollTop,
            width: overview.width,
            height: overview.height,
            cumulativeZoom: graph.cumulativeZoomFactor,
            preview: Boolean(container.querySelector('[data-atlas-preview="incoming"]'))
        };
    });
}

async function settledCamera(page) {
    await page.waitForTimeout(320);
    await page.waitForFunction(() => !window.atlasTest.editor.graph.executingCustomActions &&
        !document.documentElement.classList.contains('atlas-lod-motion'), null, { timeout: 5000 });
    return camera(page);
}

async function zoom(page, x, y, delta, count) {
    await page.mouse.move(x, y);
    await page.keyboard.down('Control');
    try {
        for (let step = 0; step < count; step++) {
            await page.mouse.wheel(0, delta);
            await page.waitForTimeout(10);
        }
    } finally {
        await page.keyboard.up('Control');
    }
}

async function pinch(page, cdp, x, y, direction) {
    await cdp.send('Input.synthesizePinchGesture', {
        x, y, scaleFactor: direction === 'in' ? 1.85 : 0.54,
        relativeSpeed: 370, gestureSourceType: 'mouse'
    });
    await page.waitForTimeout(720);
}

async function branchFocus(page, id) {
    return page.evaluate(cellId => {
        const g = window.atlasTest.editor.graph;
        const box = g.getView().getState(g.getModel().getCell(cellId)).shape.node.getBoundingClientRect();
        return { x: Math.round(box.left + box.width / 2), y: Math.round(box.top + box.height / 2),
            visible: box.left >= 0 && box.top >= 0 && box.right <= innerWidth && box.bottom <= innerHeight };
    }, id);
}

async function worldAt(page, point) {
    return page.evaluate(({ x, y }) => {
        const g = window.atlasTest.editor.graph, v = g.getView(), c = g.container;
        const r = c.getBoundingClientRect();
        return [Math.round((x - r.left + c.scrollLeft) / v.scale - v.translate.x),
            Math.round((y - r.top + c.scrollTop) / v.scale - v.translate.y)];
    }, point);
}

async function openRemoteBranch(page, route) {
    await page.locator('[data-atlas-sidebar] [data-atlas-lod="3"]').click();
    await page.waitForFunction(() => document.querySelector('[data-atlas-sidebar] [data-atlas-lod="3"]')?.getAttribute('aria-current') === 'true');
    if (route === 'link') {
        await page.locator('[data-atlas-sidebar] [data-atlas-topic="go-application-3-2"]').click();
        await page.waitForFunction(() => !document.documentElement.classList.contains('atlas-lod-motion') &&
            !window.atlasTest.editor.graph.executingCustomActions);
    } else {
        const scrolled = await page.evaluate(() => {
            const g = window.atlasTest.editor.graph;
            const r = g.view.getState(g.model.getCell('network-receive-parser')).shape.node.getBoundingClientRect();
            const c = g.container, rect = c.getBoundingClientRect();
            const left = c.scrollLeft, top = c.scrollTop;
            c.scrollBy(r.left + r.width / 2 - rect.left - rect.width / 2,
                r.top + r.height / 2 - rect.top - rect.height / 2);
            return c.scrollLeft !== left && c.scrollTop !== top;
        });
        assert.ok(scrolled, 'canvas scrolled to the remote participant');
        await page.waitForTimeout(450);
    }
    assert.equal((await camera(page)).lod, 'Auto LOD · lod-3');
    const focus = await branchFocus(page, 'network-receive-parser');
    assert.ok(focus.visible, 'remote branch participant is visible');
    return focus;
}

async function openViewer(page, mode) {
    await page.route('**/plugins/semantic-zoom.js', async route => {
        const response = await route.fetch();
        const source = await response.text();
        await route.fulfill({ response, body: source + '\nDraw.loadPlugin(ui => window.atlasTest = ui);' });
    });
    await page.goto(origin + '/atlas/open.html?atlas=minion');
    await page.locator('#' + mode).click();
    await page.waitForFunction(() => window.atlasTest?.currentPage?.getId() === 'minion-atlas');
}

async function checkRemoteBranchGestures(browser, input, route) {
    const page = await browser.newPage({ viewport: { width: 1920, height: 1080 },
        reducedMotion: input === 'wheel' ? 'reduce' : 'no-preference' });
    try {
        await openViewer(page, 'viewer');
        const baseline = (await settledCamera(page)).scale;
        const focus = await openRemoteBranch(page, route);
        await page.mouse.move(focus.x, focus.y);
        const initial = await worldAt(page, focus);
        const cdp = await page.context().newCDPSession(page);
        const participants = { 3: 'network-receive-parser', 4: 'network-receive-buffer', 5: 'network-receive-nic' };
        for (let cycle = 0; cycle < 2; cycle++) {
            for (const [from, to] of [[3, 4], [4, 3]]) {
                const inward = to > from;
                const label = input + '/' + route + ' L' + from + '→L' + to;
                if (input === 'pinch') {
                    for (let n = 0; n < 6; n++) {
                        await pinch(page, cdp, focus.x, focus.y, inward ? 'in' : 'out');
                        if (!(await camera(page)).lod.endsWith('lod-' + from)) break;
                    }
                } else {
                    await zoom(page, focus.x, focus.y, inward ? -70 : 70, 40);
                }
                const result = await settledCamera(page);
                const world = await worldAt(page, focus);
                console.log(label, Math.round(result.scale * 100) + '%', world);
                assert.equal(result.lod, 'Auto LOD · lod-' + to, label);
                assert.equal(result.preview, false);
                assert.ok(Math.abs(result.scale - baseline * (inward ? .8 : 1)) < .085, label + ' landing scale');
                assert.ok((await branchFocus(page, participants[to])).visible, label + ' participant in frame');
                if (to === 3) {
                    assert.ok(world.every((v, i) => Math.abs(v - initial[i]) <= 4), label + ' return drift');
                }
            }
        }
        await page.locator('[data-atlas-sidebar] [data-atlas-lod="5"]').click();
        await page.waitForFunction(() => document.querySelector('[aria-label="Auto LOD"]')?.textContent === 'Auto LOD · lod-5');
        assert.equal((await camera(page)).lod, 'Auto LOD · lod-5', 'direct L3→L5 jump skips L4');
    } finally {
        await page.close();
    }
}

async function assertPreviewThreshold(page, scales, expectedPreviews, level) {
    for (const [index, scale] of scales.entries()) {
        await page.evaluate(target => {
            const graph = window.atlasTest.editor.graph;
            const view = graph.getView();
            const overview = view.getState(graph.getModel().getCell('atlas-sheet'));
            graph.fireEvent(new mxEventObject('zoomPreview', 'factor', target / view.scale,
                'x', overview.x + overview.width / 2, 'y', overview.y + overview.height / 2));
        }, scale);
        const result = await settledCamera(page);
        assert.equal(result.lod, 'Auto LOD · lod-' + level);
        assert.equal(await page.locator('[data-atlas-lod][aria-current="true"]').getAttribute('data-atlas-lod'), String(level));
        assert.equal(result.preview, expectedPreviews[index], 'preview at ' + Math.round(scale * 100) + '%');
    }
    await page.evaluate(() => window.atlasTest.editor.graph.fireEvent(new mxEventObject('zoomPreviewComplete')));
}

function assertLanding(result, expectedLevel, scale, viewport) {
    assert.equal(result.lod, 'Auto LOD · lod-' + expectedLevel);
    assert.ok(Math.abs(result.scale - scale) < 0.001, JSON.stringify(result));
    assert.ok(result.left >= -1 && result.left + result.width <= viewport.width + 1, JSON.stringify(result));
    assert.ok(result.top >= -1 && result.top + result.height <= viewport.height + 1, JSON.stringify(result));
    assert.equal(result.cumulativeZoom, 1);
    assert.equal(result.preview, false);
}

async function checkDistantBranch(page) {
    await page.evaluate(() => {
        const g = window.atlasTest.editor.graph;
        g.insertVertex(g.getModel().getCell('layer-3'), 'remote-branch-test',
            'Branch outside previous level', 2180, 8160, 680, 160);
    });
    await page.waitForFunction(() => !window.atlasTest.editor.graph.executingCustomActions);
    await page.evaluate(() => {
        const g = window.atlasTest.editor.graph;
        g.executeCustomActions([{ viewbox: {
            x: 2040, y: 8020, width: 1040, height: 570, atlasLod: 'lod-3', smooth: false
        } }]);
    });
    await page.waitForFunction(() => {
        const g = window.atlasTest.editor.graph;
        const box = g.getView().getState(g.getModel().getCell('remote-branch-test'))
            ?.shape?.node?.getBoundingClientRect();
        return box && box.width > 0 && box.height > 0 && box.left >= 0 && box.top >= 0 &&
            box.right <= innerWidth && box.bottom <= innerHeight &&
            !document.documentElement.classList.contains('atlas-lod-motion');
    }, null, {timeout: 4000});
    assert.equal((await camera(page)).lod, 'Auto LOD · lod-3');
}

async function check(browser, width, mode, reducedMotion) {
    const viewport = { width, height: 808 };
    const page = await browser.newPage({ viewport, reducedMotion });
    try {
        await openViewer(page, mode);
        let result = await settledCamera(page);
        const overviewScale = result.scale;
        const deeperScale = overviewScale * 0.8;
        assertLanding(result, 0, overviewScale, viewport);

        for (let level = 1; level <= 5; level++) {
            const x = Math.round(result.left + result.width * .87);
            const y = Math.round(result.top + result.height * .83);
            await zoom(page, x, y, -70, 20);
            result = await settledCamera(page);
            assertLanding(result, level, deeperScale, viewport);
        }

        const x = Math.round(result.left + result.width * .35);
        const y = Math.round(result.top + result.height * .45);
        if (width >= 1280 && reducedMotion !== 'reduce') {
            await assertPreviewThreshold(page, [0.49, 0.31, 0.29, 0.31], [false, false, true, false], 5);
        }
        await zoom(page, x, y, 70, 20);
        result = await settledCamera(page);
        assert.equal(result.lod, 'Auto LOD · lod-4');
        assert.equal(result.preview, false);
        await zoom(page, x, y, 70, 12);
        result = await settledCamera(page);
        assertLanding(result, 3, overviewScale, viewport);

        if (reducedMotion !== 'reduce') {
            await assertPreviewThreshold(page, [1.6, 1.79, 1.81, 1.79], [false, false, true, false], 3);
        }

        await page.locator('[data-atlas-sidebar] [data-atlas-lod="5"]').click();
        await page.waitForFunction(() => !document.documentElement.classList.contains('atlas-lod-motion') &&
            document.querySelector('[aria-label="Auto LOD"]')?.textContent === 'Auto LOD · lod-5');
        result = await settledCamera(page);
        assertLanding(result, 5, deeperScale, viewport);

        await page.locator('[data-atlas-sidebar] [data-atlas-action="fit"]').click();
        result = await settledCamera(page);
        assert.equal(result.lod, 'Auto LOD · lod-5');
        assert.ok(result.scale < deeperScale, 'Whole layer must include the remote branches');
        assert.ok((await branchFocus(page, 'cpu-logic-alu')).visible, 'far edge of L5');
        await page.locator('[data-atlas-sidebar] [data-atlas-action="overview"]').click();
        await page.waitForTimeout(550);
        result = await settledCamera(page);
        assertLanding(result, 5, overviewScale, viewport);

        await checkDistantBranch(page);
        console.log(mode + ' at ' + width + 'px (' + reducedMotion + ' motion): wheel, local zoom and distant branch passed');
    } finally {
        await page.close();
    }
}

(async () => {
    const browser = await chromium.launch({ channel: 'chrome' });
    try {
        await checkRemoteBranchGestures(browser, 'wheel', 'link');
        await checkRemoteBranchGestures(browser, 'pinch', 'scrolled');
        await check(browser, 610, 'properties', 'no-preference');
        await check(browser, 1280, 'viewer', 'no-preference');
        await check(browser, 610, 'viewer', 'reduce');
    } finally {
        await browser.close();
    }
})().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
