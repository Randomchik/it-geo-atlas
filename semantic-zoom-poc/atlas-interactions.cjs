const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const origin = require('../viewer-origin.cjs');
const launcher = origin + '/atlas/open.html';

function noteIcon(page, title) {
    return page.locator(`image[*|href*="${encodeURIComponent(title)}"]`);
}

async function checkVersions(page) {
    await page.goto(launcher);
    await page.getByRole('heading', { name: 'IT Atlas', exact: true }).waitFor();
    await page.locator('#version-unified[aria-current="page"]').waitFor();
    const response = await page.request.get(await page.locator('#download').getAttribute('href'));
    assert.equal(response.status(), 200);
}

async function checkMapDetails(page, entry) {
    await page.goto(launcher);
    await page.locator(entry).click();
    await page.locator('[data-atlas-sidebar] [data-atlas-lod="0"]').waitFor();
    const canvas = page.locator('.atlas-world').first();
    const mapPin = page.locator('.atlas-world [data-spot="application.3/2"]');
    const parserTitle = page.locator('[data-geo09-marker][data-source="network-receive-parser"]');
    const popup = page.locator('.geo09-topic-popover');
    await page.locator('[data-atlas-sidebar] [data-atlas-lod="3"]').click();
    await page.waitForFunction(() => document.querySelector('[aria-label="Auto LOD"]')?.textContent === 'Auto LOD · lod-3');
    await page.waitForFunction(()=>!document.documentElement.classList.contains('atlas-lod-motion'));
    assert.equal(await canvas.getAttribute('data-hit'), 'map', 'level route starts on its map representation');
    await mapPin.waitFor({state:'visible'});
    await mapPin.hover({force:true});
    await page.waitForFunction(() => document.querySelectorAll('.atlas-world [data-tracked]').length > 0,
        null, {timeout:5000});
    await page.mouse.move(24,30);
    await page.waitForFunction(() => document.querySelectorAll('.atlas-world [data-tracked]').length === 0,
        null, {timeout:5000});
    await page.locator('[data-atlas-sidebar] [data-atlas-topic="go-application-3-2"]').click();
    await page.waitForFunction(() => !document.documentElement.classList.contains('atlas-lod-motion') &&
        document.querySelector('[data-atlas-topic="go-application-3-2"]')?.getAttribute('aria-current') === 'true');
    await page.waitForFunction(() => document.querySelector('.atlas-world')?.dataset.hit === 'detail');
    assert.ok(await canvas.evaluate(el => Number(getComputedStyle(el).getPropertyValue('--map')) < .01 &&
        Number(getComputedStyle(el).getPropertyValue('--detail')) > .99), 'detail route resolves map/detail opacity');
    await parserTitle.waitFor({state:'visible'});
    await parserTitle.hover();
    const follow = page.locator('[data-geo09-follow][data-address="network.4/1"]');
    await follow.waitFor({state:'visible'});
    const portalId = await follow.getAttribute('data-atlas-portal');
    assert.ok(portalId && portalId.startsWith('link-'), 'portal action keeps the originating link id');
    assert.ok((await follow.getAttribute('data-atlas-buttons')).split(/\s+/).includes(portalId),
        'portal action exposes all source button ids');
    assert.ok(await popup.isVisible(), 'hovering the topic title opens its portal popup');
    await page.keyboard.press('Escape');
    await popup.waitFor({state:'hidden'});
    await parserTitle.focus();
    await page.keyboard.press('Tab');
    assert.ok(await page.locator('[data-geo09-follow]:focus').count(), 'Tab enters the portal action from its marker');
    await page.keyboard.press('Escape');
    await popup.waitFor({state:'hidden'});
    const parser = page.locator('[data-participant="network-receive-parser"]').first();
    await parser.waitFor({ timeout: 10000 });
    const properties = page.getByRole('complementary', { name: 'Properties' });
    const box = await parser.boundingBox();
    await page.mouse.dblclick(box.x+box.width/2, box.y+box.height/2);
    await properties.waitFor();
    await properties.getByText(/HTTP parser/).first().waitFor();
    await page.keyboard.press('Escape');
    await properties.waitFor({ state: 'hidden' });
}

async function checkRecall(page) {
    await page.locator('[data-atlas-sidebar] [data-atlas-action="recall"]').click();
    await page.getByText('Самопроверка по уроку', { exact: true }).waitFor();
    assert.equal(await page.getByText('К схеме ↗', { exact: false }).count(), 14);
    await noteIcon(page, 'Критерий ответа').first().click();
    await page.locator('.geNoteBox').waitFor();
    await page.keyboard.press('Escape');
    await page.getByText('← К IT Atlas', { exact: true }).click();
    await page.locator('[data-atlas-sidebar] [data-atlas-action="recall"]').waitFor();
    await page.locator('[data-atlas-sidebar] [data-atlas-action="recall"]').click();
    await page.getByText('Самопроверка по уроку', { exact: true }).waitFor();
    await page.getByText('К схеме ↗', { exact: false }).nth(12).click();
    await page.locator('[data-atlas-topic="go-network-4-1"][aria-current=true]').waitFor();
}

(async () => {
    const browser = await chromium.launch({ channel: 'chrome' });
    try {
        const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
        page.setDefaultTimeout(7000);
        const errors = [];
        page.on('pageerror', error => errors.push(String(error)));
        await checkVersions(page);
        await checkMapDetails(page, '#viewer');
        await checkMapDetails(page, '#properties');
        await checkRecall(page);
        assert.deepEqual(errors, []);
        console.log('compact-03 notes, Properties, recall links and parser route passed');
    } finally {
        await browser.close();
    }
})().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
