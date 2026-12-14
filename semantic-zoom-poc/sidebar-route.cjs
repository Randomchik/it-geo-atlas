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
    async function point(text) {
        const box = await label(text).boundingBox();
        const p = {x:box.x + box.width / 2, y:box.y + box.height / 2};
        assert.ok(await page.evaluate(({x,y}) => !!document.elementFromPoint(x,y)?.closest('svg'), p),
            text + ' is visible on the canvas at ' + JSON.stringify(p));
        return p;
    }
    async function zoom(p, delta, n) {
        await page.mouse.move(p.x,p.y);
        await page.keyboard.down('Control');
        try {
            for (let i = 0; i < 40; i++) {
                await page.mouse.wheel(0,delta);
                await page.waitForTimeout(10);
            }
        } finally {
            await page.keyboard.up('Control');
        }
        await settled(n);
    }
    await panel.waitFor();
    assert.equal(await panel.locator('[data-atlas-lod]').count(),6);
    await level(0).click();
    await settled(0);
    await page.locator('.atlas-branches button').filter({has: page.locator('[data-atlas-branch="go-application-0-1"]')}).click();
    await settled(0);
    assert.equal(await panel.locator('[data-atlas-topic][aria-current="true"]').count(), 0, 'shared frame');
    assert.ok(await action('previous').isEnabled() && await action('next').isEnabled());
    await level(3).focus();
    await page.keyboard.press('Enter');
    await settled(3);
    await capture('overview');
    assert.equal(await panel.locator('[data-atlas-topic][aria-current="true"]').count(),0);
    await topic('network-3-2').click();
    await settled(3);
    assert.ok(await action('previous').isDisabled());
    await action('next').click();
    await settled(3);
    assert.equal(await topic('application-3-2').getAttribute('aria-current'),'true');
    await capture('asgi');
    const parser = await point('HTTP parser');
    await zoom(parser,-70,4);
    await point('TCP connection socket');
    await capture('socket');
    await zoom(parser,70,3);
    await point('HTTP parser');
    await action('previous').click();
    await settled(3);
    assert.equal(await topic('network-3-2').getAttribute('aria-current'),'true');
    const canvas = page.locator('.geDiagramContainer').first();
    const position = () => canvas.evaluate(c => [c.scrollLeft, c.scrollTop]);
    const before = await position();
    await topic('network-3-2').hover();
    await page.mouse.wheel(0, 300);
    await page.waitForTimeout(250);
    assert.deepEqual(await position(), before, 'scrolling topics leaves the camera alone');
    const gap = { x: parser.x + 215, y: parser.y + 72 };
    await page.mouse.move(gap.x, gap.y);
    await page.mouse.wheel(1843, 0);
    await settled(3);
    const after = await position();
    assert.equal(after[1], before[1]);
    assert.ok(after[0] > before[0]);
    assert.equal(await topic('application-3-2').getAttribute('aria-current'),'true');
    await zoom(gap, -70, 4);
    await point('TCP connection socket');
    await zoom(gap, 70, 3);
    await point('HTTP parser');
    await level(4).click();
    await settled(4);
    await topic('network-4-1').click();
    await settled(4);
    const socket = await point('TCP connection socket');
    await zoom(socket,-70,5);
    await point('NIC / driver · RX');
    await capture('nic');
    await zoom(socket,70,4);
    await point('TCP connection socket');
    await level(3).click();
    await settled(3);
    await topic('application-3-2').click();
    await settled(3);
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
    await settled(3);
    assert.equal(await panel.locator('[data-atlas-topic][aria-current="true"]').count(),0);
    await action('overview').click();
    await settled(3);
    console.log(mode + ' sidebar: L3 → ASGI → socket → ASGI → HTTP, L4 → NIC → L4, Properties, fit, overview passed');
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
