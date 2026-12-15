const {chromium}=require('playwright');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const dir='atlas-work/07/';
const name=process.argv[2]||'atlas';
const pages=JSON.parse(fs.readFileSync(dir+name+'.json'));
(async()=>{
    const browser=await chromium.launch({channel:'chrome',chromiumSandbox:true});
    const context=await browser.newContext({offline:true,viewport:{width:1600,height:980}});
    const page=await context.newPage();
    const errors=[];
    page.setDefaultTimeout(4500);
    page.on('pageerror',e=>{errors.push(e.message);console.log(e.stack?.slice(0,390));});
    page.on('console',m=>{if(m.type()==='error')console.log(m.text().slice(0,180));});
    page.on('request',r=>{if(r.url().startsWith('http')) errors.push(r.url());});
    const shot=id=>page.screenshot({path:dir+name+'-'+id+'.png'});
    const wait=ms=>page.waitForTimeout(ms);
    const layer=n=>page.locator('[data-layer="'+n+'"]');
    const active=async n=>{
        await page.waitForFunction(n=>document.querySelector('[data-layer][aria-current=true]')?.dataset.layer===String(n),n);
        await wait(590);
        console.log('layer',n,await page.locator('#pilot-head output').textContent(),await page.locator('#pilot-foot select').inputValue());
    };
    const target=async label=>{
        const point=await page.locator('foreignObject').getByText(label).first().boundingBox();
        assert.ok(point,label+' exists');
        const p={x:point.x+point.width/2,y:point.y+point.height/2};
        assert.ok(await page.evaluate(({x,y})=>!!document.elementFromPoint(x,y)?.closest('svg'),p),label+' visible '+JSON.stringify(p));
        return p;
    };
    const click=async label=>{const p=await target(label); await page.mouse.click(p.x,p.y);};
    const wheel=async(label,dir)=>{
        const p=typeof label==='object' && label ? label : label?await target(label):{x:790,y:490};
        await page.mouse.move(p.x,p.y);
        await page.keyboard.down('Control');
        try{for(let i=0;i<19;i++){await page.mouse.wheel(0,dir*70);await wait(12);}}
        finally{await page.keyboard.up('Control');}
        await wait(770);
        return p;
    };
    try{
        await page.goto(pathToFileURL(path.resolve(dir+name+'.html')).href);
        await wait(650);
        await shot('start');
        await active(1);
        if(name==='growth'){
            await layer(3).click();
            await active(3);
            await click('Выбрать тему (2)');
            const menu=page.locator('dialog[open]');
            await menu.waitFor();
            await shot('group');
            assert.equal(await menu.locator(':scope > button').count(),2);
            await menu.getByText('Пример 1').click();
            await active(4);
            assert.equal(await page.locator('#pilot-foot select').inputValue(),'runtime.4/2');
            await page.locator('svg text').filter({hasText:'Тест'}).first().waitFor();
            await page.locator('[data-cmd=home]').click();
            await active(3);
            await click('Выбрать тему (2)');
            await menu.getByText('Event loop и готовность').click();
            await active(4);
            assert.equal(await page.locator('#pilot-foot select').inputValue(),'runtime.4/1');
            assert.deepEqual(errors,[]);
            console.log('PASS growth');
            return;
        }
        await click('HTTP → ASGI');
        await active(2);
        await shot('parser');
        await target('HTTP parser');
        await click('Сокет → HTTP');
        await active(4);
        await target('TCP connection socket');
        await shot('socket');
        await page.locator('[data-cmd=back]').click();
        await active(2);
        await layer(3).click();
        await active(3);
        await shot('os');
        await layer(1).click();
        await active(1);
        await wheel('HTTP → ASGI',-1);
        await active(2);
        const pointer=await wheel('HTTP parser',-1);
        await active(3);
        await shot('linked');
        await wheel(pointer,-1);
        await active(4);
        await target('TCP connection socket');
        await wheel('TCP connection socket',1);
        await active(3);
        await wheel(null,1);
        await active(2);
        await target('HTTP parser');
        await wheel('HTTP parser',1);
        await active(1);
        if(name==='atlas'){
            await click(pages[0].topics.find(t=>t.address==='application.3/6').label);
            await active(2);
            await shot('new');
        }
        await layer(1).click();
        await active(1);
        const cdp=await context.newCDPSession(page);
        const point=await target('HTTP → ASGI');
        await cdp.send('Input.synthesizePinchGesture',{x:point.x,y:point.y,scaleFactor:1.95,relativeSpeed:390,gestureSourceType:'mouse'});
        await wait(1000);
        await active(2);
        await target('HTTP parser');
        await cdp.detach();
        console.log('PASS CDP pinch');
        await page.emulateMedia({reducedMotion:'reduce'});
        for (const p of pages) {
            for(const item of p.topics) {
                await layer(p.map).click();
                await wait(180);
                await click(item.label);
                await page.waitForFunction(addr=>document.querySelector('#pilot-foot select').value===addr,item.address);
                console.log('PASS',item.address,item.label);
            }
            await page.locator('[data-cmd=fit]').click();
            await wait(200);
            await shot('all-'+p.detail);
        }
        await layer(1).click();
        await wait(200);
        await click('HTTP parser');
        await active(2);
        const parser=await target('HTTP parser');
        await page.mouse.dblclick(parser.x,parser.y);
        await page.getByRole('complementary',{name:'Properties'}).waitFor();
        await wait(350);
        await shot('properties');
        await page.keyboard.press('Escape');
        await page.setViewportSize({width:610,height:800});
        await wait(400);
        await layer(1).click();
        await active(1);
        await shot('narrow');
        await page.locator('#pilot-foot select').selectOption('application.3/2');
        await active(2);
        await target('HTTP parser');
        assert.deepEqual(errors,[]);
        console.log('PASS');
    }catch(e){await shot('failed');throw e;}
    finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
