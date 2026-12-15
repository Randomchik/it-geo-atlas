'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const origin = require('../../viewer-origin.cjs');
const root = 'atlas-work/06';
const read = file => fs.readFileSync(file, 'utf8');
const maps = Array.from({length:6}, (_, i) => read('docs/web-architecture-v2/maps/L' + i + '.svg'));

async function exportCopy(browser, mode) {
    const page = await browser.newPage();
    const dir = 'atlas-work/geo06-' + (mode === 'B' ? 'b' : 'a');
    const xml = read(dir + '/draft.drawio');
    const registry = JSON.parse(read(dir + '/geography.json'));
    const roles = Object.fromEntries(registry.domains.map(d => [d.id,d.responsibility]));
    const file = path.resolve(root, mode + '.html');
    await page.route('**/atlas/minion-runner-atlas.drawio', route => route.fulfill({body:xml,contentType:'application/xml'}));
    if (mode !== 'before') {
        await page.route('**/plugins/semantic-zoom.js', async route => {
            const source = await (await route.fetch()).text();
            const extra = read(__dirname + '/overview.js') +
                '\nDraw.loadPlugin(ui => geographyOverview(ui,' + [mode,maps,roles].map(v => JSON.stringify(v)).join(',') + '));';
            await route.fulfill({body: source + '\n' + extra, contentType:'application/javascript'});
        });
    }
    await page.goto(origin + '/atlas/open.html');
    const download = page.waitForEvent('download');
    await page.locator('#export-html').click();
    await (await download).saveAs(file);
    await page.close();
    return {xml,file};
}

async function inspect(browser, mode) {
    const {xml,file} = await exportCopy(browser, mode);
    const context = await browser.newContext({offline:true,viewport:{width:1920,height:1080}});
    const page = await context.newPage();
    const errors = [];
    page.setDefaultTimeout(5500);
    page.on('pageerror', e => {errors.push(e.message); console.error(e.message);});
    page.on('request', r => {if (/^https?:/.test(r.url())) errors.push(r.url());});
    await page.addInitScript(() => {
        Object.defineProperty(window,'atlasPlugins',{set(plugins) {
            plugins.push(ui => window.probe = ui);
            Object.defineProperty(window,'atlasPlugins',{value:plugins});
        },configurable:true});
    });
    const capture = name => page.screenshot({path:root + '/' + mode + '-' + name + '.png'});
    const level = n => page.locator('[data-atlas-lod="' + n + '"]');
    const action = key => page.locator('[data-atlas-action="' + key + '"]');
    const topic = key => page.locator('[data-atlas-topic="go-' + key + '"]');
    const settle = async n => {
        await page.waitForFunction(l => document.querySelector('[data-atlas-lod][aria-current=true]')?.dataset.atlasLod === String(l),n);
        await page.waitForTimeout(760);
        if (errors.length) throw new Error(errors.join(', '));
    };
    const measures = {};
    async function measure(name) {
        const result = await page.evaluate(() => {
            const graph = window.probe.editor.graph;
            const c = graph.container, v = graph.view;
            const side = document.querySelector('[data-atlas-sidebar]').getBoundingClientRect().width;
            const properties = document.querySelector('.atlas-details-panel:not([hidden])')?.getBoundingClientRect().width || 0;
            const center = [(c.scrollLeft+c.clientWidth/2)/v.scale-v.translate.x,
                (c.scrollTop+c.clientHeight/2)/v.scale-v.translate.y];
            const m = graph.getModel();
            const n = document.querySelector('[data-atlas-lod][aria-current=true]').dataset.atlasLod;
            const topics = [...document.querySelectorAll('[data-atlas-topic]')].map(node => {
                const id = node.dataset.atlasTopic, link = graph.getLinkForCell(m.getCell(id));
                return {id, name:node.textContent,...JSON.parse(link.slice('data:action/json,'.length)).actions[0].viewbox};
            });
            const sheet = m.getCell('atlas-sheet').geometry;
            return {n,center,scale:v.scale,width:c.clientWidth,height:c.clientHeight,side,properties,outer:innerWidth,
                sheet:[sheet.x,sheet.y,sheet.width,sheet.height],topics};
        });
        assert.ok(Math.abs(result.width + result.side + result.properties - result.outer) <= 3,JSON.stringify(result));
        measures[name] = result;
        await capture(name);
        fs.writeFileSync(root + '/' + mode + '.json', JSON.stringify(measures,null,2));
        console.log(mode,name,result.center.map(Math.round),result.scale,result.width);
        return result;
    }
    try {
        await page.goto(pathToFileURL(file).href);
        await settle(0);
        assert.ok((await page.locator('#atlas-xml').textContent()) === xml.replace(/\r\n?/g,'\n'));
        await measure('start');
        for (let n = 0; n < 6; n++) {
            await level(n).click();
            await settle(n);
            await action('overview').click();
            await settle(n);
            const current = await measure('L' + n);
            const unique = new Set(current.topics.map(t => t.id.split('-')[1]));
            if (mode !== 'before') {
                for (const [index,key] of ['x','y'].entries()) {
                    const xs = current.topics.map(t => t[key]);
                    const expected = (mode === 'A' ? (Math.min(...xs) + Math.max(...xs))/2 :
                        current.sheet[index]) + current.sheet[index+2]/2;
                    assert.ok(Math.abs(expected-current.center[index]) < 2, 'overview '+key+' expected '+expected);
                }
                const areas = page.locator('#geo06:visible g[role=button]');
                assert.equal(await areas.count(),unique.size);
                assert.equal(await page.locator('#geo06 g[aria-disabled] [role=button]').count(),0);
                for (const domain of unique) {
                    await page.locator('#geo06 g#' + domain).click();
                    assert.equal(await page.locator('#geo06 .choices button').count(),
                        current.topics.filter(t => t.id.split('-')[1] === domain).length);
                }
                if (n === 0) {
                    await page.locator('#geo06 g#application').click();
                    await page.locator('#geo06 .choices button').first().click();
                    await settle(0);
                    assert.equal(await page.locator('[data-atlas-topic][aria-current=true]').count(),0);
                    await capture('shared');
                    await action('overview').click();
                    await settle(n);
                }
                await page.getByRole('button',{name:'На полотно',exact:true}).click();
                await capture('canvas-' + n);
            }
            await action('fit').click();
            await settle(n);
            const whole = await measure('fit-' + n);
            for (const {x,y,width,height} of whole.topics) {
                assert.ok((Math.abs(x+width/2-whole.center[0])+width/2)*whole.scale <= whole.width/2+1);
                assert.ok((Math.abs(y+height/2-whole.center[1])+height/2)*whole.scale <= whole.height/2+1);
            }
        }
        await level(3).click();
        await settle(3);
        if (mode !== 'before') {
            await page.locator('#geo06 g#network').click();
            await capture('entrances');
            await page.locator('#geo06 .choices button').filter({hasText:'Потоки HTTP'}).click();
        } else await topic('network-3-2').click();
        await settle(3);
        await measure('http');
        await action('next').click();
        await settle(3);
        const next = await measure('neighbor');
        assert.equal(await topic('application-3-2').getAttribute('aria-current'),'true');
        assert.ok(Math.abs(next.center[1]-measures.http.center[1]) < 2);
        const text = label => page.locator('foreignObject').getByText(label,{exact:true}).first();
        await text('↓ L4 · Сокет → HTTP').click();
        await settle(4);
        await capture('socket');
        await text('↑ L3 · HTTP → ASGI').click();
        await settle(3);
        await measure('return');
        const parser = page.locator('foreignObject').getByText('HTTP parser').first();
        const rect = await parser.boundingBox();
        assert.ok(await page.evaluate(p => !!document.elementFromPoint(p.x+p.width/2,p.y+p.height/2)?.closest('svg'),rect));
        await parser.dblclick();
        await page.getByRole('complementary',{name:'Properties'}).waitFor();
        await settle(3);
        await measure('properties');
        await action('collapse').click();
        await settle(3);
        await measure('rail');
        await page.keyboard.press('Escape');
        await action('recall').click();
        await page.getByText('Самопроверка по уроку',{exact:true}).first().waitFor();
        await capture('recall');
        await page.getByText('К схеме ↗').first().click();
        await settle(1);
        await measure('recall-back');
        await page.emulateMedia({reducedMotion:'reduce'});
        if (mode === 'B') {
            const original = read('atlas-work/geo06-a/draft.drawio');
            const expected = await page.evaluate(source => {
                const xml = new DOMParser().parseFromString(source,'text/xml');
                const box = node => JSON.parse(node.getAttribute('link').split('json,')[1]).actions.at(-1).viewbox;
                const entries = [...xml.querySelectorAll('object[id^="go-"]')];
                return Array.from({length:14},(_,i) => {
                    const jump = box(xml.getElementById('recall-jump-' + (i+1)));
                    const target = entries.find(e => ['x','y','atlasLod'].every(k => box(e)[k] === jump[k]));
                    return {id:target.id,lod:Number(jump.atlasLod.slice(4))};
                });
            },original);
            for (const [i,target] of expected.entries()) {
                await action('recall').click();
                await page.getByText('К схеме ↗').nth(i).click();
                await settle(target.lod);
                assert.equal(await page.locator('[data-atlas-topic="'+target.id+'"]').getAttribute('aria-current'),
                    'true','recall '+(i+1)+' → '+target.id);
                console.log('PASS recall',i+1,target.id);
            }
        }
        await page.setViewportSize({width:610,height:820});
        await level(3).click();
        await settle(3);
        await measure('narrow');
        await topic('application-3-2').click();
        await settle(3);
        await parser.dblclick();
        await page.getByRole('complementary',{name:'Properties'}).waitFor();
        await settle(3);
        await measure('narrow-properties');
        assert.deepEqual(errors,[]);
        console.log('PASS',mode,'offline, map, panels, links, recall, narrow, reduced motion');
    } catch(e) {
        await capture('failed');
        throw e;
    } finally { await context.close(); }
}

(async () => {
    const browser = await chromium.launch({channel:'chrome',chromiumSandbox:true});
    try {
        for (const mode of process.argv.length > 2 ? process.argv.slice(2) : ['before','A','B']) await inspect(browser,mode);
    } finally { await browser.close(); }
})().catch(e => {console.error(e); process.exitCode=1;});
