'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const origin = require('../../viewer-origin.cjs');

async function run(browser, mode) {
    const page = await browser.newPage({viewport:{width:1920,height:1080}});
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.setDefaultTimeout(6500);
    const root = 'atlas-work/06/' + mode + '-online-';
    if (mode === 'B') {
        await page.route('**/atlas/minion-runner-atlas.drawio', r => r.fulfill({
            path:'atlas-work/geo06-b/draft.drawio',contentType:'application/xml'}));
    }
    await page.route('**/plugins/semantic-zoom.js', async r => {
        const response = await r.fetch();
        const source = await response.text();
        assert.ok(source === fs.readFileSync('semantic-zoom-poc/semantic-zoom.js','utf8'));
        await r.fulfill({response,body:source+'\nDraw.loadPlugin(ui=>window.probe=ui);'});
    });
    await page.goto(origin + '/atlas/open.html');
    await page.locator('#viewer').click();
    const settle = async n => {
        await page.waitForFunction(lod => document.querySelector('[aria-label="Auto LOD"]')?.textContent ===
            'Auto LOD · lod-' + lod, n);
        await page.waitForTimeout(830);
    };
    const capture = name => page.screenshot({path:root+name+'.png'});
    const scale = () => page.evaluate(() => window.probe.editor.graph.view.scale);
    const focus = async id => {
        const p = await page.evaluate(id => {
            const g = window.probe.editor.graph;
            const rect = g.view.getState(g.model.getCell(id))?.shape.node.getBoundingClientRect();
            if (!rect) return null;
            const c = g.container.getBoundingClientRect();
            const x = Math.round(rect.x+rect.width/2),y = Math.round(rect.y+rect.height/2);
            return {x,y,visible: rect.left>=c.left && rect.right<=c.right && rect.top>=c.top &&
                rect.bottom<=c.bottom && !!document.elementFromPoint(x,y)?.closest('svg')};
        },id);
        console.log(mode,id,p,await scale());
        assert.ok(p?.visible,id+' is on canvas');
        return p;
    };
    const wheel = async (p,dy) => {
        await page.mouse.move(p.x,p.y);
        await page.keyboard.down('Control');
        try {
            for (let i=0;i<40;i++) {
                await page.mouse.wheel(0,dy);
                await page.waitForTimeout(10);
            }
        } finally { await page.keyboard.up('Control'); }
    };
    try {
        await settle(0);
        await capture('start');
        assert.equal(await page.locator('input:visible').count(),0,'Lightbox has no visible scale field');
        await page.locator('[data-atlas-lod="3"]').click();
        await settle(3);
        await page.locator('[data-atlas-topic="go-network-3-2"]').click();
        await settle(3);
        const pan = await page.evaluate(() => {
            const g=window.probe.editor.graph, c=g.container;
            const box = suffix => JSON.parse(g.getLinkForCell(g.model.getCell('go-'+suffix+'-3-2')).split('json,')[1]).actions[0].viewbox;
            return {x:c.scrollLeft,y:c.scrollTop,dx:Math.round((box('application').x-box('network').x)*g.view.scale)};
        });
        await page.mouse.move(960,512);
        await page.mouse.wheel(pan.dx,0);
        await settle(3);
        const after = await page.evaluate(() => {
            const c=window.probe.editor.graph.container;
            return {x:c.scrollLeft,y:c.scrollTop};
        });
        console.log(mode,pan,after);
        assert.ok(after.x > pan.x && after.y === pan.y);
        const parser = await focus('network-receive-parser');
        await capture('parser');
        const participants = {3:'network-receive-parser',4:'network-receive-buffer',5:'network-receive-nic'};
        let p = parser;
        for (const [direction,n] of [[-70,4],[-70,5],[70,4],[70,3]]) {
            await wheel(p,direction);
            await settle(n);
            await capture((direction<0?'in':'out')+n);
            const current = await focus(participants[n]);
            if (direction<0 && n===4) p=current;
        }
        await page.locator('[data-atlas-lod="5"]').click();
        await settle(5);
        await page.locator('[data-atlas-topic="go-network-5-1"]').click();
        await settle(5);
        await page.evaluate(() => {
            const g=window.probe.editor.graph;
            window.transforms=[];
            window.useFast=g.isFastZoomEnabled();
            if (!window.useFast) g.isFastZoomEnabled=()=>true;
            g.addListener('zoomPreview',(_,event) => {
                const pane=g.view.getDrawPane();
                const factors=[pane,pane.parentNode,pane.ownerSVGElement].map(el=>getComputedStyle(el).transform)
                    .filter(value => value && value!=='none').map(t=>new DOMMatrix(t).a);
                window.transforms.push({base:g.view.scale,css:factors,preview:event.getProperty('factor')});
            });
        });
        await wheel(await focus('network-receive-nic'),-70);
        await settle(5);
        const samples=await page.evaluate(()=>window.transforms);
        console.log('Fast zoom enabled by default',await page.evaluate(()=>window.useFast));
        fs.writeFileSync(root+'preview.json',JSON.stringify(samples,null,2));
        const scales = samples.flatMap(s=>s.css.map(f=>s.base*f));
        console.log('Visible wheel CSS samples',scales.length,'max',Math.max(...scales));
        assert.ok(scales.length && Math.abs(Math.max(...scales)-5)<0.001);
        await page.evaluate(()=>{if(!window.useFast) delete window.probe.editor.graph.isFastZoomEnabled;});
        assert.equal(await scale(),5);
        await page.locator('[data-atlas-topic="go-network-5-1"]').click();
        await settle(5);
        const plus = page.getByRole('button',{name:'Zoom In',exact:true});
        const minus = page.getByRole('button',{name:'Zoom Out',exact:true});
        for (let i=0;i<20 && await scale()<5;i++) await plus.click();
        await settle(5);
        assert.equal(await scale(),5);
        const center = () => page.evaluate(() => {
            const g=window.probe.editor.graph, v=g.view, c=g.container;
            return [(c.scrollLeft+c.clientWidth/2)/v.scale-v.translate.x,(c.scrollTop+c.clientHeight/2)/v.scale-v.translate.y];
        });
        const atCap = await center();
        await plus.click();
        await settle(5);
        assert.equal(await scale(),5);
        assert.deepEqual(await center(),atCap);
        await capture('buttons-500');
        await page.locator('[data-atlas-action="collapse"]').click();
        await settle(5);
        const afterResize=await center();
        assert.equal(await scale(),5);
        assert.ok(Math.hypot(...afterResize.map((v,i)=>v-atCap[i]))<1, 'resize kept camera center');
        await minus.click();
        await settle(5);
        assert.ok(await scale()<5);
        console.log(mode,'Zoom In 5 → 5, rail',afterResize,'Zoom Out',await scale());
        assert.deepEqual(errors,[]);
        console.log('PASS',mode,'horizontal, L3 → L4 → L5 → L4 → L3');
    } catch(e) {
        console.error(errors);
        await capture('failed');
        throw e;
    } finally { await page.close(); }
}
(async () => {
    const browser = await chromium.launch({channel:'chrome',chromiumSandbox:true});
    try { for(const mode of process.argv.slice(2)) await run(browser,mode); }
    finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
