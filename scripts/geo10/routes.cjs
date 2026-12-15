'use strict';
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const origin=require('../../viewer-origin.cjs');
const args=process.argv.slice(2);
const lessonAt=args.indexOf('--lesson');
const lesson=lessonAt>=0?args[lessonAt+1]:null;
if(lessonAt>=0 && (!lesson || !/^[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}$/.test(lesson))) throw new Error('--lesson requires a lesson name');
const base=lesson?`atlas-work/${lesson}/`:'atlas-work/concentric-10/';
const draft=args.includes('--draft');
const follow=args.includes('--follow');
const folder=base+(draft?'preview':'delivered');
fs.mkdirSync(folder,{recursive:true});
(async()=>{
    const browser=await chromium.launch({channel:'chrome',chromiumSandbox:true});
    const page=await browser.newPage({viewport:{width:1920,height:1080},reducedMotion:'reduce'});
    const errors=[];
    page.setDefaultTimeout(5500);
    page.on('pageerror',e=>{errors.push(e.message);console.log(e.stack.slice(0,380));});
    const wait=ms=>page.waitForTimeout(ms);
    const shot=name=>page.screenshot({path:folder+'/'+name+'.png'});
    if(draft) await page.route(origin+'/atlas/minion-runner-atlas.drawio',r=>r.fulfill({path:path.join(base,'draft.drawio'),contentType:'application/xml'}));
    await page.route('**/plugins/semantic-zoom.js',async r=>{
        const response=await r.fetch();
        await r.fulfill({response,body:await response.text()+'\nDraw.loadPlugin(ui=>window.probe=ui);'});
    });
    try{
        await page.goto(origin+'/atlas/open.html');
        await page.locator('#viewer').click();
        await page.locator('.atlas-world[data-hit=map]').waitFor();
        const level=n=>page.locator('[data-atlas-lod="'+n+'"]');
        const action=n=>page.locator('[data-atlas-action="'+n+'"]');
        const topics=await page.evaluate(()=>{
            const g=window.probe.editor.graph;
            return Array.from({length:6},(_,n)=>{
                const cell=g.model.getCell('map-'+n).children.find(c=>c.getAttribute('atlasIndex'));
                return JSON.parse(cell.getAttribute('atlasIndex')).topics;
            });
        });
        assert.equal(topics.flat().length,57);
        assert.equal(topics.flat().flatMap(t=>t.items).length,61);
        let portals=0;
        for(const [n,frames] of topics.entries()){
            await level(n).click();
            await wait(280);
            await page.mouse.move(100,30);
            await shot('map-'+n);
            const uncovered=await page.evaluate(({n,frames})=>{
                const g=window.probe.editor.graph;
                const shape=c=>g.view.getState(c).shape.node;
                const land=g.model.getCell('map-'+n).children.filter(c=>c.id.startsWith('land-')).map(c=>{
                    const path=shape(c).querySelector('path[fill]:not([fill="none"])');
                    return {id:c.getAttribute('domain'),path,inverse:path.getScreenCTM().inverse()};
                });
                const failures=[];
                for(const t of frames){
                    const box=shape(g.model.getCell('spot-'+t.address)).getBoundingClientRect();
                    for(const x of [box.left,box.right]) for(const y of [box.top,box.bottom]){
                        const at=new DOMPoint(x,y);
                        const hits=land.filter(a=>a.path.isPointInFill(at.matrixTransform(a.inverse)));
                        if(hits.length!==1 || hits[0].id!==t.domain) failures.push([t.address,x,y,hits.map(a=>a.id)]);
                    }
                }
                return failures;
            },{n,frames});
            assert.deepEqual(uncovered,[],'each topic must fit its native domain');
            console.log('L'+n,frames.length,frames.length*4,'corners');
            for(const topic of frames){
                const spot=page.locator('[data-spot="'+topic.address+'"]');
                const rect=await spot.boundingBox();
                assert.ok(rect && rect.x>245 && rect.y>0 && rect.x+rect.width<1921 && rect.y+rect.height<1081,topic.address+' '+JSON.stringify(rect));
                const point=await page.evaluate(t=>{
                    const g=window.probe.editor.graph;
                    const pos=uid=>{
                        const r=g.view.getState(g.model.getCell(uid)).shape.node.getBoundingClientRect();
                        return {x:r.left+r.width/2,y:r.top+r.height/2};
                    };
                    return [pos('pin-'+t.address),pos(t.landmark)];
                },topic);
                assert.ok(Math.hypot(point[0].x-point[1].x,point[0].y-point[1].y)<2,topic.address);
                if(process.argv.includes('--maps')) continue;
                await page.mouse.click(point[0].x,point[0].y);
                await page.locator('.atlas-world[data-hit=detail]').waitFor();
                await wait(185);
                const entry=topic.items[0].id;
                if(topic.items.length===1) await page.locator('[data-atlas-topic="'+entry+'"][aria-current=true]').waitFor();
                await page.mouse.move(100,30);
                await shot(entry);
                const ids=await page.evaluate(t=>{
                    const g=window.probe.editor.graph;
                    return Object.values(g.model.cells).filter(c=>{
                        const src=c.getAttribute('atlasSource');
                        if(!src) return false;
                        const f=g.model.getCell(src);
                        const s=g.view.getState(f);
                        if(!s) return false;
                        const x=s.getCenterX()/g.view.scale-g.view.translate.x;
                        const y=s.getCenterY()/g.view.scale-g.view.translate.y;
                        return mxUtils.contains(t.box,x,y);
                    }).map(c=>[c.id,c.getAttribute('atlasSource')]);
                },topic);
                for(const source of new Set(ids.map(e=>e[1]))){
                    const marker=page.locator('[data-geo09-marker][data-source="'+source+'"]');
                    if(!follow){
                        await marker.click();
                        for(const [uid,src] of ids) if(src===source){
                            await page.locator('[data-atlas-buttons~="'+uid+'"]').waitFor();
                            portals++;
                        }
                        await page.keyboard.press('Escape');
                        continue;
                    }
                    for(const [uid,src] of ids) if(src===source){
                        await marker.click();
                        const button=page.locator('[data-atlas-buttons~="'+uid+'"]').first();
                        await button.waitFor();
                        const expected=await page.evaluate(({uid,n,topic,src})=>{
                            const g=window.probe.editor.graph;
                            const c=g.model.getCell(uid);
                            const link=JSON.parse(c.getAttribute('link').slice('data:action/json,'.length));
                            const viewbox=link.actions.at(-1).viewbox;
                            const lod=Number(String(viewbox.atlasLod).match(/\d+$/)?.[0]);
                            const maps=Array.from({length:6},(_,i)=>{
                                const cell=g.model.getCell('map-'+i).children.find(x=>x.getAttribute('atlasIndex'));
                                return JSON.parse(cell.getAttribute('atlasIndex')).topics;
                            });
                            const same=(a,b)=>['x','y','width','height'].every(k=>Number(a[k])===Number(b[k]));
                            const target=maps[lod]?.find(t=>same(t.box,viewbox));
                            if(!target) throw Error('No topic matching portal viewbox: '+uid+' '+JSON.stringify(viewbox));
                            return {id:uid,source:src,sourceAddress:topic.address,sourceBox:topic.box,
                                viewbox,targetAddress:target.address,lod};
                        },{uid,n,topic,src});
                        assert.equal(await button.getAttribute('data-atlas-buttons').then(value=>value.split(/\s+/).includes(uid)),true,
                            uid+' must be represented by its source XML link');
                        assert.equal(await button.getAttribute('data-address'),expected.targetAddress,
                            uid+' button target must match its source XML viewbox');
                        await button.click();
                        await page.waitForFunction(({lod})=>{
                            const level=document.querySelector('[data-atlas-lod][aria-current=true]')?.dataset.atlasLod;
                            return level===String(lod) && document.querySelector('.atlas-world')?.dataset.hit==='detail';
                        },expected);
                        const reached=await page.evaluate(expected=>{
                            const g=window.probe.editor.graph,c=g.container,v=g.view;
                            const center={x:(c.scrollLeft+c.clientWidth/2)/v.scale-v.translate.x,
                                y:(c.scrollTop+c.clientHeight/2)/v.scale-v.translate.y};
                            return {center,inside:mxUtils.contains(expected.viewbox,center.x,center.y),
                                level:Number(document.querySelector('[data-atlas-lod][aria-current=true]').dataset.atlasLod)};
                        },expected);
                        assert.equal(reached.level,expected.lod,uid+' reached wrong LOD '+JSON.stringify(reached));
                        assert.ok(reached.inside,uid+' reached '+expected.targetAddress+' outside source XML viewbox '+JSON.stringify(reached));
                        await action('back').click();
                        await page.waitForFunction(({lod})=>{
                            const level=document.querySelector('[data-atlas-lod][aria-current=true]')?.dataset.atlasLod;
                            return level===String(lod) && document.querySelector('.atlas-world')?.dataset.hit==='detail';
                        },{lod:n});
                        const returned=await page.evaluate(expected=>{
                            const g=window.probe.editor.graph,c=g.container,v=g.view;
                            const center={x:(c.scrollLeft+c.clientWidth/2)/v.scale-v.translate.x,
                                y:(c.scrollTop+c.clientHeight/2)/v.scale-v.translate.y};
                            return {center,inside:mxUtils.contains(expected.sourceBox,center.x,center.y),
                                level:Number(document.querySelector('[data-atlas-lod][aria-current=true]').dataset.atlasLod)};
                        },expected);
                        assert.equal(returned.level,n,uid+' did not return to source LOD '+JSON.stringify(returned));
                        assert.ok(returned.inside,uid+' did not return to source '+expected.sourceAddress+' '+JSON.stringify(returned));
                        portals++;
                    }
                }
                await action('overview').click();
                await wait(80);
            }
        }
        if(!args.includes('--maps')) assert.equal(portals,195);
        if(!args.includes('--maps')){
            await level(0).click();
            await wait(280);
            const point=await page.evaluate(()=>{
                const g=window.probe.editor.graph;
                const r=g.view.getState(g.model.getCell('pin-application.0/1')).shape.node.getBoundingClientRect();
                return {x:r.left+r.width/2,y:r.top+r.height/2};
            });
            await page.mouse.move(point.x,point.y);
            const steps=[];
            const cdp=await page.context().newCDPSession(page);
            async function gesture(dir,n,mode){
                await page.keyboard.down('Control');
                try {
                    for(let i=0;i<9;i++){
                        await page.mouse.wheel(0,dir*65);
                        await wait(22);
                    }
                } finally {await page.keyboard.up('Control');}
                await wait(520);
                const actual=await page.evaluate(()=>[
                    +document.querySelector('[data-atlas-lod][aria-current=true]').dataset.atlasLod,
                    document.querySelector('.atlas-world').dataset.hit
                ]);
                steps.push(actual.join('/'));
                assert.deepEqual(actual,[n,mode],steps.join(' → '));
            }
            for(let n=0;n<=5;n++){
                if(n) await gesture(-1,n,'map');
                await gesture(-1,n,'detail');
            }
            for(let n=5;n>=0;n--){
                if(n<5) await gesture(1,n,'detail');
                await gesture(1,n,'map');
            }
            console.log('PASS',steps.join(' → '));
            await level(3).click();
            await wait(400);
            const parser=await page.evaluate(()=>{
                const g=window.probe.editor.graph;
                const r=g.view.getState(g.model.getCell('pin-application.3/2')).shape.node.getBoundingClientRect();
                return {x:r.left+r.width/2,y:r.top+r.height/2};
            });
            for(let i=0;i<4;i++){
                await cdp.send('Input.synthesizePinchGesture',{...parser,scaleFactor:2.3,relativeSpeed:380,gestureSourceType:'mouse'});
                await wait(470);
                if(await page.locator('[data-atlas-lod="4"][aria-current=true]').count()) break;
            }
            assert.equal(await level(4).getAttribute('aria-current'),'true','pinch across L3–L4');
            const drift=await page.evaluate(p=>{
                const g=window.probe.editor.graph;
                const r=g.view.getState(g.model.getCell('pin-network.4/1')).shape.node.getBoundingClientRect();
                return Math.hypot(p.x-r.left-r.width/2,p.y-r.top-r.height/2);
            },parser);
            assert.ok(drift<5,'pinch drift '+drift);
            console.log('PASS pinch anchor',drift);
            await cdp.detach();
        }
        assert.deepEqual(errors,[]);
        console.log('PASS 57 frames, 228 corners'+(portals?', '+portals+' portals':''));
    }finally{await shot('last');await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
