// Real local GStreamer staging UI smoke, not a mocked API.
const { chromium }=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const url=process.argv[2], token=process.env.CLUB66_OPERATOR_TOKEN;
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const get=async()=>await (await fetch(url+'/state')).json();
  const post=async(body)=>await fetch(url+'/vj/command',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(body)});
  const wait=async(fn)=>{for(let i=0;i<80;i++){if(await fn())return;await new Promise(r=>setTimeout(r,100))}throw Error('condition timed out')};
  const enabled=async(sel)=>await page.locator(sel).isEnabled();
  await page.goto(url+'/visual-booth');
  await wait(async()=>await page.locator('#layers .layer').count()===3);
  await wait(async()=>await page.locator('#cb').evaluate(x=>x.complete&&x.naturalWidth>0));
  assert.match(await page.locator('#cb').getAttribute('src'),/\/vj\/composite.jpg/);
  // Create a draft using the actual input event, then mutate the server from
  // another operator request. The stale draft must not overwrite that revision.
  const slider=page.locator('#layers input[type=range]').first();
  await slider.evaluate(e=>{e.value='0.25';e.dispatchEvent(new Event('input',{bubbles:true}))});
  const st=(await get()).smart_vj;
  const newer=JSON.parse(JSON.stringify(st.preview));newer[0].opacity=.75;
  const res=await post({op:'edit',layers:newer,session:st.session,expected_revision:st.revision,request_id:'browser-other-tab'});
  assert.equal(res.status,200);
  await slider.evaluate(e=>e.dispatchEvent(new Event('change',{bubbles:true})));
  await wait(async()=>(await page.locator('#status').innerText()).includes('review current scene'));
  assert.equal((await get()).smart_vj.preview[0].opacity,.75);
  assert.equal(await page.locator('#layers input[type=range]').first().inputValue(),'0.75');
  // Kill and reauthorize through the actual UI. One press must not reauthorize.
  await page.locator('#kill').click();
  await wait(async()=>await enabled('#allow'));
  assert.equal(await page.locator('#tally').innerText(),'BOOTH KILLED');
  assert.equal(await enabled('#reset'),false);
  await page.locator('#allow').click();
  assert.equal(await page.locator('#allow').innerText(),'CONFIRM ALLOW');
  assert.ok((await get()).engine.killed_sources.includes('visual:booth'));
  await page.locator('#allow').click();
  await wait(async()=>await enabled('#reset'));
  await page.locator('#reset').click();
  assert.equal(await page.locator('#reset').innerText(),'CONFIRM RESET');
  assert.equal((await get()).smart_vj.black,true);
  await page.locator('#reset').click();
  await wait(async()=>!(await get()).smart_vj.black);
  assert.notEqual((await get()).engine.video_bus,'visual:booth');
  assert.equal((await get()).engine.audio_bus,'file:pulse');
  // Check audit includes accepted, refused and replayed protocol requests.
  const audit=await (await fetch(url+'/audit')).json();
  assert.ok(audit.some(x=>x.op==='smart_vj:edit'&&x.accepted));
  assert.ok(audit.some(x=>x.op==='smart_vj:edit'&&!x.accepted&&x.reason.includes('refresh')));
  assert.ok(audit.some(x=>x.op==='smart_vj:edit'&&x.duplicate));
  assert.deepEqual(errors,[]);
  console.log('BROWSER_PASS committed preview, stale draft reconciliation, two-press allow/reset, no auto-route, audit');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
