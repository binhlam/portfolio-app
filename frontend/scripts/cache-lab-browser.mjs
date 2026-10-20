// Run from the repository root against compose.cache-lab.yml only.
import { chromium, expect } from '../node_modules/@playwright/test/index.mjs';
import fs from 'node:fs';
const browser = await chromium.launch({headless:true});
const context = await browser.newContext({viewport:{width:1440,height:1000}});
const page=await context.newPage();
let chatCalls=0;
const errors=[];
page.on('pageerror',error=>errors.push(error.message));
await page.route('**/api/chat',async route=>{
  chatCalls++;
  await route.fulfill({json:{request_id:'ui-fixture',answer:'This is a fixed UI-test answer that must survive an article update.',sources:[],trace:[],status:'answered'}});
});
const base='http://127.0.0.1:18083';
const api='http://127.0.0.1:18082';
const projectPath='/api/projects/lab-project-00';
const initial=await (await context.request.get(api+projectPath)).json();
try {
  await page.goto(base+'/projects/lab-project-00');
  await expect(page.getByRole('heading',{level:1})).toHaveText(initial.title);
  await page.getByRole('button',{name:/Ask about this project/}).click();
  await page.getByLabel('Your question about this project').fill('Keep this conversation open.');
  await page.getByRole('button',{name:'Send question'}).click();
  await expect(page.getByText('This is a fixed UI-test answer that must survive an article update.')).toBeVisible();
  await page.getByLabel('Your question about this project').fill('Unsent question remains here');
  let documentRequests=0;
  page.on('request',request=>{if(request.resourceType()==='document') documentRequests++;});
  for(const [name,viewport] of [['desktop',{width:1440,height:1000}],['mobile',{width:390,height:844}]]){
    await page.setViewportSize(viewport);
    const current=await (await context.request.get(api+projectPath)).json();
    const saved=await context.request.put(api+projectPath,{data:{...current,title:initial.title+' — '+name+' update'},headers:{Cookie:'portfolio_admin_session=local-cache-lab-test-session'}});
    expect(saved.status()).toBe(200);
    await expect(page.getByRole('heading',{level:1})).toHaveText(initial.title+' — '+name+' update');
    await expect(page.getByText('This article has been updated. You are reading the latest version.')).toBeVisible();
    await expect(page.getByLabel('Your question about this project')).toHaveValue('Unsent question remains here');
    await expect(page.getByText('This is a fixed UI-test answer that must survive an article update.')).toBeVisible();
    expect(chatCalls).toBe(1);expect(documentRequests).toBe(0);
    await page.screenshot({path:`.local/results/sse-${name}.png`,fullPage:false});
  }
  expect(errors).toEqual([]);
  fs.writeFileSync('.local/results/browser-check.json',JSON.stringify({desktop:true,mobile:true,realSSE:true,articleRefetched:true,chatAnswer:'UI fixture only',chatCalls,documentRequests,unsentQuestionPreserved:true,pageErrors:errors},null,2));
} catch (error) {
  await page.screenshot({path:'.local/results/browser-failure.png'});
  fs.writeFileSync('.local/results/browser-failure.json',JSON.stringify({errors,message:String(error)},null,2));
  throw error;
} finally {
  const current=await (await context.request.get(api+projectPath)).json();
  await context.request.put(api+projectPath,{data:{...current,title:initial.title},headers:{Cookie:'portfolio_admin_session=local-cache-lab-test-session'}});
  await browser.close();
}
