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
    await page.locator('[data-atlas-sidebar] [data-atlas-lod="3"]').click();
    await page.waitForFunction(() => document.querySelector('[aria-label="Auto LOD"]')?.textContent === 'Auto LOD · lod-3');
    await page.locator('[data-atlas-sidebar] [data-atlas-topic="go-application-3-2"]').click();
    await page.waitForFunction(() => !document.documentElement.classList.contains('atlas-lod-motion') &&
        document.querySelector('[data-atlas-topic="go-application-3-2"]')?.getAttribute('aria-current') === 'true');
    const parser = page.getByText('HTTP parser', { exact: false }).first();
    await parser.waitFor({ timeout: 10000 });
    const properties = page.getByRole('complementary', { name: 'Properties' });
    await parser.dblclick();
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
    await page.getByText('Сокет → HTTP · как байты становятся запросом', { exact: true }).waitFor();
}

(async () => {
    const browser = await chromium.launch({ channel: 'chrome' });
    try {
        const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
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
