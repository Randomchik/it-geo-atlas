'use strict';
const {chromium}=require('playwright');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const dir='atlas-work/09/';
const name=process.argv[2]||'atlas';
const pages=JSON.parse(fs.readFileSync(dir+name+'.json'));
(async()=>{
    const browser=await chromium.launch({channel:'chrome',chromiumSandbox:true});
    const context=await browser.newContext({offline:true,viewport:{width:1600,height:980}});
    const page=await context.newPage();
    const errors=[];
    page.setDefaultTimeout(4500);
    page.on('pageerror',e=>{errors.push(e.message);if(errors.length<5) console.log(e.stack?.slice(0,450));});
    page.on('console',m=>{if(m.type()==='error')console.log(m.text().slice(0,180));});
    page.on('request',r=>{if(r.url().startsWith('http')) errors.push(r.url());});
    await page.addInitScript(()=>{
        Object.defineProperty(window,'atlasPlugins',{set(plugins){
            plugins.push(ui=>window.probe=ui);
            Object.defineProperty(window,'atlasPlugins',{value:plugins});
        },configurable:true});
    });
    const shot=id=>page.screenshot({path:dir+name+'-'+id+'.png'});
    const wait=ms=>page.waitForTimeout(ms);
    const layer=n=>page.locator('[data-atlas-lod="'+n+'"]');
    const cmd=n=>page.locator('[data-atlas-action="'+n+'"]');
    const trace=async()=>page.evaluate(()=>{
        const g=window.probe.editor.graph,v=g.view,c=g.container;
        return {n:document.querySelector('[data-atlas-lod][aria-current=true]')?.dataset.atlasLod,
                scale:v.scale,hit:c.dataset.hit,map:c.style.getPropertyValue('--map'),details:c.style.getPropertyValue('--detail'),
                scroll:[c.scrollLeft,c.scrollTop],translate:[v.translate.x,v.translate.y],
                topic:document.querySelector('[data-atlas-topic][aria-current=true]')?.dataset.atlasTopic};
    });
    const state=async uid=>page.evaluate(uid=>{
        const g=window.probe.editor.graph;
        const s=g.view.getState(g.model.getCell(uid));
        const rect=(s?.shape?.node||s?.text?.node)?.getBoundingClientRect();
        return rect && {x:rect.left+rect.width/2,y:rect.top+rect.height/2,width:rect.width,height:rect.height};
    },uid);
    const wheel=async(p,delta,count=1)=>{
        await page.mouse.move(p.x,p.y);
        await page.keyboard.down('Control');
        try {for(let i=0;i<count;i++){await page.mouse.wheel(0,delta);await wait(24);}}
        finally{await page.keyboard.up('Control');}
        await wait(440);
    };
    const current=async n=>{
        await page.waitForFunction(n=>document.querySelector('[data-atlas-lod][aria-current=true]')?.dataset.atlasLod===String(n),n);
        await wait(100);
    };
    const click=async uid=>{
        const p=await state(uid);
        assert.ok(p && p.x>0 && p.y>0 && p.x<page.viewportSize().width && p.y<page.viewportSize().height,uid+' visible '+JSON.stringify(p));
        await page.mouse.click(p.x,p.y);
        await wait(580);
    };
    const distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
    async function sample(t){
        return page.evaluate(({entry,address,landmark,point})=>{
            const g=window.probe.editor.graph;
            const node=id=>g.view.getState(g.model.getCell(id)).shape.node;
            const rect=id=>node(id).getBoundingClientRect();
            const pin=rect('pin-'+address),shape=rect(landmark);
            const dom=rect(entry);
            const pos=r=>({x:r.left+r.width/2,y:r.top+r.height/2});
            const matrix=g.view.getDrawPane().getScreenCTM();
            const ctr=new DOMPoint(...point).matrixTransform(matrix);
            return {pin:pos(pin),actual:pos(shape),center:[ctr.x,ctr.y],w:dom.width,h:dom.height,
                map:+getComputedStyle(node('pin-'+address)).opacity,detail:+getComputedStyle(node(landmark)).opacity};
        },t);
    }
    const marker=uid=>page.locator('[data-geo09-marker][data-source="'+uid+'"]');
    const hover=async(uid,arrow,other)=>{
        const a=await state(uid);
        await page.mouse.move(a.x,a.y);
        await wait(120);
        const read=()=>page.evaluate(([arrow,other])=>{
            const g=window.probe.editor.graph;
            const node=id=>g.view.getState(g.model.getCell(id)).shape.node;
            const alpha=id=>Number(getComputedStyle(node(id)).opacity);
            return {target:node(arrow).hasAttribute('data-tracked'),a:alpha(arrow),b:alpha(other)};
        },[arrow,other]);
        const emphasis=await read();
        console.log('hover',uid,emphasis);
        await shot(uid.startsWith('region-')?'domain':'hover-'+(await trace()).n);
        assert.ok(emphasis.target && emphasis.a>.95 && emphasis.b<.6 && emphasis.b>.1,uid);
        await page.mouse.move(24,30);
        await wait(80);
        assert.deepEqual(await read(),{target:false,a:1,b:1});
    };
    try{
        await page.goto(pathToFileURL(path.resolve(dir+name+'.html')).href);
        await wait(580);
        await current(1);
        await shot('start');
        const t=pages[0].topics.find(t=>t.address==='application.3/2');
        const p=await state('pin-'+t.address);
        await hover('pin-'+t.address,'overview-continue-code','overview-geo-pv-http--pv-tls');
        await hover('region-title-1-network','overview-geo-pv-http--pv-tls','overview-continue-code');
        const series=[await sample(t)];
        const focus={x:Math.round(p.x),y:Math.round(p.y)};
        await page.evaluate(id=>{
            window.measurements=[];
            const g=window.probe.editor.graph;
            const point=g.view.getState(g.model.getCell(id)).shape.node;
            function frame(){
                const b=point.getBoundingClientRect();
                window.measurements.push([b.left+b.width/2,b.top+b.height/2,
                    +getComputedStyle(point).opacity, +g.container.style.getPropertyValue('--map')]);
                if(window.record) requestAnimationFrame(frame);
            }
            window.record=true;
            frame();
        },t.landmark);
        await wheel(focus,-42,2);
        series.push(await sample(t));
        await shot('mix');
        assert.ok(series[1].map>0 && series[1].detail>0 && series[1].map<1 && series[1].detail<1);
        await wheel(focus,-62,3);
        await current(2);
        series.push(await sample(t));
        await shot('detail');
        const frames=await page.evaluate(()=>{window.record=false;return window.measurements;});
        const drift=Math.max(...frames.map(([x,y])=>Math.hypot(x-focus.x,y-focus.y)));
        console.log('Ctrl+wheel',series,'drift',drift);
        fs.writeFileSync(dir+name+'-motion.json',JSON.stringify({series,frames,drift,focus},null,2));
        assert.ok(drift<4,'pointer drift '+drift);
        assert.ok(frames.some(f=>f[2]>0.05 && f[2]<.95 && f[3]>0.05 && f[3]<.95));
        assert.ok(series[2].map===0 && series[2].detail===1);
        assert.ok(series.every(s=>distance(s.actual,s.pin)<1.5));
        await wheel(focus,70,7);
        await current(1);
        assert.ok(distance((await sample(t)).pin,p)<2);
        await click('pin-'+t.address);
        await current(2);
        await shot('parser');
        await hover(t.landmark,'network-receive-data-5','network-reply-data-2');
        const parser=await state(t.landmark);
        await page.mouse.dblclick(parser.x,parser.y);
        await page.getByRole('complementary',{name:'Properties'}).waitFor();
        await wait(420);
        await shot('properties');
        await page.keyboard.press('Escape');
        await wait(370);
        await marker(t.landmark).focus();
        await page.keyboard.press('Tab');
        assert.ok(await page.locator('[data-geo09-follow]:focus').count());
        await page.keyboard.press('Escape');
        assert.ok(await page.locator('.geo09-topic-popover').isHidden());
        await marker(t.landmark).hover();
        await shot('popup');
        await page.locator('[data-geo09-follow][data-address="network.4/1"]').click();
        await wait(640);
        await current(4);
        await shot('socket');
        assert.equal((await trace()).topic,'network.4/1');
        await cmd('back').click();
        await current(2);
        assert.equal((await trace()).topic,t.address);
        await layer(3).click();
        await wait(710);
        await shot('os');
        await current(3);
        const socket=pages[1].topics.find(u=>u.address==='network.4/1');
        const point=await state('pin-'+socket.address);
        const cdp=await context.newCDPSession(page);
        for(let i=0;i<3 && (await trace()).n==='3';i++){
            await cdp.send('Input.synthesizePinchGesture',{x:point.x,y:point.y,scaleFactor:2.4,relativeSpeed:370,gestureSourceType:'mouse'});
            await wait(500);
            console.log('pinch',await trace());
        }
        await current(4);
        assert.ok(distance((await sample(socket)).actual,point)<6,'pinch kept socket');
        await cdp.detach();
        await layer(1).click();
        await wait(750);
        const origin=await state('pin-'+t.address);
        await wheel(origin,-72,7);
        await current(2);
        const parserPoint=await state(t.landmark);
        await wheel(parserPoint,-72,10);
        await current(3);
        const landing=await state('pin-'+socket.address);
        console.log('02 → 03',parserPoint,landing);
        assert.ok(distance(parserPoint,landing)<4);
        await shot('cross');
        await wheel(landing,-73,10);
        await current(4);
        await wheel(landing,73,9);
        await current(3);
        await wheel(landing,7,10);
        await current(2);
        const back=await state(t.landmark);
        console.log('03 → 02',back);
        assert.ok(distance(back,parserPoint)<4);
        await wheel(back,73,7);
        await current(1);
        assert.ok(distance(await state('pin-'+t.address),origin)<4);
        console.log('PASS wheel 01 → 02 → 03 → 04 → 03 → 02 → 01');
        await layer(4).click();
        await wait(640);
        await wheel(await state(socket.landmark),-75,15);
        assert.equal((await trace()).scale,5);
        await wheel(await state(socket.landmark),75);
        assert.ok((await trace()).scale<5);
        console.log('PASS 03 → 04, cap and reverse');
        await page.emulateMedia({reducedMotion:'reduce'});
        for(const pair of pages){
            await layer(pair.map).click();
            await wait(230);
            const scale=(await trace()).scale;
            const uncovered=await page.evaluate(pair=>{
                const g=window.probe.editor.graph;
                const node=uid=>g.view.getState(g.model.getCell(uid)).shape.node;
                const layer=g.model.getCell('layer-'+pair.map);
                const areas=layer.children.filter(c=>c.id.startsWith('land-')).map(c=>{
                    const el=node(c.id).querySelector('path[fill]:not([fill="none"])');
                    if(!el) throw Error('Missing native contour '+c.id);
                    return {id:c.id,path:el,local:el.getScreenCTM().inverse()};
                });
                const failures=[];
                for(const t of pair.topics){
                    const box=node(t.entry).getBoundingClientRect();
                    for(const x of [box.left,box.right]) for(const y of [box.top,box.bottom]){
                        const point=new DOMPoint(x,y);
                        const covered=areas.filter(a=>a.path.isPointInFill(point.matrixTransform(a.local)));
                        if(covered.length!==1 || !covered[0].id.startsWith('land-'+pair.map+'-'+t.domain+'-')){
                            failures.push([t.address,x,y,covered.map(a=>a.id)]);
                        }
                    }
                }
                return failures;
            },pair);
            assert.deepEqual(uncovered,[],'each corner is in its own domain only');
            console.log('PASS native contours',pair.map,pair.topics.length*4,'corners');
            for(const item of pair.topics){
                const s=await sample(item);
                assert.ok(distance(s.actual,s.pin)<1.5,item.address+' location');
                assert.ok(Math.abs(s.w-item.box.width*scale)<1 && Math.abs(s.h-item.box.height*scale)<1,item.address+' rectangle');
                await click('title-'+item.address);
                assert.equal((await trace()).topic,item.address);
                await shot(item.address.replace('/','-'));
                if(item.address==='execution.4/6'){
                    await click('linux-controls-demo-sharing');
                    await page.locator('dialog[open]').waitFor();
                    await page.keyboard.press('Escape');
                }
                for(const portal of pair.portals.filter(p=>p.origin===item.address)){
                    await marker(portal.source).click();
                    const action=page.locator('[data-geo09-follow][data-address="'+portal.address+'"]');
                    assert.ok(await action.isVisible(),portal.buttons.join());
                    await action.click();
                    await wait(210);
                    assert.equal((await trace()).topic,portal.address,portal.buttons.join());
                    await cmd('back').click();
                    await wait(220);
                    assert.equal((await trace()).topic,item.address);
                }
                await cmd('overview').click();
                await wait(160);
                console.log('PASS',item.address);
            }
        }
        await page.locator('[data-atlas-topic="network.4/1"]').click();
        await wait(320);
        await cmd('previous').click();
        await wait(300);
        assert.equal((await trace()).topic,'network.4/2');
        await cmd('next').click();
        await wait(300);
        assert.equal((await trace()).topic,'network.4/1');
        await cmd('collapse').click();
        await wait(380);
        await page.setViewportSize({width:610,height:800});
        await wait(300);
        await layer(1).click();
        await wait(260);
        await shot('narrow');
        const collapse=cmd('collapse');
        if(await collapse.getAttribute('aria-expanded')==='false') await collapse.click();
        await wait(370);
        await page.locator('[data-atlas-topic="'+t.address+'"]').click();
        await current(2);
        assert.equal((await trace()).topic,t.address);
        await page.locator('input[type=range]').fill('44');
        await wait(250);
        const mixed=await sample(t);
        assert.ok(mixed.map>0 && mixed.detail>0 && mixed.map<1 && mixed.detail<1);
        assert.deepEqual(errors,[]);
        console.log('PASS offline, pointer, two-layer opacity, local links, Properties, pinch, names, slider, narrow');
    }catch(e){await shot('failed');console.error(await trace());throw e;}
    finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
