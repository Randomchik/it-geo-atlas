'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');

const origin = require('../viewer-origin.cjs');
const root = process.env.ATLAS_EXPORT_DIR || fs.mkdtempSync(path.join(os.tmpdir(), 'atlas-export-'));
const versions = [
    ['unified', 'minion-runner-atlas', 'minion-atlas', 'minion-recall'],
    ['classic', 'ItAtlas', 'atlas-main', 'atlas-read-branch'],
    ['demo', 'semantic-zoom-poc', 'workload-path', 'page-check']
];

async function checkOffline(browser, filename, source, key, first, next) {
    const context = await browser.newContext({ offline: true, viewport: { width: 1920, height: 1080 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => { if (/^https?:/.test(request.url())) errors.push(request.url()); });
    page.on('console', line => { if (line.type() === 'error') errors.push(line.text().slice(0, 200)); });
    page.setDefaultTimeout(6000);
    if (key === 'unified') {
        await page.addInitScript(() => {
            let plugins;
            Object.defineProperty(window, 'atlasPlugins', {
                configurable: true,
                get: () => plugins,
                set: value => { plugins = value; plugins.push(ui => { window.atlasTest = ui; }); }
            });
        });
    }
    const pages = page.getByLabel('Лист атласа');
    const text = name => page.getByText(name, { exact: true }).first();
    const level = lod => page.waitForFunction(n =>
        document.querySelector('[aria-label="Auto LOD"]')?.textContent.endsWith('lod-' + n), lod);
    try {
        await page.goto(pathToFileURL(filename).href);
        await pages.waitFor();
        assert.equal(await pages.inputValue(), first);
        const xml = await page.locator('#atlas-xml').textContent();
        assert.ok(xml === source.replace(/\r\n?/g, '\n'), 'Embedded XML differs from selected map');
        if (process.env.ATLAS_EXPORT_DIR) await page.screenshot({path: path.join(root, key + '.png')});
        if (key === 'unified') {
            const autoLod = page.locator('[aria-label="Auto LOD"]');
            await autoLod.click();
            await page.waitForFunction(() => document.querySelector('[aria-label="Auto LOD"]')?.textContent === 'Manual LOD');
            const plus = page.getByRole('button', {name: 'Увеличить'});
            const minus = page.getByRole('button', {name: 'Уменьшить'});
            for (let step = 0; step < 40; step++) await plus.click();
            const buttonCap = await page.evaluate(() => window.atlasTest.editor.graph.view.scale);
            assert.ok(buttonCap <= 5.0001 && buttonCap >= 4.99, 'offline plus button reaches but does not exceed 500%');
            await plus.click();
            assert.ok(Math.abs(await page.evaluate(() => window.atlasTest.editor.graph.view.scale) - buttonCap) < 1e-4,
                'offline plus button remains capped on repeated input');
            await minus.click();
            assert.ok(await page.evaluate(() => window.atlasTest.editor.graph.view.scale) < buttonCap,
                'offline minus button immediately zooms out from the ceiling');
            await autoLod.click();
            await page.waitForFunction(() => document.querySelector('[aria-label="Auto LOD"]')?.textContent.includes('lod-0'));
            assert.ok(await page.locator('[data-atlas-sidebar] [data-atlas-lod="0"]').evaluate(element => {
                const r = element.getBoundingClientRect();
                return r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth;
            }), 'Opening sidebar level is outside viewport');
            await page.mouse.move(960, 512);
            await page.keyboard.down('Control');
            try {
                for (let step = 0; step < 20; step++) {
                    await page.mouse.wheel(0, -70);
                    await page.waitForTimeout(10);
                }
            } finally {
                await page.keyboard.up('Control');
            }
            await page.waitForFunction(()=>document.querySelector('.atlas-world')?.dataset.hit==='detail');
            await page.waitForTimeout(500);
            await page.keyboard.down('Control');
            try { for(let n=0;n<8;n++) await page.mouse.wheel(0,-70); }
            finally { await page.keyboard.up('Control'); }
            await level(1);
            await page.waitForTimeout(650);
            await page.locator('[data-atlas-sidebar] [data-atlas-lod="3"]').click();
            await level(3);
            await page.waitForTimeout(600);
            await page.locator('[data-atlas-sidebar] [data-atlas-topic="go-application-3-2"]').click();
            await page.waitForTimeout(550);
            await page.getByText('HTTP parser').first().dblclick();
            await page.getByRole('complementary', {name:'Properties'}).waitFor();
            await page.keyboard.press('Escape');
            await page.locator('[data-atlas-sidebar] [data-atlas-lod="4"]').click();
            await level(4);
            await page.waitForTimeout(450);
            await page.locator('[data-atlas-sidebar] [data-atlas-topic="go-network-4-1"]').click();
            await page.waitForFunction(() => document.querySelector('.atlas-world')?.dataset.hit === 'detail');
            await page.locator('[data-atlas-sidebar] [data-atlas-lod="3"]').click();
            await level(3);
            await page.waitForTimeout(450);
            await page.locator('[data-atlas-sidebar] [data-atlas-topic="go-application-3-2"]').click();
            await page.waitForFunction(() => document.querySelector('.atlas-world')?.dataset.hit === 'detail');
            await page.locator('[data-atlas-sidebar] [data-atlas-action="overview"]').click();
            await page.locator('[data-atlas-sidebar] [data-atlas-lod="5"]').click();
            await level(5);
            await page.waitForTimeout(600);
            await page.locator('[data-atlas-sidebar] [data-atlas-topic="go-hardware-5-1"]').click();
            await page.waitForTimeout(600);
            await text('Посчитать логические CPU').click();
            await page.locator('dialog[open] .lesson-result').waitFor();
            await page.keyboard.press('Escape');
        }
        await pages.selectOption(next);
        await page.waitForTimeout(450);
        if (key === 'unified') {
            await text('Самопроверка по уроку').waitFor();
            await page.getByText(/1\. Квота и физическая ёмкость/).first().click();
            await page.locator('.geNoteBox:visible').waitFor();
            await page.keyboard.press('Escape');
            await page.getByText('К схеме ↗').first().click();
            await level(1);
            await page.waitForFunction(() => document.querySelector('#atlas-controls select').value === 'minion-atlas');
            await require('./sidebar-route.cjs')(page, 'offline');
        }
        await pages.selectOption(first);
        assert.deepEqual(errors, []);
    } catch (error) {
        console.error(key, errors.slice(0, 6));
        if (process.env.ATLAS_EXPORT_DIR) await page.screenshot({path:path.join(root, 'failure.png')});
        throw error;
    } finally {
        await context.close();
    }
}

(async () => {
    const browser = await chromium.launch({channel:'chrome', chromiumSandbox:true});
    try {
        fs.mkdirSync(root, {recursive:true});
        const page = await browser.newPage();
        page.setDefaultTimeout(10000);
        for (const [key, name, first, next] of versions) {
            await page.goto(origin + '/atlas/open.html?atlas=' + key);
            if (key === 'unified' && process.env.ATLAS_EXPORT_DIR) {
                await page.screenshot({path: path.join(root, 'launcher.png')});
            }
            const button = page.getByRole('button', {name:'Экспорт HTML'});
            if (key === 'unified') {
                await page.route('**/js/viewer-static.min.js', r => r.fulfill({status:503}), {times:1});
                await button.click();
                await page.locator('#export-status[data-error]').waitFor();
                assert.ok(await button.isEnabled());
            }
            const downloading = page.waitForEvent('download');
            await button.click();
            const download = await downloading;
            assert.equal(download.suggestedFilename(), name + '.html');
            const filename = path.join(root, name + '.html');
            await download.saveAs(filename);
            const source = await (await page.request.get(origin + '/atlas/' + name + '.drawio')).text();
            await checkOffline(browser, filename, source, key, first, next);
            console.log('PASS', key, fs.statSync(filename).size, 'bytes');
        }
    } finally {
        await browser.close();
        if (!process.env.ATLAS_EXPORT_DIR) fs.rmSync(root, {recursive:true, force:true});
    }
})().catch(error => {console.error(error);process.exitCode = 1;});
