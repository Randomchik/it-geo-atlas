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

async function openRemoteBranch(page, route, sidebarZero = false) {
    if (sidebarZero) {
        const topic = route === 'link' ? 'go-application-3-2' : 'nav-3';
        await page.evaluate(topic => {
            const g = window.atlasTest.editor.graph;
            const link = g.getLinkForCell(g.getModel().getCell(topic));
            g.executeCustomActions(JSON.parse(link.slice('data:action/json,'.length)).actions);
        }, topic);
        await page.waitForFunction(() => {
            const g=window.atlasTest.editor.graph;
            const box=g.getView().getState(g.getModel().getCell('network-receive-parser'))?.shape?.node?.getBoundingClientRect();
            return document.querySelector('[aria-label="Auto LOD"]')?.textContent==='Auto LOD · lod-3' &&
                !g.executingCustomActions && box && box.width>0 && box.height>0;
        });
    } else {
        await page.locator('[data-atlas-sidebar] [data-atlas-lod="3"]').click();
        await page.waitForFunction(() => document.querySelector('[data-atlas-sidebar] [data-atlas-lod="3"]')?.getAttribute('aria-current') === 'true');
    }
    if (route === 'link' && !sidebarZero) {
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

async function openViewer(page, mode, sidebarZero = false) {
    await page.route('**/plugins/semantic-zoom.js', async route => {
        const response = await route.fetch();
        const source = await response.text();
        await route.fulfill({ response, body: source + '\nDraw.loadPlugin(ui => window.atlasTest = ui);' });
    });
    await page.goto(origin + '/atlas/open.html?atlas=minion' + (sidebarZero ? '&sidebar=0' : ''));
    await page.locator('#' + mode).click();
    await page.waitForFunction(() => window.atlasTest?.currentPage?.getId() === 'minion-atlas');
}

async function checkRemoteBranchGestures(browser, input, route) {
    const page = await browser.newPage({ viewport: { width: 1920, height: 1080 },
        reducedMotion: input === 'wheel' ? 'reduce' : 'no-preference' });
    try {
        await openViewer(page, 'viewer', true);
        const baseline = (await settledCamera(page)).scale;
        const focus = await openRemoteBranch(page, route, true);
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
        await page.evaluate(() => {
            const g = window.atlasTest.editor.graph;
            const link = g.getLinkForCell(g.getModel().getCell('go-hardware-5-1'));
            g.executeCustomActions(JSON.parse(link.slice('data:action/json,'.length)).actions);
        });
        await page.waitForFunction(() => document.querySelector('[aria-label="Auto LOD"]')?.textContent === 'Auto LOD · lod-5');
        assert.equal((await camera(page)).lod, 'Auto LOD · lod-5', 'direct L3→L5 jump skips L4');
    } finally {
        await page.close();
    }
}

async function worldState(page) {
    return page.evaluate(() => {
        const c = document.querySelector('.atlas-world');
        if (!c) throw new Error('Main viewer is missing .atlas-world');
        return {lod:document.querySelector('[aria-label="Auto LOD"]')?.textContent,
            scale:window.atlasTest.editor.graph.view.scale,hit:c.dataset.hit,
            map:Number(getComputedStyle(c).getPropertyValue('--map')),
            detail:Number(getComputedStyle(c).getPropertyValue('--detail'))};
    });
}

async function worldCellPoint(page, id) {
    return page.evaluate(id => {
        const g=window.atlasTest.editor.graph;
        const state=g.getView().getState(g.getModel().getCell(id));
        const box=(state?.shape?.node || state?.text?.node)?.getBoundingClientRect();
        if(!box || box.width<2 || box.height<2) throw new Error(id+' has no visible bounds');
        return {x:box.left+box.width/2,y:box.top+box.height/2};
    },id);
}

async function waitWorld(page, level, hit) {
    await page.waitForTimeout(470);
    const state=await worldState(page);
    assert.equal(state.lod,'Auto LOD · lod-'+level);
    assert.equal(state.hit,hit);
    return state;
}

async function worldWheel(page, point, direction, count=8) {
    await zoom(page,point.x,point.y,direction==='in'?-70:70,count);
    await page.waitForTimeout(470);
    return worldState(page);
}

async function checkWorldWheel(browser) {
    const page=await browser.newPage({viewport:{width:1920,height:1080},reducedMotion:'reduce'});
    try {
        await openViewer(page,'viewer');
        await page.waitForFunction(()=>!!document.querySelector('.atlas-world'));
        await page.locator('[data-atlas-sidebar] [data-atlas-lod="3"]').click();
        let state=await waitWorld(page,3,'map');
        const application=await worldCellPoint(page,'pin-application.3/2');
        state=await worldWheel(page,application,'in');
        assert.equal(state.lod,'Auto LOD · lod-3','one gesture resolves L3 without skipping its details');
        assert.equal(state.hit,'detail');
        assert.ok(state.map<.01 && state.detail>.99,'L3 map/detail opacity settles on detail');

        const parser=await worldCellPoint(page,'network-receive-parser');
        state=await worldWheel(page,parser,'in');
        assert.equal(state.lod,'Auto LOD · lod-4','the next zoom opens L4');
        assert.equal(state.hit,'map');
        const socketMap=await worldCellPoint(page,'pin-network.4/1');
        assert.ok(Math.hypot(socketMap.x-parser.x,socketMap.y-parser.y)<7,
            'L4 network pin lands under the parser zoom focus');

        state=await worldWheel(page,socketMap,'in');
        assert.equal(state.lod,'Auto LOD · lod-4');
        assert.equal(state.hit,'detail','L4 map resolves to its details before the next level');
        assert.ok(state.map<.01 && state.detail>.99);
        const buffer=await worldCellPoint(page,'network-receive-buffer');
        state=await worldWheel(page,buffer,'in');
        assert.equal(state.lod,'Auto LOD · lod-5','the L4 buffer portal opens L5');
        assert.equal(state.hit,'map');
        const nicMap=await worldCellPoint(page,'pin-network.5/1');
        assert.ok(Math.hypot(nicMap.x-buffer.x,nicMap.y-buffer.y)<7,
            'L5 network pin lands under the receive-buffer focus');
        state=await worldWheel(page,nicMap,'in');
        assert.equal(state.lod,'Auto LOD · lod-5');
        assert.equal(state.hit,'detail','NIC appears as L5 detail');
        assert.ok(state.map<.01 && state.detail>.99);

        state=await worldWheel(page,nicMap,'out');
        assert.equal(state.lod,'Auto LOD · lod-5');
        assert.equal(state.hit,'map');
        state=await worldWheel(page,buffer,'out');
        assert.equal(state.lod,'Auto LOD · lod-4');
        assert.equal(state.hit,'detail');
        state=await worldWheel(page,socketMap,'out');
        assert.equal(state.lod,'Auto LOD · lod-4');
        assert.equal(state.hit,'map');
        state=await worldWheel(page,parser,'out');
        assert.equal(state.lod,'Auto LOD · lod-3');
        assert.equal(state.hit,'detail');
        state=await worldWheel(page,application,'out');
        assert.equal(state.lod,'Auto LOD · lod-3');
        assert.equal(state.hit,'map');
        console.log('world wheel: L3 map/detail → L4 map/detail → L5 map/detail and reverse passed');
    } finally { await page.close(); }
}

async function worldPinch(page, cdp, point, direction) {
    await cdp.send('Input.synthesizePinchGesture',{x:point.x,y:point.y,
        scaleFactor:direction==='in'?1.55:.65,relativeSpeed:220,gestureSourceType:'mouse'});
    await page.waitForTimeout(560);
}

async function checkWorldPinch(browser) {
    const page=await browser.newPage({viewport:{width:1920,height:1080},reducedMotion:'reduce'});
    const cdp=await page.context().newCDPSession(page);
    try {
        await openViewer(page,'viewer');
        await page.waitForFunction(()=>!!document.querySelector('.atlas-world'));
        await page.locator('[data-atlas-sidebar] [data-atlas-lod="3"]').click();
        await waitWorld(page,3,'map');
        const point=await worldCellPoint(page,'pin-application.3/2');
        for(let i=0;i<4 && (await worldState(page)).hit==='map';i++) await worldPinch(page,cdp,point,'in');
        assert.equal((await worldState(page)).lod,'Auto LOD · lod-3');
        assert.equal((await worldState(page)).hit,'detail','pinch changes the level map into details');
        const parser=await worldCellPoint(page,'network-receive-parser');
        for(let i=0;i<5 && (await worldState(page)).lod==='Auto LOD · lod-3';i++) await worldPinch(page,cdp,parser,'in');
        const landing=await waitWorld(page,4,'map');
        const pin=await worldCellPoint(page,'pin-network.4/1');
        assert.ok(Math.hypot(pin.x-parser.x,pin.y-parser.y)<8,'pinch landing keeps the L4 pin under its focus');
        console.log('world pinch: L3 map/detail → L4 map passed at',Math.round(landing.scale*100)+'%');
    } finally { await cdp.detach(); await page.close(); }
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
        const activeButton=page.locator('[data-atlas-lod][aria-current="true"]');
        if(await activeButton.count()) assert.equal(await activeButton.getAttribute('data-atlas-lod'),String(level));
        assert.equal(result.preview, expectedPreviews[index], 'preview at ' + Math.round(scale * 100) + '%');
    }
    await page.evaluate(() => window.atlasTest.editor.graph.fireEvent(new mxEventObject('zoomPreviewComplete')));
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

async function clickCell(page, id, level) {
    const point=await page.evaluate(cellId=>{
        const g=window.atlasTest.editor.graph;
        const state=g.getView().getState(g.getModel().getCell(cellId));
        const node=state?.text?.node || state?.shape?.node;
        const box=node?.getBoundingClientRect();
        if(!box || box.width<2 || box.height<2 || box.right<0 || box.bottom<0 || box.left>innerWidth || box.top>innerHeight)
            throw new Error(cellId+' has no visible button bounds');
        return {x:box.left+box.width/2,y:box.top+box.height/2};
    },id);
    await page.mouse.click(point.x,point.y);
    await page.waitForFunction(n=>document.querySelector('[aria-label="Auto LOD"]')?.textContent==='Auto LOD · lod-'+n,level);
    return settledCamera(page);
}

async function check(browser, width, reducedMotion) {
    const viewport = { width, height: 808 };
    const page = await browser.newPage({ viewport, reducedMotion });
    try {
        await openViewer(page, 'viewer', true);
        await settledCamera(page);
        await clickCell(page,'go-application-0-1',0);
        for(const [id,level] of [
            ['link-application-0-1--application-1-1',1],
            ['link-application-1-1--application-2-2',2],
            ['link-application-2-2--application-3-1',3],
            ['link-application-3-1--application-3-2',3],
            ['link-application-3-2--network-4-1',4],
            ['link-network-4-1--network-5-1',5],
            ['link-network-5-1--network-4-1',4],
            ['link-network-4-1--application-3-2',3]
        ]) await clickCell(page,id,level);
        if(width>=1280 && reducedMotion!=='reduce') {
            await assertPreviewThreshold(page,[1.6,1.79,1.81,1.79],[false,false,true,false],3);
        }
        await checkDistantBranch(page);
        console.log('legacy buttons at '+width+'px ('+reducedMotion+' motion): L0→L5→L3 routes, preview, distant branch passed');
    } finally {
        await page.close();
    }
}

(async () => {
    const browser = await chromium.launch({ channel: 'chrome' });
    try {
        await checkRemoteBranchGestures(browser, 'wheel', 'link');
        await checkRemoteBranchGestures(browser, 'pinch', 'scrolled');
        await checkWorldWheel(browser);
        await checkWorldPinch(browser);
        await check(browser, 610, 'no-preference');
        await check(browser, 1280, 'no-preference');
        await check(browser, 610, 'reduce');
    } finally {
        await browser.close();
    }
})().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
