'use strict';
const fs=require('node:fs');
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const origin=require('../../viewer-origin.cjs');
(async()=>{
 fs.mkdirSync('atlas-work/concentric-10',{recursive:true});
 const browser=await chromium.launch({channel:'chrome',chromiumSandbox:true});
 try{
  for(const [width,reducedMotion] of [[610,'no-preference'],[1280,'no-preference'],[610,'reduce']]){
   const page=await browser.newPage({viewport:{width,height:808},reducedMotion});
   const errors=[];
   page.setDefaultTimeout(4500);
   page.on('pageerror',e=>errors.push(e.message));
   await page.goto(origin+'/atlas/open.html');
   await page.locator('#properties').click();
   await page.locator('.atlas-world[data-hit=map]').waitFor();
   await page.locator('[data-atlas-lod="3"]').click();
   await page.waitForTimeout(600);
   const topic=page.locator('[data-atlas-topic="go-application-3-2"]');
   await topic.click();
   await page.waitForTimeout(680);
   assert.equal(await topic.getAttribute('aria-current'),'true');
   await page.locator('[data-geo09-marker][data-source="network-receive-parser"]').click();
   await page.screenshot({path:'atlas-work/concentric-10/narrow-'+width+'-'+reducedMotion+'.png'});
   const follow=page.locator('[data-geo09-follow][data-address="network.4/1"]');
   const rect=await follow.boundingBox();
   assert.ok(rect.x+rect.width<=width && rect.x>=248);
   await follow.click();
   await page.waitForTimeout(580);
   assert.equal(await page.locator('[data-atlas-lod="4"]').getAttribute('aria-current'),'true');
   await page.locator('[data-atlas-action=back]').click();
   await page.waitForTimeout(480);
   assert.equal(await topic.getAttribute('aria-current'),'true');
   await page.locator('[data-atlas-action=collapse]').click();
   await page.waitForTimeout(450);
   const b=await page.locator('[data-participant=network-receive-parser]').first().boundingBox();
   await page.mouse.dblclick(b.x+b.width/2,b.y+b.height/2);
   await page.getByRole('complementary',{name:'Properties'}).waitFor();
   await page.keyboard.press('Escape');
   assert.deepEqual(errors,[]);
   console.log('PASS world',width,reducedMotion);
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1;});
