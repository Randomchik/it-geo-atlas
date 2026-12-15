'use strict';
const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require('playwright');
const origin = require('../viewer-origin.cjs');

async function route(page, mode) {
    const panel = page.locator('[data-atlas-sidebar]:visible');
    const action = name => panel.locator('[data-atlas-action="' + name + '"]');
    const topic = id => panel.locator('[data-atlas-topic="go-' + id + '"]');
    const level = n => panel.locator('[data-atlas-lod="' + n + '"]');
    const label = text => page.locator('foreignObject').getByText(text).first();
    const capture = async name => {
        if (process.env.ATLAS_EXPORT_DIR) await page.screenshot({
            path: path.join(process.env.ATLAS_EXPORT_DIR, mode + '-' + name + '.png')
        });
    };
    async function settled(n) {
        await level(n).and(page.locator('[aria-current="true"]')).waitFor();
        await page.waitForTimeout(900);
        assert.equal(await panel.locator('[data-atlas-lod][aria-current="true"]').count(), 1);
        assert.equal(await page.getByLabel('Auto LOD', {exact:true}).textContent(), 'Auto LOD · lod-' + n);
    }
    async function settledActive() {
        await page.waitForFunction(() => !document.documentElement.classList.contains('atlas-lod-motion') &&
            !window.atlasTest?.editor?.graph?.executingCustomActions);
        await page.waitForTimeout(600);
    }
    async function point(text) {
        const box = await label(text).boundingBox();
        const p = {x:box.x + box.width / 2, y:box.y + box.height / 2};
        assert.ok(await page.evaluate(({x,y}) => !!document.elementFromPoint(x,y)?.closest('svg'), p),
            text + ' is visible on the canvas at ' + JSON.stringify(p));
        return p;
    }
    async function markerPoint(source) {
        const target = marker(source);
        await target.waitFor({state:'visible'});
        const box = await target.boundingBox();
        assert.ok(box && box.width > 0 && box.height > 0, source + ' marker has visible geometry');
        return {x:box.x + box.width/2,y:box.y + box.height/2};
    }
    const spot = address => page.locator('.atlas-world [data-spot="' + address + '"]');
    async function spotPoint(address) {
        const target = spot(address);
        await target.waitFor({state:'visible'});
        const box = await target.boundingBox();
        assert.ok(box && box.width > 0 && box.height > 0, address + ' map spot has visible geometry');
        return {x:box.x + box.width/2,y:box.y + box.height/2};
    }
    async function zoom(p, delta, n) {
        await page.mouse.move(p.x,p.y);
        await page.keyboard.down('Control');
        try {
            for (let i = 0; i < 8; i++) {
                await page.mouse.wheel(0,delta);
                await page.waitForTimeout(24);
            }
        } finally {
            await page.keyboard.up('Control');
        }
        await page.waitForTimeout(480);
        await settled(n);
    }
    const canvas = page.locator('.atlas-world').first();
    const hitMode = () => canvas.getAttribute('data-hit');
    const opacity = variable => canvas.evaluate((el,name) => Number(getComputedStyle(el).getPropertyValue(name)), variable);
    const marker = source => page.locator('[data-geo09-marker][data-source="' + source + '"]');
    await panel.waitFor();
    assert.equal(await panel.locator('[data-atlas-lod]').count(),6);
    const legacyBranches = panel.locator('.atlas-branches');
    if (await legacyBranches.count()) assert.equal(await legacyBranches.isVisible(), false,
        'legacy direct links stay hidden in automatic navigation');
    await level(0).click();
    await settled(0);
    assert.equal(await panel.locator('[data-atlas-topic="go-application-0-1"]').count(), 1,
        'overview route remains available through the six LOD controls');
    assert.equal(await hitMode(), 'map');
    assert.ok(await spot('application.0/1').count(), 'overview map exposes its topic spot');
    await level(3).focus();
    await page.keyboard.press('Enter');
    await settled(3);
    await capture('overview');
    assert.equal(await hitMode(), 'map');
    assert.equal(await panel.locator('[data-atlas-topic][aria-current="true"]').count(),0, 'level button opens its map overview');
    assert.ok(await spot('application.3/2').count(), 'L3 map exposes the application topic spot');
    const applicationPin = await spotPoint('application.3/2');
    await zoom(applicationPin,-70,3);
    assert.equal(await hitMode(), 'detail', 'settled wheel changes the L3 map into L3 detail');
    assert.equal(await page.getByLabel('Auto LOD', {exact:true}).textContent(), 'Auto LOD · lod-3');
    assert.ok(await opacity('--map') < .01 && await opacity('--detail') > .99);
    await zoom(applicationPin,70,3);
    assert.equal(await hitMode(), 'map', 'reverse wheel returns to the L3 map');
    await spot('application.3/2').hover({force:true});
    await page.waitForFunction(() => document.querySelectorAll('.atlas-world [data-tracked]').length > 0);
    await page.mouse.move(24,30);
    await page.waitForFunction(() => document.querySelectorAll('.atlas-world [data-tracked]').length === 0);
    await topic('network-3-2').click();
    await settledActive();
    assert.ok(await action('previous').isDisabled(), 'first topic has no previous sibling');
    await action('next').click();
    await settledActive();
    assert.equal(await topic('application-3-2').getAttribute('aria-current'),'true');
    assert.equal(await hitMode(), 'detail', 'topic routing opens the detail representation');
    assert.ok(await opacity('--map') < .01 && await opacity('--detail') > .99,
        'detail view resolves the two-layer opacity blend');
    await capture('asgi');
    const parser = await point('HTTP parser');
    await zoom(parser,-70,4);
    assert.equal(await hitMode(), 'map', 'zooming beyond the parser opens the next level map');
    assert.ok(await spot('network.4/1').count(), 'socket route lands on its map topic');
    await capture('socket');
    const socketSpot = await spotPoint('network.4/1');
    await zoom(socketSpot,-70,4);
    assert.equal(await hitMode(), 'detail', 'L4 socket map zooms to L4 details');
    assert.equal(await page.getByLabel('Auto LOD', {exact:true}).textContent(), 'Auto LOD · lod-4');
    const buffer = await markerPoint('network-receive-buffer');
    await zoom(buffer,-70,5);
    assert.equal(await hitMode(), 'map', 'L4 buffer opens the L5 map');
    assert.ok(await spot('network.5/1').count(), 'L5 map exposes its topic spot');
    const nic = await spotPoint('network.5/1');
    await zoom(nic,-70,5);
    assert.equal(await hitMode(), 'detail', 'L5 map zooms to NIC details');
    assert.equal(await page.getByLabel('Auto LOD', {exact:true}).textContent(), 'Auto LOD · lod-5');
    assert.ok(await opacity('--map') < .01 && await opacity('--detail') > .99);
    await capture('nic');
    await zoom(nic,70,5);
    assert.equal(await hitMode(), 'map', 'reverse gesture returns to the L5 map');
    await zoom(buffer,70,4);
    assert.equal(await hitMode(), 'detail', 'reverse cross-level gesture returns to L4 details');
    await zoom(socketSpot,70,4);
    assert.equal(await hitMode(), 'map', 'reverse gesture returns to the L4 socket map');
    await zoom(parser,70,3);
    assert.equal(await hitMode(), 'detail', 'reverse cross-level gesture returns to L3 details');
    await zoom(parser,70,3);
    assert.equal(await hitMode(), 'map', 'reverse gesture returns to the L3 map');
    await level(3).click();
    await settled(3);
    await topic('application-3-2').click();
    await settledActive();
    assert.equal(await topic('application-3-2').getAttribute('aria-current'),'true');
    assert.equal(await hitMode(), 'detail');
    const portal = page.locator('[data-geo09-follow][data-address="network.4/1"]');
    await marker('network-receive-parser').hover();
    await portal.waitFor({state:'visible'});
    const portalId = await portal.getAttribute('data-atlas-portal');
    assert.ok(portalId?.startsWith('link-'), 'portal exposes the original atlas link id');
    assert.ok((await portal.getAttribute('data-atlas-buttons')).split(/\s+/).includes(portalId));
    await capture('popup');
    await portal.click();
    await settledActive();
    assert.ok((await page.getByLabel('Auto LOD', {exact:true}).textContent()).endsWith('lod-4'));
    assert.equal(await hitMode(), 'detail');
    await action('back').click();
    await settledActive();
    assert.equal(await topic('application-3-2').getAttribute('aria-current'),'true');

    const canvasPosition = () => canvas.evaluate(c => [c.scrollLeft, c.scrollTop]);
    const before = await canvasPosition();
    await topic('network-3-2').hover();
    await page.mouse.wheel(0, 300);
    await page.waitForTimeout(250);
    assert.deepEqual(await canvasPosition(), before, 'scrolling topics leaves the camera alone');
    const parserAgain = await point('HTTP parser');
    const gap = { x: parserAgain.x + 215, y: parserAgain.y + 72 };
    await page.mouse.move(gap.x, gap.y);
    await page.mouse.wheel(1843, 0);
    await settled(3);
    const after = await canvasPosition();
    assert.equal(after[1], before[1]);
    assert.ok(after[0] > before[0]);
    assert.equal(await topic('application-3-2').getAttribute('aria-current'),'false','panning away clears selection');
    await level(4).click();
    await settled(4);
    await topic('network-4-1').click();
    await settledActive();
    assert.equal(await hitMode(), 'detail');
    await level(3).click();
    await settled(3);
    await topic('application-3-2').click();
    await settledActive();
    await label('HTTP parser').dblclick();
    await page.getByRole('complementary',{name:'Properties'}).waitFor();
    for (const collapsed of [true,false]) {
        await action('collapse').click();
        await settled(3);
        const width = (await panel.boundingBox()).width;
        assert.ok(collapsed ? width >= 48 && width <= 56 : width >= 220 && width <= 260);
        await point('HTTP parser');
        await capture(collapsed ? 'rail' : 'properties');
    }
    await page.keyboard.press('Escape');
    await action('fit').click();
    await settledActive();
    assert.equal(await hitMode(), 'detail', 'fit opens the remembered topic detail');
    await action('overview').click();
    await settledActive();
    assert.equal(await hitMode(), 'map', 'overview returns to the map representation');
    assert.equal(await panel.locator('[data-atlas-topic][aria-current="true"]').count(),0);
    console.log(mode + ' sidebar: L3 map/detail → L4 map/detail → L5 NIC, hover, portal/back, Properties, fit, overview passed');
}
module.exports = route;

if (require.main === module) (async () => {
    const browser = await chromium.launch({channel:'chrome', chromiumSandbox:true});
    try {
        const page = await browser.newPage({viewport:{width:1920,height:1080}});
        const errors = [];
        page.on('pageerror', error => errors.push(error.message));
        page.setDefaultTimeout(6500);
        await page.goto(origin + '/atlas/open.html');
        await page.locator('#viewer').click();
        await route(page,'online');
        assert.deepEqual(errors,[]);
    } finally {
        await browser.close();
    }
})().catch(error => { console.error(error); process.exitCode = 1; });
