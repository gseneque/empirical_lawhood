/* SPDX-License-Identifier: MPL-2.0 */
/* Disclosed browser conformance controls; no native encounter or broadcast claim. */
import assert from 'node:assert/strict';
import {parseArgs} from 'node:util';
import {mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const {values}=parseArgs({options:{url:{type:'string'},'output-directory':{type:'string'},playwright:{type:'string'},chromium:{type:'string'}}});
for(const key of ['url','output-directory','playwright'])if(!values[key])throw Error(`Select --${key}.`);
const out=resolve(values['output-directory']);await mkdir(out,{recursive:true});
const {chromium}=await import(pathToFileURL(resolve(values.playwright)).href);
const browser=await chromium.launch({headless:true,...(values.chromium?{executablePath:values.chromium}:{}),chromiumSandbox:true});
const errors=[],requests=[],checks=[],measurements=[];
const context=await browser.newContext({reducedMotion:'reduce'});
const page=await context.newPage();
page.on('pageerror',error=>errors.push(error.message));
page.on('request',request=>requests.push({method:request.method(),url:request.url()}));
async function check(name,run){await run();checks.push({name,status:'PASS'});}
async function visibleSource(){await page.locator('#activity').filter({hasText:/Recorded|Unstarted|Idle|Active/}).waitFor();}
try{
  for(const width of [320,390,736,1024,1440]){
    await page.setViewportSize({width,height:1000});
    await page.goto(values.url+'/rubisco');await visibleSource();
    await check(`Rubisco at ${width}px`,async()=>{
      assert.match(await page.locator('#question').textContent(),/I95M/);
      assert.match(await page.locator('#disposition').textContent(),/unresolved/);
      assert.match(await page.locator('#molecule').textContent(),/Illustrative positions/);
      assert.equal(await page.locator('.metric').count(),3);
      assert.equal(await page.locator('.plot-line').count(),8);
      const size=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,width:innerWidth}));
      assert(size.scroll<=size.width+1,JSON.stringify(size));
      measurements.push({route:'rubisco',width,...size});
    });
    await page.screenshot({path:resolve(out,`rubisco-${width}.png`),fullPage:true});
  }
  await page.locator('#data-details summary').click();
  assert.equal(await page.locator('#data-table tbody tr').count(),248);
  await page.goto(values.url+'/quake');await visibleSource();
  await check('Quake remains unstarted without a fake video or actor trace',async()=>{
    assert.equal((await page.locator('#activity').textContent()).trim(),'Unstarted');
    assert.equal(await page.locator('iframe').count(),0);
    assert.match(await page.locator('#events').textContent(),/No participant events/);
    assert.match(await page.locator('#inquiry-summary').textContent(),/No organisation state has been released/);
    assert.equal(await page.locator('.inquiry-panel').count(),9);
  });
  await page.screenshot({path:resolve(out,'quake-unstarted.png'),fullPage:true});
  const preparedQuake=await (await context.request.get(values.url+'/api/snapshots/quake')).json();
  const activeFixture=structuredClone(preparedQuake);
  activeFixture.version='1.2.0';
  activeFixture.identity={...activeFixture.identity,publisher_generation:'disclosed-viewer-fixture',sequence:1};
  activeFixture.state={...activeFixture.state,activity:'active',scientific_disposition:'Exposed rendering fixture; no native scientific result'};
  activeFixture.question='Disclosed software fixture: can the viewer preserve an unresolved prediction?';
  activeFixture.infrastructure={automatic_respawn:false,last_action:null};
  const fixtureRecord=(id,status,summary,extra={})=>({id,status,summary,source_input_sequence:3,...extra});
  activeFixture.learning={schema:'el.online-inquiry-view.v2',version:2,status:'disclosed-software-fixture',observations_consumed:3,transitions_observed:2,model_updates:2,prospective_assessments:1,selection_criterion:'Disclosed rendering control only',evidence_ceiling:'NON_PROMOTABLE',
    repertoire:[fixtureRecord('operation.fixture','local-candidate','A retained operation has only the supplied local support.',{related_ids:['record.fixture'],support:{uses:1,passed:0,failed:0}})],
    operative_records:[fixtureRecord('record.fixture','available','This retained distinction enters the selected operation.',{related_ids:['operation.fixture'],support:{record_sequences:[1,3],required_by:['operation.fixture']}})],
    active_work:{id:'work.fixture',kind:'ordinary-contact',status:'selected',question_id:null,operation_id:null,requirement_id:null,source_input_sequence:3,record_sequences:[1,3],reason:'Disclosed ordinary contact has no scientific question.'},
    questions:[fixtureRecord('question.fixture','open','An unresolved question from the disclosed fixture.')],
    predictions:[fixtureRecord('prediction.fixture','sealed','The exact prediction must remain unchanged.',{predicted:{s0:'0.123456789012345678901'},proposal_id:'proposal.fixture'})],
    assessments:[fixtureRecord('assessment.fixture','unevaluable','The later observation is missing.',{observed:null,error:null,proposal_id:'proposal.fixture'})],
    regularities:[fixtureRecord('regularity.fixture','local-candidate','Support is local and incomplete.',{support:'2'})],
    prerequisites:[fixtureRecord('prerequisite.fixture','proposed','Joined use is unresolved.',{requirement_id:'requirement.fixture'})],
    actions:[fixtureRecord('action.fixture','selected','A selected action does not establish delivery.',{proposal_id:'proposal.fixture'})]};
  await page.route('**/api/snapshots/quake',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(activeFixture)}));
  await page.goto(values.url+'/quake');await visibleSource();
  await check('disclosed active inquiry preserves exact values and unknown outcomes',async()=>{
    assert.match(await page.locator('#inquiry-predictions').textContent(),/0\.123456789012345678901/);
    assert.match(await page.locator('#inquiry-assessments').textContent(),/Observed response rate: Unavailable/);
    assert.match(await page.locator('#inquiry-prerequisites').textContent(),/Joined use is unresolved/);
    assert.match(await page.locator('#inquiry-infrastructure').textContent(),/Automatic respawn: disabled/);
    assert.match(await page.locator('#inquiry-scope').textContent(),/Condition supply and subsequent use remain separate claims/);
    assert.match(await page.locator('#inquiry-active-work').textContent(),/No scientific question assigned/);
    assert.match(await page.locator('#inquiry-active-work').textContent(),/Available records/);
    assert.match(await page.locator('#inquiry-operative_records').textContent(),/operation.fixture/);
    assert.match(await page.locator('#inquiry-repertoire').textContent(),/record.fixture/);
    assert.doesNotMatch(await page.locator('#inquiry-state').textContent(),/Model updates/);
    assert.equal(await page.locator('.inquiry-records>li').count(),8);
  });
  for(const width of [320,736,1440]){
    await page.setViewportSize({width,height:1000});
    await check(`disclosed active inquiry at ${width}px`,async()=>{const size=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,width:innerWidth}));assert(size.scroll<=size.width+1,JSON.stringify(size));});
    await page.screenshot({path:resolve(out,`quake-inquiry-fixture-${width}.png`),fullPage:true});
  }
  activeFixture.identity.publisher_generation='disclosed-replacement-fixture';
  activeFixture.learning=null;
  await check('a different source generation clears prior inquiry values',async()=>{
    await page.locator('#inquiry-summary').filter({hasText:'No organisation state has been released'}).waitFor();
    assert.match(await page.locator('#inquiry-summary').textContent(),/No organisation state has been released/);
    assert.doesNotMatch(await page.locator('#inquiry-predictions').textContent(),/0\.123456789012345678901/);
    assert.doesNotMatch(await page.locator('#inquiry-active-work').textContent(),/Disclosed ordinary contact/);
  });
  await page.unroute('**/api/snapshots/quake');
  await page.goto(values.url+'/quake');await visibleSource();
  await check('keyboard navigation has visible targets',async()=>{
    await page.keyboard.press('Tab');
    const name=await page.evaluate(()=>document.activeElement.textContent);
    assert(name.includes('Skip to'));
    await page.keyboard.press('Enter');
    assert.equal(await page.evaluate(()=>document.activeElement.id),'main');
  });
  await page.goto(values.url+'/rubisco');await visibleSource();
  await page.evaluate(()=>{document.documentElement.style.zoom='2';});
  await check('200 percent zoom avoids horizontal overflow',async()=>{const v=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,width:innerWidth}));assert(v.scroll<=v.width+1,JSON.stringify(v));});
  await page.screenshot({path:resolve(out,'rubisco-zoom200.png'),fullPage:true});
  await page.evaluate(()=>{document.documentElement.style.zoom='1';});
  await check('paused polling retains source ages and stops requests',async()=>{
    await page.locator('#pause').click();await page.waitForTimeout(100);
    const count=requests.filter(r=>r.url.includes('/api/snapshots')).length;
    await page.waitForTimeout(2300);
    assert.equal(requests.filter(r=>r.url.includes('/api/snapshots')).length,count);
    assert.equal(await page.locator('#pause').textContent(),'Resume updates');
  });
  await check('viewer traffic contains only passive reads',async()=>{
    assert(requests.every(r=>r.method==='GET'));
    const allowed=new Set(['/rubisco','/quake','/assets/style.css','/assets/app.mjs','/assets/model.mjs','/api/snapshots/rubisco','/api/snapshots/quake','/api/history/quake','/favicon.ico']);
    assert(requests.every(r=>new URL(r.url).origin===new URL(values.url).origin&&allowed.has(new URL(r.url).pathname)),JSON.stringify(requests));
  });
  assert.deepEqual(errors,[]);
  const memory=await page.evaluate(()=>performance.memory?{usedJSHeapSize:performance.memory.usedJSHeapSize,totalJSHeapSize:performance.memory.totalJSHeapSize}:null);
  await writeFile(resolve(out,'browser-results.json'),JSON.stringify({scope:'EXPOSED_SOFTWARE_CONTROLS_ONLY',checks,measurements,memory,request_count:requests.length,requests,errors,actual_native_calls:0,real_broadcast_commissioning:'NOT_EXECUTED'},null,2));
  console.log(JSON.stringify({checks:checks.length,status:'PASS',request_count:requests.length,errors,memory}));
}finally{await browser.close();}
