// Local logic plus a DOM/WebGL API simulation. Real shader tests live in check_gl.py.
const assert=require('node:assert/strict');
const {test}=require('node:test');
const vm=require('node:vm');
const {execFileSync}=require('node:child_process');
const {controller}=require('./controls.js');
// The page as committed: local bumpers (ANALOG_BUMPERS) are left out even when the shell has them set.
const html=execFileSync('python3',['-c','from build import build;print(build())'],{encoding:'utf8',maxBuffer:12000000,env:{...process.env,ANALOG_BUMPERS:''}});
const js=html.split('<script>')[1].split('</script>')[0];
const data=JSON.parse(js.split('const assets=')[1].split(';\n')[0]);
function mock(navigator,extra={},globals={},page=html){
  const elements={},events={},uniform={},raf=[],videos=[];
  const gl=new Proxy({
    TEXTURE0:1,TEXTURE1:2,RGB:'RGB',RGBA:'RGBA',allocs:[],FRAMEBUFFER_COMPLETE:36053,checkFramebufferStatus:()=>36053,
    activeTexture(unit){gl.unit=unit},texImage2D(...args){gl.allocs.push([gl.unit,args])},getImageData:(x,y,w=512,h=288)=>({data:new Uint8Array(w*h*4)}),createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4),width:w,height:h}),getShaderParameter:()=>true,getProgramParameter:()=>true,getUniformLocation:(_,k)=>k,
    uniform1f:(k,v)=>uniform[k]=v,uniform1i:(k,v)=>uniform[k]=v,uniform3f:(k,...v)=>uniform[k]=v,uniform2f:(k,...v)=>uniform[k]=v,uniform4f:(k,...v)=>uniform[k]=v,uniform4fv:(k,v)=>uniform[k]=Array.from(v),
    MAX_VERTEX_TEXTURE_IMAGE_UNITS:35660,MAX_TEXTURE_IMAGE_UNITS:34930,MAX_COMBINED_TEXTURE_IMAGE_UNITS:35661,getParameter:k=>k===35661?extra.units||16:k===35660||k===34930?16:undefined,deleted:0,deleteTexture(){gl.deleted++},
    drawArrays(){gl.count=(gl.count||0)+1;gl.log.push('draw')},log:[],copyTexSubImage2D(){gl.log.push('copy'+gl.unit)},count:0,draws:[],drawImage(...a){if(gl.draws.length<5000)gl.draws.push(a)}
  },{get:(o,k)=>k in o?o[k]:()=>{}});
  function element(tag='div'){
    return {
      tagName:tag.toUpperCase(),style:{setProperty(){}},addEventListener(n,cb){this[n]=cb},
      setAttribute(k,v){this[k]=v},getContext:(kind,options)=>{if(kind==='webgl')gl.options=options;return gl},click(){this.onclick()},
      getBoundingClientRect:()=>({left:0,bottom:100,width:100,height:100}),setPointerCapture(){},
      replaceChildren(...items){this.items=items;this.value=items[0]?.value||''},
      append(...boxes){for(const box of boxes)if(box.innerHTML)for(const id of box.innerHTML.matchAll(/ id="(\w+)"/g))elements[id[1]]=element();else (this.options||=[]).push(box)},
      async decode(){},pause(){},async play(){},captureStream:()=>({getTracks:()=>tracks,addTrack:()=>added++}),toBlob(cb){cb(new Blob(['png']))},
    };
  }
  // Each element as the page opens: hidden if the page hides it; a button with its label.
  for(const item of page.split('<script>')[0].matchAll(/<(\w+) ([^>]*?\bid="(\w+)"[^>]*)>([^<]*)/g)){
    assert(!elements[item[3]],item[3]);elements[item[3]]=element(item[1]);if(/(^|\s)hidden(\s|=|$)/.test(item[2]))elements[item[3]].hidden=true;
    if(item[1]==='button'&&item[4].trim())elements[item[3]].textContent=item[4].trim();
  }
  // Inert data (local clips): its text, and remove().
  for(const [,id,text] of page.split('<script>')[0].matchAll(/<script type="application\/octet-stream" id="(\w+)">([^<]*)<\/script>/g))
    Object.assign(elements[id],{textContent:text,remove(){delete elements[id]}});
  elements.resolution.value='768';
  const tracks=[{stop(){}}];
  let added=0;
  elements.screen.captureStream=()=>({getTracks:()=>tracks,addTrack:()=>added++});
  class Recorder {
    static isTypeSupported(){return true}
    constructor(stream,options){Recorder.last=options}
    start(){this.state='recording'}
    stop(){this.state='inactive';this.ondataavailable({data:new Blob(['test'])});this.onstop()}
  }
  class AudioContext {
    resume(){return Promise.resolve()}
    createAnalyser(){return {connect(){},disconnect(){},frequencyBinCount:1024}}
    createMediaElementSource(){return {connect(){},disconnect(){}}}
    createMediaStreamDestination(){return {stream:{getAudioTracks:()=>tracks}}}
  }
  const ctx={Blob,MediaRecorder:Recorder,ImageData:class {constructor(data,width,height){Object.assign(this,{data,width,height})}},Audio:class {play(){return Promise.resolve()} pause(){} load(){} removeAttribute(){}},
    setTimeout:()=>0,clearTimeout:()=>{},document:{getElementById:id=>elements[id],createElement:tag=>{const obj=element(tag);if(tag==='video')videos.push(obj);return obj},addEventListener:(k,v)=>events[k]=v},
    requestAnimationFrame:f=>raf.push(f),Image:function(){return element('img')},
    atob,performance,window:{navigator,AudioContext,MediaRecorder:Recorder,addEventListener:(k,v)=>events[k]=v,...extra},URL:{createObjectURL:f=>f.name,revokeObjectURL(){}},...globals};
  vm.runInNewContext(page===html?js:page.split('<script>')[1].split('</script>')[0],ctx);
  return {read:code=>vm.runInNewContext(code,ctx),added:()=>added,el:elements,ev:events,uniform,gl,videos,frame:t=>raf.shift()(t),state:()=>vm.runInNewContext('model.current()',ctx)};
}
test('self-contained build with local sources only',()=>{
  assert(!html.includes('/*ASSETS*/'));
  // The page fetches nothing but the MASTER BUS feed, from the origin it was served from (the bus helper).
  assert(html.includes("connect-src 'self';"));assert.deepEqual([...html.matchAll(/fetch\(([^)]*)\)/g)].map(m=>m[1]),["'bus',{cache:'no-store',signal:busAbort?.signal}"]);
  assert(!/<(script|img|link).*?(src|href)="http/.test(html));
  assert(data.front.startsWith('data:image/png;base64,'));
});
test('pad range, release, immutability and reset',()=>{
  const m=controller(data.presets), original=m.current();
  m.move(2,-3);assert.equal(m.current().bend,100);assert.equal(m.current().chroma,original.chroma);
  m.move(NaN,0);assert.deepEqual(m.current(),original);
  m.adjust('drive',200);assert.equal(m.current().drive,100);
  assert.throws(()=>m.adjust('drive',NaN));assert.throws(()=>m.select('unknown'));
  m.select('MONITOR');assert.deepEqual(m.current(),original);
});
test('scene snapshots never capture offsets or override bypass',()=>{
  const m=controller(data.presets);
  m.select('TAPE');m.adjust('hue',30);const saved=m.current();
  m.move(1,1);m.store('A');m.toggle();m.select('ACID');m.store('B');
  m.recall('A');assert.deepEqual(m.current(),saved);assert(m.bypass);
  m.recall('B');assert.equal(m.current().name,'ACID');
});
const settle=()=>new Promise(r=>setImmediate(r));
// The page's own nesting: each static element's nearest ancestor with an id (null at the top).
function nesting(page){
  const up={},stack=[],empty=new Set(['input','br','img','meta','link','hr','source','wbr']);
  for(const m of page.split('<script>')[0].replace(/<!--[\s\S]*?-->/g,'').matchAll(/<(\/?)(\w+)([^>]*)>/g)){
    const [,close,tag,attrs]=m;
    if(close){while(stack.length&&stack.pop().tag!==tag);continue}
    const id=attrs.match(/\bid="(\w+)"/)?.[1],above=stack.findLast(s=>s.id)?.id;
    if(id)up[id]=above||null;
    if(!empty.has(tag))stack.push({tag,id});
  }
  return up;
}
// The static elements shown (none of them or their ancestors hidden), in the page's order.
const shownIn=(el,up=nesting(html))=>Object.keys(up).filter(id=>{for(let a=id;a;a=up[a])if(el[a]?.hidden)return false;return true});
test('embedded controls and render loop preserve view state and bypass',async()=>{
  const {el,frame,state,ev,uniform,gl,read}=mock();await settle();
  frame(1);assert.equal(gl.count,2,'the screen pass, then the glass');assert.equal(uniform.look,12);
  el.receiver.click();el.play.click();frame(100);frame(140);assert(uniform.decay>0);
  el.acid.click();frame(180);assert.equal(uniform.look,2);assert.equal(uniform.decay,0);
  const v=state();
  el.edit.click();assert.equal(el.master.hidden,false);el.perform.click();
  assert.equal(el.master.hidden,true);assert.deepEqual(state(),v);
  for(const cancel of [()=>el.pad.onpointercancel({pointerId:1}),()=>ev.blur(),()=>el.pad.onlostpointercapture({pointerId:1})]){
    el.pad.onpointerdown({button:0,pointerId:1,clientX:100,clientY:0});
    assert.equal(state().chroma,100);cancel();assert.deepEqual(state(),v);
  }
  el.storeA.click();el.tape.click();el.recallA.click();assert.deepEqual(state(),v);
  el.bypass.click();frame(220);assert.equal(uniform.wet,0);
  el.kaleido.click();frame(260);assert.equal(uniform.shape,2);assert.equal(uniform.wet,0);
  el.bypass.click();frame(300);assert.equal(uniform.decay,0);
  el.resolution.value='1280';el.resolution.onchange();frame(340);assert.equal(read('gpu.size().join()'),'1280,720');
  el.reset.click();assert.deepEqual(state(),v);
  el.screen.webglcontextlost({preventDefault(){}});frame(380);assert.match(el.note.textContent,/lost/);
});
test('stale local loads cannot replace a new choice',async()=>{
  const {el,videos,read}=mock();await settle();
  const file={name:'demo.mp4',type:'video/mp4'};
  el.file.onchange({target:{files:[file]}});
  el.demo.click();videos[0].onloadeddata();assert.equal(el.filename.textContent,'Dusk / 01');
  el.file.onchange({target:{files:[file]}});videos[1].onloadeddata();
  assert.equal(el.filename.textContent,file.name);assert.equal(videos[1].muted,true);
  assert(!read('run'),'opened paused, it waits for PLAY');
  el.file.onchange({target:{files:[{type:'image/svg+xml'}]}});
  assert.match(el.note.textContent,/Select a video/);
});
test('opens on the clean picture: MIX 0, no look lit; a look, MIX or AUTO FX brings effects in',async()=>{
  let {el,frame,uniform,state}=mock();await settle();
  frame(1);assert.equal(uniform.wet,0);assert.match(el.title.textContent,/CLEAN/);   // MIX 0: the shader returns the source untouched
  for(const k of ['amount','drive','feedback','timebase'])assert.equal(uniform[k],0,k);
  assert.equal(['receiver','vhs','acid','monitor'].some(id=>el[id]['aria-pressed']==='true'),false);
  el.timebase.oninput({target:{value:80}});el.reset.click();frame(20);assert.equal(uniform.wet,0,'RESET keeps the clean opening');assert.equal(uniform.timebase,0);
  el.vhs.click();frame(40);assert.equal(el.vhs['aria-pressed'],'true');assert(uniform.wet>.9);assert.equal(uniform.timebase,.45);
  ({el,frame,uniform}=mock());await settle();
  el.wet.oninput({target:{value:60}});frame(1);assert.equal(uniform.wet,.6);assert.equal(el.receiver['aria-pressed'],'true');
  ({el,frame,uniform,state}=mock());await settle();
  el.bpm.value='200';el.period.value='1';el.auto.click();el.play.click();
  for(let t=1;t<=60;t++)frame(t*40);
  assert.notEqual(state().name,'RECEIVER');assert(uniform.wet>.9,'the first rotated look comes in at its own MIX');
});
// The signal chain on its own: faults go into the composite signal and the modeled television has to cope.
const {signalChain}=require('./signal.js');
function picture(draw){const img=new Uint8ClampedArray(752*240*4);for(let y=0;y<240;y++)for(let x=0;x<752;x++)img.set([...draw(x,y),255],4*(y*752+x));return img}
const bars=[[191,191,191],[191,191,0],[0,191,191],[0,191,0],[191,0,191],[191,0,0],[0,0,191]];
const barsLine=picture((x,y)=>y===120?[255,255,255]:bars[Math.floor(x*7/752)]);
const quiet={timebase:0,wow:50,jitter:50,snow:0,weakSync:0,ghost:0,hum:0,tracking:0,afc:30,vhold:30,hhold:30};
const steady={roll:false,tear:false,track:false,rf:1,gap:0};
function tv(img=barsLine){
  const chain=signalChain();let t=0,out;
  const run=(n,p={},g={})=>{for(let i=0;i<n;i++){t+=1/30;out=chain.process(img,{...quiet,...p},t,{...steady,...g})}return chain.report};
  const px=(x,y)=>[...out.subarray(4*(y*736+x),4*(y*736+x)+3)];
  const brightRow=()=>{let best=-1,max=-1;for(let y=0;y<240;y++){let s=0;for(let x=100;x<600;x+=5)s+=px(x,y).reduce((a,b)=>a+b);if(s>max){max=s;best=y}}return best};
  return {run,px,brightRow,report:()=>chain.report,time:()=>t};
}
const edgeImage=picture(x=>x<376?[0,0,0]:[220,220,220]);
const edgeAt=(px,y)=>{let x=0;while(x<735&&px(x,y)[0]<110)x++;return x};
test('signal chain: a clean signal locks on every line and decodes colour within a few levels',()=>{
  const {run,px,brightRow}=tv();const r=run(3);
  assert.equal(r.syncLines,262);assert.equal(r.lockedLines,262);assert.equal(r.colour,true);
  assert.equal(brightRow(),120,'line 21 of the signal is the top row of the picture');
  let e=0,n=0;
  for(let y=10;y<230;y+=7)for(let x=20;x<716;x+=9){if(y===120)continue;const c=bars[Math.floor((x+8)*7/752)],o=px(x,y);for(let i=0;i<3;i++){e+=Math.abs(o[i]-c[i]);n++}}
  assert(e/n<6,'mean colour error '+(e/n).toFixed(1));
});
test('signal chain: without vertical sync the set free-runs and rolls; it relocks once sync falls in its window',()=>{
  const {run,brightRow}=tv();run(3);
  // Each field the picture moves up by the difference between the set's free-running scan and the 262-line field.
  const steps=vhold=>{run(2,{vhold},{roll:true});const rows=[];for(let i=0;i<8;i++){run(1,{vhold},{roll:true});rows.push(brightRow())}
    return rows.slice(1).map((r,i)=>rows[i]-r).filter(d=>d>0)};
  const slow=steps(30),fast=steps(70);
  assert(slow.length>3&&slow.every(d=>Math.abs(d-18)<=2),'V HOLD 30: '+slow);
  assert(fast.filter(d=>Math.abs(d-34)<=2).length>=Math.max(3,fast.length-1),'V HOLD 70: '+fast);
  let back=0;for(let i=0;i<60&&brightRow()!==120;i++){run(1);back++}
  assert.equal(brightRow(),120);run(10);assert.equal(brightRow(),120,'stays locked');assert(back<45,'relocked in '+back+' frames');
});
test('signal chain: without horizontal sync the flywheel coasts, drifts to free run and tears; it relocks',()=>{
  const edge=picture(x=>x<376?[0,0,0]:[220,220,220]);
  const {run,px}=tv(edge);run(3);
  const spread=()=>{const xs=[];for(let y=0;y<240;y+=8){let x=0;while(x<735&&px(x,y)[0]<110)x++;xs.push(x)}return Math.max(...xs)-Math.min(...xs)};
  assert(spread()<4,'straight edge when locked');
  const r=run(4,{},{tear:true});assert.equal(r.lockedLines,0);assert(r.syncLines<12,'only the vertical interval pulses');
  assert(spread()>200,'torn: the edge wanders '+spread()+' samples');
  assert.equal(run(8).lockedLines,262);assert(spread()<4);
});
test('signal chain: loss of carrier brings snow at full gain; colour returns fields after the picture',()=>{
  const {run,px}=tv();run(3);
  let r=run(6,{},{rf:0});assert(r.lockedLines<10,'no lock in snow');assert.equal(r.colour,false);
  let sum=0;for(let y=0;y<240;y+=3)for(let x=0;x<736;x+=3){const o=px(x,y);sum+=o[0];assert(o[0]===o[1]&&o[1]===o[2],'colour killer: snow is grey')}
  assert(sum/(80*246)>70,'snow is bright: '+(sum/(80*246)).toFixed(0));
  const colour=[];for(let i=0;i<8;i++)colour.push(run(1).colour);
  assert.equal(colour[0],false,'colour waits for steady burst');assert.equal(colour.at(-1),true);
});
test('signal chain: a multipath ghost lands at its delay and strength',()=>{
  const bar=picture(x=>x>=300&&x<312?[255,255,255]:[0,0,0]);
  const clean=tv(bar),ghost=tv(bar);clean.run(3);ghost.run(3,{ghost:50});
  const d=18+Math.round(30*.5),row=100,luma=(t,x)=>t.px(x,row).reduce((a,b)=>a+b)/3;
  const echo=298+d;   // the bar's centre, source 306 of 752, is sample 298 of the 736 the tube shows
  assert(luma(ghost,echo)-luma(clean,echo)>30,'echo '+luma(ghost,echo).toFixed(0)+' vs '+luma(clean,echo).toFixed(0));
  assert(luma(clean,echo+30)<12&&luma(ghost,echo+30)<12);
});
test('signal chain: the set follows slow tape wow; a slower AFC lets more of it through',()=>{
  const edge=picture(x=>x<376?[0,0,0]:[220,220,220]);
  const spread=afc=>{const {run,px}=tv(edge);run(2);const xs=[];
    for(let f=0;f<10;f++){run(1,{timebase:100,wow:100,jitter:0,afc});for(let y=20;y<220;y+=10){let x=300;while(x<500&&px(x,y)[0]<110)x++;xs.push(x)}}
    const m=xs.reduce((a,b)=>a+b)/xs.length;return Math.sqrt(xs.reduce((a,b)=>a+(b-m)**2,0)/xs.length)};
  const fast=spread(100),slow=spread(0);
  assert(slow>fast*1.5,'AFC 0 spread '+slow.toFixed(2)+' vs AFC 100 '+fast.toFixed(2));
});
test('signal chain: a glitching frame synchroniser slips whole bands while the set stays locked',()=>{
  const clean=tv(edgeImage);clean.run(3);const home=edgeAt(clean.px,120);
  const {run,px}=tv(edgeImage);let slipped=0;run(2,{framesync:70});
  for(let f=0;f<14;f++){
    const r=run(1,{framesync:70});assert.equal(r.lockedLines,262,'the synchroniser regenerates sync');
    for(let b=0;b<23;b++){
      const r0=Math.ceil(b*240/23)+1,r1=Math.floor((b+1)*240/23)-2,xs=[];
      for(let y=r0;y<=r1;y++)xs.push(edgeAt(px,y));
      assert(Math.max(...xs)-Math.min(...xs)<=3,'a band moves as one');
      if(Math.abs(xs[0]-home)>20)slipped++;
    }
  }
  assert(slipped>10,'bands slipped: '+slipped);
});
test('signal chain: a creased tape and an early head switch break the lines they cross, and only those',()=>{
  const clean=tv(edgeImage);clean.run(3);const home=edgeAt(clean.px,60);
  const {run,px,time}=tv(edgeImage);let bottom=0,quiet=0,quietN=0;
  for(let f=0;f<20;f++){
    run(1,{crease:100});
    // At 100 the crease is three times as wide (its bump reaches 63 lines either side) and the switch 66 lines up; the
    // switch's step, three times as hard, snaps back at the next field's start, and the top lines hook while the
    // flywheel catches up (down to about row 110).
    const crease=240*(((.78+.13*time())%1+1)%1);
    for(let y=0;y<240;y+=2){
      const off=Math.abs(edgeAt(px,y)-home);
      if(y>=214&&y<=220&&off>6)bottom++;
      if(y>=115&&y<160&&Math.abs(y-crease)>70&&Math.abs(y-crease+240)>70&&Math.abs(y-crease-240)>70){quietN++;if(off>3)quiet++}
    }
  }
  assert(bottom>30,'head switch skews the bottom lines: '+bottom);
  assert(quiet/quietN<.04,'lines away from the crease and the switch stay put: '+quiet+'/'+quietN);
});
test('signal chain: interference tears the picture where its burst crosses, through the sync separator',()=>{
  // A dark picture, as the separator is most exposed where the line ends in black.
  const bar=picture(x=>x>=300&&x<312?[220,220,220]:[0,0,0]);
  const clean=tv(bar);clean.run(3);const home=edgeAt(clean.px,120);
  const {run,px,time}=tv(bar);let near=0,far=0;
  for(let f=0;f<60;f++){
    run(1,{interference:67,afc:70});
    const band=262*(1-(((time()*.21+.3)%1)+1)%1)-21;
    // The burst, and the lines below it while the flywheel recovers.
    for(let y=0;y<240;y++)if(Math.abs(edgeAt(px,y)-home)>4){let d=y-band;d-=262*Math.round(d/262);d>-25&&d<70?near++:far++}
  }
  assert(near>600,'torn rows at the burst: '+near);assert(near>5*far,'mostly at the burst: '+near+' vs '+far);
  const quiet=tv(bar);quiet.run(3);let torn=0;for(let y=0;y<240;y++)if(Math.abs(edgeAt(quiet.px,y)-home)>4)torn++;assert.equal(torn,0);
});
test('signal chain: BEND pulls the horizontal oscillator; the AFC pulls back on slow bends, not fast ripples',()=>{
  const clean=tv(edgeImage);clean.run(3);const home=edgeAt(clean.px,120);
  const spread=(afc,bend)=>{const {run,px}=tv(edgeImage);run(2,{afc});let sum=0,n=0;
    for(let f=0;f<12;f++){run(1,{afc,bend});for(let y=0;y<240;y++){const o=edgeAt(px,y)-home;sum+=o*o;n++}}return Math.sqrt(sum/n)};
  assert(spread(30,0)<1,'no bend, no movement');
  const slow=spread(0,60),fast=spread(100,60);
  assert(slow>20,'AFC 0 lets the bend through: '+slow.toFixed(1));assert(fast<slow*.6,'AFC 100 holds it down: '+fast.toFixed(1));
  assert(fast>5,'but the fast ripple still passes: '+fast.toFixed(1));
});
test('the shader draws no damage: SYNC and NOISE are signal knobs, BEND only shapes ACID\'s colour',()=>{
  const frag=require('fs').readFileSync(__dirname+'/analog.frag','utf8');
  assert(!/syncAmt|noiseAmt|timebase|dropout/.test(frag));
  assert.equal((frag.match(/\bbend\b/g)||[]).length,2,'declared, and the ACID stripe density');
  const rx=require('fs').readFileSync(__dirname+'/receiver.js','utf8');assert(!/syncAmt|noiseAmt|v\.bend/.test(rx));
});
// Real WebGL refuses to copy an alpha-less screen into an RGBA texture (GL_INVALID_OPERATION), which left the history
// frame black in Chrome: no persistence, feedback or trails. The history texture must match the screen.
test('camera: shutter, frame rate and readout set the exposure and the bar\'s drift; focus, framing and sensor size set what of the tube it resolves',()=>{
  const {cameraModel,exposureFor,FIELD_RATE}=require('./camera.js');
  const base={camera:1,shutter:20,fps:30,readout:55,framing:40,tilt:12,focus:85,handheld:0,density:85};
  assert(Math.abs(FIELD_RATE-60.054)<.001,'the signal chain\'s field rate');
  assert.equal(exposureFor({...base,shutter:0}),1/30);
  assert(Math.abs(1/exposureFor({...base,shutter:100})-2000)<1);
  assert.equal(exposureFor({...base,shutter:0,fps:60}),1/60,'never longer than a frame');
  // At 30 fps the set's 60.05 Hz fields slip 0.0018 of a field a frame, so the bar crawls; at 25 fps it jumps.
  const step=fps=>{const at=t=>cameraModel({...base,fps},t,768,432).phase;return ((at(10+1/fps)-at(10))%1+1)%1};
  assert(Math.abs(step(30)-(FIELD_RATE/30-2))<1e-6);
  assert(Math.abs(step(25)-(FIELD_RATE/25-2))<1e-6);
  assert.deepEqual(cameraModel(base,10.001,768,432),cameraModel(base,10.002,768,432),'nothing moves within a frame');
  assert(cameraModel(base,3,768,432).offset.every(x=>x===0),'steady hands');
  assert.equal(new Set([1,2,3].map(t=>cameraModel({...base,handheld:100},t,768,432).offset[0])).size,3,'a hand moves it');
  const grille=(o,w=768,h=432)=>Math.abs(cameraModel({...base,...o},3,w,h).grilleGain[0]);
  assert(grille({focus:100})>3*grille({focus:0}),'defocus blurs the grille away');
  assert(grille({framing:100})>grille({framing:0}),'closer, the grille is coarser on the sensor');
  assert(grille({},1920,1080)>grille({}),'more photosites resolve it better');
  const frag=require('node:fs').readFileSync(__dirname+'/camera.frag','utf8');
  assert(!/clock|\bsin\(/.test(frag),'the camera draws no motion of its own: time enters only as the frame\'s phase');
});
test('COLOUR in the signal: comparators band a grey ramp through the encoder; the sequencer steps from the line it lands on',()=>{
  const {signalChain}=require('./signal.js');
  const W=752,H=240,ramp=new Uint8ClampedArray(W*H*4);for(let y=0;y<H;y++)for(let x=0;x<W;x++){const v=255*x/W;ramp.set([v,v,v,255],4*(y*W+x))}
  const base={afc:30,vhold:30,hhold:30,timebase:0,wow:50,jitter:50,snow:0,weakSync:0,ghost:0,hum:0,tracking:0,crease:0,framesync:0,interference:0,bend:0,swing:0,
    colourMix:100,palette:0,colourBands:4,colourSoft:5,colourStep:0,colourRate:0};
  const run=p=>{const c=signalChain();let s;for(let i=0;i<6;i++)s=c.process(ramp.slice(),p,i/30,{rf:1,gap:0});return (r,x)=>[0,1,2].map(i=>s[4*(r*c.width+x)+i])};
  const near=(a,b)=>a.every((v,i)=>Math.abs(v-b[i])<40);
  const still=run(base);
  // CLUB66: black, violet, magenta, lime up the ramp.
  for(const [x,want] of [[60,[5,4,15]],[250,[10,9,230]],[420,[255,4,124]],[600,[132,255,7]]])assert(near(still(120,x),want),x+': '+still(120,x));
  // Stepping at 40 steps a second from just before a step: the first lines keep the old palette, the rest turn by one.
  const stepping=run({...base,colourStep:.97,colourRate:40});
  assert(near(stepping(2,250),[10,9,230]),'top lines before the step '+stepping(2,250));
  assert(near(stepping(200,250),[255,4,124]),'lower lines after it '+stepping(200,250));
  const off=run({...base,colourMix:0});assert(off(120,600).every(v=>Math.abs(v-209)<12),'no colour '+off(120,600));
});
test('PAINT: refused on the clean picture; keys the set into its loop; menus set the keyer and loop; kept across looks',async()=>{
  const {el,frame,uniform,state,ev}=mock();await settle();
  el.paint.click();assert.equal(state().paint,0);assert.match(el.note.textContent,/look first/);
  el.vhs.click();el.play.click();frame(40);el.paint.click();assert.equal(el.paint['aria-pressed'],'true');
  frame(80);assert.equal(uniform.paint,1);assert.equal(uniform.keyInvert,0);assert(Math.abs(uniform.keyClip-.55)<1e-9);
  assert(Math.abs(uniform.trail-Math.exp(-.04/(.1*Math.pow(100,.6))))<1e-6,'LONG: 1.6 s');
  el.keyInvert.value='1';el.keyInvert.onchange();el.paintMotion.value='in';el.paintMotion.onchange();el.trailMode.value='100';el.trailMode.onchange();
  frame(120);assert.deepEqual([uniform.keyInvert,uniform.paintZoom,uniform.trail],[1,.15,1]);
  el.glitch.click();assert.deepEqual([state().paint,state().keyInvert,state().paintZoom,state().trail],[1,1,15,100],'kept across looks');
  assert.equal(el.paintMotion.value,'in');el.edit.click();el.paintSpin.oninput({target:{value:40}});assert.equal(el.paintMotion.value,'');
  ev.keydown({key:'p',target:{tagName:'CANVAS'},preventDefault(){},stopPropagation(){}});frame(160);assert.equal(uniform.paint,0,'P toggles it');
  const m=controller(data.presets,data.patches);m.select('VHS');m.adjust('paint',1);m.adjust('colourMix',100);m.store('A');
  const bank=JSON.parse(m.serialize());bank.version=6;for(const k of ['paint','trail','colourMix','palette'])delete bank.slots.A[k];
  m.restore(JSON.stringify(bank));m.recall('A');assert.deepEqual([m.current().paint,m.current().colourMix,m.current().trail],[0,0,60]);
});
test('COLOUR in the app: refused on the clean picture; runs the signal chain; the sequencer follows the beat',async()=>{
  const {el,frame,uniform,state,read}=mock();await settle();
  el.colour.click();assert.equal(state().colourMix,0);
  el.tunnel.click();el.play.click();frame(40);frame(80);assert.equal(uniform.signal,0,'TUNNEL brings no faults');
  el.colour.click();assert.equal(state().colourMix,100);frame(120);frame(160);assert.equal(uniform.signal,1,'COLOUR runs the chain');
  el.palette.value='2';el.palette.onchange();el.colourBands.value='6';el.colourBands.onchange();el.colourRate.value='3';el.colourRate.onchange();
  assert.deepEqual([state().palette,state().colourBands,state().colourRate],[2,6,3]);
  el.spiral.click();assert.deepEqual([state().colourMix,state().palette],[100,2],'kept across looks');
  el.colour.click();assert.equal(state().colourMix,0);
});
test('vision mixer in the signal: MIX, NAM, KEY, WIPE and IRIS of A and B ahead of the encoder; the fader at A passes A',()=>{
  const {signalChain}=require('./signal.js');
  const W=752,H=240,fill=f=>{const a=new Uint8ClampedArray(W*H*4);for(let y=0;y<H;y++)for(let x=0;x<W;x++)a.set([...f(x,y),255],4*(y*W+x));return a};
  const A=fill(()=>[40,40,40]),B=fill(x=>x<W/2?[220,220,220]:[20,20,20]),flatB=fill(()=>[220,220,220]);
  const base={afc:30,vhold:30,hhold:30,timebase:0,wow:50,jitter:50,snow:0,weakSync:0,ghost:0,hum:0,tracking:0,crease:0,framesync:0,interference:0,bend:0,swing:0,
    colourMix:0,palette:0,colourBands:4,colourSoft:5,colourStep:0,colourRate:0,aspect:16/9};
  const run=(p,b)=>{const c=signalChain();let s;for(let i=0;i<6;i++)s=c.process(A.slice(),{...base,...p},i/30,{rf:1,gap:0},b.slice());return (r,x)=>s[4*(r*c.width+x)+1]};
  const near=(got,want,what)=>assert(Math.abs(got-want)<14,what+': '+got+' not '+want);
  near(run({fader:0,bMode:0},flatB)(120,368),40,'fader at A');
  near(run({fader:50,bMode:0},flatB)(120,368),130,'MIX 50');
  near(run({fader:50,bMode:1},flatB)(120,368),220,'NAM at the middle: both full, the brighter wins');
  near(run({fader:25,bMode:1},flatB)(120,368),110,'NAM at 25: B at half gain, still the brighter');
  const nam=run({fader:50,bMode:1},B);near(nam(120,600),40,'NAM: where B is dark, A');
  const key=run({fader:50,bMode:2},B);near(key(120,150),220,'KEY: B white keyed in');near(key(120,600),40,'KEY: B black keyed out');
  const wipe=run({fader:50,bMode:3},flatB);near(wipe(120,150),220,'WIPE left');near(wipe(120,600),40,'WIPE right');
  const iris=run({fader:50,bMode:4},flatB);near(iris(120,368),220,'IRIS centre');near(iris(5,10),40,'IRIS corner');
  near(run({fader:0,bMode:4},flatB)(120,368),40,'IRIS shut');
  // IRIS opens by area: at 25 its radius is half the full one, not a quarter.
  const quarter=run({fader:25,bMode:4},flatB);near(quarter(120,368+150),220,'IRIS 25: open at 150 samples out');near(run({fader:100,bMode:4},flatB)(5,10),220,'IRIS open');
  near(run({fader:100,bMode:3},flatB)(120,700),220,'WIPE through');
});
test('source B in the app: refused on the clean picture; runs the signal chain; TAKE crosses over a bar on the beat; NONE stops it',async()=>{
  const {el,frame,uniform,read}=mock();await settle();
  el.bSource.value='card';el.bSource.onchange();assert.equal(read('bus.on'),false,'refused on the clean picture');
  el.tunnel.click();el.play.click();frame(40);frame(80);assert.equal(uniform.signal,0);
  el.bSource.value='card';el.bSource.onchange();assert.equal(read('bus.on'),true);frame(120);frame(160);assert.equal(uniform.signal,1,'B runs the chain');
  el.bMode.value='3';el.bMode.onchange();assert.equal(read('bus.mode'),3);
  el.take.click();assert.equal(el.take['aria-pressed'],'true');
  const start=read('bus.take.start');assert.equal(start,Math.ceil(read('beatPosition()')),'TAKE starts on the next beat');
  let t=160,mid=null;
  for(;read('beatPosition()')<start+4.2;t+=33){frame(t);if(mid===null&&read('beatPosition()')>start+2)mid=read('bus.fader')}
  assert(mid>35&&mid<65,'half way at two beats: '+mid);assert.equal(read('bus.fader'),100);assert.equal(el.faderOut.textContent,'B');assert.equal(el.take['aria-pressed'],'false');
  el.fader.oninput({target:{value:30}});assert.equal(read('bus.fader'),30);assert.equal(el.faderOut.textContent,'30');
  el.bSource.value='none';el.bSource.onchange();assert.equal(read('bus.on'),false);
  frame(t+=33);frame(t+=1700);frame(t+=33);assert.equal(uniform.signal,0,'chain stands down without B');
});
test('sampler: at() reads the frame stored a given time before the newest',()=>{
  const {sampler}=require('./sampler.js');const s=sampler(48);
  for(let i=0;i<40;i++)s.push(i/30,()=>i);
  assert.equal(s.at(0),39);assert.equal(s.at(1/30),38);assert.equal(s.at(.5),24);assert.equal(s.at(9),0,'the oldest there is');
  assert(Math.abs(s.span-39/30)<1e-9);
  // A reset keeps the frames' canvases to draw over again: no more than capacity are ever made.
  let made=0;const pool=sampler(8),grab=old=>old||{n:++made};
  for(let k=0;k<5;k++){for(let i=0;i<12;i++)pool.push(k*10+i/30,grab);pool.reset()}
  assert.equal(made,8,'canvases made: '+made);
});
test('SLIT SCAN: refused on the clean picture; bands of the picture drawn from the frame store at their own delay; kept across looks',async()=>{
  const {el,frame,gl,read}=mock();await settle();
  el.slit.click();assert.equal(read('slit.on'),false,'refused on the clean picture');
  el.vhs.click();el.play.click();let t=0;for(;t<1500;t+=33)frame(t);
  el.slit.click();assert.equal(el.slit['aria-pressed'],'true');
  gl.draws.length=0;frame(t+=33);
  const bands=gl.draws.filter(a=>a.length===9&&a[7]===read('base.width'));
  assert(bands.length>=5,'bands drawn: '+bands.length);
  assert(bands.every((a,i)=>i===0||a[0]!==bands[i-1][0]),'one copy for each run of a stored frame');
  assert(bands.every((a,i)=>i===0||a[6]>bands[i-1][6]),'top to bottom');
  assert.equal(bands[0][6],0,'the top band, the newest, is drawn from the store too');
  // A looping clip keeps the store.
  const held=read('cache.length');assert(held>10);assert.equal(typeof read('media')?.onseeking,'undefined');
  const one=new Set(bands.map(a=>a[0])).size;
  el.slitDepth.value='3';el.slitDepth.onchange();gl.draws.length=0;frame(t+=33);
  const three=new Set(gl.draws.filter(a=>a.length===9).map(a=>a[0])).size;
  assert(one>=6&&three>=2*one,'moments at 1 beat and 3 beats (15 stored a second here): '+one+' '+three);
  el.slitMode.value='across';el.slitMode.onchange();gl.draws.length=0;frame(t+=33);
  assert(gl.draws.some(a=>a.length===9&&a[8]===read('base.height')),'columns');
  el.spiral.click();assert.equal(read('slit.on'),true,'kept across looks');
  el.bypass.click();gl.draws.length=0;frame(t+=33);assert.equal(gl.draws.filter(a=>a.length===9).length,0,'bypass: none');
});
test('SCAN geometry and phosphor: LINES sweeps of two-sided beams; PERSIST 0.02 s to 2 s',()=>{
  const {scanGeometry,scanDecay,scanShaders,scanLit,scanPhosphors}=require('./scan.js');
  const g=scanGeometry(64,192);assert.equal(g.length,64*192*18);
  assert.equal(g[1],.5/64,'first sweep at the middle of its line');assert.equal(g[g.length-2],63.5/64);
  assert(Math.abs(scanDecay(0,.02)-Math.exp(-1))<1e-9&&Math.abs(scanDecay(100,2)-Math.exp(-1))<1e-9);
  assert.equal(scanDecay(50,0),1);
  assert(/texture2D\(picture,vec2\(/.test(scanShaders.line[0]),'the deflection reads the set\'s picture in the vertex shader');
  // The phosphor's arithmetic in 8 bits with random rounding: it settles where the beam drives it whatever PERSIST, and
  // faint light fades to black (no floor holding it up, none subtracted).
  const settle=(level,persist,frames)=>{let v=0,sum=0,n=0;const d=scanDecay(persist,1/30);
    for(let i=0;i<frames;i++){v=Math.round((v*d+(1-d)*level/2)*255+Math.random()-.5)/255;v=Math.max(0,Math.min(1,v));if(i>frames-300){sum+=v;n++}}
    return 2*sum/n};
  for(const p of [0,35,80,100])for(const level of [1,.5,.25]){const s=settle(level,p,4000);assert(Math.abs(s-level)<.02,'PERSIST '+p+', level '+level+': '+s)}
  let v=.2;const d=scanDecay(100,1/30);for(let i=0;i<4000;i++)v=Math.max(0,Math.round(v*d*255+Math.random()-.5)/255);assert.equal(v,0,'fades to black');
  // The strobe on the beam: CUT draws half of each hit at duty .5; FLASH whites that half; off, the whole frame drawn.
  // A CUT that began 10 ms before the end of a 1/30 s frame, 90% through the display's field.
  const hit={mode:0,hits:1,duty:.5,beat:1.02,rate:2,field:.9,fieldRate:60,span:1/30};
  assert.deepEqual(scanLit({...hit,mode:-1},.5,.01),[1,0],'no strobe');
  assert.deepEqual(scanLit(hit,.1,1e-4),[1,0],'a short phosphor: the top sweeps, drawn before the cut on both passes, are lit');
  assert(Math.abs(scanLit(hit,.85,1e-4)[0]-.5)<1e-9,'the bottom ones were drawn once after it began and once before: the frame shows both passes, half lit');
  assert(scanLit({...hit,span:1/60},.85,1e-4)[0]<1e-9,'in a frame of one field, the bottom one is dark: the strobe cuts at the beam');
  assert.deepEqual(scanLit(hit,.1,100),[1,0]);assert(Math.abs(scanLit(hit,.85,100)[0]-.5)<1e-3,'a long one keeps the bottom\'s pass before the cut');
  // Paused under a CUT that covers the last 8 passes, a long phosphor still holds the light of the passes before them.
  const still={...hit,beat:1.3,span:8/60};
  assert(scanLit(still,.5,2)[0]<1e-9,'running: only these passes');
  const held=scanLit({...still,settle:1},.5,2)[0];assert(Math.abs(held-Math.exp(-8/120)*.5)<1e-3,'paused: the long-run share, '+held);
  assert(scanLit({...still,settle:1},.5,1e-3)[0]<1e-9,'a short phosphor shows the cut');
  assert(/K\(colour\*gain\*f\*f\*spread\)\*sx\+K\(white\*gain\*f\*f\*spread\)\*sy/.test(scanShaders.line[1]),'the picture\'s passes and the white ones saturate apart');
  assert(/floor\(fieldEnd-when\)-floor\(fieldEnd-fields-when\)/.test(scanShaders.fade[1]),'the phosphor charges once for each pass of the beam');
  const fl=scanLit({...hit,mode:1,span:1/60},.85,1e-4);assert(fl[0]<1e-9&&Math.abs(fl[1]-1)<1e-9,'FLASH drives the beam to white');
  assert(/vec2 b=beamAt\(beatEnd-age\*beatRate\);vec3 w=mix\(exp\(-\(age-first\)\/tau\),vec3\(1\.\),vec3\(lessThanEqual\(tau\*fieldRate,vec3\(1\.\)\)\)\);/.test(scanShaders.line[0]),'the shader does the same, pass by pass; a light given out within its field counts every pass alike');
  // Full duty: the gate recovers for a field after each hit, so the picture comes through for that field.
  const full={...hit,duty:1,hits:4,span:1/60};
  assert(Math.abs(scanLit(full,.5,1e-4)[0]-0)<1e-9||scanLit(full,.5,1e-4)[0]===1,'a pass is either cut or drawn');
  let lit=0;for(let k=0;k<240;k++)lit+=scanLit({...full,beat:k/240},.5,1e-4)[0];
  assert(Math.abs(lit/240-2*4/60)<.02,'CUT at 100%: the picture for a field of each hit, '+(lit/240).toFixed(3));
  assert(/float onShare\(\)\{return min\(duty,1\.-min\(\.5,beatRate\*hits\/fieldRate\)\);\}/.test(scanShaders.line[0]),'the shader recovers the same');
  // P31 and P4: nearly all their light within the field; only a faint afterglow lasts as PERSIST says.
  const scanTau=require('./scan.js').scanTau;assert.equal(scanPhosphors[1].fast,.97);assert.equal(scanPhosphors[2].fast,.99);assert(!scanPhosphors[0].fast&&!scanPhosphors[3].fast);
  const {scanCameraTaus}=require('./scan.js');assert.deepEqual(scanCameraTaus(scanPhosphors[1],100),[3e-5,3e-5,3e-5],'filmed, P31 is its fast light');
  assert.equal(scanCameraTaus(scanPhosphors[0],50)[0],scanTau(50));
  assert(/mix\(4\.\*pow\(p\.rgb,vec3\(2\.2\)\),2\.\*max\(texture2D\(drawn,uv\)\.rgb,0\.\),fast\)/.test(scanShaders.show[1]),'the display: the afterglow by 1 - fast, this frame\'s sweeps by fast');
  assert(Math.abs(scanTau(35)-.02*Math.pow(100,.35))<1e-12);
  assert.equal(scanPhosphors.length,4);const {scanTaus}=require('./scan.js');
  for(const p of [0,50,100]){const t=scanTaus(scanPhosphors[3],p);assert.equal(t[2],5e-5,'P7: the blue flash is gone in 50 microseconds whatever PERSIST');assert(t[0]>=.05,'its afterglow lasts')}
  assert(/\*sy\)\/spread\*\.5/.test(scanShaders.line[1]),'the phosphor saturates sweep by sweep at the beam\'s true density');
});
test('SCAN in the app: refused on the clean picture; fade, sweeps and display after the screen pass; kept across looks; older banks scan nothing',async()=>{
  const {el,frame,state,gl,uniform,read}=mock();await settle();
  el.scan.click();assert.equal(state().scan,0);assert.match(el.note.textContent,/look first/);
  el.vhs.click();el.play.click();frame(40);
  el.scan.click();assert.equal(state().scan,1);assert.equal(el.scan['aria-pressed'],'true');
  let n=gl.count;frame(80);assert.equal(gl.count-n,5,'screen pass, sweeps, phosphor, display, glass');assert.equal(uniform.tube,0,'a vector display: no grille, no lines');
  el.scanLines.value='128';el.scanLines.onchange();assert.equal(state().scanLines,128);
  read('model.adjust("scanLines",100);refresh()');assert.equal(el.scanLines.value,'100','a count set in PRO shows as itself');
  el.scanLift.value='-40';el.scanLift.onchange();assert.equal(state().scanHeight,-40);
  el.camera.click();n=gl.count;frame(120);assert.equal(gl.count-n,7,'then the camera films the display: its sensor, then its demosaic, then the glass');
  assert.equal(uniform.vector,1);assert.equal(uniform.density,0,'no mask, no raster');
  assert(Math.abs(uniform.vectorTau[0]-require('./scan.js').scanTau(state().scanPersist))<1e-9,'the camera sees the phosphor\'s own decay: '+uniform.vectorTau);
  el.camera.click();
  el.play.click();n=gl.count;el.scanLines.onchange();frame(160);assert.equal(gl.count-n,5,'paused: the still picture settled, then the display, then the glass');
  el.scanPhosphor.value='3';el.scanPhosphor.onchange();assert.equal(state().scanPhosphor,3);
  el.spiral.click();assert.equal(state().scan,1,'kept across looks');
  el.bypass.click();n=gl.count;frame(200);assert.equal(gl.count-n,2,'bypass: none (the screen pass and the glass)');
  const m=controller(data.presets,data.patches);m.select('VHS');m.adjust('scan',1);m.store('A');
  const bank=JSON.parse(m.serialize());bank.version=7;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().scan,0);
});
test('MOSH codec: decodes exactly while keyed; a lost key frame at a cut leaves the old picture, dragged by the new motion; BLOOM flows; KEY restores',()=>{
  const {moshCodec,moshSize}=require('./mosh.js');
  assert.deepEqual(moshSize(1920,1080),[480,272]);assert.deepEqual(moshSize(1080,1920),[272,480]);
  const W=96,H=64,img=f=>{const a=new Uint8ClampedArray(W*H*4);for(let y=0;y<H;y++)for(let x=0;x<W;x++)a.set([...f(x,y),255],4*(y*W+x));return a};
  // A: a bright square moving right 2 px a frame on a textured ground. B: stripes moving down 2 px a frame.
  const ground=(x,y)=>40+((x*7+y*13)%23);
  const A=t=>img((x,y)=>x>=20+2*t&&x<44+2*t&&y>=20&&y<44?[230,230,230]:[ground(x,y),ground(x,y),ground(x,y)]);
  const B=t=>img((x,y)=>(((y-2*t)>>3)&1)?[200,60,60]:[30,30,120]);
  const diff=(a,b)=>{let s=0;for(let i=0;i<a.length;i+=4)s+=Math.abs(a[i]-b[i]);return s/(a.length/4)};
  const c=moshCodec(W,H);
  for(let t=0;t<6;t++){const o=c.frame(A(t));assert(diff(o,A(t))<2.5,'decodes the moving square to within the quantiser, frame '+t+': '+diff(o,A(t)))}
  assert(c.skipped>0,'blocks with nothing left to code are skipped');
  assert.equal(c.mv[2*(1*6+1)],-2,'the square\'s edge is predicted from 2 px to its left, where it was');
  const last=c.frame(A(6)).slice();
  let o=c.frame(B(0));assert.equal(c.cuts,1,'the cut is seen');assert(diff(o,last)<1,'the key frame is lost: the old picture holds');
  for(let t=1;t<6;t++)o=c.frame(B(t));
  assert(diff(o,B(5))>30,'still not the new picture: '+diff(o,B(5)));
  assert(diff(o,last)>3,'the old picture has been moved by the new motion: '+diff(o,last));
  const keyed=c.frame(B(6),{keyNow:true});assert(diff(keyed,B(6))<1.5,'a key frame restores the picture');
  const off=moshCodec(W,H);off.frame(A(0),{mosh:false});assert(diff(off.frame(B(0),{mosh:false}),B(0))<1.5,'without MOSH the cut is keyed');
  // Half-pixel motion: a pattern moving 3 px a frame is found as 3, not rounded to 2 or 4.
  const ramp=s=>img((x,y)=>{const v=128+90*Math.sin((x+s)/5)*Math.cos(y/6);return [v,v,v]});
  const hp=moshCodec(W,H);hp.frame(ramp(0));hp.frame(ramp(3));assert.equal(hp.mv[2*(1*6+2)],3,'3 px a frame: '+hp.mv[2*(1*6+2)]);
  // A quarter pixel: 0.75 px a frame is found as 0.75.
  const qp=moshCodec(W,H);qp.frame(ramp(0));qp.frame(ramp(.75));assert.equal(qp.mv[2*(1*6+2)],.75,'0.75 px: '+qp.mv[2*(1*6+2)]);
  // Clipped as decoders clip: BLOOM driven to white leaves no hidden overrange, so a darkening picture brings it down.
  const bright=(s,d=0)=>img(x=>{const v=200+50*Math.sin((x+s)/7)-d;return [v,v,v]}),green=a=>{let s=0;for(let i=1;i<a.length;i+=4)s+=a[i];return s/(a.length/4)};
  const burn=moshCodec(W,H);for(let i=0;i<4;i++)burn.frame(bright(2*i));for(let i=0;i<40;i++)burn.frame(bright(8),{bloom:true});
  let dark;for(let i=0;i<40;i++)dark=burn.frame(bright(8,2*i));assert(green(dark)<220,'comes down from white: '+green(dark));
  // KEY arrives under BLOOM.
  const arrived=burn.frame(bright(3),{bloom:true,keyNow:true}),want=bright(3);let miss=0;for(let i=0;i<want.length;i+=4)miss+=Math.abs(arrived[i+1]-want[i+1]);
  assert(miss/(want.length/4)<2.5,'a key frame under BLOOM: '+miss/(want.length/4));
  const fresh=moshCodec(W,H);fresh.frame(A(0));const still=fresh.frame(A(1),{bloom:true});assert(diff(still,A(1))<2.5,'BLOOM before any P-frame codes the frame normally');
  const bl=moshCodec(W,H);bl.frame(A(0));bl.frame(A(1));const before=bl.frame(A(2)).slice();
  let flow=bl.frame(A(2),{bloom:true});flow=bl.frame(A(2),{bloom:true}).slice();flow=bl.frame(A(2),{bloom:true});
  assert(diff(flow,before)>3,'BLOOM keeps moving a still source');
});
test('MOSH in the app: refused on the clean picture; the codec decodes the source each frame; holds when paused; key frames on the beat',async()=>{
  const {el,frame,read}=mock();await settle();
  el.mosh.click();assert.equal(read('mosh.on'),false);assert.match(el.note.textContent,/look first/);
  el.vhs.click();el.play.click();el.mosh.click();assert.equal(el.mosh['aria-pressed'],'true');
  let t=0;for(;t<300;t+=33)frame(t);assert.equal(read('mosh.thread.width'),480,'the codec runs at 480 x 272 whatever RENDER is');assert.equal(read('mosh.thread.started'),true);
  el.bloom.click();assert.equal(read('mosh.bloom'),true);el.bloom.click();
  el.moshKey.value='4';el.moshKey.onchange();for(;t<2400;t+=33)frame(t);assert.notEqual(read('mosh.lastKey'),null);
  el.spiral.click();assert.equal(read('mosh.on'),true,'kept across looks');
  el.bloom.click();el.mosh.click();assert.equal(read('mosh.bloom'),false,'MOSH off takes BLOOM off');el.mosh.click();
  el.bypass.click();frame(t+=33);assert.equal(read('mosh.live'),false,'bypass drops the codec');
});
test('MOSH codes a clip\'s frame only when the clip shows a new one; SCAN works in light',async()=>{
  const {el,frame,read,videos}=mock();await settle();
  el.file.onchange({target:{files:[{name:'demo.mp4',type:'video/mp4'}]}});const v=videos[0],shown=[];v.requestVideoFrameCallback=cb=>shown.push(cb);v.onloadeddata();
  el.vhs.click();el.play.click();el.mosh.click();
  let t=0;for(;t<300;t+=33)frame(t);
  read('globalThis.coded=0;const was=mosh.thread.submit;mosh.thread.submit=(...a)=>{coded++;return was(...a)}');
  for(let i=0;i<5;i++)frame(t+=33);assert.equal(read('coded'),0,'no new frame from the clip: nothing coded, the picture held');
  shown.shift()();frame(t+=33);frame(t+=33);assert.equal(read('coded'),1,'one new frame, one coded');
  const {scanShaders}=require('./scan.js');
  assert(/pow\(\.04\+\.92\*c,vec3\(2\.2\)\)/.test(scanShaders.line[0]),'the beam\'s light goes as its drive to the power 2.2');
  assert(/4\.\*pow\(h\.rgb,vec3\(2\.2\)\)\*decay/.test(scanShaders.fade[1])&&/pow\(v\/4\.,vec3\(1\.\/2\.2\)\)/.test(scanShaders.fade[1]),'the phosphor charges and fades in light, stored encoded');
});
test('a GPU with 8 texture units: the camera films the set\'s picture from unit 4 and binds nothing above unit 7',async()=>{
  const {el,frame,read,uniform,gl}=mock(undefined,{units:8});await settle();
  for(const k of ['shown0','shown1','shown2','shown3'])assert.equal(uniform[k],4,k);
  el.vhs.click();el.play.click();el.camera.click();
  const units=new Set(),was=gl.activeTexture;gl.activeTexture=u=>{units.add(u-gl.TEXTURE0);was(u)};
  let t=0;for(;t<1000;t+=33)frame(t);
  assert(Math.max(...units)<=7,'units used: '+[...units]);assert(units.size>0,'textures bound');assert(!gl.log.includes('copy7'),'no ring');assert.equal(uniform.raw,6,'RAW on the ring\'s copy unit');
});
test('a looping track whose length is a little over or under a whole number of beats: each pass lands on the track\'s bar; the count never goes back',async()=>{
  const {el,read}=mock();await settle();
  read('Audio=class{constructor(){this.currentTime=0;this.duration=NaN}play(){return Promise.resolve()}pause(){}load(){}removeAttribute(){}}');
  for(const [len,bpm] of [[15.0+0.026,128],[15.74,122],[15.0,128.01],[14.99,128]]){
    el.demoBeat.click();read(`sound.duration=${len};sound.currentTime=0`);read(`gridBase=0;grid={bpm:${bpm},first:0}`);
    const beats=Math.round(len*bpm/60);let last=-1;
    const over=Math.max(0,len*bpm/60-beats);
    for(let pass=0;pass<3;pass++)for(let i=0;i*0.05<len;i++){
      const s=i*0.05;read(`sound.currentTime=${Math.min(s,len-1e-3)}`);const b=read('beatPosition()');
      assert(b>=last-1e-9,`never back: ${b} after ${last} (${len} s at ${bpm})`);last=b;
      if(i===0)assert(b>=pass*beats-1e-9&&b<=pass*beats+over+1e-6,`pass ${pass} starts on beat ${pass*beats}, held at most ${over}: ${b} (${len} s at ${bpm})`);
      if(i===20)assert(Math.abs(b-(pass*beats+s*bpm/60))<1e-6,`a second into pass ${pass} the count is on the track's beat: ${b} (${len} s at ${bpm})`);
    }
    el.removeAudio.click();
  }
});
test('the glass: the tube\'s grille and lines at the screen\'s own pixels, at every RENDER; takes and stills at RENDER\'s',async()=>{
  const {el,read,uniform,frame,gl}=mock(undefined,{devicePixelRatio:2});await settle();
  // Every glass draw: its viewport, scissor and gains, and each tile copied into the take's canvas.
  const draws=[];let view=null,cut=null;const was={viewport:gl.viewport,scissor:gl.scissor};
  gl.viewport=(...v)=>view=v;gl.scissor=(...v)=>cut=v;
  let order='';
  const take=()=>{draws.length=0;order='';const d=gl.drawArrays;gl.drawArrays=()=>{order+='d';draws.push({view,cut,flip:uniform.flip,grille:uniform.grilleGain.slice(),lines:uniform.lineGain.slice()})};
    const tiles=[];const c=read('takeCtx');const di=c.drawImage;c.drawImage=(...a)=>{order+='c';tiles.push(a.slice(1))};read('gpu.take()');c.drawImage=di;gl.drawArrays=d;return tiles};
  assert(!/mask\(gl_FragCoord|mod\(floor\(gl_FragCoord\.y\),2\.\)/.test(html),'nothing drawn on the output pixels');
  const frag=require('fs').readFileSync(__dirname+'/analog.frag','utf8');
  assert(!/tubeMask|tubeLines|uniform float filmed/.test(frag),'the picture carries no grille: the trails, feedback and SCAN never hold it');
  // The canvas on the page: 768 x 432 CSS pixels at a pixel ratio of 2.
  el.screen.getBoundingClientRect=()=>({left:0,top:0,bottom:432,width:768,height:432});
  el.vhs.click();el.play.click();
  const at=r=>{el.resolution.value=String(r);el.resolution.onchange();frame(at.t=(at.t||0)+40);return {grille:uniform.grilleGain.slice(),lines:uniform.lineGain.slice(),triads:uniform.triads,tube:uniform.tube}};
  const low=at(768);
  assert.deepEqual([el.screen.width,el.screen.height],[1536,864],'the backing store is the screen\'s device pixels');
  assert.equal(read('gpu.size().join()'),'768,432','every pass but the glass at RENDER');
  // 420 triads in 1536 pixels, 240 lines in 864: the fundamentals show, the next harmonics are past the pixels' limit.
  assert(low.grille[0]>.3&&low.grille[1]===0&&low.grille[2]===0,'432p, on the page: the grille\'s fundamental, '+low.grille);
  assert(low.lines[0]>1.2&&low.lines[1]===0,'and the lines\', '+low.lines);
  assert(Math.abs(low.tube-read('model.current().density')/100*read('model.current().wet')/100)<1e-9,'DENSITY by MIX: '+low.tube);
  assert.equal(low.triads,420,'420 triads across a 16:9 picture whatever its size');
  // A still at 432p: RENDER's pixels cannot carry them.
  let tiles=take();assert.deepEqual(tiles,[[0,0,768,432,0,0,768,432]],'432p: one cell, the top-left of the buffer');
  assert(draws[0].grille.every(x=>x===0)&&draws[0].lines.every(x=>x===0),'432p take: finer than its pixels');
  assert.deepEqual(draws[0].view,[0,432,768,432]);assert.deepEqual(draws[0].cut,[0,432,768,432]);
  assert.deepEqual([read('takeCanvas.width'),read('takeCanvas.height')],[768,432]);
  assert(draws.length===2&&draws[1].grille[0]>.3&&draws[1].view.join()==='0,0,1536,864','then the screen\'s picture drawn again over it');
  at(1920);tiles=take();
  // 1920 x 1080 in a 1536 x 864 buffer: twelve cells of 640 x 270, six to a page, so two snapshots of the buffer.
  assert.equal(tiles.length,12);assert.equal(order,'dddddd'+'cccccc'+'dddddd'+'cccccc'+'d','two pages: draw six cells, copy them; again; then the screen');
  const covered=new Uint8Array(1920*1080);
  for(const [bx,by,tw,th,tx,ty] of tiles){assert(bx+tw<=1536&&by+th<=864,'inside the buffer');for(let y=ty;y<ty+th;y++)for(let x=tx;x<tx+tw;x++)covered[y*1920+x]++}
  assert(covered.every(c=>c===1),'every pixel of the take once');
  // Each cell's viewport puts the take's pixel (tx, ty) at the buffer's (bx, by), counted from the top.
  tiles.forEach(([bx,by,tw,th,tx,ty],i)=>{const [x0,y0,w,h]=draws[i].view,[sx,sy,sw,sh]=draws[i].cut;
    assert.deepEqual([w,h],[1920,1080]);assert.equal(x0+tx,bx);assert.equal(864-(y0+1080-ty),by);assert.deepEqual([sx,864-sy-sh,sw,sh],[bx,by,tw,th])});
  // The one-pixel pattern drawn before modulated the light by 0.317 (grille) at 1080p; measured in light, the lines match it too.
  const t=draws[0];assert(Math.abs(t.grille[0]-.317)<.01&&Math.abs(t.lines[0]-1.29)<.01&&t.grille[1]===0&&t.lines[1]===0,'1080p take: as strong in light as before, the fundamentals only');
  assert(draws.every(d=>d.flip===0));
  // In a small window (400 x 225 pixels) 1080p would take more than three pages: it is read back instead, drawn once
  // upside down into its own framebuffer, then the screen's picture.
  el.screen.getBoundingClientRect=()=>({left:0,top:0,bottom:112.5,width:200,height:112.5});
  let n=gl.count;el.format.onchange();assert.deepEqual([el.screen.width,el.screen.height],[400,225]);assert.equal(gl.count-n,1,'a new size: the glass draws the picture again at once');
  frame(at.t+=40);tiles=take();
  assert.equal(tiles.length,0,'no copies');assert.equal(order,'dd');assert.equal(draws[0].flip,1);assert.deepEqual(draws[0].view,[0,0,1920,1080]);
  assert.equal(draws[1].flip,0);assert.deepEqual(draws[1].view,[0,0,400,225]);
  el.screen.getBoundingClientRect=()=>({left:0,top:0,bottom:432,width:768,height:432});el.format.onchange();frame(at.t+=40);
  Object.assign(gl,was);
  el.format.value='9:16';el.format.onchange();frame(at.t+=40);assert(Math.abs(uniform.triads-420*9/16*9/16)<1e-9,'the same tube on its side: fewer triads across the narrow picture');
  el.format.value='16:9';el.format.onchange();el.resolution.value='768';el.resolution.onchange();
  // Every look is on the set's colour tube; CRT and BENT TV bend the lines with the face.
  for(const [id,warped] of [['green',0],['spiral',0],['monitor',1],['receiver',1]]){el[id].click();frame(at.t+=40);assert(uniform.tube>0,id);assert.equal(uniform.warped,warped,id)}
  assert(!data.patches.TUNNEL?.hasOwnProperty('density')&&!data.patches.SPIRAL?.hasOwnProperty('density'),'the feedback looks keep their grille');
  el.bypass.click();frame(at.t+=40);assert.equal(uniform.tube,0,'BYPASS: the clean picture');
  // A still saves the take's picture.
  read('document.createElement=(make=>k=>{const o=make(k);if(k==="a")o.onclick=()=>{};return o})(document.createElement)');
  el.bypass.click();el.still.click();assert.match(el.note.textContent,/Downloading CLUB66-ANALOG-16x9\.png/);
});
test('pass 4 live set: a look chosen with a second finger keeps the pad and HOLD FX; RESET and BYPASS let go; two arrow keys; TAKE under BYPASS; notes say what happened',async()=>{
  const {el,read,frame}=mock();await settle();
  el.vhs.click();el.play.click();
  el.pad.onpointerdown({button:0,pointerId:1,clientX:60,clientY:40});const xy=read('model.xy.slice()');assert(xy[0]>0&&xy[1]>0);
  el.hit.onpointerdown({button:0,pointerId:2});el.acid.click();
  assert.deepEqual(read('model.xy.slice()'),xy,'the pad\'s bend goes onto the new look');assert.equal(read('hit'),true,'HOLD FX still held');assert.equal(read('model.current().name'),'ACID');
  el.reset.click();assert.equal(read('model.xy.join()'),'0,0','RESET lets go');assert.equal(read('hit'),false);
  const key=k=>({key:k,preventDefault(){}});
  el.pad.onkeydown(key('ArrowRight'));el.pad.onkeydown(key('ArrowUp'));
  assert.equal(el.pad['aria-valuetext'],'BEND '+Math.round(100*read('model.xy[0]'))+', CHROMA '+Math.round(100*read('model.xy[1]')),'the pad reads its value');
  assert.equal(el.pad['aria-valuenow'],String(Math.round(100*read('model.xy[0]'))));el.pad.onkeyup(key('ArrowRight'));
  assert.notEqual(read('model.xy.join()'),'0,0','one arrow still held keeps the bend');el.pad.onkeyup(key('ArrowUp'));assert.equal(read('model.xy.join()'),'0,0');
  assert.equal(el.pad['aria-valuetext'],'BEND 0, CHROMA 0','released, it reads zero');
  el.bSource.value='card';el.bSource.onchange();el.bypass.click();el.take.click();assert.equal(read('bus.take'),null,'TAKE refused under BYPASS');assert.match(el.note.textContent,/BYPASS/);el.bypass.click();
  el.scanLift.value='-40';el.scanLift.onchange();el.scan.click();assert.match(el.note.textContent,/pushes each line down/);el.scan.click();
  el.paint.click();el.keyInvert.value='1';el.keyInvert.onchange();assert.match(el.note.textContent,/dark parts/,'the note follows the key');
});
test('pass 4: BYPASS off on the clean opening says it is still clean; CH + with no track says nothing of audio',async()=>{
  const {el}=mock();await settle();
  el.bypass.click();el.bypass.click();assert.match(el.note.textContent,/Choose a look/);
});
test('pass 5: a stream of unknown length counts its passes by its decoded length; arrows keep their bend through a look and leave HOLD FX held; RESET, SLIT depth, SCAN height and UNMAP say what they did',async()=>{
  const {el,read}=mock();await settle();
  read('Audio=class{constructor(){this.currentTime=0;this.duration=NaN}play(){return Promise.resolve()}pause(){}load(){}removeAttribute(){}}');
  el.demoBeat.click();read('sound.duration=Infinity;sound.currentTime=0;decoded={of:sound,length:8};gridBase=0;grid={bpm:120,first:0}');
  const out=[];for(let pass=0;pass<2;pass++)for(let s=0;s<8;s+=2){read(`sound.currentTime=${s}`);if(s===0&&pass)read('sound.onseeking?.()');out.push(+read('beatPosition()').toFixed(2))}
  assert.deepEqual(out,[0,4,8,12,16,20,24,28],'a pass of 8 s at 120 BPM moves the count 16 beats');
  const m=mock();await settle();const e=m.el,r=m.read;
  e.vhs.click();e.play.click();const key=k=>({key:k,preventDefault(){}});
  e.pad.onkeydown(key('ArrowRight'));const xy=r('model.xy.join()');e.acid.click();assert.equal(r('model.xy.join()'),xy,'the arrow\'s bend goes onto the new look');
  e.hit.onpointerdown({button:0,pointerId:2});e.pad.onkeyup(key('ArrowRight'));assert.equal(r('hit'),true,'HOLD FX stays held until its finger lifts');assert.equal(r('model.xy.join()'),'0,0');
  e.hit.onpointerup();e.reset.click();assert.match(e.note.textContent,/^RESET: ACID back to its own settings/);
  e.slit.click();e.slitDepth.value='3';e.slitDepth.onchange();assert.match(e.note.textContent,/^Slit scan: each band/);e.slit.click();
  e.scan.click();e.scanLift.value='-40';e.scanLift.onchange();assert.match(e.note.textContent,/pushes each line down/);
  e.unmap.onclick();assert.match(e.note.textContent,/^Nothing is mapped to/);
});
test('pass 6: SCAN counts passes from one 8-bit time in both shaders, settles over 64 fields; DENSITY mixes in light; the loops\' rounding changes every frame',()=>{
  const {scanShaders}=require('./scan.js');const frag=require('fs').readFileSync(__dirname+'/analog.frag','utf8'),glass=require('fs').readFileSync(__dirname+'/glass.frag','utf8');
  assert(/when=floor\(\(21\.\+240\.\*\(1\.-at\.y\)\)\/262\.\*255\.\+\.5\)\/255\./.test(scanShaders.line[0]),'line');
  assert(/when=floor\(\(drew\?d\.a:h\.a\)\*255\.\+\.5\)\/255\./.test(scanShaders.fade[1]),'fade');
  assert(/k<64/.test(scanShaders.line[0]));
  // (Since pass 19 the mask is maskLight, which is tubeMask with MASK on GRILLE.)
  assert(/pow\(mix\(vec3\(1\.\),maskLight/.test(glass)&&/pow\(mix\(1\.,tubeLines/.test(glass)&&!/mix\(vec3\(1\.\),pow\((tubeMask|maskLight)/.test(glass)&&/if\(maskKind<\.5\)return tubeMask\(uv\.x\)/.test(glass),'DENSITY in light');
  assert(/fract\(frameNo\*/.test(frag)&&!/grain\(gl_FragCoord\.xy\+fract\(clock/.test(frag),'seeded per frame');
});
test('pass 6: a BPM typed while MIDI clock is followed is refused, as TAP is',async()=>{
  const {el,read}=mock();await settle();
  read('follow=true;clockAlive=true');
  el.bpm.value='100';el.bpm.onchange();
  assert.equal(+el.bpm.value,126,'the clock\'s BPM stays');assert.equal(read('bpmNow()'),126);assert.match(el.note.textContent,/^Following MIDI clock/);
});
test('the beat count: a looping track\'s grid restarts each pass; a clip change, the 126 LOOP and AUTO FX keep the count and lanes; TAP leaves a running clock alone',async()=>{
  const {el,frame,read}=mock();await settle();
  // A 200.3 s track at 124 BPM, first beat 0.2 s: one pass on, its first beat is a whole beat of the count.
  read('Audio=class{constructor(){this.currentTime=0;this.duration=NaN}play(){return Promise.resolve()}pause(){}load(){}removeAttribute(){}}');
  el.demoBeat.click();read('sound.duration=200.3;sound.currentTime=199.9');read('gridBase=0;grid={bpm:124,first:0.2}');
  read('beatPosition()');read('sound.currentTime=0.2');const b=read('beatPosition()');assert(Math.abs(b-Math.round(b))<1e-9,'whole beat after a loop: '+b);
  read('sound.currentTime=0.3;sound.onseeking();sound.currentTime=0.2');assert.equal(read('loops'),1,'a seek back without a wrap counts nothing');
  read('sound.currentTime=200');read('sound.onseeking()');read('sound.currentTime=0.2;sound.onseeking()');assert.equal(read('loops'),2,'the seek to the start counts a pass');
  el.removeAudio.click();
  // A clip change keeps the count, a TAKE and a recording.
  el.vhs.click();el.play.click();let t=0;for(;t<3000;t+=33)frame(t);
  const before=read('beatPosition()');el.ident.click();assert(Math.abs(read('beatPosition()')-before)<1e-9,'clip change keeps the count');
  assert(read('run'),'a clip change keeps playing');
  // 126 LOOP after a typed 90: the count takes 126 up at once.
  el.bpm.value='90';el.bpm.onchange();el.demoBeat.click();assert.equal(read('originBpm'),126);el.removeAudio.click();
  // AUTO FX turning the look keeps a recorded MIX lane.
  for(let i=0;i<10;i++)frame(t+=33);
  el.motionBars.value='4';el.motionRec.click();el.wet.oninput({target:{value:40}});for(let i=0;i<20;i++)frame(t+=33);el.wet.oninput({target:{value:95}});
  while(read('motion.state')==='recording')frame(t+=33);assert.equal(read('motion.lanes.join()'),'wet');
  read('next()');assert.equal(read('motion.lanes.join()'),'wet','kept across looks');
  // TAP under a running clock leaves the count to the clock.
  read('follow=true;clockAlive=true');const c=read('beatBase');el.tap.click();assert.equal(read('beatBase'),c);assert.match(el.note.textContent,/Following MIDI clock/);
  read('follow=false;clockAlive=false');
});
test('SLIT SCAN on the sampler: bands read from where it plays; Source B: a later choice wins, the menu always shows what is on',async()=>{
  const {el,frame,read,gl,videos}=mock();await settle();
  el.vhs.click();el.play.click();let t=0;for(;t<3000;t+=33)frame(t);
  el.slit.click();el.division.value='1';el.repeat.click();assert.equal(read('cache.mode'),'repeat');
  const ids=new Map(),id=o=>{if(!ids.has(o))ids.set(o,ids.size);return ids.get(o)},pictures=new Set();
  for(let i=0;i<20;i++){gl.draws.length=0;frame(t+=33);pictures.add(gl.draws.filter(a=>a.length===9).map(a=>id(a[0])).join())}
  assert(pictures.size>10,'REPEAT moves the slit picture: '+pictures.size);
  el.forward.click();
  el.fileB.onchange({target:{files:[{name:'big.mp4',type:'video/mp4'}]}});const pending=videos.at(-1);
  el.bSource.value='card';el.bSource.onchange();pending.onloadeddata();
  assert.equal(read('bus.item===card'),true);assert.equal(el.bSource.value,'card');assert.equal(read('bus.choice'),'card');
  el.fileB.onchange({target:{files:[{name:'bad.mp4',type:'video/mp4'}]}});videos.at(-1).onerror();
  assert.equal(el.bSource.value,'card','a file that fails leaves the menu on what is showing');assert.equal(read('bus.item===card'),true);
});
test('keys: a menu or button last used with the pointer still passes the shortcuts on; reached with the keyboard it keeps its own',async()=>{
  const {el,ev,read}=mock();await settle();
  let stopped=0;const press=(key,tagName,keyed)=>{const target={tagName,closest:()=>target};if(!keyed)ev.pointerdown({target});ev.keydown({key,target,preventDefault(){},stopPropagation(){stopped++}})};
  el.vhs.click();
  press('b','SELECT',false);assert.equal(read('model.bypass'),true,'B from a menu picked with the pointer');assert.equal(stopped,1,'and the menu never sees it');
  press('b','SELECT',true);assert.equal(read('model.bypass'),true,'a menu reached with the keyboard keeps its letters');
  press('b','INPUT',false);assert.equal(read('model.bypass'),true,'typing');
  press('b','BUTTON',true);assert.equal(read('model.bypass'),false,'letters on a button');
  const run=read('run');press(' ','BUTTON',false);assert.equal(read('run'),!run,'Space on a button clicked with the pointer plays');
  press(' ','BUTTON',true);assert.equal(read('run'),!run,'Space on a button reached with the keyboard is the button\'s');
  el.bypass.click();assert.match(el.note.textContent,/BYPASS/);el.strobe.click();assert.match(el.note.textContent,/BYPASS is on/,'refused under BYPASS says so');
});
test('pass 3: the grid count goes forward at a loop point; REMOVE takes up the shown BPM; a shortcut does not let go of a hold; a new AUTO FX period does not turn the look; Space after a file chooser plays',async()=>{
  const {el,ev,frame,read}=mock();await settle();
  read('Audio=class{constructor(){this.currentTime=0;this.duration=NaN}play(){return Promise.resolve()}pause(){}load(){}removeAttribute(){}}');
  el.demoBeat.click();read('sound.duration=200.5;sound.currentTime=200.4');read('gridBase=0;grid={bpm:124,first:0}');
  const before=read('beatPosition()');read('sound.currentTime=0.01');const after=read('beatPosition()');
  assert(after>=before,'never back at the loop point: '+before+' then '+after);
  read('sound.currentTime=1');assert(Math.abs(read('beatPosition()')-(416+124/60))<1e-9,'a second on, on the track\'s beat and bar: 200.5 s at 124 BPM is 414.3 beats, so a pass is 104 bars');
  read('grid={bpm:116.4,first:0}');el.removeAudio.click();assert.equal(read('originBpm'),read('bpmNow()'),'REMOVE: the count runs at the BPM shown');
  el.vhs.click();el.play.click();let t=0;for(;t<400;t+=33)frame(t);
  const key=k=>({key:k,target:{tagName:'BUTTON',closest:()=>null},preventDefault(){},stopPropagation(){}});
  el.hit.onpointerdown({button:0,pointerId:1});assert.equal(read('hit'),true);ev.keydown(key('s'));el.hit.onkeyup(key('s'));assert.equal(read('hit'),true,'a shortcut leaves HOLD FX held');
  el.hit.onkeyup(key(' '));assert.equal(read('hit'),false);el.strobe.click();
  el.auto.click();for(let i=0;i<5;i++)frame(t+=33);const look=read('model.current().name');el.period.value='4';el.period.onchange();frame(t+=33);
  assert.equal(read('model.current().name'),look,'a new period does not turn the look by itself');el.auto.click();
  const file={tagName:'INPUT',type:'file',closest:()=>file};ev.pointerdown({target:file});const was=read('run');ev.keydown({key:' ',target:file,preventDefault(){},stopPropagation(){}});
  assert.equal(read('run'),!was,'Space after OPEN CLIP plays');
});
test('INTERLACED camera: two fields 1/(2 FPS) apart, each pass of the beam drawing the picture the set showed then; stored with scenes; older banks progressive',async()=>{
  const frag=html.split('<script>')[1];
  assert(/float slotOf\(float m\)\{return dot\(step\(upAt,vec3\(m\)\),vec3\(1\.\)\);\}/.test(frag)&&/e\+=share\*x\.x\*one\(s\);flash\+=x\.y;/.test(frag)&&/share=min\(P,1\.\)/.test(frag),'each pass draws the picture the set showed in its field (a sweep under a field, its share of it)');
  for(let i=0;i<4;i++)assert(new RegExp('if\\(e\\.'+'xyzw'[i]+'>1e-4\\)seen\\+=e\\.'+'xyzw'[i]+'\\*pow\\(texture2D\\(shown'+i+',at\\)').test(frag),'and the camera adds what it caught of picture '+i);
  assert(/late\*rate\*fieldGap/.test(frag)&&/late=interlace>\.5\?mod\(s\.y,2\.\):0\./.test(frag)&&/e=exposed\(s\.y,f,t,late,f0\)/.test(frag)&&/e1=exposed\(s\.y,f,t,1\.-late,f1\)/.test(frag),'odd rows open a field later; each site also records the other field');
  assert(/min\(readout,fieldGap\)/.test(frag),'a field is read out within a field\'s time');
  assert.equal(frag.match(/rawAt\(vec2\([^)]*\)\)/g).length,9,'each pixel\'s colour is made from nine sensor readings');
  assert(/float x=decodeRaw\(interlace>\.5&&abs\(o\.y\)>\.5\?t\.g:t\.r\);/.test(frag),'interlaced, the rows above and below give their reading in this pixel\'s field');
  assert(/min\(exposure,fieldGap\)/.test(frag),'a field is open at most a field\'s time');
  const {el,frame,uniform,state,gl,read}=mock();await settle();
  el.vhs.click();el.play.click();el.interlace.click();assert.equal(state().interlace,1);assert.match(el.note.textContent,/Press CAMERA/);
  frame(40);frame(80);assert.notEqual(uniform.interlace,1,'nothing to weave without the camera');
  // The first frame filmed sees the picture as it is; each picture is then kept, after the camera, with its field.
  const kept=()=>gl.allocs.filter(([unit])=>unit===gl.TEXTURE0+6).length,log=()=>gl.log.filter(x=>x!=='copy2');
  assert.equal(kept(),0,'nothing kept until the camera films');
  el.camera.click();gl.log.length=0;frame(120);
  assert.deepEqual(log(),['draw','draw','draw','draw','copy7'],'first frame: the set, the camera\'s sensor and demosaic on it as it is, the glass, then kept');assert.equal(uniform.raw,11);assert.equal(kept(),1);
  assert.deepEqual(uniform.upAt.join(),'10000,10000,10000');
  let t=120;for(let i=0;i<6;i++)frame(t+=40);assert.equal(kept(),4,'four pictures, then the oldest is reused');
  const up=uniform.upAt;
  assert(up.every((x,i)=>i===0||x>up[i-1])&&up[2]<10,'pictures went up in order, in whole fields: '+up.join());
  assert(up.every(Number.isInteger),'at vertical sync');
  assert.equal(uniform.interlace,1);assert.equal(uniform.fieldGap,1/60);
  // Frames are filmed once their last rows have closed: behind the set, never ahead of it.
  const done=require('./camera.js').frameDone({...state(),interlace:1},Math.ceil(read('clock')*require('./camera.js').FIELD_RATE));
  assert(done<Math.floor(read('clock')*30),'behind the set');
  el.play.click();gl.log.length=0;el.edit.click();frame(t+=10);
  assert.deepEqual(log(),['draw','draw','draw','draw'],'paused: the still picture as it is, nothing kept');assert.deepEqual(uniform.upAt.join(),'10000,10000,10000');el.play.click();
  // 25 FPS: 25 frames a second filmed from 30 ticks; the canvas holds each until the next closes.
  el.edit.click();el.fps.oninput({target:{value:25}});
  for(let i=0;i<10;i++)frame(t+=33.4);gl.log.length=0;for(let i=0;i<60;i++)frame(t+=33.4);
  const filmed=log().filter((x,i,a)=>x==='draw'&&a[i+1]==='draw'&&a[i+2]==='draw'&&a[i+3]==='draw').length;
  assert(filmed>=48&&filmed<=52,'25 frames a second filmed: '+filmed+' in 2 s');assert.equal(uniform.fieldGap,1/50,'50i at 25');
  el.camera.click();const gone=gl.deleted;frame(t+=33.4);assert(gl.deleted>=gone+4,'camera off: its pictures are let go');el.camera.click();
  el.interlace.click();for(let i=0;i<4;i++)frame(t+=33.4);assert.equal(uniform.interlace,0);
  const m=controller(data.presets,data.patches);m.select('VHS');m.adjust('interlace',1);m.store('A');
  const bank=JSON.parse(m.serialize());bank.version=8;delete bank.slots.A.interlace;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().interlace,0);
});
test('LFOs: shapes, bipolar swing about the knob, clamped to its range, locked to the beat',()=>{
  const {lfoValue,applyLFO}=require('./mod.js');
  const near=(a,b)=>Math.abs(a-b)<1e-9;
  assert(near(lfoValue('sine',.25),1)&&near(lfoValue('sine',.75),-1));
  assert(near(lfoValue('triangle',.25),1)&&near(lfoValue('triangle',.5),0)&&near(lfoValue('triangle',.75),-1));
  assert(near(lfoValue('up',0),-1)&&near(lfoValue('down',0),1)&&lfoValue('square',.2)===1&&lfoValue('square',.7)===-1);
  assert.equal(lfoValue('random',3.1),lfoValue('random',3.9),'held for a cycle');assert.notEqual(lfoValue('random',3.1),lfoValue('random',4.1));
  const v={bend:50,hue:0};
  assert.equal(applyLFO(v,{on:true,target:'bend',shape:'sine',rate:4,depth:40},.25).bend,70,'1/4: a cycle a beat; 40 swings 20 either side');
  assert.equal(applyLFO({bend:90},{on:true,target:'bend',shape:'square',rate:4,depth:100},.1).bend,100,'clamped');
  assert.equal(applyLFO(v,{on:false,target:'bend',shape:'sine',rate:4,depth:40},.25),v);
});
test('motion recorder: knobs moved during the take loop on the beat; a knob moved later is handed back; a look change ends the take',()=>{
  const {motionRecorder}=require('./mod.js');
  const m=motionRecorder(['drive','bend']),v={name:'VHS',drive:20,bend:0};
  m.arm(8.3,4,v);assert.equal(m.state,'recording');
  for(let b=8;b<12;b+=1/30)m.step(b,{...v,drive:b<10?20:80},false);
  m.step(12.01,v,false);assert.equal(m.state,'playing');assert.deepEqual(m.lanes,['drive'],'bend never moved');
  assert.equal(m.step(13,v,false).drive,20);assert.equal(m.step(15.5,v,false).drive,80);assert.equal(m.step(17,v,false).drive,20,'loops every 4 beats');
  m.release('drive');assert.equal(m.state,'idle');assert.equal(m.step(15.5,v,false).drive,20);
  m.arm(0,8,v);m.step(.5,{...v,bend:60},false);m.step(1,{...v,bend:60},false);m.step(1.5,{...v,name:'TAPE',bend:60},false);
  assert.equal(m.state,'playing','a new look ends the take');assert.equal(m.step(1.2,v,false).bend,60);assert.equal(m.step(1.2,v,true).bend,0,'the live pad wins');
  m.clear();m.arm(0,16,v);m.step(.5,{...v,drive:70},false);m.step(2.5,{...v,drive:70},false);m.stop(2.6);
  assert.equal(m.state,'playing');assert.equal(m.length,3,'stopped early: to the nearest whole beat');
  // Pressed just before a beat, the take starts on it; stopped just after one, it ends there; a look change ends it
  // at its nearest beat, not padded to the length asked for.
  m.clear();m.arm(10.99,4,v);for(let b=10.99;b<15;b+=1/30)m.step(b,{...v,drive:20+Math.round(15*Math.max(0,b-11))},false);m.step(15.01,v,false);
  assert.equal(m.state,'playing');assert.equal(m.length,4);assert.equal(m.step(19,v,false).drive,20);
  assert(m.step(18.97,v,false).drive>=79,'the sweep runs to its end: '+m.step(18.97,v,false).drive);
  m.clear();m.arm(0,16,v);m.step(.5,{...v,drive:70},false);m.step(3.05,{...v,drive:70},false);m.stop(3.09);assert.equal(m.length,3,'stopped just after a beat');
  m.clear();m.arm(0,16,v);m.step(.5,{...v,drive:70},false);m.step(6.03,{...v,name:'TAPE',drive:70},false);assert.equal(m.length,6,'a look change ends the take at its nearest beat');
  assert.equal(m.peek(6.5,v,false).drive,70);m.clear();m.arm(0,4,v);assert.equal(m.peek(1,{...v,drive:90},false).drive,90,'peek records nothing');assert.equal(m.lanes.length,0);
});
test('LFO and motion in the app: an LFO swings HUE through its range on the beat; a recorded DRIVE move loops',async()=>{
  const {el,frame,uniform,state}=mock();await settle();
  el.vhs.click();el.play.click();
  el.lfoATarget.value='hue';el.lfoATarget.onchange();el.lfoARate.value='4';el.lfoARate.onchange();el.lfoA.click();
  assert.equal(el.lfoA['aria-pressed'],'true');
  let lo=Infinity,hi=-Infinity,t=0;for(;t<1200;t+=33){frame(t);if(uniform.hue!==undefined){lo=Math.min(lo,uniform.hue);hi=Math.max(hi,uniform.hue)}}
  assert(hi>65&&hi<=72.001&&lo<-65&&lo>=-72.001,'±72 at depth 40: '+lo+' '+hi);
  el.lfoA.click();
  el.motionRec.click();assert.equal(el.motionRec.textContent,'RECORDING');
  const beat=60/126*1000;let start=t;
  el.drive.oninput({target:{value:10}});for(;t<start+4*beat;t+=33)frame(t);
  el.drive.oninput({target:{value:90}});for(;t<start+8.6*beat;t+=33)frame(t);
  assert.equal(el.motionRec.textContent,'MOTION ON');assert.equal(state().drive,90);
  const seen=new Set();for(;t<start+16.5*beat;t+=33){frame(t);seen.add(Math.round(uniform.drive*100))}
  assert(seen.has(10)&&seen.has(90),'the take plays back: '+[...seen]);
  el.drive.oninput({target:{value:55}});frame(t+=33);frame(t+=33);assert.equal(Math.round(uniform.drive*100),55,'handed back');
  assert.equal(el.motionRec.textContent,'REC MOTION');
});
test('CAMERA films the set: refused on the clean picture, kept across looks, off with bypass; older banks film nothing',async()=>{
  const {el,frame,uniform,state,gl}=mock();await settle();
  el.camera.click();assert.equal(state().camera,0);assert.match(el.note.textContent,/look first/);
  el.vhs.click();el.play.click();el.camera.click();assert.equal(el.camera['aria-pressed'],'true');
  let n=gl.count;frame(100);assert.equal(uniform.filming,1);assert.equal(uniform.tube,0,'the camera films the grille and lines; the glass adds none');assert.equal(gl.count-n,4,'the screen pass, then the camera\'s sensor and demosaic, then the glass');
  assert(uniform.exposure>0&&uniform.rate>60);
  el.glitch.click();assert.equal(state().camera,1,'kept across looks');
  el.bypass.click();n=gl.count;frame(140);assert.equal(uniform.tube,0);assert.equal(gl.count-n,2);
  el.bypass.click();el.camera.click();frame(180);assert(uniform.tube>0,'camera off: the set\'s own grille and lines');assert.equal(el.camera['aria-pressed'],'false');
  el.edit.click();el.shutter.oninput({target:{value:100}});assert.equal(el.shutterOut.textContent,'1/2000');
  el.tilt.oninput({target:{value:-35}});assert.equal(el.tiltOut.textContent,'-3.5°');
  const m=controller(data.presets,data.patches);m.select('VHS');m.adjust('camera',1);m.store('A');
  const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);
  bank.version=5;for(const k of ['camera','shutter','fps','readout','framing','tilt','focus','handheld'])delete bank.slots.A[k];
  m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().camera,0);assert.equal(m.current().fps,30);
});
test('STROBE: refused on the clean picture; CUT, FLASH and DOUBLE on the beam in the final pass, HOLD in the frame store',async()=>{
  const {el,frame,uniform,gl,read,ev}=mock();await settle();el.edit.click();   // PRO's controls
  el.strobe.click();assert.equal(read('strobe.on'),false);assert.match(el.note.textContent,/look first/);
  el.vhs.click();el.play.click();el.strobe.click();assert.equal(el.strobe['aria-pressed'],'true');
  let n=gl.count;frame(100);assert.equal(gl.count-n,3,'the screen pass, the set\'s beam, then the glass');assert(uniform.tube>0,'the grille shows over the strobe');
  assert(uniform.span>0&&uniform.span<.2,'the frame\'s time: every pass in it shows');
  assert.deepEqual([uniform.filming,uniform.strobeMode,uniform.hits,uniform.duty],[0,0,2,.5]);
  assert(uniform.beat>=0&&uniform.beat<64);
  for(const [mode,value] of [['flash',1],['double',2]]){el.strobeMode.value=mode;el.strobeMode.onchange();frame(n=140+value*40);assert.equal(uniform.strobeMode,value)}
  el.strobeRate.value='8';el.strobeRate.onchange();el.strobeDuty.value='.25';el.strobeDuty.onchange();frame(300);
  assert.deepEqual([uniform.hits,uniform.duty],[8,.25]);
  el.camera.click();frame(340);assert.deepEqual([uniform.filming,uniform.strobeMode],[1,2],'filmed, the camera integrates the strobe');
  el.camera.click();el.strobeMode.value='hold';el.strobeMode.onchange();n=gl.count;frame(380);
  assert.equal(gl.count-n,2,'HOLD needs no final pass');assert.notEqual(read('heldHit'),null);
  el.bypass.click();n=gl.count;frame(420);assert.equal(gl.count-n,2);assert.equal(read('heldHit'),null,'bypass releases the hold');
  el.bypass.click();ev.keydown({key:'s',target:{tagName:'CANVAS'},preventDefault(){},stopPropagation(){}});assert.equal(read('strobe.on'),false,'S toggles it');
});
test('BENT TV opens on a picture made in line; a picture still in flight from an earlier run is dropped',()=>{
  const sent=[];let instance;
  global.Worker=class{constructor(){instance=this}postMessage(m){sent.push(m)}};
  try{
    const {receiverThread}=require('./receiver.js');
    const t=receiverThread(),v={amount:70,bands:39,chroma:96,clipLevel:44,drive:58,freq:48,loopDelay:32,loopGain:38,react:68,resonance:79,waves:100};
    const img=()=>new Uint8ClampedArray(512*288*4).fill(120);
    t.start(img(),512,288,v,0);const first=t.take();assert(first.fresh&&first.picture.length===512*288*4,'the first picture, now');
    t.submit(img(),512,288,v,.03);assert(t.busy);const old=sent.at(-1).run;
    t.start(img(),512,288,v,1);t.take();
    instance.onmessage({data:{out:new Uint8ClampedArray(4),run:old}});
    assert(!t.busy);assert.equal(t.take().fresh,false,'the earlier run\'s picture is dropped');
    t.submit(img(),512,288,v,1.03);instance.onmessage({data:{out:new Uint8ClampedArray(4),run:sent.at(-1).run}});
    assert.equal(t.take().picture.length,4,'this run\'s picture is shown');
  }finally{delete global.Worker}
});
test('history texture matches the alpha-less screen so frame copies work in real browsers',async()=>{
  const {gl}=mock();await settle();
  assert.equal(gl.options.alpha,false);
  const history=gl.allocs.filter(([unit])=>unit===gl.TEXTURE1);
  assert(history.length>0);
  for(const [,args] of history)assert.deepEqual([args[2],args[6]],[gl.RGB,gl.RGB]);
});
test('PLAY pressed while a clip is opening plays that clip; a clip chosen while playing is cut in and plays on',async()=>{
  const {el,videos,read}=mock();await settle();
  const file={name:'demo.mp4',type:'video/mp4'};
  el.file.onchange({target:{files:[file]}});el.play.click();videos[0].onloadeddata();await settle();
  assert.equal(el.filename.textContent,file.name);assert.equal(el.play.textContent,'PAUSE');
  el.file.onchange({target:{files:[{name:'next.mp4',type:'video/mp4'}]}});videos[1].onloadeddata();
  assert.equal(read('media'),videos[0],'cued: the old clip stays on until the new one moves');await settle();
  assert.equal(read('media'),videos[1]);assert.equal(el.play.textContent,'PAUSE');assert(read('run'));
});
test('the signal chain runs only when a fault is set or held, and stands down after the relock',async()=>{
  const {el,frame,uniform}=mock();await settle();
  frame(1);assert.equal(uniform.signal,0,'clean opening');
  el.roll.onpointerdown({button:0,pointerId:5});frame(20);assert.equal(uniform.signal,0,'no faults on the clean picture');
  el.tunnel.click();el.play.click();frame(40);frame(80);assert.equal(uniform.signal,0,'TUNNEL brings no faults');
  el.roll.onpointerdown({button:0,pointerId:5});assert.equal(el.roll['aria-pressed'],'true');frame(120);assert.equal(uniform.signal,1);
  el.roll.onpointerup();frame(160);assert.equal(uniform.signal,1,'still running while it relocks');
  for(let t=200;t<=2400;t+=40)frame(t);assert.equal(uniform.signal,0,'stands down');
  el.ghost.oninput({target:{value:30}});frame(2440);assert.equal(uniform.signal,1);
  el.vhs.click();frame(2480);assert.equal(uniform.signal,1,'VHS brings tracking and snow');
  el.bypass.click();frame(2520);assert.equal(uniform.signal,0);
  el.bypass.click();el.glitch.click();frame(2560);frame(2600);assert.equal(uniform.signal,1,'GLITCH: SYNC breaks the signal');
  for(const k of ['syncAmt','bend','noiseAmt'])el[k].oninput({target:{value:0}});
  for(let t=2640;t<=4400;t+=40)frame(t);assert.equal(uniform.signal,0,'SYNC, BEND and NOISE at 0: GLITCH is steady');
  el.noiseAmt.oninput({target:{value:30}});frame(4440);frame(4480);assert.equal(uniform.signal,1,'NOISE is snow at the tuner');
  el.noiseAmt.oninput({target:{value:0}});for(let t=4520;t<=6400;t+=40)frame(t);assert.equal(uniform.signal,0);
  el.bend.oninput({target:{value:40}});frame(6440);frame(6480);assert.equal(uniform.signal,1,'BEND pulls the oscillator');
  const m=controller(data.presets,data.patches);m.select('VHS');m.store('A');
  const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);
  bank.version=4;for(const k of ['snow','weakSync','ghost','hum','tracking','afc','vhold','hhold'])delete bank.slots.A[k];
  m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().tracking,0);assert.equal(m.current().afc,30);
});
test('TIMEBASE off by default, set by the SIMPLE looks; WOW and JITTER in PRO; HOLD FX; older looks keep none',async()=>{
  const {el,frame,uniform}=mock();await settle();
  assert.equal(controller(data.presets).current().timebase,0,'off without a look preset');
  el.titleClip?.click();el.play.click();frame(100);
  const expected={vhs:[.45,.5,.65],tape:[.35,.65,.4],receiver:[.3,.5,.5],monitor:[.1,.5,.25],glitch:[0,.5,.5],prism:[0,.5,.5],spiral:[0,.5,.5],tunnel:[0,.5,.5]};
  let t=140;
  for(const [look,values] of Object.entries(expected)){el[look].click();frame(t+=40);assert.deepEqual([uniform.timebase,uniform.wow,uniform.jitter],values,look)}
  el.vhs.click();el.timebase.oninput({target:{value:80}});frame(t+=40);assert.equal(uniform.timebase,.8);
  el.reset.click();frame(t+=40);assert.equal(uniform.timebase,.45,'RESET returns to the look');
  el.timebase.oninput({target:{value:10}});el.hit.onpointerdown({button:0,pointerId:3});frame(t+=40);assert.equal(uniform.timebase,.7);
  el.hit.onpointercancel();frame(t+=40);assert.equal(uniform.timebase,.1);
  el.bypass.click();frame(t+=40);assert.equal(uniform.wet,0);
  const m=controller(data.presets,data.patches);
  m.select('MONITOR');m.adjust('timebase',60);m.store('A');
  const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);
  m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().timebase,60);
  bank.version=3;for(const k of ['timebase','wow','jitter'])delete bank.slots.A[k];
  m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().timebase,0);assert.equal(m.current().wow,50);
  bank.slots.A.timebase=101;bank.version=5;assert.throws(()=>m.restore(JSON.stringify(bank)));
});
test('version 10 banks: COLOUR\'s bands under their own key; BENT TV\'s BANDS back; SCAN\'s phosphor',()=>{
  const m=controller(data.presets,data.patches);
  m.select('MONITOR');m.adjust('bands',70);m.adjust('colourBands',6);m.adjust('scanPhosphor',3);m.store('A');
  const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);
  m.restore(JSON.stringify(bank));m.recall('A');
  assert.deepEqual([m.current().bands,m.current().colourBands,m.current().scanPhosphor],[70,6,3]);
  // A version 9 scene: one bands, COLOUR's.
  bank.version=9;bank.slots.A.bands=5;delete bank.slots.A.colourBands;delete bank.slots.A.scanPhosphor;
  m.restore(JSON.stringify(bank));m.recall('A');
  assert.deepEqual([m.current().bands,m.current().colourBands,m.current().scanPhosphor],[39,5,0]);
  // Version 5: BENT TV's own.
  bank.version=5;bank.slots.A.bands=70;
  m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().bands,70);assert.equal(m.current().colourBands,4);
});
const {pulse,tempo,band,modulate}=require('./controls.js');
test('tempo rejects long pauses, pulse follows tap phase, bounded modulation',()=>{
  const taps=[];
  assert.equal(tempo(taps,0),null);assert.equal(tempo(taps,476),126.05);assert.equal(tempo(taps,1900),null);
  // A run of taps: a straight line through them, to a hundredth; a tap well off the run begins a new one.
  taps.length=0;const human=[0,9,-7,4,-11,6,0,-3,8,-5,2,-9,7,1,-4,3];
  let v;for(let k=0;k<16;k++)v=tempo(taps,1000+k*60000/126+human[k]);
  assert(Math.abs(v-126)<.3,'16 taps at 126 BPM with 11 ms of slop: '+v);assert.equal(taps.length,16);
  for(let k=0;k<8;k++)v=tempo(taps,1e5+k*300+(k%2?14:-14));assert(Math.abs(v-200)<1,'200 BPM with 14 ms of slop keeps the run: '+v);
  assert.equal(taps.length,8);assert.equal(tempo(taps,1e5+7*300+170),null,'a tap at half the interval begins a new run');
  assert.equal(pulse(0,126),1);assert(pulse(.3,126)<.05);
  const src={bend:40};assert.equal(modulate(src,'bend',50,1).bend,70);assert.equal(src.bend,40);
  assert.equal(modulate(src,'bend',100,10).bend,100);
  const bins=new Uint8Array(1024);bins.fill(240,1,8);
  assert(band(bins,48000,35,155)>.9);assert.equal(band(bins,48000,4600,9600),0);
});
test('scene import is atomic and excludes media, transient gesture and bypass',()=>{
  const m=controller(data.presets);m.move(1,1);m.store('A');m.toggle();
  const raw=m.serialize(),bank=JSON.parse(raw);
  assert.equal(bank.slots.A.bend,1);assert.equal(bank.slots.A.bypass,undefined);
  assert.deepEqual(m.restore(raw),['A']);bank.slots.B={...bank.slots.A,hue:999};
  assert.throws(()=>m.restore(JSON.stringify(bank)));assert.deepEqual(JSON.parse(m.serialize()),JSON.parse(raw));
  assert.throws(()=>m.restore('{"version":1,"slots":{}}'));
});
test('FORMAT: the whole set renders at 9:16, 4:5 and 1:1 from the RENDER short side; the tube keeps its triad pitch',async()=>{
  const {el,frame,uniform,read}=mock();await settle();frame(5);
  for(const [format,w,h] of [['9:16',432,768],['4:5',432,540],['1:1',432,432],['16:9',768,432]]){
    el.format.value=format;el.format.onchange();frame(10);assert.equal(read('gpu.size().join()'),w+','+h,format);
  }
  el.resolution.value='1920';el.format.value='9:16';el.format.onchange();frame(20);assert.equal(read('gpu.size().join()'),'1080,1920');
  assert.deepEqual(read('[base.width,base.height].join()'),'720,1280','the set is fed at most 720 lines');
  el.vhs.click();el.camera.click();frame(40);assert(Math.abs(uniform.triads-420*9/16*9/16)<1e-9,'triads '+uniform.triads);
});
test('record only during playback, add audio when selected, finish on pause',async()=>{
  const {el,added,frame,read}=mock();await settle();frame(5);
  el.capture.click();assert.match(el.note.textContent,/PLAY/);
  el.demoBeat.click();el.play.click();el.capture.click();
  assert.equal(added(),1);assert.equal(el.resolution.disabled,true);assert.equal(el.format.disabled,true);
  el.play.click();assert.equal(el.download.hidden,false);assert.equal(el.resolution.disabled,false);
  assert.equal(el.download.download.replace(/\.\w+$/,''),'CLUB66-take-16x9');
  assert.match(read('MediaRecorder').last.mimeType,/avc1\.640028,mp4a\.40\.2/);assert.equal(read('MediaRecorder').last.videoBitsPerSecond,Math.round(768*432*30*.2));
  el.removeAudio.click();el.play.click();el.capture.click();assert.equal(added(),1);
  el.capture.click();assert.equal(el.capture.textContent,'RECORD');
});
test('eight Simple looks, shared Pro intensity and momentary signal break',async()=>{
  const {el,frame,uniform,state}=mock();await settle();
  frame(1);
  for(const [i,id] of ['monitor','tape','acid','vhs','glitch','prism','green','fold'].entries()){
    el[id].click();frame(100+i*40);
    assert.equal(uniform.look,i);assert.equal(uniform.shape,i===5?2:0);
  }
  el.wet.oninput({target:{value:52}});
  const saved=state();
  el.hit.onpointerdown({button:0,pointerId:3});frame(500);
  assert.equal(uniform.syncAmt,1);assert.equal(uniform.wet,.52);
  el.hit.onpointercancel();frame(540);assert.equal(uniform.syncAmt,.67);
  assert.deepEqual(state(),saved);
  el.hit.onpointerdown({button:0,pointerId:3});el.bypass.click();frame(580);
  assert.equal(uniform.wet,0);assert.equal(el.hit['aria-pressed'],'false');
  el.edit.click();el.bypass.click();frame(620);assert.deepEqual(state(),saved);
});
test('rotation uses played beats, holds on bypass, preserves intensity and yields to recall',async()=>{
  const {el,frame,state}=mock();await settle();
  el.bpm.value=120;el.period.value=4;
  el.fold.click();el.wet.oninput({target:{value:44}});el.storeA.click();
  el.auto.click();el.play.click();frame(100);frame(4100);
  el.bypass.click();frame(14100);assert.equal(state().name,'FOLD');
  el.bypass.click();frame(18100);assert.equal(state().name,'GREEN');
  assert.equal(state().wet,44);
  el.play.click();frame(30100);el.play.click();frame(40100);
  assert.equal(state().name,'GREEN');
  el.recallA.click();frame(50100);assert.equal(state().name,'FOLD');
  assert.equal(el.auto['aria-pressed'],'false');
});
test('Pro feedback settings survive Simple, scene recall and independent clean bypass',async()=>{
  const {el,frame,uniform,state}=mock();await settle();
  el.spiral.click();el.play.click();frame(100);assert.equal(uniform.feedback,0);
  frame(140);assert(uniform.feedback>.9);assert.equal(uniform.spin,.65);
  el.edit.click();el.spin.oninput({target:{value:-80}});el.zoom.oninput({target:{value:72}});
  el.resonance.oninput({target:{value:91}});el.amount.oninput({target:{value:64}});
  el.perform.click();frame(180);assert.equal(uniform.spin,-.8);
  assert.equal(uniform.resonance,.91);assert.equal(uniform.amount,.64);
  assert(uniform.feedback>.9);assert.equal(el.play.textContent,'PAUSE');
  const snapshot=state();el.storeB.click();el.liquid.click();frame(220);
  assert.equal(uniform.feedback,0);el.recallB.click();frame(260);
  assert.deepEqual(state(),snapshot);assert.equal(uniform.feedback,0);
  frame(300);assert(uniform.feedback>.9);
  el.bypass.click();frame(340);assert.equal(uniform.feedback,0);assert.equal(uniform.wet,0);
  el.bypass.click();frame(380);assert.equal(uniform.feedback,0);
  frame(420);assert(uniform.feedback>.9);frame(700);assert.equal(uniform.feedback,0);
});
test('legacy banks load with neutral DSP, invalid signed controls rejected atomically',()=>{
  const m=controller(data.presets,data.patches);
  m.select('FOLD');m.store('A');const bank=JSON.parse(m.serialize());
  bank.version=1;
  for(const k of ['amount','freq','speed','feedback','resonance','clipLevel','zoom','spin','tint','flow'])delete bank.slots.A[k];
  m.select('LIQUID');m.restore(JSON.stringify(bank));m.recall('A');
  assert.equal(m.current().feedback,0);assert.equal(m.current().amount,0);
  const upgraded=m.serialize(),invalid=JSON.parse(upgraded);invalid.slots.A.spin=-101;
  assert.throws(()=>m.restore(JSON.stringify(invalid)));assert.equal(m.serialize(),upgraded);
});
test('speed affects only FX time and mix at zero cancels recursion',async()=>{
  const {el,frame,uniform}=mock();await settle();
  el.tunnel.click();el.play.click();frame(100);frame(140);
  const t=uniform.clock;
  el.speed.oninput({target:{value:0}});frame(180);assert.equal(uniform.clock,t);
  el.wet.oninput({target:{value:0}});frame(220);assert.equal(uniform.feedback,0);
  el.wet.oninput({target:{value:100}});frame(260);assert.equal(uniform.feedback,0);
});
test('bundled source changes keep active look and ignore stale completions',{skip:!data.clips.titleClip},async()=>{
  const {el,frame,uniform,videos}=mock();await settle();
  el.liquid.click();el.titleClip.click();el.gridClip.click();
  videos[1].onloadeddata();videos[0].onloadeddata();frame(100);
  assert.equal(uniform.look,10);assert.equal(videos[1].muted,true);
  assert.equal(videos[1].src,data.clips.gridClip);assert.equal(el.filename.textContent,el.gridClip.textContent);
});
const {sampler}=require('./sampler.js');
test('timestamped loop is bounded, runs in both directions and scrubs to either edge',()=>{
  const ring=sampler(48);
  assert(!ring.select('repeat',0,120,1));
  for(let i=0;i<=120;i++)ring.push(i/30,()=>i);
  assert.equal(ring.length,48);
  assert(ring.select('reverse',4,120,1));assert.equal(ring.read(4),120);
  assert.equal(ring.read(4.2),114);assert.equal(ring.read(4.5),120);
  ring.push(5,()=>150);assert.equal(ring.read(5),120);
  ring.select('repeat',5,120,.5);
  assert.equal(ring.read(5.1),115);assert.equal(ring.read(5.35),115);
  ring.select('scratch',6,120,1);
  ring.scrub(0);assert.equal(ring.read(6),73);
  ring.scrub(1);assert.equal(ring.read(6),120);
  ring.select('freeze',7,120,1);assert.equal(ring.read(9),120);
  ring.reset();assert.equal(ring.read(10),null);
});
test('delay and echo keep recording, long interruptions drop stale data',()=>{
  const ring=sampler();
  for(let i=0;i<=30;i++)ring.push(i/30,()=>i);
  for(const mode of ['delay','echo']){
    assert(ring.select(mode,1,120,1));assert.equal(ring.read(1),15);
  }
  ring.push(1.1,()=>33);assert.equal(ring.read(1.1),18);
  ring.push(4,()=>120);assert.equal(ring.read(4),null);
});
test('freeze persists through mode switch, bypass clears time and dropout',async()=>{
  const {el,frame,uniform,read}=mock();await settle();
  el.receiver.click();el.play.click();for(let i=1;i<20;i++)frame(i*40);
  el.freeze.click();el.edit.click();frame(820);assert.equal(read('cache.mode'),'freeze');
  el.loss.click();frame(860);assert.equal(uniform.signal,1,'SIGNAL LOSS runs the signal chain');
  el.bypass.click();frame(900);assert.equal(read('cache.length'),0);
  assert.equal(read('cache.mode'),'forward');assert.equal(uniform.signal,0);
  assert.equal(uniform.wet,0);assert.equal(el.play.textContent,'PAUSE');
});
test('a source change is a cut: the set plays on with its track, look, held pad, effect clock and frame store',async()=>{
  const {el,frame,read,videos,uniform}=mock();await settle();
  el.demoBeat.click();el.vhs.click();el.play.click();let t=0;for(;t<2000;t+=33)frame(t);
  el.freeze.click();frame(t+=33);assert.equal(read('cache.mode'),'freeze');
  const audio=read('sound'),held=read('cache.length'),clock=uniform.clock;read('pointer=7');
  el.file.onchange({target:{files:[{name:'b.mp4',type:'video/mp4'}]}});videos[0].onloadeddata();await settle();frame(t+=33);
  assert.equal(read('media'),videos[0]);assert(read('run'),'still playing');assert.equal(read('sound'),audio);
  assert.equal(read('model.current().name'),'VHS');assert.equal(read('pointer'),7,'the pad stays held');
  assert.equal(read('cache.mode'),'freeze');assert.equal(read('cache.length'),held,'the frame store keeps the old picture');
  assert(uniform.clock>clock,'the effect clock runs on');
  assert.match(el.note.textContent,/Loaded b\.mp4\. Playing\./);
  let stopped=0;videos[0].pause=()=>stopped++;el.ident.click();frame(t+=33);assert(read('run'));assert.equal(stopped,1,'the old clip stops');
  // Paused, a clip waits for PLAY; a take leaves the sources free and locks the raster and the track.
  read('pointer=null');el.play.click();el.file.onchange({target:{files:[{name:'c.mp4',type:'video/mp4'}]}});videos[1].onloadeddata();
  assert(!read('run'));assert.match(el.note.textContent,/Loaded c\.mp4\. Press Play\./);
  read('recordingUI(true)');assert(!el.file.disabled&&!el.ident.disabled&&!el.gridClip?.disabled,'sources stay free');
  assert.equal(el.format.disabled,true);assert.equal(el.song.disabled,true);read('recordingUI(false)');
});
test('while a clip opens: a refused file leaves it, an action keeps its note; a loop says it holds the old picture',{skip:!data.clips.titleClip},async()=>{
  const {el,frame,read,videos}=mock();await settle();
  el.vhs.click();el.play.click();let t=0;for(;t<2000;t+=33)frame(t);
  el.titleClip.click();assert.equal(el.note.textContent,'Opening '+el.titleClip.textContent+'…');
  el.file.onchange({target:{files:[{name:'notes.txt',type:'text/plain'}]}});assert.match(el.note.textContent,/^Select a video/);
  el.strobe.click();const said=el.note.textContent;assert.match(said,/^Strobe/);
  videos[0].onloadeddata();await settle();
  assert.equal(read('media'),videos[0],'the refused file did not cancel the clip');assert.equal(el.filename.textContent,el.titleClip.textContent);
  assert.equal(el.note.textContent,said,'the cut leaves STROBE\'s note');
  el.freeze.click();frame(t+=33);el.gridClip.click();videos[1].onloadeddata();await settle();
  assert.match(el.note.textContent,/^Loaded .+\. Playing\. FREEZE plays the old picture until LIVE\./);
  // A file whose pixels cannot be read (Safari's VP9 WebM) is refused, and the set plays on.
  const shown=read('media');read('readable=()=>false');
  el.file.onchange({target:{files:[{name:'v.webm',type:'video/webm'}]}});videos[2].onloadeddata();await settle();
  assert.equal(read('media'),shown);assert(read('run'));assert.match(el.note.textContent,/^Cannot read that file in this browser/);
});
test('newest tuned channel wins and keeps audio playing',{skip:!data.clips.titleClip},async()=>{
  const {el,frame,videos,read}=mock();await settle();
  el.demoBeat.click();el.play.click();frame(100);
  const audio=read('sound');el.channel.click();el.channel.click();
  videos[1].onloadeddata();videos[0].onloadeddata();await settle();frame(140);
  assert.equal(read('media'),videos[1]);assert.equal(read('sound'),audio);
  assert(read('run'));assert.equal(read('cache.mode'),'forward');
});
test('named presets round-trip, reject excessive banks, keep bypass',async()=>{
  const {el,read,state}=mock();await settle();el.edit.click();   // PRO's controls
  el.green.click();el.patchName.value='Night / 01';el.saveLook.click();
  const raw=read('model.serialize()');el.circuit.click();el.bypass.click();
  el.loadLook.click();assert.equal(state().name,'GREEN');assert(read('model.bypass'));
  const m=controller(data.presets,data.patches);m.restore(raw);assert.deepEqual(m.names(),['P:Night / 01']);
  for(let i=1;i<32;i++)m.store('P:'+i);
  assert.throws(()=>m.store('P:33'));assert.throws(()=>m.store('__proto__'));
  m.forget('P:1');m.store('P:33');assert.equal(m.names().length,32);
});
test('track tempo: the 126 LOOP reads 126.00 with its first kick on the grid; a synthetic 123.7 house track to a hundredth',()=>{
  const {detectTempo}=require('./tempo.js');
  const wav=Buffer.from(data.beat.split(',')[1],'base64'),at=wav.indexOf('data')+8,rate=wav.readUInt32LE(24),channels=wav.readUInt16LE(22);
  const pcm=new Float32Array((wav.length-at)/2/channels);for(let i=0;i<pcm.length;i++)pcm[i]=wav.readInt16LE(at+2*channels*i)/32768;
  const loop=detectTempo(pcm,rate),beat=60/126,off=d=>Math.abs(((d%beat)+beat*1.5)%beat-beat/2);
  assert(Math.abs(loop.bpm-126)<.05,'loop BPM '+loop.bpm);assert(off(loop.first)<.012,'loop first beat '+loop.first);
  assert(Math.abs(loop.first)<.012,'the first kick is the first beat (bar 1), not the second: '+loop.first);
  let s=7;const rnd=()=>((s=(s*16807)%2147483647)/2147483647-.5),R=22050,x=new Float32Array(70*R),b=60/123.7;
  for(let i=0;i<x.length;i++)x[i]=.02*rnd();
  for(let t=.37;t<70;t+=b/2){const i0=Math.round(t*R),on=Math.round((t-.37)/b*2)%2===0;
    for(let i=0;i<R*.25&&i0+i<x.length;i++){const u=i/R;x[i0+i]+=on?.9*Math.exp(-u/.15)*Math.sin(2*Math.PI*50*u*(1+4*Math.exp(-u/.015)))+.4*Math.exp(-u/.003)*rnd()*2:.18*Math.exp(-u/.015)*rnd()*2}}
  const house=detectTempo(x,R),hb=60/123.7,hoff=Math.abs((((house.first-.37)%hb)+hb*1.5)%hb-hb/2);
  assert.equal(house.bpm,123.7);assert(hoff<.01,'house phase '+hoff);
  // Four to the floor at 180 and 190, with and without an offbeat hat (on 3:2 of 190 a hat falls on every other beat
  // of 126.67): on its beat or every other one, never at 2/3 (off the beat) for the prior's sake.
  for(const bpm of [180,190])for(const hats of [false,true]){
    let q=11;const r2=()=>((q=(q*16807)%2147483647)/2147483647-.5),y=new Float32Array(40*R),bb=60/bpm;
    for(let i=0;i<y.length;i++)y[i]=.02*r2();
    for(let t=.2;t<40;t+=bb){const i0=Math.round(t*R);for(let i=0;i<R*.12&&i0+i<y.length;i++){const u=i/R;y[i0+i]+=.9*Math.exp(-u/.05)*Math.sin(2*Math.PI*50*u*(1+4*Math.exp(-u/.015)))+.4*Math.exp(-u/.003)*r2()*2}
      if(hats){const h0=Math.round((t+bb/2)*R);for(let i=0;i<R*.06&&h0+i<y.length;i++)y[h0+i]+=.16*Math.exp(-i/R*60)*r2()}}
    const r=detectTempo(y,R);assert(Math.abs(r.bpm-bpm)<.2||Math.abs(r.bpm-bpm/2)<.1,bpm+' BPM'+(hats?' with hats':'')+' reads '+r.bpm);
  }
});
test('track tempo in the app: the 126 LOOP sets a grid; TAP during the analysis keeps the tapped tempo',async()=>{
  const wav=Buffer.from(data.beat.split(',')[1],'base64'),at=wav.indexOf('data')+8,rate=wav.readUInt32LE(24),channels=wav.readUInt16LE(22);
  const pcm=new Float32Array((wav.length-at)/2/channels);for(let i=0;i<pcm.length;i++)pcm[i]=wav.readInt16LE(at+2*channels*i)/32768;
  const pending=[];
  class OfflineAudioContext{decodeAudioData(){return new Promise(r=>pending.push(()=>r({length:pcm.length,sampleRate:rate,numberOfChannels:1,getChannelData:()=>pcm})))}}
  const {el,read}=mock(undefined,{OfflineAudioContext});await settle();
  const drain=async()=>{for(let i=0;i<20;i++)await settle()};
  el.demoBeat.click();await drain();assert.equal(pending.length,1);pending.shift()();await drain();
  assert(Math.abs(read('grid.bpm')-126)<.05,'grid '+read('grid?.bpm'));assert.equal(+el.bpm.value,126);assert(Math.abs(+el.note.textContent.match(/Track tempo ([\d.]+) BPM/)[1]-126)<.05,el.note.textContent);
  el.removeAudio.click();assert.equal(read('grid'),null);
  el.demoBeat.click();await drain();el.tap.click();pending.shift()();await drain();
  assert.equal(read('grid'),null,'the tapped tempo stands');
});
test('MIDI clock: tempo from the pulses, beats every 24, START and song position, a gap starts over',()=>{
  const {midiClock}=require('./controls.js');
  const c=midiClock(),step=60000/126/24;let r,beats=[];
  for(let i=0;i<72;i++){r=c.pulse(1000+i*step+(i%3-1)*1.5);if(r.beat)beats.push(i)}
  assert.deepEqual(beats,[0,24,48]);assert(Math.abs(r.bpm-126)<.3,'126 BPM through 1.5 ms of jitter: '+r.bpm);
  c.start();assert.deepEqual([c.pulse(2500).beat,c.pulse(2520).index],[true,0],'START: the next pulse is beat 1');
  c.locate(8);r=c.pulse(2540);assert.deepEqual([r.beat,r.index],[true,2],'eight sixteenths in: beat 3 begins');
  r=c.pulse(4000);assert.equal(r.bpm,null,'after a gap the tempo is measured again');
  // STOP holds the song position, the pulses still giving the tempo; CONTINUE goes on from it.
  const d=midiClock();let n=0;for(;n<30;n++)d.pulse(n*20);d.stop();assert.equal(d.stopped,true);
  for(;n<80;n++){r=d.pulse(n*20);assert(!r.beat&&r.index===1,'held at pulse 30')}assert(Math.abs(r.bpm-125)<.5,'tempo while stopped: '+r.bpm);
  d.resume();r=d.pulse(n++*20);assert.deepEqual([r.beat,r.index],[false,1]);for(let i=0;i<18;i++)r=d.pulse(n++*20);assert.deepEqual([r.beat,r.index],[true,2],'pulse 48 is beat 3');
});
test('CLOCK follows MIDI clock: BPM, pulse phase on the beat, AUTO FX on the bar; released on disconnect',async()=>{
  const port={};
  const {el,frame,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});
  await settle();await el.midi.onclick();assert.equal(el.follow.disabled,false);
  const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.bpm.value='126';for(let i=0;i<10;i++)send(i*10,248);assert.equal(el.bpm.value,'126','ignored until CLOCK is on');
  el.follow.click();assert.equal(el.follow['aria-pressed'],'true');
  el.vhs.click();el.play.click();el.auto.click();frame(1);
  const step=60000/120/24;let t=100;
  send(t,250);
  for(let i=0;i<48;i++)send(t+=step,248);
  assert.equal(el.bpm.value,120);assert.match(el.mapping.textContent,/CLOCK 120/);
  frame(t);const origin=read('origin');frame(t+200);
  for(let i=0;i<24;i++)send(t+=step,248);
  assert(read('origin')>origin,'each beat realigns the pulse');
  const before=read('model.current().name');
  for(let i=0;i<24*29;i++)send(t+=step,248);
  assert.equal(read('model.current().name'),before,'31 beats in, the look holds');
  for(let i=0;i<24;i++)send(t+=step,248);
  assert.notEqual(read('model.current().name'),before,'beat 33, the first of bar 9, turns the look');
  // The count runs on under the clock: four beats later it is four beats on, on a whole beat, never back to zero.
  const b0=read('beatPosition()'),n0=read('beatBase');let last=b0;
  for(let i=0;i<96;i++){send(t+=step,248);if(i%4===3){frame(t);const b=read('beatPosition()');assert(b>=last-.05,'never back: '+last+' to '+b);last=b}}
  assert.equal(read('beatBase')-n0,4,'four clock beats count four');assert(Number.isInteger(n0));
  // A new tempo: the status line shows the BPM the field shows, pulse by pulse, not a beat late.
  const slow=60000/100/24;
  for(let i=0;i<36;i++){send(t+=slow,248);assert.equal(el.mapping.textContent.match(/CLOCK (\d+)/)?.[1],String(el.bpm.value),'pulse '+i)}
  await el.midi.onclick();assert.equal(el.follow['aria-pressed'],'false');assert(el.follow.disabled);
});
test('the beat count goes on through TAP, a new BPM and track loops; a recorded lane is handed back by buttons and menus',async()=>{
  const {el,frame,read}=mock();await settle();
  el.vhs.click();el.play.click();let t=0;for(;t<3000;t+=33)frame(t);
  const before=read('beatPosition()');read('tapAt(stamp)');const first=read('beatPosition()');
  assert(first>=before-.5&&first<before+3.5&&first%4===0,'the first TAP of a run is the first beat of a bar: '+before+' to '+first);
  for(let i=0;i<14;i++)frame(t+=33);
  const b2=read('beatPosition()');read('tapAt(stamp)');const after=read('beatPosition()');
  assert(Number.isInteger(after)&&Math.abs(after-b2)<=.5,'the next lands on the whole beat it falls nearest: '+b2+' to '+after);
  // TAP acts on the press; the browser's click after it does nothing more; a click from the keyboard or MIDI taps.
  const n=read('taps.length');el.tap.onclick({isTrusted:true,detail:1});assert.equal(read('taps.length'),n);
  el.tap.onclick({isTrusted:true,detail:0});assert.equal(read('taps.length'),1,'a tap long after the last begins a run');
  el.bpm.value='90';el.bpm.onchange();assert(Math.abs(read('beatPosition()')-read('beatPosition()'))<.01);
  const c0=read('beatPosition()');el.bpm.value='125.63';el.bpm.onchange();assert.equal(read('bpmNow()'),125.63,'a typed BPM to a hundredth');
  assert.equal(el.bpm.value,'125.6');assert(Math.abs(read('beatPosition()')-c0)<.01,'a new BPM carries the count on');
  // A track that loops: the count keeps rising.
  read('sound={currentTime:7.9,duration:8,pause(){},play(){return Promise.resolve()}};loopsOf=null');
  const l0=read('beatPosition()');read('sound.currentTime=.1');const l1=read('beatPosition()');
  assert(l1>l0,'the loop keeps counting: '+l0+' to '+l1);read('sound=null');
  // COLOUR on during a take, then off: the lane goes back to the knob.
  el.motionRec.click();for(let i=0;i<60;i++)frame(t+=33);
  el.colour.click();for(let i=0;i<150;i++)frame(t+=33);
  el.colour.click();assert.equal(read('model.current().colourMix'),0);
  for(let i=0;i<120;i++){frame(t+=33);assert.equal(read('moved(model.current()).colourMix'),0,'COLOUR off stays off')}
});
test('MIDI opt-in, learn, note-off filtering, channel match, unmap and disconnect',async()=>{
  let calls=0;const port={};
  const {el,ev,state,read,frame}=mock({requestMIDIAccess:async opts=>{
    assert.equal(opts.sysex,false);calls++;return {inputs:new Map([['device',port]])};
  }});
  let t=0;const tick=()=>frame(t+=33);
  await settle();assert.equal(calls,0);await el.midi.onclick();assert.equal(calls,1);
  const send=(...data)=>port.onmidimessage({data});
  el.binding.value='drive';el.learn.click();send(176,4,60);assert.match(el.note.textContent,/^MIDI: CC 4 CH 1 now plays DRIVE\./);send(176,4,127);
  tick();assert.equal(state().drive,100);send(177,4,0);tick();assert.equal(state().drive,100);
  // A stream of CC is applied once a frame, at its latest value; a slider a finger is on ignores it.
  let inputs=0;const was=el.drive.oninput;el.drive.oninput=e=>{inputs++;was(e)};
  for(let v=0;v<=40;v++)send(176,4,v);assert.equal(state().drive,100,'not before the frame');tick();
  assert.equal(inputs,1,'forty-one CC, one change');assert.equal(state().drive,31);
  ev.pointerdown({pointerId:7,target:{closest:s=>s==='input[type=range]'?el.drive:null}});send(176,4,127);tick();
  assert.equal(state().drive,31,'the finger on DRIVE has it');ev.pointerup({pointerId:7,clientX:0,clientY:0});send(176,4,127);tick();assert.equal(state().drive,100);
  el.unmap.click();send(176,4,0);tick();assert.equal(state().drive,100);
  // A CC button (127 pressed, 0 released) is learned as it is pressed, and presses as it rises through 64.
  el.binding.value='bypass';el.learn.click();send(176,41,127);assert.match(el.note.textContent,/^MIDI: CC 41 CH 1 now plays BYPASS\./);send(176,41,0);
  send(176,41,127);assert(read('model.bypass'),'pressed');send(176,41,100);assert(read('model.bypass'),'still held: no second press');
  send(176,41,0);send(176,41,127);assert(!read('model.bypass'),'pressed again');el.unmap.click();
  el.binding.value='bypass';el.learn.click();send(144,60,80);send(144,60,0);send(128,60,127);
  assert(!read('model.bypass'));send(144,60,85);assert(read('model.bypass'));
  // Learned again for another target: the note says which target lost the key.
  el.binding.value='loss';el.learn.click();send(144,60,90);assert.match(el.note.textContent,/^MIDI: NOTE 60 CH 1 now plays .+\. BYPASS is unmapped\./);
  await el.midi.onclick();assert.equal(port.onmidimessage,null);
});
test('BENT TV persists Pro signal controls, dry bypass and version 2 upgrade',async()=>{
  const {el,frame,uniform,state}=mock();await settle();frame(100);
  assert.equal(state().name,'RECEIVER');assert.equal(uniform.look,12);assert.equal(uniform.decoded,2);
  el.edit.click();el.loopGain.oninput({target:{value:93}});
  el.glass.oninput({target:{value:34}});el.storeA.click();el.green.click();
  assert.equal(el.tube.hidden,true);el.perform.click();el.recallA.click();
  assert.equal(state().loopGain,93);el.bypass.click();frame(140);assert.equal(uniform.wet,0);
  el.bypass.click();frame(180);assert.equal(uniform.glass,.34);
  const m=controller(data.presets,data.patches);m.select('FOLD');m.store('A');
  const bank=JSON.parse(m.serialize());bank.version=2;
  for(const k of ['glass','bands','react','waves','loopGain','loopDelay'])delete bank.slots.A[k];
  m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().glass,64);
});
test('scanline feedback travels downstream and resets independently on every row',()=>{
  const w=128, input=new Uint8Array(w*2*4),scan=require('./receiver').receiver(w,2);
  const m=controller(data.presets,data.patches);m.select('RECEIVER');
  const v={...m.current(),waves:0,bend:0,syncAmt:0,noiseAmt:0,loopGain:85};
  const dry=scan(input,v,0).slice();
  input.fill(255,4*52,4*55);
  const hit=scan(input,v,0).slice();
  assert.deepEqual(hit.slice(0,40*4),dry.slice(0,40*4));
  assert.deepEqual(hit.slice(w*4),dry.slice(w*4));
  assert.notDeepEqual(hit.slice(60*4,w*4),dry.slice(60*4,w*4));
  for(const change of [{loopGain:0},{loopDelay:100},{clipLevel:100},{freq:80},{resonance:2},{waves:80}]){
    assert.notDeepEqual(scan(input,{...v,...change},0),hit);
  }
  assert.deepEqual(scan(input,v,0),hit);
});
test('pass 9, touch: each finger lets go of only what it held; a finger on the pad takes over from a palm on the picture',async()=>{
  const {el,read,state,frame}=mock();await settle();
  el.vhs.click();el.play.click();frame(1);
  el.pad.onpointerdown({button:0,pointerId:1,clientX:100,clientY:0});el.hit.onpointerdown({button:0,pointerId:2});el.roll.onpointerdown({button:0,pointerId:3});
  assert.equal(state().chroma,100);assert(read('hit'));assert(read('fault.roll'));
  el.pad.onpointerup({pointerId:1});
  assert.equal(read('pointer'),null);assert.equal(read('model.xy.join()'),'0,0','the bend goes back');
  assert(read('hit'),'HOLD FX stays held by its own finger');assert(read('fault.roll'),'ROLL stays held by its own finger');
  el.hit.onpointerdown({button:0,pointerId:4});el.hit.onpointerup({pointerId:2});assert(read('hit'),'one of two fingers on HOLD FX lifted');
  el.hit.onpointerup({pointerId:4});assert(!read('hit'));
  el.roll.onpointerdown({button:0,pointerId:5});el.roll.onlostpointercapture({pointerId:3});assert(read('fault.roll'));
  el.roll.onpointerup({pointerId:5});assert(!read('fault.roll'));
  el.screen.onpointerdown({button:0,pointerId:6,clientX:30,clientY:20});assert.equal(read('pointer'),6,'a palm on the picture');
  el.pad.onpointerdown({button:0,pointerId:7,clientX:100,clientY:0});assert.equal(read('pointer'),7,'the pad takes over');assert.equal(state().chroma,100);
  el.screen.onpointerup({pointerId:6});assert.equal(read('pointer'),7,'the palm lifting changes nothing');
  el.screen.onpointerdown({button:0,pointerId:8,clientX:30,clientY:20});assert.equal(read('pointer'),7,'the picture does not take the pad\'s place');
  el.pad.onpointerup({pointerId:7});assert.equal(read('pointer'),null);
  el.hit.onpointerdown({button:0,pointerId:9});el.reset.click();assert(!read('hit'),'RESET lets go of everything');el.hit.onpointerup({pointerId:9});assert(!read('hit'));
});
test('pass 9, a set on an iPad: the screen stays on; a track the system stops keeps the beat; a refused track or clip waits for the next tap while the set plays on',async()=>{
  const {el,ev,read,frame,videos}=mock();await settle();
  read('locks=[];window.navigator={wakeLock:{request:k=>{const l={kind:k,released:false,release(){this.released=true;return Promise.resolve()}};locks.push(l);return Promise.resolve(l)}}}');
  read('plays=0;refuse=false;Audio=class{constructor(){this.currentTime=0;this.duration=NaN}play(){plays++;return refuse?Promise.reject({name:"NotAllowedError"}):Promise.resolve()}pause(){}load(){}removeAttribute(){}}');
  el.vhs.click();el.play.click();await settle();
  assert.equal(read('locks.length'),1);assert.equal(read('locks[0].kind'),'screen');
  el.play.click();await settle();assert(read('locks[0].released'),'released on pause');el.play.click();await settle();assert.equal(read('locks.length'),2);
  let t=0;for(;t<500;t+=33)frame(t);
  // Stopped by the system: the beat runs on from the effect clock; the next tap restarts the track, on its own bar.
  el.demoBeat.click();read('sound.onplaying()');read('sound.duration=8;gridBase=0;grid={bpm:120,first:0};sound.currentTime=1');frame(t+=33);
  const c0=read('beatPosition()');read('sound.onpause()');assert.match(el.note.textContent,/stopped by the system/);
  for(let i=0;i<30;i++)frame(t+=33);const c1=read('beatPosition()');
  assert(Math.abs(c1-c0-2)<.1,'a second on, two beats on at 120: '+c0+' to '+c1);assert(read('run'));
  const p=read('plays');ev.pointerup({isTrusted:true,pointerId:1,clientX:0,clientY:0});assert.equal(read('plays'),p+1,'the next tap starts it');
  read('sound.onplaying()');frame(t+=33);assert(read('beatPosition()')>c1,'playing, the time not yet moved: the beat runs on');
  read('sound.currentTime=1.5');const c2=read('beatPosition()');
  assert(Math.abs(c2-c1)<=2+1e-9,'the least move, at most two beats either way: '+c1+' to '+c2);assert(Math.abs(c2-3-Math.round(c2-3))<1e-9&&Math.round(c2-3)%4===0,'on the track\'s own bar: '+c2);
  // Refused for want of a tap: the set plays on (no stop, no end of a take), and the next tap starts the track.
  read('refuse=true');el.removeAudio.click();el.demoBeat.click();await settle();await settle();
  assert(read('run'),'the set plays on');assert.match(el.note.textContent,/wants a tap/);
  const s0=read('beatPosition()');for(let i=0;i<15;i++)frame(t+=33);assert(read('beatPosition()')>s0+.8,'the beat runs on');
  read('refuse=false');const p2=read('plays');ev.pointerup({isTrusted:true,pointerId:2,clientX:0,clientY:0});assert.equal(read('plays'),p2+1);
  ev.pointerup({isTrusted:true,pointerId:3,clientX:0,clientY:0});assert.equal(read('plays'),p2+1,'only once');
  // A clip cut in from MIDI that the browser will not start: cut in on its first frame; the next tap starts it.
  read('const make=document.createElement;document.createElement=k=>{const o=make(k);if(k==="video"){o.calls=0;o.play=()=>{o.calls++;return Promise.reject({name:"NotAllowedError"})}}return o}');
  el.channel.click();const clip=videos.at(-1);clip.onloadeddata();await settle();await settle();
  assert.equal(read('media'),clip);assert(read('run'));assert.match(el.note.textContent,/wants a tap/);
  const n=clip.calls;ev.pointerup({isTrusted:true,pointerId:4,clientX:0,clientY:0});assert.equal(clip.calls,n+1);
  // So for a clip from the rack and a local file: each cut in on its first frame, saying so, and the next tap starts it.
  el.gridClip.textContent='LATTICE';
  for(const [open,name] of [[()=>el.gridClip.click(),'LATTICE'],[()=>el.file.onchange({target:{files:[{name:'own.mp4',type:'video/mp4'}]}}),'own.mp4']]){
    open();const v=videos.at(-1);v.onloadeddata();await settle();await settle();
    assert.equal(read('media'),v,name);assert.match(el.note.textContent,new RegExp('Loaded '+name+'\\. The browser wants a tap'));
    const k=v.calls;ev.pointerup({isTrusted:true,pointerId:5,clientX:0,clientY:0});assert.equal(v.calls,k+1,name+': the tap starts it');
  }
  // Paused while the browser refuses it: cut in, and PLAY (not a tap) starts it.
  el.spinClip.click();const sv=videos.at(-1);sv.onloadeddata();el.play.click();await settle();await settle();
  assert.equal(read('media'),sv);assert(!read('run'));assert.doesNotMatch(el.note.textContent,/wants a tap/);assert(!read('owed.has(media)'));
});
test('pass 9, beat and bar: AUTO FX turns on the count\'s bars, skipping one under a held pad; SIMPLE sliders leave it on; a loop\'s pass is whole bars',async()=>{
  const {el,frame,read}=mock();await settle();
  el.bpm.value='120';el.bpm.onchange();el.period.value='1';el.period.onchange();el.vhs.click();el.play.click();el.auto.click();
  let t=0,look=read('model.current().name');const turns=[];
  for(;t<9000;t+=33){
    if(t>=3500&&t<3533)el.pad.onpointerdown({button:0,pointerId:1,clientX:50,clientY:50});
    if(t>=4600&&t<4633)el.pad.onpointerup({pointerId:1});
    frame(t);const now=read('model.current().name');if(now!==look){turns.push(+read('beatPosition()').toFixed(2));look=now}
  }
  assert(turns.length>=2,'turns '+turns);
  for(const c of turns)assert(c%4<.1,'on the bar: '+turns);
  assert(!turns.some(c=>c>6.9&&c<9.3),'the turn under the held pad is skipped: '+turns);
  el.drive.oninput({target:{value:50}});assert(read('auto'),'DRIVE leaves AUTO FX on');
  el.loopGain.oninput({target:{value:93}});assert(!read('auto'),'a Pro parameter ends it');
  read('Audio=class{constructor(){this.currentTime=0;this.duration=NaN}play(){return Promise.resolve()}pause(){}load(){}removeAttribute(){}}');
  el.demoBeat.click();read('sound.duration=40;grid={bpm:128,first:0}');assert.equal(read('passBeats()'),88,'85.3 beats loop as 22 bars');
  read('sound.duration=60/128');assert.equal(read('passBeats()'),1,'a one-beat loop is one beat');
});
test('pass 9, MIDI clock: the count\'s bar is the clock\'s; STOP and CONTINUE; one clock from two inputs; the least move after a gap; a steady BPM',async()=>{
  const a={},b={};
  const {el,frame,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['a',a],['b',b]])})});
  await settle();await el.midi.onclick();el.follow.click();el.vhs.click();el.play.click();
  let t=0;for(;t<1300;t+=33)frame(t);
  const send=(port,at,...data)=>port.onmidimessage({data,timeStamp:at,currentTarget:port});
  let at=t,pi=0;const pulses=(n,bpm,jitter=0)=>{for(let i=0;i<n;i++){at+=60000/bpm/24;while(t+33<=at)frame(t+=33);send(a,at+(pi++%3-1)*jitter,248);send(b,at+7,248)}};
  const before=read('beatPosition()');send(a,at,250);pulses(1,120);
  assert(Math.abs(read('beatBase')-before)<=2.5&&read('beatBase')%4===0,'START: the nearest bar line, from '+before+' to '+read('beatBase'));
  pulses(24*7,120);assert.equal(+el.bpm.value,120,'the second input\'s clock is not added');assert.match(el.mapping.textContent,/CLOCK 120/);
  const look=read('model.current().name');el.auto.click();el.auto.click();
  send(a,at,252);assert.match(el.mapping.textContent,/CLOCK STOP/);
  const s0=read('beatPosition()');pulses(24*3,120);const s1=read('beatPosition()');
  assert(s1-s0>2.5,'stopped, the count runs on at the BPM: '+s0+' to '+s1);
  send(a,at,251);pulses(24,120);const n=read('beatBase');assert(n>=s1-1.25,'on CONTINUE at most a beat back, to its bar');assert.equal(n%4,0,'on the clock\'s bar: '+n);
  // A gap: the first beat after it goes to the next whole beat, then by the least move to the clock's beat in the bar.
  for(let i=0;i<70;i++)frame(t+=33);at=t;const g=read('beatPosition()');pulses(24,120);assert(read('beatBase')>=g-1.25,'after a gap: '+g+' to '+read('beatBase'));
  // A clock between two whole BPM, with jitter, does not flicker the field (shown over eight beats, once settled).
  pulses(24*8,125.5,1.5);assert(['125','126'].includes(String(el.bpm.value)),'settled: '+el.bpm.value);let changes=0,shown=el.bpm.value;for(let i=0;i<24*32;i++){pulses(1,125.5,1.5);if(el.bpm.value!==shown){changes++;shown=el.bpm.value}}
  assert.equal(changes,0,'field changes at 125.5 BPM over 32 beats, shown '+shown);assert(Math.abs(read('bpmNow()')-125.5)<.5,'the count runs at the clock\'s tempo');
});
test('pass 9: a track loaded mid-set keeps the count running until it moves; TAP under MIDI clock places its beat; a media clock running behind the sound is measured and made up',async()=>{
  const port={};
  const {el,frame,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  read('Audio=class{constructor(){this.currentTime=0;this.duration=NaN;this.paused=false}play(){return Promise.resolve()}pause(){}load(){}removeAttribute(){}}');
  el.vhs.click();el.play.click();let t=0;for(;t<1000;t+=33)frame(t);
  const c0=read('beatPosition()');el.demoBeat.click();for(let i=0;i<10;i++)frame(t+=33);
  assert(read('beatPosition()')>c0+.6,'the count runs on while the track opens: '+c0+' to '+read('beatPosition()'));
  // WebKit says playing a few frames before the time moves: the count runs on until it has.
  read('sound.currentTime=.02');read('sound.onplaying()');const cp=read('beatPosition()');for(let i=0;i<3;i++)frame(t+=33);
  assert(read('beatPosition()')>cp+.15,'playing, the time not yet moved: the count runs on');
  read('sound.currentTime=.04');const c1=read('beatPosition()');read('sound.currentTime=.54');
  assert(Math.abs(read('beatPosition()')-c1-1.05)<.01,'then on the track\'s clock');
  // A clock joined mid-track: a note says how to place it; TAP on the one places a bar at the pulse nearest the tap.
  el.removeAudio.click();await el.midi.onclick();el.follow.click();
  const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  let at=t;const pulses=n=>{for(let i=0;i<n;i++){at+=60000/120/24;while(t+33<=at)frame(t+=33);send(at,248)}};
  pulses(30);assert.match(el.note.textContent,/^Following MIDI clock\. START or a song position/);pulses(10);
  read('tapAt('+(at+2)+')');assert.match(el.note.textContent,/^Beat placed on the MIDI clock/);const placed=read('beatBase');assert.equal(placed%4,0);
  pulses(24);assert.equal(read('beatBase'),placed+1,'the next clock beat, a beat on: the pulse tapped began it');
  el.follow.click();
  // The lag: the graph's latest samples matched against the decoded track, a few times; the count reads on by it.
  read('queue=[];setTimeout=f=>{queue.push(f);return 1}');
  el.demoBeat.click();read('sound.currentTime=4;sound.paused=false');
  read(`(()=>{const d=new Float32Array(22050*8);let s=3,y=0;for(let i=0;i<d.length;i++){y=.95*y+.05*((s=(s*16807)%2147483647)/2147483647-.5);d[i]=y*Math.exp(-(i%11025)/2000)}
    globalThis.pcmTest=d;pcm={of:sound,data:d,rate:22050};
    ac.sampleRate=44100;link.connect=()=>{};link.disconnect=()=>{};
    ac.createAnalyser=()=>({connect(){},disconnect(){},getFloatTimeDomainData(x){
      const end=(sound.currentTime+.1)*22050;for(let j=0;j<x.length;j++){const u=end-(x.length-j)/2,i=Math.floor(u);x[j]=d[i]+(u-i)*(d[i+1]-d[i])}}});})()`);
  const p0=read('position()');read('sound.onplaying()');
  for(let i=0;i<8&&read('lag.of!==sound');i++){read('sound.currentTime+=.23');read('queue.splice(0).forEach(f=>f())')}
  assert(read('lag.of===sound'),'measured');assert(Math.abs(read('lag.s')-.1)<.001,'100 ms behind: '+read('lag.s'));
  assert(Math.abs(read('position()-sound.currentTime-lag.s'))<1e-9&&read('lag.s')>.099,'the count reads the track 100 ms on: '+read('position()-sound.currentTime'));assert.equal(read('pcm'),null,'the copy is let go');
  assert(p0<read('position()'));
  // With a grid, the count reads the track at the same measured time (the BASS of WebKit's sound on the beat).
  const withLag=read('grid={bpm:126,first:0};gridBase=0;gridHeld=-Infinity;beatPosition()');
  const without=read('(()=>{const l=lag;lag={of:null,s:0};gridHeld=-Infinity;const v=beatPosition();lag=l;gridHeld=-Infinity;return v})()');
  assert(Math.abs(withLag-without-read('lag.s')*126/60)<1e-6,'the grid count is on the measured time: '+(withLag-without));
});
test('pass 10, signal: each fault the same up to 70, then on to its physical extreme at 100, past what the set can follow',()=>{
  const torn=p=>{const clean=tv(edgeImage);clean.run(3);const home=edgeAt(clean.px,120);const {run,px}=tv(edgeImage);run(3,p);let n=0,locked=0;
    for(let f=0;f<10;f++){locked+=run(1,p).lockedLines;for(let y=0;y<240;y+=4)if(Math.abs(edgeAt(px,y)-home)>8)n++}return {torn:n/600,locked:locked/2620}};
  // The tape: at 70 the flywheel holds most lines; at 100 they move up to a quarter of a line and the set loses them.
  const t70=torn({timebase:70,wow:70,jitter:70}),t100=torn({timebase:100,wow:100,jitter:100});
  assert(t70.locked>.8&&t100.locked<.4,'TIMEBASE, WOW, JITTER: locked '+t70.locked.toFixed(2)+' at 70, '+t100.locked.toFixed(2)+' at 100');
  // H HOLD past what the flywheel can pull in: slanted bars with sync present.
  assert(torn({hhold:70}).locked>.95&&torn({hhold:100}).locked<.05,'H HOLD 100 loses the lines');
  // V HOLD 100: the vertical oscillator's window misses sync, so the picture rolls with sync present.
  {const {run,brightRow}=tv();run(3,{vhold:100});const rows=[];for(let i=0;i<6;i++){run(1,{vhold:100});rows.push(brightRow())}
   assert(new Set(rows).size>3,'V HOLD 100 rolls: '+rows);const s=tv();s.run(3,{vhold:70});const r0=s.brightRow();s.run(3,{vhold:70});assert.equal(s.brightRow(),r0,'V HOLD 70 holds')}
  // BEND: four times as much at 100.
  const bend=b=>{const clean=tv(edgeImage);clean.run(3);const home=edgeAt(clean.px,120);const {run,px}=tv(edgeImage);run(2,{afc:0});let s=0,n=0;
    for(let f=0;f<6;f++){run(1,{afc:0,bend:b});for(let y=0;y<240;y++){s+=(edgeAt(px,y)-home)**2;n++}}return Math.sqrt(s/n)};
  assert(bend(100)>1.6*bend(70),'BEND 100 '+bend(100).toFixed(0)+' against 70 '+bend(70).toFixed(0));
  // The frame synchroniser's read address slips rows past 70: bands come up from elsewhere in the picture.
  const rows=picture((x,y)=>x<(y*3)%700+20?[0,0,0]:[220,220,220]);
  const moved=a=>{const clean=tv(rows);clean.run(3);const {run,px}=tv(rows);let n=0;for(let f=0;f<10;f++){run(1,{framesync:a});
    for(let y=8;y<232;y+=8)if(Math.abs(edgeAt(px,y)-edgeAt(clean.px,y))>2)n++}return n};
  const fs=a=>{const {run}=tv(edgeImage);let l=0;for(let f=0;f<10;f++)l+=run(1,{framesync:a}).lockedLines;return l/2620};
  assert(fs(100)>.995,'it regenerates sync, so the set stays locked through it: '+fs(100));
  assert(moved(100)>moved(70),'more of the picture is wrong at 100: '+moved(100)+' against '+moved(70));
  // Interference and tracking at 100 tear and fill more of the picture than at 70; nothing becomes NaN.
  const inter=a=>torn({interference:a,afc:70}).torn;assert(inter(100)>inter(70),'interference');
  const noise=a=>{const {run,px}=tv(edgeImage);run(4,{tracking:a});let n=0;for(let y=0;y<240;y++)for(let x=0;x<300;x+=10)if(px(x,y)[0]>60)n++;return n};
  assert(noise(100)>1.5*noise(70),'TRACKING 100 covers more: '+noise(100)+' against '+noise(70));
  // WEAK SYNC clips the whites past 70; GHOST lands further off and stronger; every value stays a number.
  const white=a=>{const {run,px}=tv(edgeImage);run(4,{weakSync:a,afc:100});let m=0;for(let y=0;y<240;y++)for(let x=400;x<700;x+=10)m=Math.max(m,px(x,y)[0]);return m};
  assert(white(100)<white(60),'whites clipped at 100: '+white(100)+' against '+white(60));
  const {signalChain}=require('./signal.js');const ch=signalChain();let out;
  const all={timebase:100,wow:100,jitter:100,crease:100,tracking:100,interference:100,weakSync:100,ghost:100,snow:100,hum:100,bend:100,hhold:100,vhold:100,framesync:100,afc:30,swing:0,colourMix:0};
  for(let f=0;f<30;f++)out=ch.process(barsLine,all,f/30,{...steady,track:f%7===0});
  // (The picture is bytes, where a NaN would be 0: the chain's own state shows one, and a NaN line would be black.)
  for(const [k,v] of Object.entries(ch.report))if(typeof v==='number')assert(Number.isFinite(v),'all at 100: '+k+' '+v);
  let lit=0;for(let y=0;y<240;y++){let s=0;for(let x=0;x<736;x++)s+=out[4*(y*736+x)]+out[4*(y*736+x)+1]+out[4*(y*736+x)+2];if(s>0)lit++}
  assert(lit>200,'all at 100: still a picture, '+lit+' lines lit');
});
test('pass 10: RECALL and a loaded preset let go of a motion loop; a latching pad presses on every edge; a slider scrolled past is put back; the count locks to the nearest bar',async()=>{
  const port={};
  const {el,ev,frame,read,state}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.bpm.value='120';el.bpm.onchange();el.vhs.click();el.play.click();let t=0;for(;t<400;t+=33)frame(t);
  // A motion loop playing DRIVE: RECALL brings the scene's DRIVE back.
  el.drive.value='20';el.drive.oninput({target:el.drive});el.storeA.click();
  read('motion.arm(beatPosition(),1,model.current())');for(let i=0;i<10;i++){read('model.adjust("drive",'+(30+5*i)+')');read('motion.step(beatPosition(),model.current(),null)');frame(t+=33)}
  for(let i=0;i<40;i++)frame(t+=33);assert.equal(read('motion.state'),'playing');assert(read('motion.lanes').includes('drive'));
  el.recallA.click();assert(!read('motion.lanes').includes('drive'),'RECALL lets go of the knob');frame(t+=33);assert.equal(state().drive,20);
  // RECALL while a loop is being recorded: the loop is dropped, not left to play over the recalled knobs.
  read('motion.arm(beatPosition(),1,model.current())');read('model.adjust("drive",60)');read('motion.step(beatPosition(),model.current(),null)');
  el.recallA.click();assert.equal(read('motion.state'),'idle');for(let i=0;i<60;i++)frame(t+=33);assert.equal(state().drive,20,'the recalled knob stays');
  // A latching pad: its release comes at the next press, more than 0.7 s on. Every edge then presses.
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='bypass';el.learn.click();send(1000,144,36,127);assert(!read('model.bypass'),'learned, not pressed');
  send(2000,128,36,0);assert(!read('model.bypass'),'the release after 0.7 s: a latching pad, its light now off as the button is');assert.match(el.note.textContent,/latching pad/);
  send(3000,144,36,127);assert(read('model.bypass'),'each press after: on');send(4000,128,36,0);assert(!read('model.bypass'),'off');send(5000,144,36,127);
  assert(read('model.bypass'));assert(read('latched.has("NOTE 36 CH 1")'),'kept with the mapping');send(5600,128,36,0);
  // A momentary pad held through LEARN reads as latching; its first quick hit shows it is not, and it is momentary after.
  el.binding.value='paint';el.learn.click();send(5700,144,38,127);send(6500,128,38,0);assert(read('latched.has("NOTE 38 CH 1")'));
  const p0=state().paint>0;send(6900,144,38,127);assert.notEqual(state().paint>0,p0,'its press plays');send(7000,128,38,0);
  assert.notEqual(state().paint>0,p0,'its release 100 ms on does not');assert(!read('latched.has("NOTE 38 CH 1")'));assert.match(el.note.textContent,/momentary pad/);
  // A learn on a button not yet usable (RECALL B, nothing stored): the release still settles the pad as momentary.
  el.binding.value='recallB';el.learn.click();send(7100,144,39,127);send(7200,128,39,0);assert(!read('learnedAt.has("NOTE 39 CH 1")'));
  send(9000,144,39,127);send(9900,128,39,0);assert(!read('latched.has("NOTE 39 CH 1")'),'a later long press is still momentary');
  // A momentary pad lets go at once and plays only on its press.
  el.binding.value='strobe';el.learn.click();send(10000,144,37,127);send(10100,128,37,0);
  const s0=read('strobe.on');send(11000,144,37,127);assert.notEqual(read('strobe.on'),s0,'pressed');send(11400,128,37,0);assert.notEqual(read('strobe.on'),s0,'its release presses nothing');
  // A finger landing on a slider's track, then scrolling the page: the slider goes back; the knob never moved.
  const drive=state().drive,range={closest:s=>s==='input[type=range]'?el.drive:null};
  el.drive.getBoundingClientRect=()=>({left:0,top:0,width:300,height:20,bottom:20});el.drive.min='0';el.drive.max='100';
  ev.pointerdown({pointerId:9,pointerType:'touch',clientX:250,clientY:10,target:range});
  el.drive.value='83';ev.input({target:el.drive,stopImmediatePropagation(){this.stopped=true}});
  ev.pointermove({pointerId:9,clientX:251,clientY:50});ev.pointercancel({pointerId:9});
  assert.equal(String(el.drive.value),String(drive),'put back');assert.equal(state().drive,drive,'nothing changed');
  // Moving along it: the value the finger put there goes in, though the knob rewrote the slider meanwhile.
  ev.pointerdown({pointerId:10,pointerType:'touch',clientX:210,clientY:10,target:range});el.drive.value='70';ev.input({target:el.drive,stopImmediatePropagation(){}});
  read('refresh()');assert.equal(String(el.drive.value),String(drive),'rewritten from the knob');
  ev.pointermove({pointerId:10,clientX:240,clientY:12});assert.equal(state().drive,70,'slid');ev.pointerup({pointerId:10,clientX:240,clientY:12});
  // Scrolled past while the knob moved (MIDI, AUTO FX): put back as the knob is now.
  ev.pointerdown({pointerId:11,pointerType:'touch',clientX:30,clientY:10,target:range});el.drive.value='10';ev.input({target:el.drive,stopImmediatePropagation(){}});
  read('model.adjust("drive",44)');ev.pointercancel({pointerId:11});assert.equal(String(el.drive.value),'44');
  // A finger on the thumb is not held: it drags as it always has.
  ev.pointerdown({pointerId:12,pointerType:'touch',clientX:133,clientY:10,target:range});assert(!read('slideFrom.size'),'on the thumb');ev.pointerup({pointerId:12,clientX:133,clientY:10});
  // The first TAP of a run: the nearest bar line, back or on.
  read('taps.length=0;dropGrid()');const b=read('beatPosition()');read('tapAt(performance.now())');const placed=read('beatBase');
  assert.equal(placed%4,0);assert(Math.abs(placed-b)<=2+.1,'TAP: '+b+' to '+placed);
  // A grid landing and the return from a stall: the nearest of the track's bar lines (the stall: the iPad test above).
  const perf=require('fs').readFileSync(__dirname+'/performance.js','utf8');
  assert(/gridBase=4\*Math\.round\(\(was-loops\*passBeats\(\)/.test(perf)&&/gridBase\+=4\*Math\.round\(\(v-raw\)\/4\)/.test(perf),'grid: nearest bar');
  // STROBE at 100%: the gate's field of recovery, in the camera's shader too.
  const cam=require('fs').readFileSync(__dirname+'/camera.frag','utf8');
  assert(/on=min\(duty,1\.-min\(\.5,beatRate\*hits\/rate\)\)/.test(cam),'full duty: a field of picture each hit');
  assert(/for\(int k=0;k<40;k\+\+\)\{float age=first\+float\(k\)\*sweepPeriod\/rate;if\(k>0&&\(age>span\|\|float\(k\)>=8\.\/sweepPeriod\)\)break;e\+=beam\(beat-age\*beatRate\);n\+=1\.;\}/.test(cam),'camera off: every pass in the frame, both fields');
});
test('pass 11, signal: V BEND bends the vertical deflection; V HOLD rolls both ways; TAPE NOISE; the beam\'s sweep for the camera',()=>{
  const {signalChain}=require('./signal.js');
  // V HOLD: slow without sync the picture rolls up; below the lock range it rolls down with sync present; -10 holds.
  const roll=(p,g)=>{const {run,brightRow}=tv();run(3,p,g);let last=brightRow(),d=0;for(let i=0;i<6;i++){run(1,p,g);const r=brightRow();d+=((r-last+360)%240)-120;last=r}return d/6};
  assert(roll({vhold:40},{roll:true})<-2,'slow, without sync: up '+roll({vhold:40},{roll:true}));
  assert(roll({vhold:-30})>2,'fast: down, sync present '+roll({vhold:-30}));
  {const {run,brightRow}=tv();run(3,{vhold:-10});const r0=brightRow();run(4,{vhold:-10});assert.equal(brightRow(),r0,'V HOLD -10 holds')}
  // V HOLD -100: three retraces a field, the pictures piled in a band across the middle, dark above and below.
  {const grey=picture(()=>[128,128,128]),{run,px}=tv(grey);const r=run(6,{vhold:-100});assert.equal(r.retraces,3);
   const row=y=>{let s=0;for(let x=100;x<600;x+=5)s+=px(x,y)[1];return s};let top=0,mid=0;for(let y=0;y<40;y++)top+=row(y);for(let y=100;y<140;y++)mid+=row(y);
   assert(top===0&&mid>0,'a band in the middle: '+top+' above, '+mid+' in it')}
  // V BEND: off is the chain as it was; up to 70 the lines spread and bunch with no gaps; at 100 they fold and gaps open.
  const gaps=b=>{const grey=picture(()=>[128,128,128]),{run,px}=tv(grey);run(6,{vbend:b});const row=y=>{let s=0;for(let x=100;x<600;x+=5)s+=px(x,y)[1];return s};
    let n=0;const mid=row(120)||1;for(let y=20;y<220;y++)if(row(y)<.25*mid+1)n++;return n};
  assert.equal(gaps(70),0,'70: no gaps');assert(gaps(100)>10,'100: gaps where lines fold away: '+gaps(100));
  {const a=signalChain(),b=signalChain();let x,y;for(let f=0;f<5;f++){x=a.process(barsLine,{...quiet},f/30,steady).slice();y=b.process(barsLine,{...quiet,vbend:0,tapeNoise:0},f/30,steady)}
   assert.deepEqual(Array.from(x),Array.from(y),'V BEND and TAPE NOISE at 0: the chain as it was')}
  // The sweep the camera and STROBE are timed by: locked, a locked set's; without sync, its own period; at V HOLD -100, a third.
  const sweep=p=>{const c=signalChain();for(let f=0;f<8;f++)c.process(barsLine,{...quiet,...p},f/30,steady);return [...c.sweep]};
  {const s=sweep({});assert.equal(s[0],1);assert.equal(s[1],0);assert.equal(s[2],0)}
  assert(Math.abs(sweep({weakSync:100})[0]-281/262)<.01,'free running at V HOLD 30: 281 lines');
  assert(Math.abs(sweep({vhold:-100})[0]-89/262)<.01,'V HOLD -100: 89 lines');
  {const s=sweep({vbend:100});assert.equal(s[2],1);assert(Math.max(...s.slice(3).map(Math.abs))>20,'V BEND 100 delays rows by tens of lines')}
  // TAPE NOISE: grain and streaks grow to 70, then four times by 100 (with clicks); each value stays a number.
  const sd=n=>{const grey=picture(()=>[128,128,128]),{run,px}=tv(grey);run(4,{tapeNoise:n});let s=0,s2=0,k=0;
    for(let y=40;y<200;y++)for(let x=60;x<600;x+=3){const l=px(x,y)[1];s+=l;s2+=l*l;k++}return Math.sqrt(s2/k-(s/k)**2)};
  const n0=sd(0),n70=sd(70),n100=sd(100);assert(n70>2*n0&&n100>3*n70,'tape noise: '+[n0,n70,n100].map(v=>v.toFixed(1)));
  const ch=signalChain();let out;
  const all={timebase:100,wow:100,jitter:100,crease:100,tracking:100,interference:100,weakSync:100,ghost:100,snow:100,hum:100,bend:100,vbend:100,tapeNoise:100,
    hhold:100,vhold:-100,framesync:100,afc:30,swing:0,colourMix:0};
  for(let f=0;f<30;f++)out=ch.process(barsLine,all,f/30,{...steady,track:f%7===0});
  for(const [k,v] of Object.entries(ch.report))if(typeof v==='number')assert(Number.isFinite(v),'all at their extremes: '+k+' '+v);
  for(const v of ch.sweep)assert(Number.isFinite(v),'the sweep stays a number');
  let lit=0;for(let y=0;y<240;y++){let s=0;for(let x=0;x<736;x++)s+=out[4*(y*736+x)+1];if(s>0)lit++}
  assert(lit>20,'all at their extremes: still a picture, '+lit+' lines lit');
});
test('pass 11: V HOLD learns as a CC across -100 to 100; new controls load as 0 from older banks; the face is kept across looks and drawn',async()=>{
  const port={};
  const {el,frame,state,uniform,gl,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<200;t+=33)frame(t);       // TUNNEL brings no faults
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='vhold';el.learn.click();send(1000,176,20,64);send(1100,176,20,0);frame(t+=33);assert.equal(state().vhold,-100,'CC 0 is -100');
  send(1200,176,20,127);frame(t+=33);assert.equal(state().vhold,100,'CC 127 is 100');
  el.binding.value='halation';el.learn.click();send(1300,176,21,64);send(1400,176,21,127);frame(t+=33);assert.equal(state().halation,100,'HALATION learns as a CC');
  // V HOLD below the lock range runs the chain by itself, as a fault does.
  for(const k of ['vhold','halation']){el[k].value=String(k==='vhold'?30:0);el[k].oninput({target:el[k]})}
  for(let i=0;i<70;i++)frame(t+=33);assert.equal(uniform.signal,0,'V HOLD 30 with no fault set: the clean source');
  el.vhold.value='-40';el.vhold.oninput({target:el.vhold});for(let i=0;i<4;i++)frame(t+=33);assert.equal(uniform.signal,1,'V HOLD -40 runs the chain');
  el.vhold.value='30';el.vhold.oninput({target:el.vhold});
  // HALATION and CONVERGE: one more pass (the face's light blurred), the glass told; kept across looks; off is none.
  for(let i=0;i<3;i++)frame(t+=33);let n=gl.count;frame(t+=33);const plain=gl.count-n;
  assert.equal(uniform.face,0);
  el.halation.value='70';el.halation.oninput({target:el.halation});el.converge.value='50';el.converge.oninput({target:el.converge});
  n=gl.count;frame(t+=33);assert.equal(gl.count-n,plain+2,'the halo: the face\'s light averaged, then spread');
  assert.equal(uniform.face,1);assert(Math.abs(uniform.halation[0]-.07)<1e-9&&Math.abs(uniform.halation[2]-.07)<1e-9,'halation '+uniform.halation);
  assert(Math.abs(uniform.converge[0]-.0015)<1e-9,'converge '+uniform.converge);
  el.tape.click();frame(t+=33);assert.equal(state().halation,70,'kept across looks');assert.equal(state().converge,50);
  el.camera.click();for(let i=0;i<3;i++)frame(t+=33);assert.equal(uniform.face,0,'filmed, the camera sees the face, not the glass');
  el.camera.click();
  // Banks are version 13; a version 10 bank loads V BEND, TAPE NOISE, HALATION and CONVERGE at 0, and V HOLD as it was.
  el.vhold.value='-60';el.vhold.oninput({target:el.vhold});el.vbend.value='40';el.vbend.oninput({target:el.vbend});el.storeA.click();
  const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);
  assert.equal(bank.slots.A.vhold,-60);assert.equal(bank.slots.A.vbend,40);
  bank.version=10;for(const k of ['vbend','tapeNoise','halation','converge'])delete bank.slots.A[k];m.restore(JSON.stringify(bank));m.recall('A');
  for(const k of ['vbend','tapeNoise','halation','converge'])assert.equal(m.current()[k],0,k);assert.equal(m.current().vhold,-60);
});
test('pass 13: the tape\'s FM path: emphasis and limiter, the head\'s band and noise, the colour comb; TAPE NOISE comes out of it; TAPE SPEED and DEVIATION',async()=>{
  const {signalChain}=require('./signal.js');
  // Off is the chain as it was.
  {const a=signalChain(),b=signalChain();let x,y;for(let f=0;f<5;f++){x=a.process(barsLine,{...quiet,timebase:20},f/30,steady).slice();y=b.process(barsLine,{...quiet,timebase:20,tapeSpeed:0,deviation:0,tapeNoise:0},f/30,steady)}
   assert.deepEqual(Array.from(x),Array.from(y),'TAPE SPEED, DEVIATION and TAPE NOISE at 0: the chain as it was')}
  const grey=picture(()=>[128,128,128]);
  const sd=(p,img=grey)=>{const {run,px}=tv(img);run(4,p);let s=0,s2=0,k=0;
    for(let y=40;y<200;y++)for(let x=60;x<600;x+=3){const l=px(x,y)[1];s+=l;s2+=l*l;k++}return Math.sqrt(s2/k-(s/k)**2)};
  // TAPE NOISE through the FM path: about 2% of white at 70 (as before), the FM threshold past it.
  const n70=sd({tapeNoise:70}),n100=sd({tapeNoise:100});
  assert(n70>4.5&&n70<9,'TAPE NOISE 70: '+n70.toFixed(2));assert(n100>5*n70,'TAPE NOISE 100: '+n100.toFixed(1));
  // Speeds: each track narrower and fainter.
  const sp=sd({tapeSpeed:1}),ep=sd({tapeSpeed:70});assert(sp<4&&ep>1.5*sp,'SP '+sp.toFixed(2)+', EP '+ep.toFixed(2));
  // Played back clean at SP the picture is the one recorded, a little softer; the colour comb halves its vertical detail.
  const stripes=picture((x,y)=>y&1?[200,40,40]:[40,40,200]);
  {const {run,px}=tv(stripes);run(4,{timebase:1});const a=px(300,100),b=px(300,101);
   const {run:run2,px:px2}=tv(stripes);run2(4,{tapeSpeed:1});const c=px2(300,100),d=px2(300,101);
   assert(Math.abs(a[0]-b[0])>80&&Math.abs(c[0]-d[0])<.5*Math.abs(a[0]-b[0]),'combed: '+[a[0],b[0],c[0],d[0]])}
  // DEVIATION: past the limiter the white box trails dark; at 100 its white sparks (the FM threshold); 90 holds.
  const box=picture((x,y)=>Math.abs(x-300)<40&&Math.abs(y-120)<30?[255,255,255]:[20,20,20]);
  const trail=p=>{const {run,px}=tv(box);run(4,p);let s=0;for(let y=100;y<140;y++)s+=px(352,y)[1];return s/40};
  assert(trail({deviation:70})<trail({tapeSpeed:1})-3,'a dark streak after the white at 70: '+trail({deviation:70}).toFixed(1)+' vs '+trail({tapeSpeed:1}).toFixed(1));
  const sparks=p=>{const {run,px}=tv(box);run(4,p);let n=0;for(let y=100;y<140;y++)for(let x=272;x<325;x++){const g=px(x,y)[1];if(g<150)n++}return n};
  assert.equal(sparks({deviation:90}),0,'90: whites hold');assert(sparks({deviation:100})>100,'100: whites spark '+sparks({deviation:100}));
  // Every extreme stays a number.
  const ch=signalChain();let out;
  for(let f=0;f<20;f++)out=ch.process(barsLine,{...quiet,tapeNoise:100,tapeSpeed:100,deviation:100,timebase:100,tracking:100},f/30,steady);
  // (The screen is clamped bytes, so a number lost inside the chain shows in its sweep and report, or as a dead screen.)
  for(const v of ch.sweep)if(!Number.isFinite(v))assert.fail('a sweep of '+v);
  for(const [k,v] of Object.entries(ch.report))if(typeof v==='number'&&!Number.isFinite(v))assert.fail(k+' '+v);
  let lo=255,hi=0;for(let i=0;i<out.length;i+=4){lo=Math.min(lo,out[i+1]);hi=Math.max(hi,out[i+1])}
  assert(hi-lo>60,'the picture is still there: '+lo+'..'+hi);
  // The top line's colour is combed as every other line's.
  {const red=picture(()=>[200,40,40]);const {run,px}=tv(red);run(4,{tapeSpeed:70});const a=px(300,0),b=px(300,1),c=px(300,2);
   assert(Math.abs(a[0]-c[0])<12&&Math.abs(a[0]-b[0])<12,'the first line as the others: '+[a,b,c])}
  // MIDI learns TAPE SPEED; a version 11 bank loads TAPE SPEED and DEVIATION at 0.
  const port={};
  const {el,frame,state,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<200;t+=33)frame(t);
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='tapeSpeed';el.learn.click();send(1000,176,22,64);send(1100,176,22,127);frame(t+=33);assert.equal(state().tapeSpeed,100,'TAPE SPEED learns as a CC');
  el.deviation.value='40';el.deviation.oninput({target:el.deviation});el.storeA.click();
  const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.deviation,40);
  bank.version=11;for(const k of ['tapeSpeed','deviation'])delete bank.slots.A[k];m.restore(JSON.stringify(bank));m.recall('A');
  for(const k of ['tapeSpeed','deviation'])assert.equal(m.current()[k],0,k);
});
test('pass 14: PURITY and MAGNET land the beams on their neighbours\' stripes; the mask keeps the magnet\'s field until DEGAUSS',async()=>{
  // The landing model, as glass.frag and camera.frag have it.
  for(const f of ['glass.frag','camera.frag']){
    const src=require('fs').readFileSync(__dirname+'/'+f,'utf8');
    assert(src.includes('const vec3 eff=vec3(.62,1.,.78);const float S=.45,P=.325;')&&src.includes('return eff*(a0*a+a1*b);'),f+': the landing model');
    assert(src.includes('bool mag=')&&/purity\.x\+purity\.y\+magnetLand\.x\+magnetLand\.y\+degauss\.x>0\./.test(src),f+': off is none');
  }
  const eff=[.62,1,.78],S=.45,P=.325;
  const land=(c,err)=>{const i=c.map((v,k)=>v/eff[k]);let n=Math.floor(err);const u=err-n;n=((n%3)+3)%3;
    const a0=Math.max(0,Math.min(u+S,P)-Math.max(u-S,-P))/(2*P),a1=Math.max(0,Math.min(u+S,1+P)-Math.max(u-S,1-P))/(2*P);
    const sh=m=>[0,1,2].map(k=>i[((k-m)%3+3)%3]);const a=sh(n),b=sh((n+1)%3);return eff.map((e,k)=>e*(a0*a[k]+a1*b[k]))};
  const near=(a,b,e=1e-9)=>a.every((v,k)=>Math.abs(v-b[k])<e);
  assert(near(land([.8,.5,.2],0),[.8,.5,.2]),'in place: as asked');
  assert(near(land([.8,.5,.2],.12),[.8,.5,.2]),'within the black matrix\'s margin: as asked');
  assert(land([1,1,1],.18)[1]<.95,'past it, light is lost to the black');
  const red=land([1,0,0],1);assert(red[0]===0&&red[1]>1.5&&red[2]===0,'a stripe over, red\'s beam lights green: '+red);
  const white=land([1,1,1],1);assert(white[1]>white[0]&&white[1]>white[2],'white, a stripe over: green (red\'s gun runs the hardest)');
  assert(near(land([.3,.6,.9],3),[.3,.6,.9]),'a triad over: as asked');
  assert(near(land([.3,.6,.9],-1),land([.3,.6,.9],2)),'either way round');
  // The app: off is no face; PURITY and MAGNET as landing errors and bends; the mask keeps 30%; DEGAUSS takes it.
  const port={};
  const {el,frame,state,uniform,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.monitor.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  assert.equal(uniform.face,0);assert.deepEqual(uniform.purity,[0,0]);assert.deepEqual(uniform.magnetLand,[0,0]);assert.deepEqual(uniform.degauss,[0,0,0]);
  const set=(k,v)=>{el[k].value=String(v);el[k].oninput({target:el[k]})};
  set('purity',70);frame(t+=33);assert.equal(uniform.face,1);
  assert(Math.abs(uniform.purity[0]-.175)<1e-9&&Math.abs(uniform.purity[1]-.35)<1e-9,'purity '+uniform.purity);
  set('purity',100);frame(t+=33);assert(Math.abs(uniform.purity[1]-2)<1e-9,'past 70, four times: '+uniform.purity);
  set('purity',0);set('magnet',70);frame(t+=33);
  assert(Math.abs(uniform.magnetLand[0]-2.38)<1e-9&&Math.abs(uniform.magnet[3]-.0084)<1e-9&&Math.abs(uniform.magnet[2]-.15)<1e-9,'magnet 70 '+uniform.magnet+' '+uniform.magnetLand);
  const x0=uniform.magnet[0];for(let i=0;i<10;i++)frame(t+=33);assert.notEqual(uniform.magnet[0],x0,'a hand holds it');
  set('magnet',100);frame(t+=33);assert(Math.abs(uniform.magnetLand[0]-10.2)<1e-9&&Math.abs(uniform.magnet[3]-.048)<1e-9,'magnet 100 '+uniform.magnetLand);
  set('magnet',0);frame(t+=33);
  assert.equal(uniform.face,1,'the mask keeps it');assert.equal(uniform.magnetLand[0],0);assert(Math.abs(uniform.magnetLand[1]-3.06)<1e-9,'kept '+uniform.magnetLand);
  assert.deepEqual(uniform.magnet.slice(0,2),[.7,.4],'where it rested');
  assert(Math.abs(uniform.keptAt[2]-.09)<1e-9,'at the height of the field that gave it: '+uniform.keptAt);
  el.tunnel.click();frame(t+=33);assert(Math.abs(uniform.magnetLand[1]-3.06)<1e-9,'the same set in another look');
  el.degauss.click();frame(t+=33);
  assert(uniform.degauss[0]>5&&uniform.degauss[0]<=6&&uniform.magnetLand[1]<3.06&&uniform.magnetLand[1]>2.5,'degaussing '+uniform.degauss+' '+uniform.magnetLand);
  for(let i=0;i<20;i++)frame(t+=33);assert(uniform.degauss[0]<1.5&&uniform.degauss[0]>0,'dying away '+uniform.degauss);
  for(let i=0;i<70;i++)frame(t+=33);assert.equal(uniform.face,0,'gone');
  // In BYPASS the set's face is not shown, so the magnet acts on nothing.
  el.bypass.click();set('magnet',80);frame(t+=33);set('magnet',0);frame(t+=33);el.bypass.click();frame(t+=33);assert.equal(uniform.face,0,'bypassed, nothing kept');assert.deepEqual(uniform.magnetLand,[0,0]);
  // RESET takes what the mask keeps at once.
  set('magnet',60);frame(t+=33);set('magnet',0);frame(t+=33);assert(uniform.magnetLand[1]>0);
  el.reset.click();frame(t+=33);assert.equal(uniform.face,0,'RESET');
  // MAGNET learns as a CC and DEGAUSS as a note; a version 12 bank loads PURITY and MAGNET at 0.
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='magnet';el.learn.click();send(1000,176,30,64);send(1100,176,30,127);frame(t+=33);assert.equal(state().magnet,100,'MAGNET learns as a CC');
  el.binding.value='degauss';el.learn.click();send(1200,144,40,100);send(1250,128,40,0);send(1300,144,40,100);frame(t+=33);
  assert(uniform.degauss[0]>0,'DEGAUSS from a pad');
  set('purity',40);el.storeA.click();
  const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.purity,40);assert.equal(bank.slots.A.magnet,100);
  bank.version=12;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().purity,0);assert.equal(m.current().magnet,0);
});
test('pass 15: H AUDIO and V AUDIO put the track\'s waveform into the yoke: lines thrown across and down; no track, no change',async()=>{
  const {signalChain}=require('./signal.js');
  const bar=picture((x,y)=>Math.abs(x-376)<30||y%40<3?[235,235,235]:[30,30,30]);
  const wave=f=>{const a=new Float32Array(526);for(let l=0;l<526;l++)a[l]=.8*Math.sin(2*Math.PI*f*l/15734);return a};
  const field=(p,audio)=>{const ch=signalChain();let s;for(let i=0;i<6;i++)s=ch.process(bar.slice(),{...quiet,...p,audio},i/30,steady).slice();return {s,ch}};
  const same=(a,b)=>{for(let i=0;i<a.length;i++)if(a[i]!==b[i])return false;return true};
  const base=field({timebase:20},null).s;
  // At 0, or with no track, the chain is as before.
  assert(same(field({timebase:20,hAudio:0,vAudio:0},wave(1000)).s,base),'at 0, a track changes nothing');
  assert(same(field({timebase:20,hAudio:70,vAudio:70},null).s,base),'no track, no change');
  // H AUDIO: the bar's left edge moves line by line with a kilohertz tone.
  const edge=s=>{const e=[];for(let y=20;y<220;y++){if(y%40<6)continue;let x=150;while(x<600&&s[4*(y*736+x)+1]<130)x++;e.push(x)}return e};
  const sd=a=>{const m=a.reduce((x,y)=>x+y)/a.length;return Math.sqrt(a.reduce((x,y)=>x+(y-m)**2,0)/a.length)};
  const e0=sd(edge(base)),e70=sd(edge(field({timebase:20,hAudio:70},wave(1000)).s)),e100=sd(edge(field({timebase:20,hAudio:100},wave(1000)).s));
  assert(e0<1&&e70>6&&e100>2*e70,'thrown across: '+[e0,e70,e100].map(x=>x.toFixed(1)));
  // The yoke's band: the horizontal stage passes 1 kHz better than 8 kHz.
  assert(sd(edge(field({timebase:20,hAudio:70},wave(8000)).s))<.6*e70,'the horizontal stage rolls off past 2.5 kHz');
  // V AUDIO: the stripes move down and up with a 100 Hz tone; the vertical yoke passes it, not 3 kHz.
  const rowsLit=s=>{const r=[];for(let y=0;y<240;y++)if(s[4*(y*736+100)+1]>130)r.push(y);return r.join()};
  assert.notEqual(rowsLit(field({timebase:20,vAudio:70},wave(100)).s),rowsLit(base),'the stripes move');
  // How far the rows moved, from the beam's crossings (the chain's sweep for the camera).
  const moved=f=>{const {ch}=field({timebase:20,vAudio:70},wave(f));let d=0;for(let r=0;r<240;r++)d+=ch.sweep[3+r]**2;return Math.sqrt(d/240)};
  assert(moved(100)>8&&moved(3000)<.25*moved(100),'the vertical yoke passes the bass: '+moved(100).toFixed(1)+' vs '+moved(3000).toFixed(1));
  // Extremes stay numbers.
  const {ch,s}=field({timebase:100,hAudio:100,vAudio:100,vbend:100},wave(60));
  for(const v of ch.sweep)if(!Number.isFinite(v))assert.fail('a sweep of '+v);
  for(const [k,v] of Object.entries(ch.report))if(typeof v==='number'&&!Number.isFinite(v))assert.fail(k+' '+v);
  // The app: the track's waveform, a value a line; it runs the chain; MIDI and banks.
  const port={};
  const {el,frame,state,uniform,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  assert.equal(read('yokeAudio()'),null,'no track');
  el.hAudio.value='70';el.hAudio.oninput({target:el.hAudio});for(let i=0;i<70;i++)frame(t+=33);assert.equal(uniform.signal,0,'no track: the clean source');
  read('sound={paused:false,pause(){},play(){return Promise.resolve()},currentTime:0,duration:10};ac={sampleRate:48000};bins=new Uint8Array(1024);analyser={fftSize:2048,frequencyBinCount:1024,getByteFrequencyData(){},getFloatTimeDomainData:a=>{for(let i=0;i<a.length;i++)a[i]=i%2?1:0}}');
  const lines=read('Array.from(yokeAudio())');assert.equal(lines.length,526);assert(lines.every(v=>v>.25&&v<.75),'each line the mean of its samples');
  for(let i=0;i<4;i++)frame(t+=33);assert.equal(uniform.signal,1,'with a track it runs the chain: '+read('run')+' '+el.note.textContent);
  read('sound=null');
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='vAudio';el.learn.click();send(1000,176,31,64);send(1100,176,31,127);frame(t+=33);assert.equal(state().vAudio,100,'V AUDIO learns as a CC');
  el.storeA.click();const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.hAudio,70);
  bank.version=13;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().hAudio,0);assert.equal(m.current().vAudio,0);
});

test('pass 16: SHUTTLE: the heads read across the tracks: noise bars from the FM path, each band from its own field, the lines slipping',async()=>{
  const {signalChain}=require('./signal.js');
  const grey=picture(()=>[128,128,128]);
  const run=(p,src=()=>grey,n=8)=>{const ch=signalChain();let s;for(let i=0;i<n;i++)s=ch.process(src(i).slice(),{...quiet,...p},5+i/30,steady).slice();return {s,ch}};
  const same=(a,b)=>{for(let i=0;i<a.length;i++)if(a[i]!==b[i])return false;return true};
  assert(same(run({timebase:20,shuttle:0}).s,run({timebase:20}).s),'at 0, play: as before');
  // Noise bars: rows whose noise is far above the quietest rows', in runs; eight at 70, one at a still frame (-9).
  const bars=s=>{const sd=[];for(let y=0;y<240;y++){let m=0,q=0;for(let x=100;x<636;x++){const v=s[4*(y*736+x)+1];m+=v;q+=v*v}m/=536;sd.push(Math.sqrt(q/536-m*m))}
    const lo=[...sd].sort((a,b)=>a-b)[40];let n=0,gap=99;for(const v of sd){if(v>4*lo+3){if(gap>=4)n++;gap=0}else gap++}return n};
  const b70=bars(run({shuttle:70}).s),bStill=bars(run({shuttle:-17}).s),b0=bars(run({timebase:20}).s);
  assert(b0===0&&b70>=7&&b70<=9&&bStill===1,'bars: play '+b0+', x9 '+b70+', still '+bStill);
  const b100=bars(run({shuttle:100}).s);assert(b100>b70,'past 70, more: '+b100);
  // Fields read across: a source that brightens each field shows darker (older) bands toward the top, searching forward.
  const ramp=i=>picture(()=>[40+6*i,40+6*i,40+6*i]);
  const part=(s,a,b)=>{let m=0;for(let y=a;y<b;y++)for(let x=100;x<636;x++)m+=s[4*(y*736+x)+1];return m/((b-a)*536)};
  const {s}=run({shuttle:50},ramp,24);
  assert(part(s,180,235)-part(s,5,60)>12,'forward: the bottom bands are the newest fields: '+part(s,5,60).toFixed(0)+' / '+part(s,180,235).toFixed(0));
  const r=run({shuttle:-50},ramp,24).s;
  assert(part(r,5,60)-part(r,180,235)>12,'reverse: the top bands are the newest: '+part(r,5,60).toFixed(0)+' / '+part(r,180,235).toFixed(0));
  // Engaged from play it starts on the track, and a little off play is a little noise: the bar crawls in later.
  const nearSd=s=>{const sd=[];for(let y=0;y<240;y++){let m=0,q=0;for(let x=100;x<636;x++){const v=s[4*(y*736+x)+1];m+=v;q+=v*v}m/=536;sd.push(Math.sqrt(Math.max(0,q/536-m*m)))}return sd.reduce((a,b)=>a+b)/240};
  assert(nearSd(run({shuttle:1},undefined,4).s)<2*nearSd(run({shuttle:0,tapeNoise:1},undefined,4).s)+2,'SHUTTLE 1 starts clean');
  // A reset (the chain stopped) forgets the ring: a later shuttle shows no fields from before.
  {const ch=signalChain();for(let i=0;i<12;i++)ch.process(picture(()=>[20,20,20]).slice(),{...quiet,shuttle:70},5+i/30,steady);ch.reset();
   let s;for(let i=0;i<3;i++)s=ch.process(picture(()=>[220,220,220]).slice(),{...quiet,shuttle:70},40+i/30,steady).slice();
   let low=0;for(let y=0;y<240;y++)if(part(s,y,y+1)<80)low++;assert(low<40,'no rows from before the reset: '+low)}
  // Extremes stay numbers.
  for(const v of [100,-100]){const {ch}=run({shuttle:v,timebase:100,tapeNoise:100});for(const x of ch.sweep)if(!Number.isFinite(x))assert.fail('sweep');
    for(const [k,x] of Object.entries(ch.report))if(typeof x==='number'&&!Number.isFinite(x))assert.fail(k)}
  // The app: reverse runs the chain too; MIDI across -100 to 100; banks.
  const port={};
  const {el,frame,state,uniform,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  el.shuttle.value='-40';el.shuttle.oninput({target:el.shuttle});for(let i=0;i<4;i++)frame(t+=33);assert.equal(uniform.signal,1,'reverse runs the chain');
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='shuttle';el.learn.click();send(1000,176,33,64);send(1100,176,33,0);frame(t+=33);assert.equal(state().shuttle,-100,'CC 0 is -100');
  send(1200,176,33,64);frame(t+=33);assert.equal(state().shuttle,0,'CC 64 is play');send(1300,176,33,127);frame(t+=33);assert.equal(state().shuttle,100);
  el.storeA.click();const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.shuttle,100);
  bank.version=14;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().shuttle,0);
});

test('pass 17: EHT and POWER: the raster grows and dims with the picture\'s light, line by line; off it collapses to a line and a spot, on it warms up',async()=>{
  const port={};
  const {el,frame,state,uniform,read,gl}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  const close=(a,b,tol=1e-6)=>Math.abs(a-b)<=tol;
  // Off: as before (the face's uniforms at rest).
  assert.deepEqual(uniform.eht,[0,1,1,1]);assert.equal(uniform.ehtOn,0);
  // At 70, 3% bigger for a white field; past 70 a failing supply. The measure and the supply's state are two small
  // passes on the GPU (nothing is read back).
  let n=gl.count;frame(t+=33);const plain=gl.count-n;
  el.eht.value='70';el.eht.oninput({target:el.eht});frame(t+=33);
  assert.equal(uniform.ehtOn,1);assert(close(uniform.eht[0],.03)&&uniform.eht[1]===1,'at 70: '+uniform.eht);
  n=gl.count;frame(t+=33);assert.equal(gl.count-n,plain+2,'the measure, then the state');
  {let reads=0;gl.readPixels=()=>reads++;frame(t+=33);frame(t+=33);assert.equal(reads,0,'nothing read back')}
  el.eht.value='100';el.eht.oninput({target:el.eht});frame(t+=33);
  assert(close(uniform.eht[0],.03/.7*4),'by 100, a failing supply: '+uniform.eht[0]);
  // Without a fourteenth unit, EHT does nothing (POWER still works).
  {const m=mock({},{units:12});await settle();m.el.tunnel.click();m.el.play.click();let s=0;for(;s<300;s+=33)m.frame(s);
   m.el.eht.value='100';m.el.eht.oninput({target:m.el.eht});m.frame(s+=33);assert.equal(m.uniform.eht[0],0)}
  // POWER off: the height closes in a few hundredths of a second, then the width; a spot, bright, then dark.
  el.eht.value='0';el.eht.oninput({target:el.eht});frame(t+=33);
  el.power.click();frame(t+=33);frame(t+=33);assert(uniform.ehtOn===1&&uniform.eht[3]<.3&&uniform.eht[2]>.9,'a line: '+uniform.eht);
  for(let i=0;i<30;i++)frame(t+=33);assert(uniform.eht[2]<.05&&uniform.eht[3]<.01&&uniform.eht[1]>1,'a spot, bright: '+uniform.eht);
  for(let i=0;i<200;i++)frame(t+=33);assert.equal(uniform.eht[1],0,'dark');
  // POWER on: the picture comes up out of black as the cathodes warm (about 4 s from cold).
  read('clock+=60');                                                    // a minute off: the cathodes cold
  el.power.click();for(let i=0;i<15;i++)frame(t+=33);assert(uniform.eht[1]<.5&&uniform.eht[2]===1&&uniform.eht[3]===1,'warming: '+uniform.eht);
  for(let i=0;i<150;i++)frame(t+=33);assert.equal(uniform.ehtOn,0,'warm: as before');
  // Off and straight back on: the cathodes are still hot.
  el.power.click();for(let i=0;i<10;i++)frame(t+=33);el.power.click();frame(t+=33);frame(t+=33);assert(uniform.eht[1]>.9,'hot: '+uniform.eht[1]);
  // RESET: on, as it was.
  el.power.click();frame(t+=33);el.reset.click();frame(t+=33);frame(t+=33);assert.equal(uniform.ehtOn,0);
  // MIDI: EHT a CC, POWER a note; banks.
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='eht';el.learn.click();send(1000,176,34,64);send(1100,176,34,127);frame(t+=33);assert.equal(state().eht,100,'EHT learns as a CC');
  el.binding.value='power';el.learn.click();send(2000,144,40,100);send(2050,128,40,0);frame(t+=33);
  send(3000,144,40,100);send(3050,128,40,0);frame(t+=33);frame(t+=33);assert(uniform.eht[3]<1,'POWER plays from a note');
  el.storeA.click();const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.eht,100);
  bank.version=15;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().eht,0);
});

test('pass 18: SHARPNESS: the set\'s peaking: outlines on every edge, noise lifted above the coring; overdriven past 70',async()=>{
  const {signalChain}=require('./signal.js');
  const edge=picture(x=>x<376?[70,70,70]:[150,150,150]),grey=picture(()=>[128,128,128]);
  const run=(p,src,n=8)=>{const ch=signalChain();let s;for(let i=0;i<n;i++)s=ch.process(src.slice(),{...quiet,...p},5+i/30,steady).slice();return s};
  const same=(a,b)=>{for(let i=0;i<a.length;i++)if(a[i]!==b[i])return false;return true};
  assert(same(run({timebase:20,sharpness:0},edge),run({timebase:20},edge)),'at 0: as before');
  // Luma across row 120 (three rows): the plateaus, and the overshoot and undershoot beside the edge.
  const luma=s=>Array.from({length:736},(_,x)=>{let v=0;for(let k=-1;k<=1;k++){const i=4*((120+k)*736+x);v+=.299*s[i]+.587*s[i+1]+.114*s[i+2]}return v/3});
  const ring=s=>{const r=luma(s),e=r.findIndex((v,i)=>i>250&&v>110),lo=r.slice(200,300).reduce((a,b)=>a+b)/100,hi=r.slice(470,560).reduce((a,b)=>a+b)/90,w=r.slice(e-14,e+15);
    return {over:Math.max(...w)-hi,under:lo-Math.min(...w),lo,hi}};
  const r0=ring(run({},edge)),r70=ring(run({sharpness:70},edge)),r100=ring(run({sharpness:100},edge));
  assert(r0.over<2&&r0.under<3,'no outline at 0: '+JSON.stringify(r0));
  assert(r70.over>5&&r70.under>8&&Math.abs(r70.hi-r0.hi)<2&&Math.abs(r70.lo-r0.lo)<2,'at 70, outlines; the levels kept: '+JSON.stringify(r70));
  assert(r100.over>4*r70.over,'by 100, overdriven: '+JSON.stringify(r100));
  // Noise: lifted with the detail.
  const sd=s=>{let m=0,q=0,n=0;for(let y=60;y<180;y+=3)for(let x=200;x<550;x++){const v=s[4*(y*736+x)+1];m+=v;q+=v*v;n++}m/=n;return Math.sqrt(q/n-m*m)};
  const n0=sd(run({snow:25},grey)),n70=sd(run({snow:25,sharpness:70},grey)),n100=sd(run({snow:25,sharpness:100},grey));
  assert(n70>1.2*n0&&n100>2*n70,'noise: '+[n0,n70,n100].map(v=>v.toFixed(1)));
  // Extremes stay numbers, and between them the outlines grow without a step (the delay is fractional).
  let last=0;for(const v of [72,76,80,84,88,92,96,100]){const o=ring(run({sharpness:v},edge,4)).over;assert(Number.isFinite(o)&&o>=last-2,'at '+v+': '+o);last=o}
  // The app: SHARPNESS runs the chain; MIDI; banks.
  const port={};
  const {el,frame,state,uniform,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  assert.equal(uniform.signal,0,'off: no chain');
  el.sharpness.value='70';el.sharpness.oninput({target:el.sharpness});for(let i=0;i<4;i++)frame(t+=33);assert.equal(uniform.signal,1,'SHARPNESS runs the chain');
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='sharpness';el.learn.click();send(1000,176,35,64);send(1100,176,35,127);frame(t+=33);assert.equal(state().sharpness,100,'SHARPNESS learns as a CC');
  el.storeA.click();const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.sharpness,100);
  bank.version=16;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().sharpness,0);
});

test('pass 19: MASK: a slot mask, a delta mask and a monochrome P31 tube, beside the grille; the grille unchanged at 0',async()=>{
  const {maskShape,cameraModel}=require('./camera.js');
  // The shapes: the grille has none; the slot's bridges step half a pitch a triad (two diagonal components, darkening),
  // and a second vertical one; the delta's three lattice components, equal when nothing tilts.
  const one=()=>1;
  assert.deepEqual(maskShape(0,16/9,one,1),{a:[0,0,0,0],b:[0,0,0,0]});
  const slot=maskShape(1,16/9,one,1);assert.equal(slot.a[0],180);assert(slot.a[1]<0&&slot.a[1]===slot.a[2]&&slot.a[3]<0,'slot: '+slot.a);
  const dot=maskShape(2,16/9,one,1);assert.equal(dot.a[1],180);assert(Math.abs(dot.a[0]-180*Math.sqrt(3)/2*16/9)<1e-9);
  assert(Math.abs(dot.b[0]-2/3)<1e-12&&dot.b[0]===dot.b[1]&&dot.b[1]===dot.b[2],'delta, held to 2/3: '+dot.b);
  assert(maskShape(2,16/9,one,.22).b[0]<2/3,'the glass\'s is under the hold');
  // The shaders' pattern (the three components, a colour's phases a third of a turn apart in each): never below nothing,
  // mean 1 for every colour, and the colours' dots apart (where one peaks, the others are low).
  const pat=(x,y,c)=>{const ph=2*Math.PI*c/3,a=[2*Math.PI*y*dot.a[1],2*Math.PI*(-x*dot.a[0]-.5*y*dot.a[1]),2*Math.PI*(x*dot.a[0]-.5*y*dot.a[1])];
    return 1+a.reduce((s,t,i)=>s+dot.b[i]*Math.cos(t-ph),0)};
  let lo=Infinity;const mean=[0,0,0];let N=0;
  for(let i=0;i<200;i++)for(let j=0;j<200;j++){const x=2*i/200/dot.a[0],y=2*j/200/dot.a[1];for(const c of [0,1,2]){const v=pat(x,y,c);lo=Math.min(lo,v);mean[c]+=v}N++}
  assert(lo>-1e-9&&mean.every(m=>Math.abs(m/N-1)<.01),'delta pattern: '+lo+' '+mean.map(m=>m/N));
  assert(pat(0,0,0)>2.9&&pat(0,0,1)<.7&&pat(0,0,2)<.7,'the colours apart');
  // A sampling that keeps nothing past a frequency keeps none of the pattern.
  assert.deepEqual(maskShape(2,16/9,(fx,fy)=>Math.hypot(fx,fy)>100?0:1,1).b,[0,0,0,0]);
  // The camera: a tilted camera keeps the two slanted components differently.
  const base={fps:30,shutter:0,readout:50,framing:50,tilt:0,handheld:0,focus:80,interlace:0,density:100};
  const flat=cameraModel({...base,mask:2},1,640,360),tilted=cameraModel({...base,mask:2,tilt:200},1,640,360);
  assert(Math.abs(flat.maskB[1]-flat.maskB[2])<1e-9&&Math.abs(tilted.maskB[1]-tilted.maskB[2])>1e-4,'tilt: '+tilted.maskB);
  assert.deepEqual(cameraModel({...base,mask:0},1,640,360).maskA,[0,0,0,0]);
  // The app: off, the face and the mask's uniforms are as before; each type is named; MONO needs no look of its own.
  const port={};
  const {el,frame,state,uniform,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.monitor.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  assert.equal(uniform.maskKind,0);assert.deepEqual(uniform.maskA,[0,0,0,0]);assert.deepEqual(uniform.maskB,[0,0,0,0]);
  for(const [v,name] of [[1,'SLOT'],[2,'DELTA'],[3,'MONO'],[0,'GRILLE']]){
    el.mask.value=String(v);el.mask.oninput({target:el.mask});frame(t+=33);frame(t+=33);
    assert.equal(uniform.maskKind,v,'kind '+v);assert.equal(el.maskOut.textContent,name);
    // (The mock's screen is small, so the pixels keep little of either pattern: the gains may be 0, the pitches not.)
    if(v===1)assert(uniform.maskA[0]===180&&uniform.maskA[1]<=0,'slot uniforms: '+uniform.maskA);
    if(v===2)assert(uniform.maskA[1]===180&&uniform.maskB[0]>=0,'delta uniforms: '+uniform.maskA);
  }
  // A monochrome tube has one gun: CONVERGE does nothing on it. The slider reads its type to a screen reader.
  el.converge.value='60';el.converge.oninput({target:el.converge});el.mask.value='3';el.mask.oninput({target:el.mask});frame(t+=33);frame(t+=33);
  assert.deepEqual(uniform.converge,[0,0],'MONO: no convergence');assert.equal(el.mask['aria-valuetext'],'mono');
  el.mask.value='0';el.mask.oninput({target:el.mask});frame(t+=33);frame(t+=33);assert(uniform.converge[0]>0,'GRILLE: converge as before');
  el.converge.value='0';el.converge.oninput({target:el.converge});
  // Kept across looks with the face's other controls; MIDI; banks.
  el.mask.value='2';el.mask.oninput({target:el.mask});el.green.click();frame(t+=33);assert.equal(state().mask,2,'kept across looks');
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='mask';el.learn.click();send(1000,176,36,64);send(1100,176,36,127);frame(t+=33);assert.equal(state().mask,3,'CC 127 is MONO');
  send(1200,176,36,0);frame(t+=33);assert.equal(state().mask,0,'CC 0 is the grille');send(1300,176,36,127);frame(t+=33);
  el.storeA.click();const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.mask,3);
  bank.version=17;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().mask,0);
});

test('pass 20: BENT SIGNAL: the circuit in the set\'s composite, ahead of sync and burst; off, the set as before',async()=>{
  const {signalChain}=require('./signal.js');
  const bars=picture(x=>[[255,255,255],[255,255,0],[0,255,255],[0,255,0],[255,0,255],[255,0,0],[0,0,255],[0,0,0]][x/94|0]);
  const circuit={drive:58,freq:48,resonance:79,clipLevel:44,loopGain:38,loopDelay:32};    // BENT TV's own
  const run=p=>{const ch=signalChain(),rep=[];let s;for(let i=0;i<40;i++){s=ch.process(bars.slice(),{...quiet,...circuit,...p},5+i/30,steady).slice();if(i>=20)rep.push(ch.report)}
    const m=k=>rep.reduce((a,r)=>a+(+r[k]),0)/rep.length;return {s,locked:m('lockedLines'),synced:m('syncLines'),burst:m('burst'),psi:m('psi'),colour:m('colour'),gain:m('gain')}};
  const same=(a,b)=>{for(let i=0;i<a.length;i++)if(a[i]!==b[i])return false;return true};
  const off=run({}),zero=run({bentSignal:0});
  assert(same(off.s,zero.s),'at 0: as before');
  assert(same(run({timebase:20}).s,run({timebase:20,bentSignal:0}).s),'at 0 with a fault: as before');
  // Up to about half: locked, the burst rung up, the hue turned, the AGC turning the gain up on the smaller tip.
  const b30=run({bentSignal:30}),b70=run({bentSignal:70}),b100=run({bentSignal:100});
  assert(b30.synced===262&&b30.burst>1.5*off.burst&&Math.abs(b30.psi)>.2&&b30.colour===1&&b30.gain>off.gain,'at 30: '+JSON.stringify({...b30,s:0}));
  assert(b70.locked<b30.locked,'at 70 the lines slip: '+b70.locked);
  assert(b100.synced===0&&b100.colour===1,'by 100 the stage oscillates: no sync; the bend holds the killer, so colour stays: '+JSON.stringify({...b100,s:0}));
  assert.equal(run({bentSignal:100,killer:3}).colour,0,'KILLER KILLS: black and white');
  // With no loop there is nothing to oscillate: overdriven, the AGC runs to its limit after tips the rails have crushed.
  // The AGC's gain comes before the stage, so it cannot lift the stage's output past its rails: no white blow-out.
  const dry=run({bentSignal:100,loopGain:0});let white=0;for(let i=0;i<dry.s.length;i+=4)if(dry.s[i]===255&&dry.s[i+1]===255&&dry.s[i+2]===255)white++;
  assert(dry.gain>3.9&&dry.locked<131&&white<.01*dry.s.length/4,'LOOP GAIN 0 at 100: '+JSON.stringify({...dry,s:0,white}));
  // Between 0 and 100, and at the knobs' extremes, everything the set reports stays a number.
  for(const p of [{bentSignal:5},{bentSignal:50},{bentSignal:85},{bentSignal:95},{bentSignal:100,resonance:100,loopGain:100,loopDelay:0,clipLevel:0,drive:100},{bentSignal:100,resonance:0,loopGain:100,loopDelay:100,clipLevel:100,drive:0,freq:100}]){
    const r=run(p);assert([r.locked,r.synced,r.burst,r.psi,r.gain].every(Number.isFinite),JSON.stringify(p))}
  // The app: BENT SIGNAL runs the chain on any look; MIDI; banks.
  const port={};
  const {el,frame,state,uniform,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  assert.equal(uniform.signal,0,'off: no chain');
  el.bentSignal.value='40';el.bentSignal.oninput({target:el.bentSignal});for(let i=0;i<4;i++)frame(t+=33);assert.equal(uniform.signal,1,'BENT SIGNAL runs the chain');
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='bentSignal';el.learn.click();send(1000,176,37,64);send(1100,176,37,127);frame(t+=33);assert.equal(state().bentSignal,100,'BENT SIGNAL learns as a CC');
  el.storeA.click();const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.bentSignal,100);
  bank.version=18;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().bentSignal,0);
});

test('pass 21: RF BEAT: a second carrier in the channel, beating with the vision carrier at the detector; off, as before',async()=>{
  const {signalChain}=require('./signal.js');
  const grey=picture(()=>[128,128,128]);
  const run=(p,n=30)=>{const ch=signalChain(),rep=[];let s;for(let i=0;i<n;i++){s=ch.process(grey.slice(),{...quiet,...p},5+i/30,steady).slice();if(i>=n-10)rep.push(ch.report)}
    const m=k=>rep.reduce((a,r)=>a+(+r[k]),0)/rep.length;
    let mu=0,q=0,c=0;for(let y=40;y<200;y++)for(let x=100;x<636;x++){const g=s[4*(y*736+x)+1];mu+=g;q+=g*g;c++}mu/=c;
    return {s,sd:Math.sqrt(q/c-mu*mu),synced:m('syncLines'),colour:m('colour')}};
  const same=(a,b)=>{for(let i=0;i<a.length;i++)if(a[i]!==b[i])return false;return true};
  assert(same(run({}).s,run({rfBeat:0}).s),'at 0: as before');
  assert(same(run({snow:20}).s,run({snow:20,rfBeat:0}).s),'at 0 with SNOW: as before');
  const b0=run({}),b30=run({rfBeat:30}),b70=run({rfBeat:70}),b100=run({rfBeat:100});
  assert(b30.sd>3*b0.sd&&b70.sd>1.5*b30.sd,'the beat grows: '+[b0,b30,b70].map(r=>r.sd.toFixed(1)));
  assert(b70.synced===262&&b70.colour===1,'held to 70');
  assert(b100.synced<262/2,'by 100 the beat takes sync: '+JSON.stringify({...b100,s:0}));
  assert(b100.colour===1&&run({rfBeat:100,killer:1}).colour===0,'and the colour: KILLER WORKS kills it, the bend (the default) holds it');
  // It drifts: the bars a few seconds on are not where they were.
  const at=t=>{const ch=signalChain();let s;for(let i=0;i<6;i++)s=ch.process(grey.slice(),{...quiet,rfBeat:50},t+i/30,steady).slice();return s};
  assert(!same(at(5),at(9)),'the carrier drifts');
  // Through SIGNAL LOSS the other transmitter's carrier stays and the AGC turns up for it: dark with the beat, not grey
  // with snow. Between stations (the gap CH + leaves) it is gone with the channel.
  const loss=p=>{const ch=signalChain();let s;for(let i=0;i<8;i++)s=ch.process(grey.slice(),{...quiet,...p},5+i/30,{...steady,rf:i<4?1:0}).slice();
    let m=0;for(let i=0;i<s.length;i+=4)m+=s[i+1];return m/(s.length/4)};
  const snowy=loss({}),beaten=loss({rfBeat:50});assert(snowy>90&&beaten<snowy/2,'SIGNAL LOSS: '+snowy.toFixed(0)+' '+beaten.toFixed(0));
  const sig=require('fs').readFileSync(__dirname+'/signal.js','utf8');
  assert(/link\(len,len\+n,p,0,t,true\)/.test(sig)&&/p\.rfBeat>0&&!between\?/.test(sig),'the gap is between stations');
  // The app: RF BEAT runs the chain; MIDI; banks.
  const port={};
  const {el,frame,state,uniform,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  assert.equal(uniform.signal,0,'off: no chain');
  el.rfBeat.value='40';el.rfBeat.oninput({target:el.rfBeat});for(let i=0;i<4;i++)frame(t+=33);assert.equal(uniform.signal,1,'RF BEAT runs the chain');
  await el.midi.onclick();const send=(at2,...data)=>port.onmidimessage({data,timeStamp:at2});
  el.binding.value='rfBeat';el.learn.click();send(1000,176,38,64);send(1100,176,38,127);frame(t+=33);assert.equal(state().rfBeat,100,'RF BEAT learns as a CC');
  el.storeA.click();const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.rfBeat,100);
  bank.version=19;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().rfBeat,0);
});

test('pass 22: LAG: a tube camera; its target keeps part of each frame\'s charge; off, the camera as before',async()=>{
  const {lagShape}=require('./camera.js');
  assert.deepEqual(lagShape({lag:0}),[0,1,1]);
  const l70=lagShape({lag:70}),l100=lagShape({lag:100}),l30=lagShape({lag:30});
  assert(Math.abs(l70[0]-.6)<1e-9&&Math.abs(l70[2]-1.5)<1e-9,'at 70: '+l70);
  assert(Math.abs(l100[0]-.95)<1e-9&&Math.abs(l100[2]-.42)<1e-9,'by 100: '+l100);
  assert(l30[0]<l70[0]&&l30[2]>l70[2],'less lag and more beam below 70: '+l30);
  // The beam's model (camera.frag's beamRead and target): a steady light settles to being read whole; a step leaves a
  // trail that dies away; a highlight past the beam sticks, and is read off at the beam's limit after it has gone.
  const read=(q,s)=>Math.min((1-s[0]/(1+Math.max(q,0)/s[1]))*q,s[2]);
  const run=(lights,s)=>{let q=0;return lights.map(L=>{q=Math.min(4,q+L-read(q,s));return read(q,s)})};
  const steady=run(Array(60).fill(.3),l70);assert(Math.abs(steady[59]-.3)<1e-3,'steady: '+steady[59]);
  const trail=run([...Array(60).fill(.3),...Array(10).fill(0)],l70).slice(60);
  assert(trail[0]>.05&&trail[0]<.3&&trail[3]<trail[0]&&trail[9]<.02,'a trail: '+trail.map(x=>x.toFixed(3)));
  const comet=run([...Array(20).fill(1.2),...Array(20).fill(0)],l100).slice(20);
  assert(comet[0]>=.42-1e-9&&comet[4]>=.42-1e-9,'a comet tail at the beam\'s limit: '+comet.map(x=>x.toFixed(2)));
  // The app: CAMERA films with LAG; uniforms; frames since; banks and MIDI.
  const port={};
  const {el,frame,state,uniform,read:r}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.monitor.click();el.play.click();el.camera.click();let t=0;for(;t<400;t+=33)frame(t);
  assert.deepEqual(uniform.lag,[0,1,1,0],'off: the sensor as before');
  el.lag.value='70';el.lag.oninput({target:el.lag});frame(t+=33);
  assert(uniform.lag[0]>.59&&uniform.lag[3]===0,'the first frame starts from a steady picture: '+uniform.lag);
  for(let i=0;i<6;i++)frame(t+=33);assert(uniform.lag[3]>=1&&uniform.lag[3]<=4,'then frames since: '+uniform.lag);
  assert(Math.abs(uniform.lagCollect-1)<1e-9,'at the usual shutter, the usual charge: '+uniform.lagCollect);
  el.shutter.value='100';el.shutter.oninput({target:el.shutter});frame(t+=33);frame(t+=33);
  assert(uniform.lagCollect<.05,'a fast shutter collects less: '+uniform.lagCollect);
  el.shutter.value='20';el.shutter.oninput({target:el.shutter});
  // Paused, each draw shows the steady charge of what the camera sees: no ghost of the picture before the change.
  el.play.click();el.framing.value='60';el.framing.oninput({target:el.framing});frame(t+=33);
  assert.equal(uniform.lag[3],0,'paused: the steady picture');
  el.play.click();for(let i=0;i<3;i++)frame(t+=33);
  el.lag.value='0';el.lag.oninput({target:el.lag});frame(t+=33);frame(t+=33);assert.deepEqual(uniform.lag,[0,1,1,0]);
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='lag';el.learn.click();send(1000,176,39,64);send(1100,176,39,127);frame(t+=33);assert.equal(state().lag,100,'LAG learns as a CC');
  el.storeA.click();const m=r('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.lag,100);
  bank.version=20;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().lag,0);
  // No fifteenth unit: no lag.
  const few=mock({},{units:14});await settle();few.el.monitor.click();few.el.play.click();few.el.camera.click();
  few.el.lag.value='70';few.el.lag.oninput({target:few.el.lag});for(let i=0;i<4;i++)few.frame(i*33);assert.deepEqual(few.uniform.lag,[0,1,1,0]);
});

test('pass 23: AUTO IRIS: the camera meters its own frame and servos its iris; off, the camera as before',async()=>{
  const {irisShape}=require('./camera.js');
  const at=v=>irisShape({iris:v});
  assert(Math.abs(at(70)[1]-.7)<1e-12&&Math.abs(at(70)[0]-2*Math.PI*2)<1e-9&&at(70)[2]===8,'at 70: '+at(70));
  assert(at(30)[0]<at(70)[0]&&at(30)[1]===at(70)[1],'quicker as it rises, as damped: '+at(30));
  assert(Math.abs(at(100)[1]-.1)<1e-12&&Math.abs(at(100)[0]-2*at(70)[0])<1e-9&&Math.abs(at(100)[2]-16)<1e-9,'by 100 twice as quick, a tenth damped: '+at(100));
  // halo.frag's mode 3 and the camera's opening, by their text: the servo and its hold; the light scaled only when on.
  const halo=require('fs').readFileSync(__dirname+'/halo.frag','utf8'),camf=require('fs').readFileSync(__dirname+'/camera.frag','utf8');
  assert(/if\(mode>2\.5\)\{[\s\S]*if\(irisStep\.x<0\.\)\{at=0\.;v=0\.;\}[\s\S]*else if\(irisStep\.x>0\.\)\{\s*float want=at\+log2\(IRIS_REF\/[\s\S]*if\(float\(f\)>=irisFrames\)break;\s*float e=want-at;/.test(halo),'mode 3: the error from the camera\'s frame, recomputed each frame over a stall');
  assert(/at=\(p\.r\*256\.\+p\.g\)\/65536\./.test(halo)&&/return \(p\.r\*256\.\+p\.g\)\/65536\./.test(camf),'the same decoding in both, 0 stops exact');
  assert(halo.indexOf('if(mode>2.5)')<halo.indexOf('if(mode>1.5)'),'mode 3 before mode 2');
  assert(/light\*=mix\(1\.,exp2\(irisAt\(\)\),irisOn\);/.test(camf),'the opening scales the light at the sensor');
  // The app: filmed with AUTO IRIS, the pass runs and the camera reads it; it starts from where it stands; off, none.
  const port={};
  const {el,frame,state,uniform,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.monitor.click();el.play.click();el.camera.click();let t=0;for(;t<400;t+=33)frame(t);
  assert.equal(uniform.irisOn,0,'off');
  el.iris.value='50';el.iris.oninput({target:el.iris});frame(t+=33);
  assert.equal(uniform.irisOn,1,'on, the camera reads the iris');
  assert.equal(uniform.irisStep[0],-1,'turned on, it starts where it stands');
  frame(t+=33);assert(uniform.irisStep[0]>0&&uniform.irisStep[0]<.5&&uniform.irisFrames===1,'then it servos, a camera frame at a time: '+uniform.irisStep);
  frame(t+=300);assert(uniform.irisFrames===9&&Math.abs(uniform.irisStep[0]-.3)<1e-9,'a stall, stepped frame by frame: '+uniform.irisFrames);
  el.camera.click();frame(t+=33);frame(t+=33);el.camera.click();frame(t+=33);   // off for a moment (nothing filmed), on
  assert.equal(uniform.irisStep[0],-1,'CAMERA on again: from where it stands');
  el.iris.value='0';el.iris.oninput({target:el.iris});frame(t+=33);assert.equal(uniform.irisOn,0,'off again');
  el.iris.value='50';el.iris.oninput({target:el.iris});frame(t+=33);assert.equal(uniform.irisStep[0],-1,'on again: from where it stands');
  await el.midi.onclick();const send=(at2,...data)=>port.onmidimessage({data,timeStamp:at2});
  el.binding.value='iris';el.learn.click();send(1000,176,40,64);send(1100,176,40,127);frame(t+=33);assert.equal(state().iris,100,'AUTO IRIS learns as a CC');
  el.storeA.click();const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.iris,100);
  bank.version=21;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().iris,0);
  const few=mock({},{units:15});await settle();few.el.monitor.click();few.el.play.click();few.el.camera.click();
  few.el.iris.value='70';few.el.iris.oninput({target:few.el.iris});for(let i=0;i<4;i++)few.frame(i*33);assert.equal(few.uniform.irisOn,0,'no sixteenth unit: no iris');
});

test('pass 24: BENT SIGNAL and RF BEAT played to their ends; KILLER: the colour killer as a bend point; off, as before',async()=>{
  const {signalChain}=require('./signal.js');
  const bars=picture(x=>[[255,255,255],[255,255,0],[0,255,255],[0,255,0],[255,0,255],[255,0,0],[0,0,255],[0,0,0]][x/94|0]);
  const grey=picture(()=>[128,128,128]);
  const stock={drive:18,resonance:65,loopGain:38,clipLevel:58,freq:42,loopDelay:32};          // the circuit as it opens
  const run=(img,p,n=40)=>{const ch=signalChain(),rep=[];let s;for(let i=0;i<n;i++){s=ch.process(img.slice(),{...quiet,...stock,...p},5+i/30,steady).slice();if(i>=n-15)rep.push(ch.report)}
    const m=k=>rep.reduce((a,r)=>a+(+r[k]),0)/rep.length;let sat=0;for(let i=0;i<s.length;i+=4)sat+=Math.max(s[i],s[i+1],s[i+2])-Math.min(s[i],s[i+1],s[i+2]);
    return {s,synced:m('syncLines'),colour:m('colour'),sat:sat/(s.length/4)}};
  const same=(a,b)=>{for(let i=0;i<a.length;i++)if(a[i]!==b[i])return false;return true};
  const off=run(bars,{}),apart=r=>{let d=0;for(let i=0;i<r.s.length;i++)d+=Math.abs(r.s[i]-off.s[i]);return d/r.s.length};
  // KILLER changes nothing on a signal it would pass anyway, until it is tied off.
  assert(same(run(bars,{killer:1}).s,off.s)&&same(run(bars,{killer:2}).s,off.s),'WORKS and HELD on a clean signal: as before');
  const bw=run(bars,{killer:3});assert(bw.colour===0&&bw.sat<1,'KILLS: black and white');
  // Stock circuit: plain by 30; by 100 sync gone and the colour at its loudest, held by the bend; KILLS gives the grey back.
  const b15=run(bars,{bentSignal:15}),b30=run(bars,{bentSignal:30}),b100=run(bars,{bentSignal:100});
  assert(apart(b15)>15&&apart(b30)>apart(b15),'clearly bent by 30: '+[apart(b15),apart(b30)].map(v=>v.toFixed(1)));
  assert(b100.synced===0&&b100.colour===1&&b100.sat>b30.sat,'100: no sync, colour alive: '+JSON.stringify({...b100,s:0}));
  const grey100=run(bars,{bentSignal:100,killer:3});assert(grey100.synced===0&&grey100.colour===0,'the grey 100 is still there');
  // The quench: at 80 on a flat grey the stage's oscillation quenches itself and the lines keep their sync (with the
  // loop's gain unquenched it holds in oscillation there: saturation over 200, no sync).
  const flat80=run(grey,{bentSignal:80,killer:2});assert(flat80.synced===262&&flat80.sat<50,'quenched at 80: '+JSON.stringify({...flat80,s:0}));
  // Turned down, the set is back: after both bends at 100, the same as a set that was never bent.
  {const ch=signalChain(),p={...quiet,...stock};for(let i=0;i<30;i++)ch.process(bars.slice(),{...p,bentSignal:100,rfBeat:100,killer:2},5+i/30,steady);
    let s;for(let i=0;i<30;i++)s=ch.process(bars.slice(),p,6+i/30,steady).slice();
    assert(ch.report.syncLines===262&&ch.report.lockedLines===262&&+ch.report.colour===1,'relocked');
    let d=0;for(let i=0;i<s.length;i++)d+=Math.abs(s[i]-off.s[i]);assert(d/s.length<1,'back to the picture: '+(d/s.length).toFixed(2))}
  // Below where its wire takes the killer (50 for BENT SIGNAL, 78 for RF BEAT), BEND is WORKS.
  assert(same(run(bars,{bentSignal:45}).s,run(bars,{bentSignal:45,killer:1}).s),'BENT SIGNAL 45: BEND is WORKS');
  assert(same(run(grey,{rfBeat:70},30).s,run(grey,{rfBeat:70,killer:1},30).s),'RF BEAT 70: BEND is WORKS');
  // RF BEAT's top end: the other transmitter's picture and a beat slid down to broad bands; colour held by the bend.
  const r70=run(grey,{rfBeat:70},30),r100=run(grey,{rfBeat:100},30);
  assert(r100.colour===1&&r100.sat>2*r70.sat&&r100.synced<262/2,'RF BEAT 100: '+JSON.stringify({...r100,s:0}));
  const sig=require('fs').readFileSync(__dirname+'/signal.js','utf8');
  assert(/const f=buf\.subarray\(f0,f0\+FIELD\)/.test(sig)&&/if\(!otherOn\)\{other\.set\(f,0\);other\.set\(f,FIELD\)\}/.test(sig),'the other transmitter carries this programme as encoded, from the field RF BEAT comes up on');
  // The app: KILLER on its own runs the chain; its readout; MIDI; banks.
  const port={};
  const {el,frame,state,uniform,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  assert.equal(uniform.signal,0,'off: no chain');assert.equal(el.killerOut.textContent,'BEND');
  for(const k of ['1','2']){el.killer.value=k;el.killer.oninput({target:el.killer});for(let i=0;i<4;i++)frame(t+=33);assert.equal(uniform.signal,0,'WORKS and HELD alone leave the clean picture')}
  el.killer.value='3';el.killer.oninput({target:el.killer});for(let i=0;i<4;i++)frame(t+=33);
  assert.equal(uniform.signal,1,'KILLER runs the chain');assert.equal(el.killerOut.textContent,'KILLS');assert.equal(el.killer['aria-valuetext'],'kills');
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='killer';el.learn.click();send(1000,176,39,64);send(1100,176,39,0);frame(t+=33);assert.equal(state().killer,0,'KILLER learns as a CC');
  send(1200,176,39,90);frame(t+=33);assert.equal(state().killer,2);assert.equal(el.killerOut.textContent,'HELD');
  el.storeA.click();const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.killer,2);
  const bad=JSON.parse(m.serialize());bad.slots.A.killer=4;assert.throws(()=>m.restore(JSON.stringify(bad)),'KILLER past KILLS is refused');
  bank.version=22;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().killer,0);
});

test('pass 25: BENT HIT and RF HIT: held, the bend at the top; let go, exactly where it was; MIDI; REC MOTION',async()=>{
  const port={};
  const {el,ev,frame,state,uniform,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  const now=k=>read('moved(model.current(),1e-9).'+k);       // what the chain is given (read only: nothing recorded)
  const src=require('fs').readFileSync(__dirname+'/app.js','utf8');assert(/'BENT HIT':'RF HIT'/.test(src),'the buttons\' names');
  assert.equal(uniform.signal,0,'off: no chain');
  el.bentSignal.value='25';el.bentSignal.oninput({target:el.bentSignal});for(let i=0;i<4;i++)frame(t+=33);
  // A finger: held, BENT SIGNAL at 100 and the knob untouched; let go, 25 again.
  el.bentHit.onpointerdown({button:0,pointerId:1});frame(t+=33);
  assert.equal(now('bentSignal'),100);assert.equal(state().bentSignal,25,'the knob stays');assert.equal(el.bentHit['aria-pressed'],'true');
  el.bentHit.onpointerup({pointerId:1});frame(t+=33);assert.equal(now('bentSignal'),25,'let go: where it was');assert.equal(el.bentHit['aria-pressed'],'false');
  // Two fingers: it lets go with the last. The keyboard holds it as a finger does.
  el.bentHit.onpointerdown({button:0,pointerId:1});el.bentHit.onpointerdown({button:0,pointerId:2});el.bentHit.onpointerup({pointerId:1});
  assert.equal(now('bentSignal'),100,'one finger still on it');el.bentHit.onpointerup({pointerId:2});assert.equal(now('bentSignal'),25);
  const key=k=>({key:k,preventDefault(){},repeat:false});
  el.rfHit.onkeydown(key(' '));assert.equal(now('rfBeat'),100,'RF HIT: RF BEAT at the top');el.rfHit.onkeyup(key(' '));assert.equal(now('rfBeat'),0);
  // Off with the bend at 0, a hit runs the chain and the set runs on 1.5 s after it, as after a fault.
  el.bentSignal.value='0';el.bentSignal.oninput({target:el.bentSignal});for(let i=0;i<60;i++)frame(t+=33);assert.equal(uniform.signal,0);
  el.bentHit.onpointerdown({button:0,pointerId:3});for(let i=0;i<4;i++)frame(t+=33);assert.equal(uniform.signal,1,'a hit runs the chain');
  el.bentHit.onpointerup({pointerId:3});for(let i=0;i<20;i++)frame(t+=33);assert.equal(uniform.signal,1,'and the set runs on');
  for(let i=0;i<60;i++)frame(t+=33);assert.equal(uniform.signal,0,'then stands down');
  // BYPASS lets go of a held hit; so does leaving the window, for a finger.
  el.bentHit.onpointerdown({button:0,pointerId:4});el.bypass.click();assert.equal(read('hitBy.bentHit.size'),0);assert.equal(el.bentHit['aria-pressed'],'false');
  el.bypass.click();assert.equal(read('model.bypass'),false);
  el.bentHit.onpointerdown({button:0,pointerId:4});ev.blur();assert.equal(now('bentSignal'),0,'window blur lets a finger go');
  // MIDI: a note held is the hit held; a CC button, likewise. A quick press and release after LEARN lets go.
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='bentHit';el.learn.click();send(1000,144,60,100);send(1050,128,60,0);
  send(2000,144,60,100);frame(t+=33);assert.equal(now('bentSignal'),100,'NOTE 60 holds BENT HIT');
  send(2100,144,60,0);frame(t+=33);assert.equal(now('bentSignal'),0,'note-on at velocity 0 lets go');
  el.binding.value='rfHit';el.learn.click();send(3000,176,40,127);send(3900,176,40,0);
  send(4000,176,40,127);frame(t+=33);assert.equal(now('rfBeat'),100,'a CC button holds RF HIT');
  send(4060,176,40,0);frame(t+=33);assert.equal(now('rfBeat'),0,'and lets go as it falls');
  // A key still held keeps its hit through a window blur, and lets go when nothing could release it any more: its release
  // taken by LEARN, UNMAP, DISCONNECT.
  send(5000,144,60,100);ev.blur();frame(t+=33);assert.equal(now('bentSignal'),100,'a MIDI hold outlasts a window blur');
  el.binding.value='killer';el.learn.click();send(5100,128,60,0);frame(t+=33);assert.equal(now('bentSignal'),0,'its release under LEARN lets go');el.learn.click();
  send(5200,144,60,100);frame(t+=33);assert.equal(now('bentSignal'),100);el.binding.value='bentHit';el.unmap.click();frame(t+=33);assert.equal(now('bentSignal'),0,'UNMAP lets go');
  send(5300,176,40,127);frame(t+=33);assert.equal(now('rfBeat'),100);await el.midi.onclick();frame(t+=33);assert.equal(now('rfBeat'),0,'DISCONNECT lets go');
  // REC MOTION: the hit is a lane of its own, played back where it fell; the knob keeps its own value.
  el.bentSignal.value='20';el.bentSignal.oninput({target:el.bentSignal});
  el.motionBars.value='4';el.motionRec.click();for(let i=0;i<10;i++)frame(t+=33);
  el.bentHit.onpointerdown({button:0,pointerId:5});for(let i=0;i<8;i++)frame(t+=33);el.bentHit.onpointerup({pointerId:5});
  while(read('motion.state')==='recording')frame(t+=33);
  assert.equal(read('motion.lanes.join()'),'bentHit','only the hit is recorded');
  let up=0,down=0;for(let i=0;i<80;i++){frame(t+=33);if(now('bentSignal')===100)up++;else if(now('bentSignal')===20)down++}
  assert(up>4&&down>up,'played back: '+up+' hit, '+down+' not');assert.equal(state().bentSignal,20);
  assert.match(el.note.textContent,/BENT HIT/,'the note names the lane');
  // Held live, the hit is the performer's again.
  el.bentHit.onpointerdown({button:0,pointerId:6});assert.equal(read('motion.lanes.join()'),'');el.bentHit.onpointerup({pointerId:6});
  for(let i=0;i<40;i++){frame(t+=33);assert.equal(now('bentSignal'),20)}
  // Held past the end of a take, the hit stays at the top while it is held: the lane playing its start does not drop it.
  el.motionRec.click();for(let i=0;i<10;i++)frame(t+=33);el.rfHit.onpointerdown({button:0,pointerId:7});
  while(read('motion.state')==='recording')frame(t+=33);assert.equal(read('motion.lanes.join()'),'rfHit');
  for(let i=0;i<80;i++){frame(t+=33);assert.equal(now('rfBeat'),100,'held: '+i)}
  el.rfHit.onpointerup({pointerId:7});
});

test('the page\'s one script declares each top-level function once (a second declaration would silently replace the first)',()=>{
  const fs=require('fs'),parts=[...fs.readFileSync(__dirname+'/index.in.html','utf8').matchAll(/^\/\*([A-Z]+)\*\/$/gm)].map(m=>m[1].toLowerCase()).filter(p=>p!=='assets');
  const seen=new Map(),twice=[];
  for(const part of parts){const file=(part==='control'?'controls':part==='live'?'performance':part)+'.js';
    for(const m of fs.readFileSync(__dirname+'/'+file,'utf8').matchAll(/^function ([\w$]+)/gm)){if(seen.has(m[1]))twice.push(m[1]+' in '+seen.get(m[1])+' and '+file);else seen.set(m[1],file)}}
  assert(parts.length>=12,'parts: '+parts);assert.deepEqual(twice,[]);
});

test('pass 26: FB GAIN: the loop camera\'s gain past unity; runs away while it is up, dies away when it comes down; off, as before',async()=>{
  const frag=require('fs').readFileSync(__dirname+'/analog.frag','utf8');
  // 0 leaves both loops exactly as they were: every use of the gain is behind fbGain>0.
  assert(/vec3 echo=clamp\(fbGain>0\.\?last\*fbPass\(\):last,0\.,1\.\);/.test(frag),'the looks\' feedback: unchanged at 0');
  assert(/loop=\(fbGain>0\.\?min\((\(\.0625\*texture2D\(history,q-dx\)\.rgb\+\.875\*texture2D\(history,q\)\.rgb\+\.0625\*texture2D\(history,q\+dx\)\.rgb\)\*trail)\*fbPass\(\),1\.\)\s*:\1\)\s*\/\/[^\n]*\n\s*\+step\(trail/.test(frag),
    'PAINT\'s loop: unchanged at 0; the gain acts on what comes back, before the rounding, so the rounding noise is not amplified');
  // The shader's own constants: 1 at 0, 1.6 at 70, 4.8 at 100 a pass, to the power of the frame's length in passes.
  assert(frag.includes('float o=max(0.,(fbGain-.7)/.3);')&&frag.includes('return pow((1.+.6*min(fbGain/.7,1.))*(1.+2.*o*o),frameStep);'));
  assert.equal((frag.match(/fbPass\(\)/g)||[]).length,3,'defined once, used twice');
  assert(frag.indexOf('float fbPass()')<frag.indexOf('vec3 painted('),'defined before PAINT uses it');
  // The gain a pass (frameStep 1), as the shader has it: 1 at 0, 1.6 at 70, 4.8 at 100; and a frame twice as long is two passes.
  const pass=(x,step=1)=>{const o=Math.max(0,(x-.7)/.3);return Math.pow((1+.6*Math.min(x/.7,1))*(1+2*o*o),step)};
  assert.equal(pass(0),1);assert(Math.abs(pass(.7)-1.6)<1e-9&&Math.abs(pass(1)-4.8)<1e-9&&Math.abs(pass(.5,2)-pass(.5)**2)<1e-12);
  // The loop as the shader runs it, on a level: below 1/G of the mix it settles; above, it runs to the clip; turned down it dies away.
  const run=(level,mix,gains)=>{let h=0;const out=[];for(const g of gains){h=Math.min(1,Math.max(0,(1-mix)*level+mix*Math.min(1,h*g)));out.push(h)}return out};
  const up=run(.3,.9,[...Array(40).fill(pass(.85)),...Array(40).fill(1)]);
  // At the clip what comes back is all white, and the mix still lets the picture in under it: (1-mix)*level+mix.
  assert(Math.abs(up[39]-(.1*.3+.9))<1e-6,'runs away to the clip: '+up[39]);{const low=run(.2,.7,Array(60).fill(pass(.2)))[59];assert(low>.3&&low<.4,'with the gain under 1/mix it settles, brighter, short of the clip: '+low)}assert(Math.abs(up[79]-.3)<.01,'and comes back to the picture: '+up[79]);
  // The app: the uniform, MIDI, banks.
  const port={};
  const {el,frame,state,uniform,read}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  assert.equal(uniform.fbGain,0,'off');
  el.fbGain.value='85';el.fbGain.oninput({target:el.fbGain});frame(t+=33);assert(Math.abs(uniform.fbGain-.85)<1e-9);
  // A still picture makes no pass: its redraws (a slider moved while paused) have no gain, so the loop holds.
  el.play.click();for(let i=0;i<3;i++){el.fbGain.value=String(86+i);el.fbGain.oninput({target:el.fbGain});frame(t+=33);assert.equal(uniform.fbGain,0,'paused: no gain')}
  el.play.click();frame(t+=33);frame(t+=33);assert(Math.abs(uniform.fbGain-.88)<1e-9,'playing again, the gain is back');
  await el.midi.onclick();const send=(at,...data)=>port.onmidimessage({data,timeStamp:at});
  el.binding.value='fbGain';el.learn.click();send(1000,176,41,64);send(1100,176,41,127);frame(t+=33);assert.equal(state().fbGain,100,'FB GAIN learns as a CC');
  el.storeA.click();const m=read('model');const bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.fbGain,100);
  const bad=JSON.parse(m.serialize());bad.slots.A.fbGain=101;assert.throws(()=>m.restore(JSON.stringify(bad)),'past 100 is refused');
  bank.version=23;m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().fbGain,0,'older banks load it at 0');
});

test('pass 27: FIELDS +1 FRAME: while fields take longer than a draw, one the thread was too busy for waits and is sent as it comes back, read two ticks ahead; ON TIME and a quick thread as before',async()=>{
  const {signalThread}=require('./signal.js');
  // The thread on its own: each field's round trip is timed, and onfree is called as each comes back.
  {let w;global.Worker=class{constructor(){w=this}postMessage(){}};global.URL=URL;global.Blob=Blob;
   try{const t=signalThread();let freed=0;t.onfree=()=>freed++;assert(t.threaded);
     t.submit(new Uint8ClampedArray(752*240*4),{},0,{});assert(t.busy);w.onmessage({data:{gen:0,screen:new Uint8ClampedArray(4),sweep:new Float32Array(3)}});
     assert(!t.busy);assert.equal(freed,1);assert(t.trip>=0&&t.trip<1e3);
   }finally{delete global.Worker}}
  assert(/<select id="fieldQueue"[^>]*><option value="0" selected>ON TIME<\/option><option value="1">\+1 FRAME<\/option><\/select>/.test(html),'FIELDS opens ON TIME');
  // The app, with a thread that returns each field `late` ms after it was sent, in time order with the draws (every 33 ms).
  const run=async(late,queue)=>{
    let now=0,t=0,worker=null,inflight=null,drawing=false;const sent=[],beatAt=new Map();
    class Worker{constructor(){worker=this}postMessage(m){if(m.rgba){m.direct=drawing;sent.push(m);inflight={m,due:now+late}}}}
    const {el,frame,read}=mock(undefined,{},{Worker,performance:{now:()=>now}});await settle();
    el.fieldQueue.value=queue;el.vhs.click();el.play.click();el.snow.value='30';el.snow.oninput({target:el.snow});el.colourRate.value='3';el.colourRate.onchange();
    const back=()=>{const {m}=inflight;inflight=null;worker.onmessage({data:{gen:m.gen,screen:new Uint8ClampedArray(736*240*4),sweep:new Float32Array(3+240)}})};
    const until=T=>{while(inflight&&inflight.due<=T){now=inflight.due;back()}};
    const draw=()=>{const T=t+33;until(T);t=T;now=T;drawing=true;frame(T);drawing=false;beatAt.set(read('fxTime'),read('beatPosition()'))};
    return {el,read,draw,sent,beatAt,late:x=>late=x,hold:()=>{const q=inflight;inflight=null;return ()=>{inflight=q;until(Infinity)}}};
  };
  const tick=126/60*.033;
  for(const [late,queue,rate] of [[45,'1',[20,24]],[45,'0',[14,16]],[12,'1',[29,31]],[12,'0',[29,31]]]){
    const a=await run(late,queue);for(let i=0;i<20;i++)a.draw();
    const n=a.sent.length;for(let i=0;i<60;i++)a.draw();const got=(a.sent.length-n)/2;
    assert(got>=rate[0]&&got<=rate[1],late+' ms, FIELDS '+queue+': '+got+' fields a second');
    // Each field's knobs are read a tick ahead of its draw, or two for one that waited (sent as the thread came back).
    for(const m of a.sent.slice(n)){const ahead=(m.p.colourStep-a.beatAt.get(m.t))/tick;assert(Math.abs(ahead-(m.direct?1:2))<1e-6,late+' '+queue+': '+ahead)}
    assert.equal(a.sent.slice(n).some(m=>!m.direct),queue==='1'&&late>33,'only a slow thread on +1 FRAME waits');
  }
  // On +1 FRAME, slow: a waiting field keeps its own draw's knobs, effect time and RF gap; it goes with ON TIME, a resize
  // and a reset.
  const a=await run(45,'1');for(let i=0;i<20;i++)a.draw();
  let resume=a.hold();a.draw();a.el.snow.value='60';a.el.snow.oninput({target:a.el.snow});const t1=a.read('fxTime'),s1=a.sent.at(-1).p.snow;
  a.read('retune=7');resume();const q=a.sent.at(-1);
  assert(!q.direct&&q.t===t1&&q.p.snow===s1,'its own draw\'s knobs and time');assert.equal(q.g.gap,0,'a cut after it began to wait is not on it');assert.equal(a.read('retune'),7,'but kept for the next draw');
  a.read('retune=0');
  for(const [what,act] of [['ON TIME',()=>a.el.fieldQueue.value='0'],['a resize',()=>a.read('gpu.resize()')],['BYPASS',()=>a.el.bypass.click()]]){
    for(let i=0;i<6;i++)a.draw();resume=a.hold();a.draw();const k=a.sent.length;act();resume();
    assert(a.sent.length===k||a.sent.at(-1).direct,what+': the waiting field is not sent');
    a.el.fieldQueue.value='1';if(what==='BYPASS')a.el.bypass.click();
  }
  // A stall (one slow return) does not make a quick thread wait: the quickest of the last four returns counts.
  const c=await run(12,'1');for(let i=0;i<20;i++)c.draw();c.late(60);c.draw();c.draw();c.late(12);const k=c.sent.length;for(let i=0;i<10;i++)c.draw();
  assert(c.sent.slice(k).every(m=>m.direct),'one stall: nothing waits');
});

test('READY presets: built in after the saved ones, light to destroyed; never loaded at the start; each a look and its controls, over defaults; not stored or deleted',async()=>{
  const {el,frame,state,read}=mock();await settle();el.edit.click();   // PRO's controls
  const fresh=state();assert.equal(fresh.wet,0,'the instrument opens clean: no READY preset is loaded');
  const list=read('readyLooks.map(r=>r[0]).join()');assert.equal(list,'BEND LIGHT,BEND HARD,BEND OUT,BEND GREY,RF BEAT,BEND + RF,FEEDBACK FLOOD,PAINT FLOOD,DESTROYED');
  assert.equal(el.library.value,'R:BEND LIGHT','with nothing saved, the first READY preset is chosen in the menu');
  assert.equal(el.deleteLook.disabled,true,'a READY preset cannot be deleted');assert.equal(el.loadLook.disabled,false);
  el.vhs.click();el.play.click();let t=0;for(;t<200;t+=33)frame(t);
  // Something carried across looks, on before: a READY preset sets it back to its default.
  read("model.adjust('camera',1);model.adjust('paint',1);refresh()");
  const n=read('readyLooks.length');
  for(let i=0;i<n;i++){
    const [name,look,set]=JSON.parse(read('JSON.stringify(readyLooks['+i+'])'));
    el.library.value='R:'+name;el.library.onchange();assert.equal(el.deleteLook.disabled,true);
    el.loadLook.click();frame(t+=33);const s=state();
    assert.equal(s.name,look,name);
    for(const [k,v] of Object.entries(set))assert.equal(s[k],v,name+' '+k);
    const base=JSON.parse(read("(model.select('"+look+"'),JSON.stringify(model.current()))"));
    for(const k of Object.keys(base))if(!(k in set))assert.equal(s[k],read('carried').includes(k)?read('ranges.'+k+'[2]'):base[k],name+': '+k+' is the look\'s own or the default');
    el.library.value='R:'+name;el.loadLook.click();
  }
  assert.equal(read('model.names().length'),0,'not stored');
  // Saved presets come first; they can still be deleted.
  el.patchName.value='MINE';el.saveLook.click();assert.equal(el.library.value,'P:MINE');assert.equal(el.deleteLook.disabled,false);
  assert.deepEqual(read('$("library").items.map(o=>o.value||o.label).join()'),'P:MINE,READY');
});

test('pass 29: ON THE BEAT: on BEAT or BAR, a source, a look, a scene, a preset and the set\'s switches are armed and land together on the line; OFF, paused and bypassed act at once',{skip:!data.clips.titleClip},async()=>{
  assert(/<select id="onBeat"[^>]*><option value="off" selected>OFF<\/option><option value="beat">BEAT<\/option><option value="bar">BAR<\/option><\/select>/.test(html),'ON THE BEAT opens OFF');
  const {el,ev,frame,read,videos}=mock();await settle();el.edit.click();   // PRO's controls
  let t=0;const draw=()=>frame(t+=33),pos=()=>read('beatPosition()'),look=()=>read('model.current().name');
  const key=k=>ev.keydown({key:k,target:{tagName:'CANVAS'},preventDefault(){},stopPropagation(){}});
  const frac=()=>pos()-Math.floor(pos()),mid=()=>{while(frac()<.3||frac()>.6)draw()};
  // Draws until the look is name; the counts before and at the draw it changed on.
  const until=(test,most=200)=>{for(let i=0;i<most;i++){const b=pos();draw();if(test())return [b,pos()]}assert.fail('did not land')};
  el.vhs.click();el.play.click();draw();draw();
  // OFF: everything at once, as before.
  el.tunnel.click();assert.equal(look(),'TUNNEL');el.strobe.click();assert(read('strobe.on'));el.strobe.click();assert.equal(read('armed.size'),0);
  el.onBeat.value='beat';el.onBeat.onchange();assert.match(el.note.textContent,/land on the next beat/);
  // Armed: shown as waiting (to assistive tech too); lands on the first draw at or after the next beat, not before.
  mid();let line=Math.ceil(pos());el.vhs.click();
  assert.equal(look(),'TUNNEL');assert.equal(el.vhs['data-armed'],'beat');assert.equal(el.vhs['aria-describedby'],'armedNote');
  assert.match(el.armedNote.textContent,/next beat/);assert.match(el.note.textContent,/^VHS: armed for the next beat/);
  let [b,a]=until(()=>look()==='VHS');assert(b<line&&a>=line,'on the line: '+b+' '+a+' '+line);
  assert.equal(el.vhs['data-armed'],'');assert.equal(el.vhs['aria-describedby'],'');
  // Pressed again: cancelled. A newer look replaces it.
  mid();el.tunnel.click();el.tunnel.click();assert.equal(read('armed.size'),0);assert.match(el.note.textContent,/TUNNEL: cancelled/);
  for(let i=0;i<40;i++)draw();assert.equal(look(),'VHS','a cancelled look never lands');
  mid();el.tunnel.click();el.tape.click();assert.equal(el.tunnel['data-armed'],'');assert.equal(el.tape['data-armed'],'beat');
  until(()=>look()!=='VHS');assert.equal(look(),'TAPE');
  // A press just after a line counts as on it (LATE): it lands on the next draw.
  until(()=>frac()<.069);el.vhs.click();draw();assert.equal(look(),'VHS','late press: at once');
  // Keyboard shortcuts and number keys arm as the buttons do; switches are armed one by one and land with the look.
  mid();line=Math.ceil(pos());key('s');key('p');key('2');
  assert(!read('strobe.on'));assert.equal(read('model.current().paint'),0);assert.equal(el.green['data-armed'],'beat');assert.equal(read('armed.size'),3);
  [b,a]=until(()=>look()==='GREEN');assert(b<line&&a>=line);assert(read('strobe.on'),'STROBE on the same draw');assert.equal(read('model.current().paint'),1,'PAINT on the same draw');
  key('s');key('p');until(()=>!read('strobe.on'));assert.equal(read('model.current().paint'),0);
  // BAR: the next bar line.
  el.onBeat.value='bar';el.onBeat.onchange();mid();line=4*Math.ceil(pos()/4+1e-9);el.vhs.click();assert.equal(el.vhs['data-armed'],'bar');
  [b,a]=until(()=>look()==='VHS');assert(b<line&&a>=line,'on the bar: '+b+' '+a+' '+line);assert.equal(line%4,0);
  // A preset is the one chosen when LOAD was pressed; a scene as stored.
  el.storeA.click();mid();el.library.value='R:BEND HARD';el.loadLook.click();el.library.value='R:BEND OUT';
  until(()=>read('model.current().bentSignal')>0);assert.equal(read('model.current().bentSignal'),70,'BEND HARD, as chosen at LOAD');
  mid();el.recallA.click();assert.equal(el.recallA['data-armed'],'bar');until(()=>read('model.current().bentSignal')===0);assert.equal(look(),'VHS');
  // A source cues at once and is cut in at the line, with a look armed with it on the same draw. One not ready by the
  // line takes them both on to the next line, and the note says so.
  el.onBeat.value='beat';el.onBeat.onchange();
  mid();const n=videos.length;el.titleClip.click();el.tunnel.click();const clip=videos[n];assert.equal(read('media')===clip,false);
  line=Math.ceil(pos());until(()=>pos()>=line);assert.notEqual(read('media'),clip);assert.equal(look(),'VHS','waits with the source');
  assert.match(el.note.textContent,/was not ready for the beat: it and what was armed with it lands on the next/);
  clip.onloadeddata();await settle();await settle();assert.notEqual(read('media'),clip,'ready, held for the line');assert.equal(read('armed.get("source").ready'),true);
  line=Math.ceil(pos()+1e-9);[b,a]=until(()=>read('media')===clip);assert(b<line&&a>=line);assert.equal(look(),'TUNNEL','the look on the same draw');
  // CH + pressed again is cancelled, and the next CH + is the same channel.
  mid();const ch=read('nextChannel');el.channel.click();el.channel.click();assert.equal(read('nextChannel'),ch);assert.equal(read('armed.size'),0);
  // Pausing drops what is armed (a cueing clip is let go, and never cut in later); paused, a choice acts at once.
  mid();const m=videos.length;el.gridClip.click();el.vhs.click();el.play.click();assert.equal(read('armed.size'),0);
  assert.equal(el.vhs['data-armed'],'');assert.equal(el.gridClip['data-armed'],'');
  videos[m].onloadeddata();await settle();await settle();assert.equal(read('media'),clip,'a dropped clip is never cut in');assert.equal(look(),'TUNNEL');
  el.vhs.click();assert.equal(look(),'VHS','paused: at once');el.play.click();draw();
  // BYPASS, RESET and the menu drop what is armed; bypassed, a choice acts at once.
  for(const [what,act,after] of [['BYPASS',()=>el.bypass.click(),()=>el.bypass.click()],['RESET',()=>el.reset.click(),()=>{}],['the menu',()=>{el.onBeat.value='bar';el.onBeat.onchange()},()=>{el.onBeat.value='beat';el.onBeat.onchange()}]]){
    mid();const was=look();el.liquid.click();act();assert.equal(read('armed.size'),0,what);after();
    for(let i=0;i<40;i++)draw();assert.notEqual(look(),'LIQUID',what+': dropped, not played late');
  }
  assert.match(el.note.textContent,/ON THE BEAT: .*next beat/);
  el.bypass.click();el.liquid.click();assert.equal(look(),'LIQUID','bypassed: at once');el.bypass.click();draw();
  // A tempo change while armed: the line is a beat of the count, reached at the new tempo.
  mid();line=Math.ceil(pos());el.vhs.click();el.bpm.value='63';el.bpm.onchange();const at=t;
  [b,a]=until(()=>look()==='VHS');assert(b<line&&a>=line);
  // The count put back past the line (a bar found, a TAP): it lands on the next line from there, not a bar later.
  mid();el.tunnel.click();const from=pos();read(`rebeat(false,0,${from-2.5})`);line=Math.ceil(pos());
  [b,a]=until(()=>look()==='TUNNEL');assert(b<line&&a>=line&&a<from-1,'retargeted: '+a+' '+from);
  el.bpm.value='126';el.bpm.onchange();
  // While the chain runs on its thread, a source lands a tick early, so its field is shown on the first draw at or after
  // the line; a look is drawn at once, and lands on that draw.
  {
    let worker=null,inflight=null;class Worker{constructor(){worker=this}postMessage(m){if(m.rgba)inflight=m}}
    const w=mock(undefined,{},{Worker});await settle();let T=0;
    const back=()=>{if(inflight){const m=inflight;inflight=null;worker.onmessage({data:{gen:m.gen,screen:new Uint8ClampedArray(736*240*4),sweep:new Float32Array(3+240)}})}};
    const d=(gap=33)=>{back();w.frame(T+=gap)},p=()=>w.read('beatPosition()');
    w.el.vhs.click();w.el.play.click();for(let i=0;i<4;i++)d();
    w.el.onBeat.value='beat';w.el.onBeat.onchange();while(p()%1<.3||p()%1>.6)d();
    const lead=w.read('leadBeats'),L=Math.ceil(p());assert(Math.abs(lead-126/60*.033)<1e-9,'a tick: '+lead);
    w.el.tape.click();let before;for(;;){before=p();d();if(w.read('model.current().name')==='TAPE')break}
    assert(p()>=L-1e-9&&before<L,'the first draw at or after the line: '+p()+' '+L);
    // A clip and a look together: the clip the draw before the line, the look on the first draw at or after it.
    {while(p()%1<.3||p()%1>.6)d();const L1=Math.ceil(p()),n=w.videos.length;w.el.gridClip.click();w.el.vhs.click();const clip=w.videos[n];
     clip.onloadeddata();await settle();await settle();
     for(;;){d();if(w.read('media')===clip)break}const at=p();assert(at<L1&&at+w.read('leadBeats')>=L1-1e-9,'the clip the draw before: '+at);
     assert.equal(w.read('model.current().name'),'TAPE','the look waits for the line');assert.equal(w.read('armed.size'),1);
     d();assert(p()>=L1-1e-9);assert.equal(w.read('model.current().name'),'VHS','the look on the first draw at or after it');assert.equal(w.read('armedLine'),null)}
    // A clip not ready by then waits for the next line, and stays armed for it until it is ready.
    while(p()%1<.3||p()%1>.6)d();const L2=Math.ceil(p()),n=w.videos.length;w.el.gridClip.click();const clip=w.videos[n];
    // A long draw just before the line (its lead is more than the next draw's distance), then short ones.
    while(p()<L2-.4)d();d((L2-.19-p())*60000/126);assert.equal(w.read('armedLine'),L2);
    d(50);assert.equal(w.read('armedLine'),L2+1,'pushed at the long draw');assert.match(w.el.note.textContent,/was not ready for the beat/);
    for(let i=0;i<6;i++){d(31);assert.equal(w.read('armedLine'),L2+1,'kept for the next line')}
    clip.onloadeddata();await settle();await settle();for(let i=0;i<3;i++)d();assert.notEqual(w.read('media'),clip,'held for its line');
    for(;;){d();if(w.read('media')===clip)break}const at=p();assert(at+w.read('leadBeats')>=L2+1-1e-9&&at<L2+1,'on the next line: '+at);
  }
});

test('pass 29 review: ON THE BEAT lands in the order pressed, as OFF would; switches come in with the first look; CLUB66 and DUSK take a late press; a jump past the line waits; AUTO FX and REC MOTION after a look come after it; a scene or preset as it was when pressed',{skip:!data.clips.titleClip},async()=>{
  const {el,ev,frame,read,videos}=mock();await settle();el.edit.click();   // PRO's controls
  let t=0;const draw=(gap=33)=>frame(t+=gap),pos=()=>read('beatPosition()'),look=()=>read('model.current().name');
  const key=k=>ev.keydown({key:k,target:{tagName:'CANVAS'},preventDefault(){},stopPropagation(){}});
  const frac=(s=1)=>pos()%s,mid=(s=1)=>{while(frac(s)<.3*s||frac(s)>.6*s)draw()};
  const until=(test,most=300)=>{for(let i=0;i<most;i++){draw();if(test())return pos()}assert.fail('did not land')};
  // From the clean opening (MIX 0), a switch pressed after the first look comes in with it.
  el.play.click();draw();el.onBeat.value='beat';el.onBeat.onchange();mid();el.vhs.click();key('s');
  assert.equal(read('armed.size'),2,'STROBE armed with the first look');until(()=>look()==='VHS');assert(read('strobe.on'));key('s');until(()=>!read('strobe.on'));
  // In the order pressed: PAINT then RECALL of a scene with PAINT on gives PAINT on, as with OFF.
  el.onBeat.value='off';el.onBeat.onchange();el.paint.click();el.storeA.click();el.paint.click();assert.equal(read('model.current().paint'),0);
  el.onBeat.value='beat';el.onBeat.onchange();mid();el.paint.click();el.recallA.click();until(()=>!read('armed.size'));
  assert.equal(read('model.current().paint'),1,'PAINT, then the scene: on');
  // A scene as stored when RECALL was pressed; a preset as saved when LOAD was pressed, even if saved over or deleted.
  el.paint.click();until(()=>read('model.current().paint')===0);el.storeA.click();mid();el.recallA.click();
  read("model.adjust('trail',77)");el.storeA.click();assert.equal(read('armed.size'),1);until(()=>!read('armed.size'));assert.notEqual(read('model.current().trail'),77,'the scene as it was');
  read("model.adjust('bentSignal',40)");el.patchName.value='MINE';el.saveLook.click();el.tunnel.click();until(()=>look()==='TUNNEL');
  mid();el.library.value='P:MINE';el.loadLook.click();read("model.forget('P:MINE')");until(()=>look()==='VHS');assert.equal(read('model.current().bentSignal'),40);
  // CLUB66 and DUSK are ready at once: a press just after a line lands on the next draw, and what is armed after it too.
  el.onBeat.value='bar';el.onBeat.onchange();until(()=>frac(4)<.069);el.demo.click();el.tape.click();draw();
  assert.equal(read('media'),null,'DUSK, late: at once');assert.equal(look(),'TAPE');
  // Armed, DUSK lets go of a clip still opening (opened with ON THE BEAT off), as it does at once.
  el.onBeat.value='off';el.onBeat.onchange();const n=videos.length;el.gridClip.click();el.onBeat.value='beat';el.onBeat.onchange();mid();el.ident.click();
  videos[n].onloadeddata();await settle();await settle();assert.notEqual(read('media'),videos[n],'the clip is let go');until(()=>read('media')===read('card'));
  // An armed file that cannot be decoded says so.
  mid();const f=videos.length;el.file.onchange({target:{files:[{name:'bad.mp4',type:'video/mp4'}]}});assert.match(el.note.textContent,/Choose another to replace it/);
  videos[f].onerror();assert.equal(read('armed.size'),0);assert.match(el.note.textContent,/Cannot decode that file/);
  // The count put forward past the line, or a stall over it: the next line, not off the beat.
  mid();let line=Math.ceil(pos());el.vhs.click();read(`rebeat(false,0,${line+.3})`);draw();assert.equal(look(),'TAPE','not off the beat');assert.equal(read('armedLine'),line+1);
  assert(until(()=>look()==='VHS')>=line+1);
  mid();line=Math.ceil(pos());el.tape.click();draw(400);assert.equal(look(),'VHS','a stall over the line');assert.equal(read('armedLine'),line+1);until(()=>look()==='TAPE');
  // AUTO FX and REC MOTION pressed after an armed look wait with it, and come after it: AUTO FX on, the recording kept.
  el.onBeat.value='bar';el.onBeat.onchange();mid(4);el.vhs.click();el.auto.click();assert(!read('auto'),'waits');assert.equal(el.auto['data-armed'],'bar');
  until(()=>look()==='VHS');assert(read('auto'),'AUTO FX on after the look');el.auto.click();assert(!read('auto'),'no look armed: at once');
  mid(4);el.recallA.click();key('m');assert.equal(read('motion.state'),'idle');until(()=>!read('armed.size'));assert.equal(read('motion.state'),'recording','REC MOTION after the scene');
  // A cued clip is checked as it is ready (a pixel read, about 30 ms of a WebKit draw), not on the draw it lands on.
  mid();const c=videos.length;read('globalThis.__reads=0;readable=(f=>i=>{__reads++;return f(i)})(readable)');el.spinClip.click();
  videos[c].onloadeddata();await settle();await settle();assert.equal(read('__reads'),1,'checked as it is ready');
  until(()=>read('media')===videos[c]);assert.equal(read('__reads'),1,'not again on the draw it lands on');
  // One that cannot be read is dropped as it is ready, and says so.
  mid();const u=videos.length;read('readable=()=>false');el.titleClip.click();videos[u].onloadeddata();await settle();await settle();
  assert.equal(read('armed.size'),0);assert.match(el.note.textContent,/Cannot read that file/);assert.equal(read('media'),videos[c]);
  // The armed line is dark on a control lit in the accent.
  assert.match(html,/#bypass\[aria-pressed=true\],\.bank button\[aria-pressed=true\],#receiver\[aria-pressed=true\]\{--armed:#090909/);
});

test('bumpers: ANALOG_BUMPERS makes each MP4 in a local folder a source button, in the order of its number and named without it, in B\'s menu and on CH +; without it the page has none; never written into the repository',async()=>{
  const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'bumpers-'));
  for(const [name,bytes] of [['2 TWO.mp4','two'],['10 TEN.mp4','ten'],['1 ONE.MP4','one'],['notes.txt','no'],['3 A&B .mp4','ab'],['._1 ONE.mp4','mac'],
    ['3D TITLE.mp4','3d'],['zeta.mp4','z'],['Alpha.mp4','a']])fs.writeFileSync(path.join(dir,name),bytes);
  fs.mkdirSync(path.join(dir,'4 DIR.mp4'));
  const env={...process.env,ANALOG_BUMPERS:dir},guard=path.join(__dirname,'bumper-guard-test.html');
  let page,refused;
  try{
    page=execFileSync('python3',['-c','from build import build;print(build())'],{encoding:'utf8',maxBuffer:40000000,env});
    // Built as a page into the repository, it is refused, and nothing is written.
    try{execFileSync('python3',['build.py',guard],{env,stdio:'pipe'})}catch(e){refused=String(e.stderr)}
  }finally{fs.rmSync(dir,{recursive:true});const made=fs.existsSync(guard);if(made)fs.rmSync(guard);assert(!made,'written into the repository')}
  assert.match(refused,/outside the repository/);
  assert(!/bumper|BUMPERS/.test(html),'none without it, and no trace of the slot');
  const rack=page.match(/<div class="tools" id="clipRack" hidden>.*?<\/div>/)[0];
  const labels=['ONE','TWO','A&amp;B','TEN','3D TITLE','Alpha','zeta'];
  assert.match(rack,new RegExp('<button id="spinClip" hidden>SPIRAL</button>'+labels.map((l,i)=>`<button id="bumper${i+1}" hidden>${l}</button>`).join('')+'</div>$'));
  const clips=JSON.parse(page.split('const assets=')[1].split(';\n')[0]).clips,keys=labels.map((_,i)=>'bumper'+(i+1));
  assert.deepEqual(Object.keys(clips).slice(-7),keys);
  // Each rides outside the script, in an inert element: inside it, they added about 50 MB to WebKit's page process.
  assert.equal(clips.bumper2,'#bumper2Data');
  assert(page.split('<script>\n')[0].includes('<script type="application/octet-stream" id="bumper2Data">'+Buffer.from('two').toString('base64')+'</script>'));
  assert(!page.split('<script>\n')[1].includes('data:video/mp4;base64,'+Buffer.from('two').toString('base64')));
  // As the page starts, each is read once into the data URL the built-in clips play from, and its element let go.
  const {el,read,videos}=mock(undefined,{},{},page);await settle();
  const url=bytes=>'data:video/mp4;base64,'+Buffer.from(bytes).toString('base64');
  assert.deepEqual(keys.map(k=>read('assets.clips.'+k)),['one','two','ab','ten','3d','a','z'].map(url));
  assert.equal(el.bumper2Data,undefined);
  // The page plays them as it plays the built-in clips: their buttons, B's menu, CH +.
  assert.equal(el.bumper1.hidden,false);el.bumper3.click();assert.equal(videos.at(-1).src,url('ab'));
  el.vhs.click();el.bSource.value='bumper5';el.bSource.onchange();assert.equal(videos.at(-1).src,url('3d'));
  // A copy of the page saved as it ran has the list but not the data: that clip is left out, and the rest plays.
  const saved=mock(undefined,{},{},page.replace(/<script type="application\/octet-stream" id="bumper2Data">[^<]*<\/script>/,''));await settle();
  assert.equal(saved.read('assets.clips.bumper2'),undefined);assert.notEqual(saved.el.bumper2.hidden,false,'never shown');assert.equal(saved.el.bumper3.hidden,false);
  assert(!Array.from(saved.read('channels')).includes('bumper2'));assert(!saved.el.bSource.options.some(o=>o.value==='bumper2'));
  assert(el.bSource.options.some(o=>o.value==='bumper7'));
  assert.deepEqual(Array.from(read('channels')).slice(-8,-1),keys);assert.equal(read('channels').at(-1),'synth','then SYNTH');
});

// The audio pass: what BASS, MIDS and HATS hear (listen.js), the live tempo, and SOURCE (TRACK, LIVE INPUT, MASTER BUS).
const listenSpec=(rate=48000,N=2048)=>({bass=-150,mids=-150,hats=-150,floor=-150,jitter=0,seed={s:7}})=>{
  const s=new Float32Array(N),hz=rate/(2*N),rnd=()=>(seed.s=(seed.s*16807)%2147483647)/2147483647-.5;
  for(let i=0;i<N;i++){const f=i*hz;let v=floor;if(f>=30&&f<180)v=Math.max(v,bass);if(f>=250&&f<2000)v=Math.max(v,mids);if(f>=4600&&f<9600)v=Math.max(v,hats);s[i]=v+jitter*rnd()}
  return s;
};
// A 126 BPM groove at 30 frames a second, as spectra: a kick (and, given, a sustained bassline under it), hats on the offbeat.
function groove({level=0,sustained=false,seconds=20,fps=30}={}){
  const out=[],spec=listenSpec(),seed={s:11};
  for(let i=0;i<seconds*fps;i++){
    const t=i/fps,ph=(t*126/60)%1,kick=Math.exp(-ph*126/60/.09);
    const bass=10*Math.log10(10**((level-12+40*Math.log10(kick+1e-6)/2)/10)+(sustained?10**((level-16)/10):0));
    const hat=Math.exp(-Math.abs(ph-.5)*126/60/.03);
    out.push({t,ph,s:spec({bass,mids:level-30+20*Math.log10(kick+1e-3)/2,hats:level-40+20*Math.log10(hat+1e-4)/2,floor:level-90,jitter:2,seed})});
  }
  return out;
}
// Spectra whose whole-band onset (the mean rise, dB, 30 Hz to 16 kHz, that the gate reads) is r each frame: alternate
// bins move against each other, so half of them rise by 2r and the level stays put.
function onsetFrames(rs,{level=-40}={}){
  const N=2048,hz=48000/(2*N);let x=0;
  return rs.map(r=>{x+=x>0?-2*r:2*r;const s=new Float32Array(N).fill(level);for(let i=Math.ceil(30/hz);i<Math.ceil(16000/hz);i++)s[i]=level+(i%2?x:-x);return s});
}
// Two onsets a beat at 126 BPM (one every 7 frames at 30 a second), the rest a steady rise below them, set so the
// onsets stand c above their average as they land (c times 0.94 just before the next).
const onsetBeats=(c,seconds=30)=>{const b=(7/c-1)/6;return Array.from({length:30*seconds},(_,t)=>t%7?b:1)};
function listenRun(frames,o){const {listener,listenDefaults}=require('./listen.js');const L=listener();return frames.map(f=>({...f,...L.step(f.s,48000,1/30,{...listenDefaults,...o})}))}
function kickRatio(run,key){
  const at=[],before=[];for(const f of run.slice(120)){if(f.ph<.12)at.push(f[key]);else if(f.ph>.85)before.push(f[key])}
  const m=a=>a.reduce((x,y)=>x+y,0)/a.length;return {at:m(at),before:m(before),pinned:run.slice(120).filter(f=>f[key]>=.99).length/(run.length-120)};
}
test('listen: the kick stands clear of the level between kicks, over a sustained bassline too; never pinned; hot and quiet alike',()=>{
  for(const sustained of [false,true]){
    const hot=kickRatio(listenRun(groove({level:0,sustained})),'bass'),low=kickRatio(listenRun(groove({level:-30,sustained})),'bass');
    for(const r of [hot,low]){assert(r.at>=2*r.before,'kick '+r.at.toFixed(2)+' before the next '+r.before.toFixed(2)+(sustained?' (sustained)':''));assert(r.pinned<.1,'pinned '+r.pinned)}
    assert(Math.abs(hot.at-low.at)<.25*hot.at,'-30 dB moves as the hot loop does: '+low.at.toFixed(2)+' vs '+hot.at.toFixed(2));
  }
  // HATS on the offbeat, not the kick.
  const h=listenRun(groove({}));let on=0,off=0;for(const f of h.slice(120)){if(Math.abs(f.ph-.5)<.08)on+=f.hats;else if(f.ph<.2)off+=f.hats}assert(on>3*off,'hats '+on+' vs '+off);
  // LEVEL on a sustained bassline stays up between kicks; HIT does not.
  const lv=kickRatio(listenRun(groove({sustained:true}),{response:{bass:'level'}}),'bass'),hit=kickRatio(listenRun(groove({sustained:true}),{response:{bass:'hit'}}),'bass');
  assert(lv.before>3*hit.before,'level between kicks '+lv.before.toFixed(2)+', hit '+hit.before.toFixed(2));
});
test('listen: an ordinary beat reaches 0.7 and more, hot and quiet, over a sustained bassline too; under 10% pinned',()=>{
  // The aim (from the six real clips): the median beat's peak at least 55 on a real set and 70 on the loop. At 1.2 of
  // the onset's peak and the level over 1.12 this groove's median beat peaked at 0.59 (0.38 over a bassline).
  for(const level of [0,-30])for(const sustained of [false,true]){
    const run=listenRun(groove({level,sustained})).slice(120),w={};
    for(const f of run){const j=Math.floor(f.t*126/60);w[j]=Math.max(w[j]||0,f.bass)}
    const q=Object.values(w).slice(0,-1).sort((a,b)=>a-b),pinned=run.filter(f=>f.bass>=.99).length/run.length;
    assert(q[q.length>>1]>=.7,`median beat ${q[q.length>>1].toFixed(2)} at ${level} dB${sustained?', sustained':''}`);assert(pinned<.1,'pinned '+pinned);
  }
  // LEVEL at the band's own running peak is full (it was held to 0.89).
  const lv=listenRun(groove({}),{response:{bass:'level'},sharp:1}).slice(120);assert(Math.max(...lv.map(f=>f.bass))>.99);
});
test('listen: the gate holds through a busy passage (onsets 1.23 to 1.32 above their average) and shuts on a steady one; 1.45 to 1.55 does not open it',()=>{
  const {listener,listenDefaults}=require('./listen.js');
  const go=(frames,L)=>frames.map(s=>{const r=L.step(s,48000,1/30,listenDefaults);return {gate:r.gate,crest:L.crest}});
  // Open on the groove, then a passage like a real set's busiest (measured 1.1 to 1.3 between hits): at a close of
  // 1.35 it shut after 11 s; it holds.
  let L=listener();go(groove({seconds:6}).map(f=>f.s),L);const busy=go(onsetFrames(onsetBeats(1.32)),L),late=busy.slice(-300);
  assert(late.every(f=>f.crest>1.2&&f.crest<1.35),'the passage: '+Math.min(...late.map(f=>f.crest)).toFixed(3)+' to '+Math.max(...late.map(f=>f.crest)).toFixed(3));
  assert(busy.every(f=>f.gate>.9),'held: '+Math.min(...busy.map(f=>f.gate)).toFixed(2));
  // A steady onset (as steady noise: 1.0) shuts it within a second.
  const steady=go(onsetFrames(Array(300).fill(.7)),L);assert(steady.findIndex(f=>f.gate<.5)<30&&steady.at(-1).gate<.01);
  // Shut, onsets standing 1.45 to 1.55 above their average (hum with hiss measured up to 1.40) do not open it; 1.9 does.
  L=listener();go(onsetFrames(Array(180).fill(.7)),L);const mid=go(onsetFrames(onsetBeats(1.55)),L);
  assert(mid.slice(-300).every(f=>f.crest>1.4&&f.crest<1.6)&&mid.every(f=>f.gate<.01),'1.55 stays shut');
  L=listener();go(onsetFrames(Array(180).fill(.7)),L);const hi=go(onsetFrames(onsetBeats(1.9)),L);assert(hi.findIndex(f=>f.gate>.5)<60,'1.9 opens it within 2 s');
});
test('listen: a sound starting from silence (a track loaded, a source chosen) opens the gate within 2 s and hits at once; steady noise from silence does not, nor as the analyser\'s window fills',()=>{
  // The frames after silence only set where the next rise from, until the analyser's window is full of sound. Counted,
  // their huge rises set the gate's averages and the bands' references, which held the gate shut for seconds and could
  // open it on noise as they unwound.
  // A bassline under the kick, started between kicks, as a real set starts: every band at full level at once.
  const spec=listenSpec(),silence=Array.from({length:30},()=>({s:spec({floor:-Infinity})}));
  for(const level of [0,-30])for(const quiet of [silence,silence.slice(0,1)]){
    const run=listenRun([...quiet,...groove({level,sustained:true,seconds:8}).slice(5)]).slice(quiet.length);
    const open=run.findIndex(f=>f.gate>.9);assert(open>=0&&open<60,`${level} dB: open at frame ${open}`);
    const w={};for(const f of run.slice(open)){const j=Math.floor(f.t*126/60-.01);w[j]=Math.max(w[j]||0,f.bass)}
    const q=Object.values(w).slice(1,-1).sort((a,b)=>a-b);assert(q[q.length>>1]>=.5,`${level} dB: the median beat once open ${q[q.length>>1].toFixed(2)} (0.19 when the start set the references)`);
  }
  const seed={s:9},noise=listenRun([...silence,...Array.from({length:600},()=>({s:spec({floor:-40,jitter:6,seed})}))]);
  assert(noise.every(f=>f.gate<.01),'noise from silence: '+Math.max(...noise.map(f=>f.gate)).toFixed(2));
  // As the browsers start a track: one frame just above nothing, still under the floor (-109 dB, its bins up by 1 dB),
  // then the window filling over three frames (-70, -44, -40.5 dB) before the noise is steady at -40. Counting the first
  // set the gate's averages near 0, and the window's 26 dB rise then stood 20 times above them: the gate opened.
  const s2={s:21},fill=listenRun([...silence,{s:spec({floor:-109})},...[-70,-44,-40.5].map(floor=>({s:spec({floor,jitter:6,seed:s2})})),
    ...Array.from({length:600},()=>({s:spec({floor:-40,jitter:6,seed:s2})}))]);
  assert(fill.every(f=>f.gate<.01),'noise as the window fills: '+Math.max(...fill.map(f=>f.gate)).toFixed(2));
  // Music the same way: counted, the window's rise set both averages to 26 dB and the gate stayed shut for seconds.
  const g=groove({sustained:true,seconds:8}).slice(5),up=[-30,-4,-.5].map((d,i)=>({s:g[i].s.map(v=>v+d)}));
  const music=listenRun([...silence,{s:spec({floor:-109})},...up,...g.slice(3)]).slice(31),opened=music.findIndex(f=>f.gate>.9);
  assert(opened>=0&&opened<60,'music as the window fills: open at frame '+opened);
  // A sound, silence, the sound again: the same.
  const back=listenRun([...groove({seconds:4}),...silence,...silence,...groove({seconds:6})]).slice(-180+60);assert(back.every(f=>f.gate>.9));
});
test('listen: held (the page has read a steady beat), a busy passage opens the gate the crest would not, and only silence shuts it',()=>{
  const {listener,listenDefaults}=require('./listen.js'),go=(frames,L,hold)=>frames.map(s=>L.step(s,48000,1/30,{...listenDefaults,hold}));
  // A busy passage from the start: onsets 1.32 above their average, under the 1.6 that opens the gate.
  const busy=onsetFrames(onsetBeats(1.32,20));
  assert(go(busy,listener(),false).every(f=>f.gate<.01),'not held: the crest never opens it');
  const L=listener(),held=go(busy,L,true);assert(held.findIndex(f=>f.gate>.9)<30&&held.slice(30).every(f=>f.gate>.9),'held: open within a second, and open throughout');
  // Silence, held: shut within 3 s (the slow level never quite reaches -110 on a muted feed), and the bands fall as they
  // do unheld, over the release: under 0.001 within half a second.
  const spec=listenSpec(),quiet=go(Array.from({length:120},()=>spec({floor:-Infinity})),L,true);
  assert(quiet[90].gate<.01,'silence shuts a held gate: '+quiet[90].gate.toFixed(2));assert(quiet.slice(15).every(f=>f.bass<.001&&f.mids<.001&&f.hats<.001));
  // The sound back, still held: open again.
  assert(go(busy.slice(0,60),L,true).at(-1).gate>.9);
});
test('listen: silence and steady room noise move nothing; music opens the gate',()=>{
  const spec=listenSpec(),seed={s:3};
  const silent=listenRun(Array.from({length:300},()=>({s:spec({floor:-Infinity})})));assert(silent.every(f=>f.bass===0&&f.mids===0&&f.hats===0));
  const room=listenRun(Array.from({length:600},()=>({s:spec({floor:-62,jitter:6,seed})})));
  assert(room.slice(60).every(f=>f.bass<.02&&f.hats<.02),'room noise: '+Math.max(...room.map(f=>Math.max(f.bass,f.mids,f.hats))));
  const music=listenRun(groove({level:-30}));assert(music.slice(120).some(f=>f.gate>.9),'the gate opens for a -30 dB loop');
});
test('listen: release to 10% in RELEASE; ATTACK slows the rise; SHARP and SENS',()=>{
  const {listener}=require('./listen.js'),spec=listenSpec();
  const hit=(o,n=40)=>{const L=listener(),out=[];
    // Music first, so the gate is open; then one hit and quiet.
    for(const f of groove({seconds:6}))L.step(f.s,48000,1/30,o);
    for(let i=0;i<n;i++){const s=spec({bass:i===0?-6:-60,mids:-60,hats:-70,floor:-90});L.step(s,48000,1/30,o);out.push(L.band('bass').env)}return out};
  const o={sens:1,attack:0,release:.167,sharp:1,response:{bass:'hit'}};
  const e=hit(o),peak=e[0],at=e[5];assert(peak>.5,'peak '+peak);assert(Math.abs(at/peak-.1)<.04,'5 frames (167 ms) on: '+(at/peak).toFixed(3)+' of the peak');
  const slow=hit({...o,attack:.1});assert(slow[0]<.5*peak,'attack 100 ms: '+slow[0].toFixed(2)+' vs '+peak.toFixed(2));
  const L=listener();let a,b;for(const f of groove({seconds:8})){a=L.step(f.s,48000,1/30,{...o,sharp:1});}
  const L2=listener();for(const f of groove({seconds:8}))b=L2.step(f.s,48000,1/30,{...o,sharp:3});assert(L.band('bass').env===L2.band('bass').env&&b.bass<=a.bass);
});
test('live tempo: 8 s windows every 2 s; two readings agree within 0.5% (three when far from the count); under the floor it holds; the beat must agree too',()=>{
  const {tempoFollower}=require('./listen.js');const f=tempoFollower();
  let t=0;const push=s=>{for(let i=0;i<s*30;i++){t+=1000/30;f.push(new Float32Array(1600),48000,t)}};
  push(7.9);assert.equal(f.take(t),null,'not 8 s yet');push(.2);const w=f.take(t);assert(w&&w.data.length===Math.round(8*12000)&&w.rate===12000&&w.length===8&&w.end===t);
  assert.equal(f.take(t+1000),null,'every 2 s');
  const win=end=>({end,length:8}),r=(bpm,c=12,first=.2)=>({bpm,confidence:c,first});
  assert.equal(f.read(r(126),126,win(10000)),null,'one reading is not enough');
  const two=f.read(r(126.3),126,win(12000));assert(two&&Math.abs(two.bpm-126.15)<1e-9,'two within 0.5%: their mean');
  assert.equal(f.read(r(5,3),126,win(14000)),null,'under the floor: held');
  assert.equal(f.read(r(132),126,win(16000)),null);assert.equal(f.read(r(131.9),126,win(18000)),null,'over 4% from the count: a third');
  assert(Math.abs(f.read(r(131.95),126,win(20000)).bpm-131.95)<.05);
  // The beat: a window ending 2 s later on the same grid agrees; one 0.45 of a beat out does not.
  const g=tempoFollower(),p=60/120;g.read(r(120,12,.1),120,win(10000));
  const ok=g.read(r(120,12,.1),120,win(12000));assert(ok.beat!=null,'the same grid');
  const out=g.read(r(120,12,.1+.45*p),120,win(14000));assert(out&&out.beat===null,'a beat out of step is not taken');
});
function liveMock({secure=true,protocol='file:',gum='ok',fetchSeq=[]}={}){
  const wires=[],streams=[],gumCalls=[],timers=[],fetches=[];
  class AC{constructor(){Object.assign(this,{state:'running',currentTime:0,sampleRate:48000,destination:{name:'destination'}})}
    resume(){return Promise.resolve()}
    node(name,more={}){const n={name,connect(t){wires.push([name,t.name]);return t},disconnect(t){wires.push([name,'x'])},...more};return n}
    createAnalyser(){return this.node('analyser',{fftSize:4096,frequencyBinCount:2048,getFloatFrequencyData(a){a.fill(-150)},getFloatTimeDomainData(a){a.fill(0)}})}
    createMediaElementSource(){return this.node('track')}
    createMediaStreamSource(s){return this.node('live',{stream:s})}
    createMediaStreamDestination(){return this.node('tap',{stream:{getAudioTracks:()=>[{}]}})}
    createBuffer(c,n,r){const d=new Float32Array(n);return {length:n,sampleRate:r,getChannelData:()=>d}}
    createBufferSource(){const n=this.node('bus',{start(at){n.at=at},stop(){}});return n}
  }
  const md={mode:gum,
    getUserMedia:async c=>{gumCalls.push(c);if(md.mode!=='ok')throw Object.assign(new Error(md.mode),{name:md.mode});
      const t={label:'Mixer record out',stop(){t.stopped=true}};const s={t,getAudioTracks:()=>[t],getTracks:()=>[t]};streams.push(s);return s},
    enumerateDevices:async()=>[{kind:'audioinput',deviceId:'default',label:'Default'},{kind:'audioinput',deviceId:'d1',label:'Mixer record out'},{kind:'audioinput',deviceId:'d2',label:'Built-in Microphone'}],
    addEventListener(k,f){md['on'+k]=f}};
  const fetch=async url=>{fetches.push(url);const next=fetchSeq.shift();if(!next)return new Promise(()=>{});return next()};
  class Audio{constructor(){Object.assign(this,{currentTime:0,paused:true,duration:15.238})}play(){this.paused=false;return Promise.resolve()}pause(){this.paused=true}load(){}removeAttribute(){}}
  const m=mock({mediaDevices:md},{AudioContext:AC,isSecureContext:secure,location:{protocol}},{fetch,Audio,setTimeout:(f,ms)=>{timers.push([f,ms]);return timers.length}});
  return {...m,wires,streams,gumCalls,md,timers,fetches};
}
const drain=async()=>{for(let i=0;i<30;i++)await settle()};
test('SOURCE: LIVE INPUT opens on the press, is analysed only, and the picture, look and count carry on through every switch',async()=>{
  const {el,read,frame,wires,streams,gumCalls,md}=liveMock();await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<600;t+=33)frame(t);
  assert.equal(gumCalls.length,0,'no input is asked for before LIVE INPUT is pressed');
  el.demoBeat.click();await drain();assert.equal(el.trackName.textContent,'126 / DUB LOOP');
  assert(wires.some(w=>w[0]==='track'&&w[1]==='destination'),'the track plays on its own path');assert(!wires.some(w=>w[0]==='analyser'&&w[1]==='destination'),'the analyser reaches no output');
  const look=JSON.stringify(read('model.current()')),b0=read('beatPosition()');
  el.source.value='live';el.source.onchange();await drain();
  assert.equal(JSON.stringify(gumCalls[0]),JSON.stringify({audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false}}),'the signal as it is, the system default');
  assert.match(el.note.textContent,/^LIVE INPUT: Mixer record out\. Analysed only, never played out/);
  assert(wires.some(w=>w[0]==='live'&&w[1]==='analyser'));assert(!wires.some(w=>(w[0]==='live'||w[0]==='analyser')&&w[1]==='destination'),'never to the speakers');
  assert.equal(read('sound'),null,'the track is let go');assert.equal(el.mode.value,'bass','SIMPLE: choosing the source is all it takes');
  for(let i=0;i<30;i++)frame(t+=33);
  const b1=read('beatPosition()');assert(b1>b0&&b1-b0<3,'the count runs on: '+b0.toFixed(2)+' to '+b1.toFixed(2));assert.equal(JSON.stringify(read('model.current()')),look,'the look is as it was');
  el.edit.click();assert.equal(read('source'),'live','PRO: the same source');assert.equal(el.byEar.hidden,false);assert.equal(el.bpmDouble.hidden,false);
  await drain();assert.equal(el.inputDevice.items.map(o=>o.value).join(),',d1,d2','PRO lists the inputs');
  el.perform.click();assert.equal(read('source'),'live');assert.equal(el.bpmDouble.hidden,true);assert.equal(el.byEar.hidden,true);
  // RECORD takes the live sound and says so.
  el.capture.click();assert.match(el.note.textContent,/with the live input's sound/);assert(wires.some(w=>w[0]==='analyser'&&w[1]==='tap'));assert.equal(el.source.disabled,true,'the source is held during a take');el.capture.click();
  // Unplugged: said, the beat runs on; plugged in again: back without asking.
  streams[0].t.onended();assert.match(el.note.textContent,/^LIVE INPUT lost: unplugged, or taken by another app\..*The beat runs on at \d+(\.\d)? BPM\./);assert(streams[0].t.stopped);
  const b2=read('beatPosition()');for(let i=0;i<30;i++)frame(t+=33);assert(read('beatPosition()')>b2+1.5,'the beat runs on');
  md.ondevicechange();await drain();assert.equal(gumCalls.length,2);assert.match(el.note.textContent,/^LIVE INPUT back: Mixer record out/);
  // PRO: another input; the one open is closed first.
  el.edit.click();el.inputDevice.value='d2';el.inputDevice.onchange();await drain();assert(streams[1].t.stopped);assert.equal(gumCalls[2].audio.deviceId.exact,'d2');el.perform.click();
  // Back to TRACK: the input is closed, the loop comes back with MOD as it is.
  el.source.value='track';el.source.onchange();await drain();
  assert(streams[2].t.stopped,'the input is stopped when the source changes');assert.equal(el.trackName.textContent,'126 / DUB LOOP');assert.equal(el.mode.value,'bass');
  assert(read('beatPosition()')>b2+1.5);
});
test('SOURCE: LIVE INPUT refused, missing or on a plain http page says so and the beat runs on',async()=>{
  for(const [gum,said] of [['NotAllowedError',/^LIVE INPUT refused: allow audio input/],['NotFoundError',/^No audio input found\. LIVE INPUT picks one up when it is plugged in\./]]){
    const {el,read,frame,md,gumCalls}=liveMock({gum});await settle();el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
    el.source.value='live';el.source.onchange();await drain();assert.match(el.note.textContent,said);assert.match(el.note.textContent,/The beat runs on at 126 BPM\.$/);
    assert.equal(read('source'),'live','no other source taken without saying so');
    const b=read('beatPosition()');for(let i=0;i<30;i++)frame(t+=33);assert(read('beatPosition()')>b+1.5);
    md.mode='ok';md.ondevicechange();await drain();
    if(gum==='NotFoundError'){assert.equal(gumCalls.length,2);assert.match(el.note.textContent,/^LIVE INPUT back/)}
    else assert.equal(gumCalls.length,1,'refused: not asked again until LIVE INPUT is chosen again');
  }
  const {el,gumCalls}=liveMock({secure:false});await settle();el.source.value='live';el.source.onchange();await drain();
  assert.match(el.note.textContent,/^LIVE INPUT needs a secure page \(https, or the file opened on this device\): on a plain http link the browser offers no input\./);assert.equal(gumCalls.length,0);
});
test('SOURCE: MASTER BUS from the helper: missing, refused and dropped feeds said once and retried; it comes back; never played out',async()=>{
  const pcm=n=>{const b=new Uint8Array(2*n+1);for(let i=0;i<n;i++){b[2*i]=0;b[2*i+1]=i%2?16:240}return b};
  const reply=(status,body)=>()=>Promise.resolve({status,ok:status===200,json:async()=>body,body:status===200?{getReader:()=>{const chunks=[pcm(2048),new Uint8Array(4096)];return {read:async()=>chunks.length?{value:chunks.shift(),done:false}:{done:true},cancel:async()=>{}}}}:null});
  const seq=[reply(503,{state:'no-feed'}),reply(503,{state:'bad-passphrase'}),reply(200),reply(200)];
  const {el,read,frame,wires,timers,fetches}=liveMock({protocol:'http:',fetchSeq:seq});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  el.source.value='bus';el.source.onchange();await drain();
  assert.equal(fetches[0],'bus','the page\'s own origin');assert.match(el.note.textContent,/^MASTER BUS: no feed: the station is not sending, or cannot be reached\. Retrying\. The beat runs on at 126 BPM\./);
  const wake=async()=>{const due=timers.filter(x=>x[1]>=1000);timers.length=0;for(const [f] of due)f();await drain()};
  await wake();assert.match(el.note.textContent,/^MASTER BUS: the feed refused the passphrase\. Retrying\./);
  await wake();assert.match(el.note.textContent,/^MASTER BUS: the feed dropped\. Retrying\./,'on, then dropped');
  assert(wires.some(w=>w[0]==='bus'&&w[1]==='analyser'));assert(!wires.some(w=>w[1]==='destination'),'never to the speakers');
  assert.equal(read('busCarry.length'),1,'an odd byte waits for the next chunk');
  const b=read('beatPosition()');for(let i=0;i<30;i++)frame(t+=33);assert(read('beatPosition()')>b+1.5,'the beat runs on');
  await wake();assert.equal(fetches.length,4,'it comes back');
  el.source.value='track';el.source.onchange();await drain();assert.equal(read('busNodes.length'),0,'let go');
  // However long the feed is away, the helper is asked at most 2 s apart, so its return is followed within about 2 s.
  {const down=()=>()=>Promise.resolve({status:503,ok:false,json:async()=>({state:'no-feed'}),body:null});
    const {el,timers}=liveMock({protocol:'http:',fetchSeq:Array.from({length:8},down)});await settle();el.tunnel.click();el.play.click();
    el.source.value='bus';el.source.onchange();await drain();const waits=[];
    for(let i=0;i<6;i++){const due=timers.filter(x=>x[1]>=1000);timers.length=0;waits.push(...due.map(x=>x[1]).filter(ms=>[1000,2000,4000,8000].includes(ms)));for(const [f] of due)f();await drain()}
    assert.deepEqual(waits,[1000,2000,2000,2000,2000,2000])}
  // Not served by the helper: said, and not asked again.
  for(const m of [liveMock({protocol:'file:'}),liveMock({protocol:'http:',fetchSeq:[reply(404,{})]})]){await settle();
    m.el.source.value='bus';m.el.source.onchange();await drain();assert.match(m.el.note.textContent,/^MASTER BUS needs the console opened from the bus helper on this Mac \(bus\.py prints the address\)\./);
    const asked=m.fetches.length;assert(asked<=1);for(const [f] of m.timers.splice(0))f();await drain();assert.equal(m.fetches.length,asked,'not asked again')}
});
test('live tempo in the app: readings set the BPM and draw the count onto the beat; PRO TAP takes over until AUTO BPM; ×2 and ÷2',async()=>{
  const {el,read,frame}=liveMock();await settle();el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  el.source.value='live';el.source.onchange();await drain();
  const heard=(bpm,first=.1)=>read(`tempoHeard({bpm:${bpm},confidence:12,first:${first}},{end:stamp,length:8})`);
  heard(128);assert.equal(read('bpmNow()'),126,'one reading');heard(128);assert.equal(read('bpmNow()'),128);assert.match(el.note.textContent,/^Tempo from the sound: 128 BPM\./);
  heard(128,.3);assert(Math.abs(read('phaseDebt'))<=.5,'a beat out of step with the last is not taken: '+read('phaseDebt'));heard(128,.3);
  const debt=read('phaseDebt');assert(Math.abs(debt)>.01&&Math.abs(debt)<=.5);
  for(let i=0;i<10;i++)frame(t+=33);assert(Math.abs(read('phaseDebt'))<Math.abs(debt),'drawn in a little at a time');
  // SIMPLE: TAP sets the beat and the follower carries on. PRO: it takes over until AUTO BPM.
  el.tap.click();assert.equal(read('byEar'),true);
  el.edit.click();el.tap.click();assert.equal(read('byEar'),false);assert.equal(el.byEar['aria-pressed'],'false');
  heard(120);heard(120);assert.notEqual(read('bpmNow()'),120,'held');
  el.perform.click();assert.equal(el.byEar.hidden,false,'SIMPLE shows AUTO BPM while PRO has the tempo');el.byEar.click();assert.equal(read('byEar'),true);assert.equal(el.byEar.hidden,true);
  // ×2 while following: readings are doubled from now on (174 read as 87).
  el.edit.click();heard(87);heard(87);assert.equal(read('bpmNow()'),128,'far from the count: a third reading');heard(87);assert.equal(read('bpmNow()'),87);el.bpmDouble.click();assert.equal(read('bpmNow()'),174);heard(87);assert.equal(read('bpmNow()'),174);assert.equal(read('byEar'),true);
  el.bpmHalf.click();assert.equal(read('bpmNow()'),87);
});
test('track tempo: no steady beat (noise) leaves the BPM and sets no grid; ×2 and ÷2 keep the grid\'s first beat and land on a bar',async()=>{
  let s=5;const noise=new Float32Array(22050*20).map(()=>(s=(s*16807)%2147483647)/2147483647-.5),pending=[];let pcm=noise,rate=22050;
  class OfflineAudioContext{decodeAudioData(){return new Promise(r=>pending.push(()=>r({length:pcm.length,sampleRate:rate,numberOfChannels:1,getChannelData:()=>pcm})))}}
  class Audio{constructor(){Object.assign(this,{currentTime:0,paused:true,duration:15.238})}play(){this.paused=false;return Promise.resolve()}pause(){this.paused=true}load(){}removeAttribute(){}}
  const {el,read}=mock(undefined,{OfflineAudioContext},{Audio});await settle();
  el.demoBeat.click();await drain();pending.shift()();await drain();
  assert.equal(read('grid'),null);assert.equal(+el.bpm.value,126);assert.match(el.note.textContent,/^No steady beat found in the track: the BPM stays at 126\./);
  const wav=Buffer.from(data.beat.split(',')[1],'base64'),at=wav.indexOf('data')+8,ch=wav.readUInt16LE(22);rate=wav.readUInt32LE(24);pcm=new Float32Array((wav.length-at)/2/ch);for(let i=0;i<pcm.length;i++)pcm[i]=wav.readInt16LE(at+2*ch*i)/32768;
  el.byEar.click();await drain();pending.shift()();await drain();assert(Math.abs(read('grid.bpm')-126)<.05,'AUTO BPM finds the track\'s tempo again');
  el.edit.click();const b=read('beatPosition()'),first=read('grid.first');el.bpmHalf.click();
  assert(Math.abs(read('grid.bpm')-63)<.03&&read('grid.first')===first&&read('gridBase')%4===0&&Math.abs(read('beatPosition()')-b)<=2);
  el.bpmDouble.click();assert(Math.abs(read('grid.bpm')-126)<.05);el.bpmDouble.click();assert.match(el.note.textContent,/out of range/);
});
test('review, pass 31: a stalled bus is said and retried; a suspended context piles nothing up; a busy input is retried and said; the lost input, not the next default; a beat placed lets go of the drawing-in; ×2 on a stopped track',async()=>{
  const pcm=n=>new Uint8Array(2*n);
  // The connection stays open and nothing comes: after 3 s it is a stalled feed, said, and asked for again.
  const hang=()=>Promise.resolve({status:200,ok:true,body:{getReader:()=>{let first=true;return {read:()=>first?(first=false,Promise.resolve({value:pcm(1024),done:false})):new Promise(()=>{}),cancel:async()=>{}}}}});
  const {el,read,frame,timers,fetches}=liveMock({protocol:'http:',fetchSeq:[hang,hang]});await settle();
  el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  el.source.value='bus';el.source.onchange();await drain();
  assert.match(el.note.textContent,/^MASTER BUS on/);
  const stalls=timers.filter(x=>x[1]===3000);assert(stalls.length>=1);timers.length=0;for(const [f] of stalls)f();await drain();
  assert.match(el.note.textContent,/^MASTER BUS: the feed stopped arriving\. Retrying\./);
  for(const [f] of timers.splice(0).filter(x=>x[1]>=1000&&x[1]!==3000))f();await drain();assert.equal(fetches.length,2,'asked for again');
  // Suspended (an interruption): the feed is let go, not scheduled to play all at once on resume.
  const n=read('busNodes.length');read("(ac.state='suspended',busFeed(new Uint8Array(4096)),busNodes.length)");assert.equal(read('busNodes.length'),n);
  read("ac.state='running'");
  // LIVE INPUT: an input busy at the moment it comes back is said, and tried again at the next change.
  {const {el,md,streams,gumCalls}=liveMock();await settle();el.tunnel.click();el.play.click();
    el.source.value='live';el.source.onchange();await drain();
    streams[0].t.onended();md.mode='NotReadableError';md.ondevicechange();await drain();
    assert.match(el.note.textContent,/^LIVE INPUT could not reopen \(NotReadableError\)\. It tries again when an input is plugged in or out\./);
    md.mode='ok';md.ondevicechange();await drain();assert.equal(gumCalls.length,3);assert.match(el.note.textContent,/^LIVE INPUT back/)}
  // The input lost is the one waited for: while it is gone, no other (the built-in microphone) is taken in its place.
  {const {el,md,streams,gumCalls}=liveMock();await settle();el.tunnel.click();el.play.click();
    const gum=md.getUserMedia;md.getUserMedia=async c=>{const s=await gum(c);s.t.getSettings=()=>({deviceId:'d1'});return s};
    el.source.value='live';el.source.onchange();await drain();
    const list=md.enumerateDevices;md.enumerateDevices=async()=>(await list()).filter(d=>d.deviceId!=='d1');
    streams[0].t.onended();md.ondevicechange();await drain();assert.equal(gumCalls.length,1,'not reopened on another input');
    md.enumerateDevices=list;md.ondevicechange();await drain();assert.equal(gumCalls.length,2);assert.equal(gumCalls[1].audio.deviceId.exact,'d1','the same input back')}
  // A TAP lets go of what the live tempo had left to draw in.
  {const {el,read,frame}=liveMock();await settle();el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
    el.source.value='live';el.source.onchange();await drain();
    read('phaseDebt=.4');el.tap.onpointerdown?.({isPrimary:true,button:0,timeStamp:t,preventDefault(){}});if(read('phaseDebt')!==0)el.tap.click?.();
    assert.equal(read('phaseDebt'),0)}
  // ×2 on a track stopped by the system (its count on the effect clock): the count goes on from where it was.
  {const {el,read,frame}=liveMock();await settle();el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
    read("grid={bpm:63,first:0};sound=new Audio();sound.paused=false;stall={count:10,at:clock-40,from:null}");
    const b=read('beatPosition()');read('scaleTempo(2)');const a=read('beatPosition()');assert(Math.abs(a-b)<.05,'from '+b.toFixed(2)+' to '+a.toFixed(2))}
});
test('live tempo: once on the beat, a move to the off-beat waits for a third agreeing reading; the first placement takes two',async()=>{
  const {el,read,frame}=liveMock();await settle();el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  el.source.value='live';el.source.onchange();await drain();read('tempoSet=126;rebeat(false)');
  // Readings of one sound whose beats fall on a fixed grid (C, every p), the window ending at the frame drawn.
  const p=60/126,C=read('stamp')/1000+.1;
  const heard=(shift=0)=>{const end=read('stamp')/1000,first=(((C-end+8+shift)%p)+p)%p;return read(`tempoHeard({bpm:126,confidence:12,first:${first}},{end:stamp,length:8}),phaseDebt`)};
  heard();heard();assert.equal(read('heardPhased'),true,'the first placement: two readings');
  for(let i=0;i<120;i++)frame(t+=33);assert(Math.abs(read('phaseDebt'))<1e-9,'drawn in');
  heard();assert(Math.abs(read('phaseDebt'))<.02,'on the beat: nothing to move');
  read('phaseDebt=0');
  heard(p/2);assert.equal(read('phaseDebt'),0);heard(p/2);assert.equal(read('phaseDebt'),0,'two in a row on the off-beat are held');
  const d=heard(p/2);assert(Math.abs(Math.abs(d)-.5)<.05,'the third moves the count: '+d);
  // A small move (a tenth of a beat) is taken on two, as before.
  read('phaseDebt=0');heard(0);heard(.1*p);const s=heard(.1*p);assert(Math.abs(s)>.05,'a small move: '+s);
});
test('SYNTH: the motion follows the beat count (the BPM with no sound), pushed x1 to x2.5 on a hit; never backward; silence settles it',()=>{
  const {synthMotion,synthPatches}=require('./synth.js'),{synthRanges}=require('./controls.js');
  const v={...Object.fromEntries(Object.entries(synthRanges).map(([k,r])=>[k,r[2]])),synthRate:50,synthPush:100};
  const none={bass:0,mids:0,hats:0},hit={bass:1,mids:0,hats:0};
  assert.deepEqual(Object.fromEntries(Object.keys(synthRanges).map(k=>[k,synthRanges[k][2]])),synthPatches.BARS,'the defaults are the first patch');
  for(const p of Object.values(synthPatches))assert.deepEqual(Object.keys(p).sort(),Object.keys(synthRanges).sort(),'a patch sets every knob');
  let m=synthMotion(),a=0;m.step(v,none,10,.033);
  for(let i=1;i<=40;i++)a=m.step(v,none,10+i/10,.033).phase;assert(Math.abs(a-1)<1e-9,'MOTION 50: a cycle a bar (4 beats), no sound: '+a);
  m=synthMotion();m.step(v,hit,10,.033);const b=m.step(v,hit,11,.033).phase;assert(Math.abs(b-.25*2.5)<1e-9,'PUSH 100 at full bass: x2.5');
  m=synthMotion();m.step({...v,synthPush:0},hit,10,.033);assert(Math.abs(m.step({...v,synthPush:0},hit,11,.033).phase-.25)<1e-9,'PUSH 0: x1');
  m=synthMotion();m.step(v,none,10,.033);const c=m.step(v,none,6,.033).phase;assert.equal(c,0,'a count put back: still, not backward');
  assert(Math.abs(m.step(v,none,20,.033).phase-.5)<1e-9,'a jump ahead: at most two beats');
  assert.equal(m.step(v,none,20,0).phase,m.step(v,none,20,0).phase,'paused: the same picture');
  m=synthMotion();m.step({...v,synthRate:0},none,0,.033);assert.equal(m.step({...v,synthRate:0},none,8,.033).phase,0,'MOTION 0: still');
  // Silence: BASS's zoom falls back over about a second (not at once), while the motion runs on at the BPM.
  m=synthMotion();let beat=0;const at=(h,dt=.033)=>m.step(v,h,beat+=dt*2.1,dt);
  const loud=at(hit).zoom;assert(Math.abs(loud-(1+.35*.4))<1e-9,'BASS 40 at full: 1.14');
  const z1=at(none,.1).zoom,z2=(at(none,.4),at(none,.5)).zoom,z3=(at(none,.5),at(none,.5)).zoom;
  assert(z1<loud&&z1>1.1,'not at once: '+z1);assert(z2<z1&&z2>1,'falling: '+z2);assert(z3-1<.01,'settled within about 2 s: '+z3);
  const before=at(none).phase;assert(at(none).phase>before,'the motion runs on');
  // MIDS reach WARP, HATS the noise, each in proportion; at 0 they reach nothing.
  m=synthMotion();const r=m.step({...v,synthMids:50,synthHats:50,synthWarp:0,synthNoise:0},{bass:0,mids:1,hats:1},0,.033);
  assert(Math.abs(r.field[1]-.2)<1e-9&&Math.abs(r.field[2]-.3)<1e-9,'MIDS 50 bends .2, HATS 50 lays .3');
  m=synthMotion();const q=m.step({...v,synthBass:0,synthMids:0,synthHats:0},{bass:1,mids:1,hats:1},0,.033);
  assert.deepEqual([q.zoom,q.field[1],q.field[2]],[1,0,0],'depths at 0: the sound reaches nothing but the push');
  // SIDES from an LFO (not whole) is drawn whole; a redraw with no time passing holds what was heard; reset hears nothing.
  assert.equal(synthMotion().step({...v,synthSides:5.6},none,0,.033).shape[0],6);
  m=synthMotion();const held=m.step(v,hit,0,.033).zoom;assert.equal(m.step(v,none,0,0).zoom,held,'paused: held');
  m=synthMotion();m.step(v,none,0,.033);assert.equal(m.step(v,hit,0,0).zoom,1,'a level with no time passing is not taken');
  m.reset();assert.equal(m.step(v,none,0,.033).zoom,1,'reset: nothing heard');
  // The noise's drift wraps at its period (256 cells), each axis on its own.
  m=synthMotion();let d=[0,0];for(let b=0;b<4000;b+=.5)d=m.step({...v,synthRate:100,synthPush:0},none,b,.033).drift;
  assert(d.every(x=>x>=0&&x<256));
});
test('SYNTH in the app: a source (button, B, CH +), ON THE BEAT; drawn only while chosen, in the draw, into the source canvas; patches; knobs kept across looks, in scenes, presets, MIDI, LFO and MOD',async()=>{
  const {el,frame,uniform,read,gl,videos}=mock();await settle();
  let t=0;const draw=(gap=33)=>frame(t+=gap);
  assert(/<button id="demo">DUSK<\/button><button id="synth">SYNTH<\/button><select id="synthPatch" aria-label="SYNTH patch" hidden><\/select>/.test(html));
  assert(/<option value="dusk">B: DUSK<\/option><option value="synth">B: SYNTH<\/option>/.test(html));
  // Not chosen: never drawn (no SYNTH uniform set), the menu hidden, the knobs not sent to the screen pass.
  el.play.click();for(let i=0;i<5;i++)draw();
  assert(!('s_phase' in uniform),'SYNTH not drawn until chosen');assert(el.synthPatch.hidden);assert(!('synthFreq' in uniform));
  // Chosen: drawn at each draw into the source canvas (A), from the top left of the screen's canvas, before the source
  // canvas goes up; then the program and viewport the screen pass uses are back, and the source's FX run once.
  let programs=0;const baseCanvas=read('base');
  gl.createProgram=()=>({program:++programs});gl.useProgram=x=>gl.log.push(['use',x]);gl.viewport=(...a)=>gl.log.push(['vp',...a]);
  gl.drawImage=(...a)=>{gl.draws.push(a);gl.log.push(['copy',...a.slice(1)])};gl.texImage2D=(...a)=>{gl.allocs.push([gl.unit,a]);if(a[5]===baseCanvas)gl.log.push('up')};
  read('globalThis.__fx=0;sourceFX=(f=>()=>{__fx++;f()})(sourceFX)');
  el.synth.click();assert.equal(read('media'),read('synth'));assert.equal(el.filename.textContent,'SYNTH');assert(!el.synthPatch.hidden);
  gl.draws.length=0;gl.log.length=0;draw();
  const [bw,bh]=[read('base.width'),read('base.height')],[W,H]=read('gpu.size()'),log=gl.log;
  assert.equal(programs,1,'linked when first drawn');assert.equal(read('__fx'),1,'the source FX, once');
  const start=log.findIndex(e=>e[0]==='use'&&e[1]?.program===1),back=log.findIndex((e,i)=>i>start&&e[0]==='use'),up=log.indexOf('up');
  assert(start>=0&&back>start&&log[back][1]===undefined,'the screen pass\'s program back');
  assert.deepEqual(log.slice(start,back).filter(e=>e[0]==='vp').at(-1)?.length?log.findLast((e,i)=>i<back&&e[0]==='vp').slice(1):null,[0,0,W,H],'its viewport back');
  // (The mock's screen buffer is 100 x 100: the picture is drawn a cell at a time, each placed at the top left.)
  const cells=[];let at=null;
  for(const e of log.slice(start,back)){if(e[0]==='vp')at=e.slice(1);else if(e==='draw')cells.push({vp:at});else if(e[0]==='copy'&&e[7]===e[3])cells.at(-1).copy=e.slice(1)}
  let area=0;for(const {vp,copy} of cells){
    const [sx,sy,w,h,x,y]=copy;assert.deepEqual([sx,sy],[0,0]);assert.deepEqual(vp,[-x||0,100-bh+y,bw,bh],'the cell at the top left');area+=w*h;
    assert(w<=100&&h<=100&&x+w<=bw&&y+h<=bh);
  }
  assert.equal(area,bw*bh,'the cells cover the picture');assert(up>back,'drawn before the source canvas goes up');assert.equal(typeof uniform.s_phase,'number');
  assert.deepEqual(uniform.s_size,[bw,bh]);
  // A buffer within a tenth of the picture: drawn at its size and scaled up, in one copy.
  el.screen.width=760;el.screen.height=428;gl.draws.length=0;gl.log.length=0;draw();
  const ones=gl.draws.filter(a=>a[0]===el.screen);assert.deepEqual(ones.map(a=>a.slice(1)),[[0,0,760,427,0,0,bw,bh]]);
  assert.deepEqual(gl.log.find(e=>e[0]==='vp'),['vp',0,1,760,427]);el.screen.width=el.screen.height=100;
  // frameInto leaves SYNTH's picture where it drew it.
  let fills=0;gl.fillRect=()=>fills++;gl.draws.length=0;read('frameInto(bPixels,synth,768,432,752,240)');
  assert.equal(gl.draws.length+fills,0,'not blanked');delete gl.fillRect;
  assert.deepEqual(uniform.s_osc.slice(0,1),[.5*2**3],'FREQ 40: 4 cycles a height');
  const p0=uniform.s_phase;for(let i=0;i<10;i++)draw();assert.notEqual(uniform.s_phase,p0,'it moves on the count');
  // Patches: each sets SYNTH's knobs; moved off, CUSTOM.
  assert.deepEqual((el.synthPatch.options||[]).map(o=>o.value),['BARS','RINGS','CHECKER','MARBLE','WINDOW','HEX','']);
  el.synthPatch.value='RINGS';el.synthPatch.onchange();assert.equal(read('model.current().synthFm'),50);assert.equal(el.synthPatch.value,'RINGS');
  read("model.adjust('synthFm',51)");read('refresh()');assert.equal(el.synthPatch.value,'','CUSTOM');
  // Kept across looks; stored in a scene and recalled with it.
  el.vhs.click();assert.equal(read('model.current().synthFm'),51,'kept across looks');
  el.storeA.click();read("model.adjust('synthFm',10)");el.recallA.click();assert.equal(read('model.current().synthFm'),51,'RECALL');
  // A bank from before SYNTH (version 24) gets SYNTH's defaults; this one is version 25.
  const m=read('model'),bank=JSON.parse(m.serialize());assert.equal(bank.version,25);assert.equal(bank.slots.A.synthFm,51);
  for(const k of Object.keys(bank.slots.A))if(k.startsWith('synth'))delete bank.slots.A[k];bank.version=24;
  m.restore(JSON.stringify(bank));m.recall('A');assert.equal(m.current().synthFm,0);assert.equal(m.current().synthFreq,40);
  // MIDI, LFO and MOD reach them.
  assert(read("ccKeys.includes('synthAngle')&&actions.includes('synthPush')"),'MIDI CC');
  assert((el.lfoATarget.options||[]).some(o=>o.value==='synthAngle'));assert((el.target.options||[]).some(o=>o.value==='synthWarp'));
  assert((el.bassTarget.options||[]).some(o=>o.value==='synthSize'));
  assert.equal(read("modulate({synthAngle:-100},'synthAngle',100,1).synthAngle"),100,'MOD: to the top of the knob');
  el.lfoATarget.value='synthAngle';el.lfoATarget.onchange();el.lfoA.click();const angles=new Set();
  for(let i=0;i<40;i++){draw();angles.add(uniform.s_osc[1].toFixed(3))}assert(angles.size>5,'LFO A swings ANGLE');el.lfoA.click();
  // Chosen again after another source, it starts from nothing heard (a kick long ago does not zoom it).
  read("synthMove.step({...model.current()},{bass:1,mids:1,hats:1},beatPosition(),.033)");el.demo.click();el.synth.click();draw();
  assert.equal(uniform.s_zoom,1,'reset as it comes in');
  // Another source: SYNTH is no longer drawn.
  el.demo.click();draw();const p1=uniform.s_phase;for(let i=0;i<5;i++)draw();assert.equal(uniform.s_phase,p1);assert(el.synthPatch.hidden);
  // As B: drawn into B's raster, cell by cell; not on the clean picture, where B is not seen.
  el.bSource.value='synth';el.bSource.onchange();assert.equal(read('bus.item'),read('synth'));assert(!el.synthPatch.hidden);
  gl.draws.length=0;draw();const intoB=gl.draws.filter(a=>a[0]===el.screen);
  assert(intoB.length&&intoB.every(a=>a[5]+a[7]<=752+1e-9&&a[6]+a[8]<=240+1e-9),'into B');
  assert(Math.abs(intoB.reduce((s,a)=>s+a[7]*a[8],0)-752*240)<1e-6,'all of B');
  const fx=read('__fx');el.bypass.click();gl.draws.length=0;draw();assert.equal(gl.draws.filter(a=>a[0]===el.screen).length,0,'not under BYPASS');
  assert.equal(read('__fx'),fx+1,'A is DUSK: its FX once a draw, none for B');el.bypass.click();
  el.bSource.value='none';el.bSource.onchange();
  // CH +: the bundled clips, then SYNTH, tuned in as a channel is (dead air, then a signal to find).
  const ch=read('channels');assert.equal(ch.at(-1),'synth');
  read(`nextChannel=${ch.length-1}`);el.channel.click();assert.equal(read('media'),read('synth'));assert(read('lossAt')===read('clock'),'dead air');
  // ON THE BEAT: armed, it lands on the line, ready at once as CLUB66 and DUSK are.
  el.demo.click();el.onBeat.value='bar';el.onBeat.onchange();const frac=()=>read('beatPosition()')%4;
  while(frac()<1||frac()>3)draw();el.synth.click();assert.equal(read('media'),null,'armed: not yet');assert(read("armed.get('source').ready"));
  for(let i=0;i<200&&read('media')!==read('synth');i++)draw();assert.equal(read('media'),read('synth'),'lands on the bar');
  assert(frac()<.2||frac()>3.9,'on the bar line: '+frac());
});
test('SYNTH that a browser cannot build says so and leaves the set: CLUB66, out of B and off CH +',async()=>{
  const {el,frame,read,gl}=mock();await settle();let t=0;
  el.play.click();frame(t+=33);gl.getShaderParameter=()=>false;gl.getShaderInfoLog=()=>'0:1: no';
  el.synth.click();frame(t+=33);
  assert.equal(read('media'),read('card'));assert.match(el.note.textContent,/SYNTH is not available in this browser: 0:1: no/);
  assert(el.synth.disabled);assert(!read('channels').includes('synth'));assert(!el.bSource.options?.some(o=>o.value==='synth'));
  frame(t+=33);assert.equal(read('media'),read('card'),'and stays there');
});
test('layout: SOURCE and the tempo row come straight after the sampler, in the picture\'s column, before the looks; the phone keeps its order',()=>{
  // Wide: one column holds the picture (it stays in view, over the whole deck), the sampler, then the transport and the
  // tempo row, so Tab reaches them in the order they are seen; the looks and the pad are the other column.
  const at=s=>{const i=html.indexOf(s);assert(i>=0,s);return i};
  const stage=at('<div class="stage">'),timebank=at('<section id="timebank"'),transport=at('<section class="transport"'),tune=at('<div class="tools" id="tune">'),aside=at('<aside>');
  assert(stage<timebank&&timebank<transport&&transport<tune&&tune<aside,'stage, sampler, transport, tempo row, then the looks');
  assert(html.slice(at('<div class="deck">'),stage).trim()==='<div class="deck">','the stage is the deck\'s first column');
  assert(/<\/span>\s*<\/div>\s*<\/div>\s*$/.test(html.slice(tune,aside)),'the stage closes after the tempo row');
  assert(!html.includes('.deck>.transport'),'no longer placed in the looks\' column');
  // A phone: the stage and the picture let their parts into the page's one column, which keeps its order: the looks,
  // the sampler, then the transport and the tempo row.
  assert(html.includes('@media(max-width:740px){.stage,#picture{display:contents}aside{order:1}#timebank{order:2}.transport,#tune{order:3}}'));
  assert(html.includes('#bpmHalf,#bpmDouble{min-width:44px}'),'44 px targets');
});
test('the gate held by a steady beat: a TRACK once its tempo reads 7 or more, for that track only; noise does not hold it',async()=>{
  let s=5;const noise=new Float32Array(22050*20).map(()=>(s=(s*16807)%2147483647)/2147483647-.5),pending=[];let pcm=noise,rate=22050;
  class OfflineAudioContext{decodeAudioData(){return new Promise(r=>pending.push(()=>r({length:pcm.length,sampleRate:rate,numberOfChannels:1,getChannelData:()=>pcm})))}}
  class Audio{constructor(){Object.assign(this,{currentTime:0,paused:true,duration:15.238})}play(){this.paused=false;return Promise.resolve()}pause(){this.paused=true}load(){}removeAttribute(){}}
  const {el,read}=mock(undefined,{OfflineAudioContext},{Audio});await settle();
  assert.equal(read('audioSettings().hold'),false,'nothing loaded');
  el.demoBeat.click();await drain();assert.equal(read('audioSettings().hold'),false,'before the reading lands');
  pending.shift()();await drain();assert.equal(read('grid'),null);assert.equal(read('audioSettings().hold'),false,'noise reads under 7');
  const wav=Buffer.from(data.beat.split(',')[1],'base64'),at=wav.indexOf('data')+8,ch=wav.readUInt16LE(22);rate=wav.readUInt32LE(24);pcm=new Float32Array((wav.length-at)/2/ch);for(let i=0;i<pcm.length;i++)pcm[i]=wav.readInt16LE(at+2*ch*i)/32768;
  el.byEar.click();await drain();pending.shift()();await drain();assert(read('grid.bpm')>125);assert.equal(read('audioSettings().hold'),true,'the 126 LOOP reads 7 or more');
  // TAP or a typed BPM change the count, not the track: still held. A new track is not, until its own reading lands.
  el.tap.click();assert.equal(read('audioSettings().hold'),true);
  el.demoBeat.click();await drain();assert.equal(read('audioSettings().hold'),false,'a new track');pending.shift()();await drain();assert.equal(read('audioSettings().hold'),true);
  el.removeAudio.click();await drain();assert.equal(read('audioSettings().hold'),false,'no track');
});
test('the gate held by a steady beat: LIVE INPUT and MASTER BUS for 20 s after a reading of 7 or more; reset with the source and the follower',async()=>{
  const {el,read,frame}=liveMock();await settle();el.tunnel.click();el.play.click();let t=0;for(;t<300;t+=33)frame(t);
  el.source.value='live';el.source.onchange();await drain();for(let i=0;i<5;i++)frame(t+=33);
  const heard=c=>read(`tempoHeard({bpm:128,confidence:${c},first:.1},{end:stamp,length:8})`),hold=()=>read('audioSettings().hold');
  assert.equal(hold(),false,'no reading yet: the crest gate alone');
  heard(6.9);assert.equal(hold(),false,'under 7');heard(7.4);assert.equal(hold(),false,'one window of 7 or more');
  heard(7.4);assert.equal(hold(),true,'two agreeing: the follower takes the reading');
  // Readings under 7 (a breakdown) keep it for 20 s from the last taken, then it lets go.
  heard(3.5);heard(5);assert.equal(hold(),true);
  read('steadyAt=performance.now()-19900');assert.equal(hold(),true,'19.9 s on');read('steadyAt=performance.now()-20100');assert.equal(hold(),false,'20.1 s on');
  heard(9);heard(9);assert.equal(hold(),true);
  // AUTO BPM restarts the follower, and with it the hold.
  el.edit.click();el.byEar.click();assert.equal(hold(),false,'AUTO BPM');heard(9);heard(9);assert.equal(hold(),true);
  // Windows spanning silence into steady noise, as measured: high readings, each at another tempo. None is taken.
  el.byEar.click();el.byEar.click();assert.equal(hold(),false);
  for(const [c,bpm] of [[30.3,93],[31.6,71],[15.1,112],[4,112],[19.4,94],[8.7,133],[6.6,144]])read(`tempoHeard({bpm:${bpm},confidence:${c},first:.1},{end:stamp,length:8})`);
  assert.equal(hold(),false,'silence into noise holds nothing');
  // A new source starts afresh; a live hold never carries over to a track.
  el.source.value='track';el.source.onchange();await drain();assert.equal(hold(),false,'TRACK');
  el.source.value='live';el.source.onchange();await drain();for(let i=0;i<5;i++)frame(t+=33);assert.equal(hold(),false,'LIVE INPUT again: afresh');
});
// SIMPLE: what the Director chose (README, "SIMPLE and PRO"). The static elements each view shows, as the page opens.
const SIMPLE_SHOWS=['app','perform','edit','title','meter','picture','screen','play','ident','demo','synth','file','format','still','filename',
  'clipRack','titleClip','gridClip','spinClip','note','timebank','timing','division','freeze','repeat','reverse','delay','echo','scratch','seek',
  'forward','loss','channel','source','demoBeat','song','removeAudio','trackName','capture','tune','mode','tap','bpm','motionBar','motionLevel',
  'receiver','looks','circuit','tunnel','liquid','spiral','fold','green','glitch','acid','monitor','vhs','tape','prism','auto','period','hit',
  'desk','reset','bypass','named','library','loadLook'];
const PRO_ADDS=['target','bpmHalf','bpmDouble','onBeatBox','onBeat','depthBox','depth','faults','roll','tear','track','xyRow','xyOut','pad','point',
  'camera','interlace','macros','strobes','strobe','strobeMode','strobeRate','strobeDuty','painting','paint','keyInvert','paintMotion','trailMode',
  'colouring','colour','palette','colourBands','colourRate','extras','slits','slit','slitMode','slitDepth','moshing','mosh','bloom','moshKey',
  'scanning','scan','scanLines','scanPhosphor','scanLift','bRow','bSource','bMode','fileB','faderRow','take','fader','faderOut','lfoRowA','lfoA',
  'lfoATarget','lfoAShape','lfoARate','lfoRowB','lfoB','lfoBTarget','lfoBShape','lfoBRate','motionRow','motionRec','motionBars','master','tube',
  'tubeParams','signalBox','signalParams','cameraBox','cameraParams','paintBox','paintParams','colourBox','colourParams','scanBox','scanParams',
  'synthBox','synthParams','modBox','modParams','lfoADepthOut','lfoADepth','lfoBDepthOut','lfoBDepth','audioBox','inputDevice','audioParams',
  'bassRow','bassDepthOut','bassTarget','bassResponse','bassDepth','midsRow','midsDepthOut','midsTarget','midsResponse','midsDepth','hatsRow',
  'hatsDepthOut','hatsTarget','hatsResponse','hatsDepth','audioSensOut','audioSens','audioAttackOut','audioAttack','audioReleaseOut','audioRelease',
  'audioSharpOut','audioSharp','circuitParams','mixers','flat','mirror','kaleido','resolution','fieldQueue','expert','scenes','storeA','recallA',
  'exportBank','importBank','storeB','recallB','patchName','saveLook','deleteLook','midiRow','midi','binding','follow','learn','unmap','mapping','proKeys'];
test('SIMPLE and PRO: each shows its own controls (explicit lists); the page opens on SIMPLE, with PRO\'s hidden in the page itself',async()=>{
  const up=nesting(html);
  // Hidden before any script runs: no flash of PRO's controls as the page loads.
  const opening=Object.fromEntries(Object.keys(up).map(id=>[id,{hidden:new RegExp('<\\w+ [^>]*\\bid="'+id+'"[^>]*\\shidden[\\s>=]').test(html.split('<script>')[0])}]));
  assert.deepEqual(shownIn(opening,up).filter(id=>!['synthPatch','filmClip','flowerClip','titleClip','gridClip','spinClip','clipRack','download','byEar','armedNote','tube'].includes(id)),
    SIMPLE_SHOWS.filter(id=>!['clipRack','titleClip','gridClip','spinClip'].includes(id)),'as written in the page');
  const {el,read}=mock();await settle();
  assert.equal(el.app['data-view'],undefined,'the page says SIMPLE itself');assert.match(html,/<main id="app" data-view="simple">/);
  assert.deepEqual(shownIn(el,up),SIMPLE_SHOWS);assert.equal(el.perform['aria-pressed'],undefined);
  el.edit.click();const pro=shownIn(el,up);
  assert.deepEqual(pro.filter(id=>!SIMPLE_SHOWS.includes(id)),PRO_ADDS);assert(SIMPLE_SHOWS.every(id=>pro.includes(id)),'PRO loses nothing');
  assert.equal(el.app['data-view'],'pro');assert.equal(el.edit['aria-pressed'],'true');
  el.perform.click();assert.deepEqual(shownIn(el,up),SIMPLE_SHOWS);assert.equal(el.app['data-view'],'simple');
  // Everything still opens off: nothing plays, sounds or listens until pressed.
  assert.equal(read('run'),false);assert(!read('sound'));assert.equal(read('soundOn()'),false);assert.equal(read('fresh'),true);
});
const everything=read=>JSON.parse(read(`JSON.stringify({v:model.current(),bypass:model.bypass,xy:model.xy,run,source,strobe,slit:{...slit},
  mosh:{on:mosh.on,bloom:mosh.bloom,key:mosh.key},lfos,bus:{on:bus.on,choice:bus.choice,fader:bus.fader,mode:bus.mode,take:!!bus.take},motion:motion.state,
  lanes:motion.lanes,armed:[...armed.keys()],bpm:bpmNow(),grid,pos:beatPosition(),audio:audioSettings(),byEar,heardLock,auto,hit,fresh})`));
test('SIMPLE and PRO: a switch of view changes nothing that plays, sounds or is set; what PRO left on is named, and carries on',async()=>{
  const {el,read,frame}=mock();await settle();let t=0;const tick=n=>{for(let i=0;i<n;i++)frame(t+=33)};
  const values=()=>Object.fromEntries(Object.entries(el).filter(([id])=>!['perform','edit','app','note','library'].includes(id)).map(([id,e])=>[id,[e.value,e['aria-pressed'],e.disabled,e.textContent,e['data-armed']]]));
  // Nothing on from PRO: nothing said.
  el.edit.click();el.tunnel.click();el.play.click();tick(5);el.note.textContent='';el.perform.click();assert.equal(el.note.textContent,'');
  el.edit.click();
  el.strobe.click();el.lfoA.click();el.bSource.value='card';el.bSource.onchange();el.fader.value='60';el.fader.oninput({target:el.fader});
  el.onBeat.value='bar';el.onBeat.onchange();el.drive.value='90';el.drive.oninput({target:el.drive});el.auto.click();tick(5);
  const before=everything(read),shown=values(),picked=el.library.value;
  el.perform.click();
  assert.deepEqual(everything(read),before,'the picture, the sound, the source, the count and every setting as they were');assert.deepEqual(values(),shown);
  assert.equal(el.note.textContent,'Still on from PRO: STROBE, LFO A, SOURCE B, SLIDERS, ON THE BEAT. RESET turns off all but ON THE BEAT.');
  tick(5);assert(read('strobe.on')&&read('lfos.A.on')&&read('bus.fader')===60&&read('auto'),'and carry on in SIMPLE');
  const simple=everything(read);el.edit.click();assert.deepEqual(everything(read),simple);assert.equal(el.library.value,picked);
  // Sliders set again by a look are no longer PRO's; the face's, which looks carry, count by their value.
  const landed=()=>{for(let i=0;i<300&&read('armed.size');i++)tick(1)};
  el.vhs.click();landed();el.perform.click();assert.equal(el.note.textContent,'Still on from PRO: STROBE, LFO A, SOURCE B, ON THE BEAT. RESET turns off all but ON THE BEAT.');
  el.edit.click();el.halation.value='30';el.halation.oninput({target:el.halation});el.vhs.click();landed();el.perform.click();
  assert.equal(el.note.textContent,'Still on from PRO: STROBE, LFO A, SOURCE B, FACE (HALATION), ON THE BEAT. RESET turns off all but ON THE BEAT.');
  el.edit.click();el.onBeat.value='off';el.onBeat.onchange();el.halation.value='0';el.halation.oninput({target:el.halation});el.lfoA.click();el.perform.click();
  assert.equal(el.note.textContent,'Still on from PRO: STROBE, SOURCE B. RESET turns them off.');
});
test('SIMPLE lands sources and looks on the beat by itself once a sound has given the tempo; with none, at once; ON THE BEAT stays PRO\'s, OFF',async()=>{
  const pending=[],wav=Buffer.from(data.beat.split(',')[1],'base64'),at=wav.indexOf('data')+8,ch=wav.readUInt16LE(22),rate=wav.readUInt32LE(24);
  const pcm=new Float32Array((wav.length-at)/2/ch);for(let i=0;i<pcm.length;i++)pcm[i]=wav.readInt16LE(at+2*ch*i)/32768;
  class OfflineAudioContext{decodeAudioData(){return new Promise(r=>pending.push(()=>r({length:pcm.length,sampleRate:rate,numberOfChannels:1,getChannelData:()=>pcm})))}}
  class Audio{constructor(){Object.assign(this,{currentTime:0,paused:true,duration:15.238})}play(){this.paused=false;return Promise.resolve()}pause(){this.paused=true}load(){}removeAttribute(){}}
  const {el,read,frame}=mock(undefined,{OfflineAudioContext},{Audio});await settle();
  let t=0;const draw=()=>{read('sound&&!sound.paused&&(sound.currentTime=(sound.currentTime+.033)%sound.duration)');frame(t+=33)};
  const look=()=>read('model.current().name'),pos=()=>read('beatPosition()'),frac=()=>pos()-Math.floor(pos()),mid=()=>{for(let i=0;i<60&&(frac()<.3||frac()>.6);i++)draw()};
  el.vhs.click();el.play.click();for(let i=0;i<5;i++)draw();
  // A sound, its tempo not yet found: at once.
  el.demoBeat.click();await drain();for(let i=0;i<5;i++)draw();assert.equal(read('grid'),null);el.tunnel.click();assert.equal(look(),'TUNNEL');
  pending.shift()();await drain();assert(read('grid.bpm')>125);assert(read('soundOn()'),'the track plays');
  for(let i=0;i<10;i++)draw();
  // Found: armed, shown as armed, on the next beat; ON THE BEAT is still OFF.
  mid();const line=Math.ceil(pos());el.glitch.click();assert.equal(look(),'TUNNEL');assert.equal(el.glitch['data-armed'],'beat');
  assert.match(el.note.textContent,/^GLITCH: armed for the next beat/);assert.equal(read('manualStep()'),0);
  for(let i=0;i<60&&look()!=='GLITCH';i++)draw();assert.equal(look(),'GLITCH');assert(pos()>=line-.05,'on the beat');assert.equal(el.glitch['data-armed'],'');
  // A source too.
  mid();el.demo.click();assert.equal(el.demo['data-armed'],'beat');for(let i=0;i<60&&el.demo['data-armed'];i++)draw();assert.equal(el.filename.textContent,'Dusk / 01');
  // PRO, ON THE BEAT OFF: at once.
  el.edit.click();mid();el.acid.click();assert.equal(look(),'ACID');el.perform.click();
  // Armed, and the sound gone before the line: it lands at once.
  mid();el.liquid.click();assert.equal(look(),'ACID');el.removeAudio.click();await drain();draw();assert.equal(look(),'LIQUID');
  // No sound: at once.
  el.tape.click();assert.equal(look(),'TAPE');
  // ON THE BEAT set in PRO is the manual setting in SIMPLE too, and keeps its value.
  el.edit.click();el.onBeat.value='bar';el.onBeat.onchange();el.perform.click();assert.equal(el.onBeat.value,'bar');
  el.prism.click();assert.equal(el.prism['data-armed'],'bar');assert.equal(look(),'TAPE');
});
test('SIMPLE lands looks on the beat once a live sound\'s tempo is taken, and at once before',async()=>{
  const {el,read,frame}=liveMock();await settle();let t=0;el.vhs.click();el.play.click();for(;t<300;t+=33)frame(t);
  el.source.value='live';el.source.onchange();await drain();for(let i=0;i<5;i++)frame(t+=33);
  el.tunnel.click();assert.equal(read('model.current().name'),'TUNNEL','no tempo yet: at once');
  for(let i=0;i<2;i++)read('tempoHeard({bpm:128,confidence:9,first:.1},{end:stamp,length:8})');assert.equal(read('heardLock'),true);
  el.glitch.click();assert.equal(read('model.current().name'),'TUNNEL');assert.equal(el.glitch['data-armed'],'beat');
});
test('SIMPLE: a key for a control in PRO says so and does nothing; MIDI plays it in both views; B, Space and 1–8 work',async()=>{
  const port={};
  const {el,ev,read,frame}=mock({requestMIDIAccess:async()=>({inputs:new Map([['device',port]])})});await settle();
  const key=k=>ev.keydown({key:k,target:{tagName:'CANVAS'},preventDefault(){},stopPropagation(){}});
  el.vhs.click();el.play.click();frame(33);
  for(const [k,id,name] of [['s','strobe','STROBE'],['p','paint','PAINT'],['c','colour','COLOUR'],['t','slit','SLIT SCAN'],['x','scan','SCAN'],['d','mosh','MOSH'],['m','motionRec','REC MOTION']]){
    const was=JSON.stringify(everything(read));key(k);assert.equal(el.note.textContent,name+' is in PRO.');assert.equal(JSON.stringify(everything(read)),was,id);
  }
  key('1');assert.equal(read('model.current().name'),'FOLD');key('b');assert.equal(read('model.bypass'),true);key('b');
  el.edit.click();key('s');assert.equal(read('strobe.on'),true,'in PRO, S plays STROBE');key('s');
  await el.midi.onclick();const send=(...data)=>port.onmidimessage({data});
  el.binding.value='strobe';el.learn.click();send(176,20,127);send(176,20,0);assert.equal(read('strobe.on'),false,'learned, not pressed');
  el.perform.click();send(176,20,127);frame(66);assert.equal(read('strobe.on'),true,'MIDI plays STROBE in SIMPLE');
});
test('SIMPLE lists the READY presets only; PRO the saved ones first; each view keeps its choice',async()=>{
  const {el,read}=mock();await settle();
  const listed=()=>el.library.items.flatMap(o=>o.options?o.options.map(x=>x.value):[o.value]);
  const ready=['BEND LIGHT','BEND HARD','BEND OUT','BEND GREY','RF BEAT','BEND + RF','FEEDBACK FLOOD','PAINT FLOOD','DESTROYED'].map(n=>'R:'+n);
  assert.deepEqual(listed(),ready);
  el.edit.click();el.patchName.value='MINE';el.saveLook.click();assert.deepEqual(listed(),['P:MINE',...ready]);assert.equal(el.library.value,'P:MINE');
  el.perform.click();assert.deepEqual(listed(),ready);assert.equal(el.library.value,'R:BEND LIGHT');
  el.library.value='R:RF BEAT';el.edit.click();assert.equal(el.library.value,'P:MINE');el.perform.click();assert.equal(el.library.value,'R:RF BEAT');
  el.loadLook.click();assert.equal(read('model.current().rfBeat'),85,'LOAD in SIMPLE');
});

// RESET in SIMPLE: every PRO-only control on, each with its settings moved off how the page opens.
async function allOn(){
  const m=mock();await settle();const {el,read,frame}=m;let t=0;m.tick=n=>{for(let i=0;i<n;i++)frame(t+=33)};
  el.edit.click();el.tunnel.click();el.play.click();m.tick(3);
  const set=(id,v)=>{el[id].value=v;(el[id].onchange||el[id].oninput)?.({target:el[id]})};   // the bands' response is read as it is
  set('strobeMode','double');set('strobeRate','1');set('strobeDuty','.75');el.strobe.click();
  set('keyInvert','1');el.paint.click();set('palette','2');el.colour.click();set('slitMode','wave');set('slitDepth','2');el.slit.click();
  set('scanLines','96');el.scan.click();set('moshKey','4');el.mosh.click();el.bloom.click();el.camera.click();el.interlace.click();
  set('lfoATarget','hue');set('lfoARate','4');el.lfoA.click();el.lfoB.click();set('bMode','2');set('bSource','card');set('fader','60');
  set('bassTarget','feedback');set('bassResponse','hit');set('bassDepth','50');set('midsTarget','freq');set('hatsTarget','drive');
  set('target','feedback');set('depth','70');set('mode','pulse');set('halation','60');set('magnet','40');
  el.motionBars.value='4';el.motionRec.click();el.wet.oninput({target:{value:40}});m.tick(20);el.wet.oninput({target:{value:95}});
  for(let i=0;i<200&&read('motion.state')==='recording';i++)m.tick(1);
  set('onBeat','bar');m.tick(3);
  return m;
}
const OFF_SETTINGS=`[paintRanges,colourRanges,scanRanges,cameraRanges,faceRanges].flatMap(r=>Object.keys(r)).filter(k=>!['paint','colourMix','scan','camera'].includes(k))`;
// The face as drawn: the glass's and the camera's uniforms for it, and the halo's pass.
const faceDrawn=u=>JSON.stringify(['face','halo','halation','converge','purity','magnet','magnetLand','keptAt','degauss','eht','ehtOn','maskKind','maskA','maskB'].map(k=>u[k]));
// What the picture is made from: every knob but the settings of what is off, every switch, B, the motion, MOD and the bands.
const pictureFrom=read=>JSON.parse(read(`(()=>{const off=${OFF_SETTINGS};return JSON.stringify({v:Object.fromEntries(Object.entries(model.current()).filter(([k])=>!off.includes(k))),
  strobe:strobe.on,slit:slit.on,mosh:[mosh.on,mosh.bloom],lfos:[lfos.A.on,lfos.B.on],bus:[bus.on,bus.choice,bus.fader,!!bus.take],moving:motion.state==='recording'||motion.state==='playing',
  bands:['bass','mids','hats'].map(b=>$(b+'Target').value||'none'),mod:[$('mode').value||'off',$('target').value||'amount',$('depth').value||'36'],bypass:model.bypass,run})})()`));
// What RESET keeps for PRO.
const keptForPro=read=>JSON.parse(read(`(()=>{const off=${OFF_SETTINGS};return JSON.stringify({strobe:[strobe.mode,strobe.hits,strobe.duty],slit:[slit.mode,slit.beats],moshKey:mosh.key,
  lfos:['A','B'].map(id=>[lfos[id].target,lfos[id].shape,lfos[id].rate,lfos[id].depth]),bMode:bus.mode,lanes:motion.lanes,length:motion.length,
  bands:['bass','mids','hats'].map(b=>[$(b+'Depth').value,$(b+'Response').value]),settings:Object.fromEntries(off.map(k=>[k,model.current()[k]])),onBeat:$('onBeat').value})})()`));
test('RESET in SIMPLE turns off what PRO left on and keeps its settings for PRO: the picture is a fresh page\'s on that look',async()=>{
  const m=await allOn(),{el,read,gl}=m;
  const kept=keptForPro(read);
  assert.deepEqual(kept.lanes,['wet']);assert.equal(kept.strobe[0],'double');assert.equal(kept.settings.palette,2);
  el.perform.click();
  assert.equal(el.note.textContent,'Still on from PRO: STROBE, PAINT, COLOUR, SLIT SCAN, SCAN, MOSH, BLOOM, CAMERA, INTERLACED, LFO A, LFO B, SOURCE B, REC MOTION, '+
    'BASS, MIDS, HATS, MOD FEEDBACK, FACE (HALATION, MAGNET), SLIDERS, ON THE BEAT. RESET turns off all but ON THE BEAT.');
  el.reset.click();
  assert.equal(el.note.textContent,'RESET: TUNNEL back to its own settings. Off from PRO: STROBE, PAINT, COLOUR, SLIT SCAN, SCAN, MOSH, BLOOM, CAMERA, INTERLACED, '+
    'LFO A, LFO B, REC MOTION, BASS, MIDS, HATS, FACE (HALATION, MAGNET); their settings are kept in PRO. SOURCE B taken off; MOD back to AMOUNT, DEPTH 36. Left on: ON THE BEAT.');
  m.tick(5);
  const fresh=mock();await settle();fresh.el.mode.value='pulse';fresh.el.tunnel.click();fresh.el.play.click();
  let t=0;for(let i=0;i<5;i++)fresh.frame(t+=33);
  assert.deepEqual(pictureFrom(read),pictureFrom(fresh.read),'the picture as a fresh page\'s on TUNNEL');
  assert.equal(faceDrawn(m.uniform),faceDrawn(fresh.uniform),'the face drawn at rest, as a fresh page\'s');
  let n=gl.count;m.tick(1);const passes=gl.count-n;n=fresh.gl.count;fresh.frame(t+=33);assert.equal(passes,fresh.gl.count-n,'the same passes a frame');
  assert.equal(read('$("onBeat").value'),'bar','ON THE BEAT left as it was');assert(read('run'),'the set plays on');
  // Back in PRO every setting is there, and each comes back on as it was; in SIMPLE again, only what RESET leaves is named.
  el.edit.click();el.perform.click();assert.equal(el.note.textContent,'Still on from PRO: ON THE BEAT.');el.edit.click();
  assert.deepEqual(keptForPro(read),kept,'every setting kept for PRO');assert.equal(kept.settings.halation,60);assert.equal(el.face['aria-pressed'],'false');assert.equal(el.motionRec.textContent,'PLAY MOTION');assert.equal(el.motionRec['aria-pressed'],'false');
  el.onBeat.value='off';el.onBeat.onchange();
  el.strobe.click();el.lfoA.click();el.paint.click();el.motionRec.click();m.tick(2);
  assert(read('strobe.on')&&read('strobe.mode')==='double'&&read('lfos.A.on')&&read('lfos.A.target')==='hue'&&read('model.current().paint')===1&&read('model.current().keyInvert')===1);
  assert.equal(read('motion.state'),'playing');assert.equal(read('motion.lanes.join()'),'wet');assert.equal(el.motionRec.textContent,'MOTION ON');
  el.face.click();m.tick(1);assert.equal(el.face['aria-pressed'],'true');assert.equal(el.note.textContent,'FACE on: HALATION, MAGNET.');
  assert(m.uniform.halation[0]>0&&m.uniform.magnetLand[0]>0,'the face back as it was');
});
test('RESET in PRO is as it was: what PRO has on stays on; with nothing PRO-only on, RESET in SIMPLE does and says the same',async()=>{
  const m=await allOn(),{el,read}=m;
  const before=pictureFrom(read);el.reset.click();
  assert.equal(el.note.textContent,'RESET: TUNNEL back to its own settings.');
  const after=pictureFrom(read);
  assert.deepEqual({...after,v:null},{...before,v:null},'every switch, B, the motion, MOD and the bands as they were');
  assert.equal(read('motion.state'),'playing');assert.equal(read('bus.fader'),60);assert.equal(read('faceOff'),false);assert.equal(m.el.face['aria-pressed'],'true');
  const pro=mock(),simple=mock();await settle();let t=0;
  for(const p of [pro,simple]){p.el.edit.click();p.el.vhs.click();p.el.play.click();p.el.drive.value='90';p.el.drive.oninput({target:p.el.drive});for(let i=0;i<3;i++)p.frame(t+=33)}
  simple.el.perform.click();pro.el.reset.click();simple.el.reset.click();
  assert.deepEqual(everything(simple.read),everything(pro.read));assert.equal(simple.el.note.textContent,pro.el.note.textContent);
  assert.equal(pro.el.note.textContent,'RESET: VHS back to its own settings.');
});

test('a clip late for the beat: once it lands, the note that it was late gives way to "Loaded …"; a newer note is left; ON THE BEAT the same',{skip:!data.clips.titleClip},async()=>{
  const pending=[],wav=Buffer.from(data.beat.split(',')[1],'base64'),at=wav.indexOf('data')+8,ch=wav.readUInt16LE(22),rate=wav.readUInt32LE(24);
  const pcm=new Float32Array((wav.length-at)/2/ch);for(let i=0;i<pcm.length;i++)pcm[i]=wav.readInt16LE(at+2*ch*i)/32768;
  class OfflineAudioContext{decodeAudioData(){return new Promise(r=>pending.push(()=>r({length:pcm.length,sampleRate:rate,numberOfChannels:1,getChannelData:()=>pcm})))}}
  class Audio{constructor(){Object.assign(this,{currentTime:0,paused:true,duration:15.238})}play(){this.paused=false;return Promise.resolve()}pause(){this.paused=true}load(){}removeAttribute(){}}
  const {el,read,frame,videos}=mock(undefined,{OfflineAudioContext},{Audio});await settle();
  let t=0;const draw=()=>{read('sound&&!sound.paused&&(sound.currentTime=(sound.currentTime+.033)%sound.duration)');frame(t+=33)};
  const pos=()=>read('beatPosition()'),frac=()=>pos()-Math.floor(pos()),mid=()=>{for(let i=0;i<60&&(frac()<.3||frac()>.6);i++)draw()};
  el.vhs.click();el.play.click();el.demoBeat.click();await drain();pending.shift()();await drain();for(let i=0;i<10;i++)draw();assert(read('grid.bpm')>125);
  const late=async(clipId,between)=>{
    mid();const n=videos.length;el[clipId].click();const clip=videos[n],line=read('armedLine');assert.equal(el[clipId]['data-armed'],read('armedStep')===4?'bar':'beat');
    for(let i=0;i<300&&pos()<line+.1;i++)draw();assert.notEqual(read('media'),clip);assert.match(el.note.textContent,/was not ready for the (beat|bar): it lands on the next\./);
    between?.();clip.onloadeddata();await settle();await settle();
    for(let i=0;i<300&&read('media')!==clip;i++)draw();assert.equal(read('media'),clip,'it lands');
  };
  await late('titleClip');assert.equal(el.note.textContent,'Loaded '+el.titleClip.textContent+'. Playing. All processing stays in this browser.');
  // A newer note, about something else, is left in place.
  await late('gridClip',()=>el.bloom.click());assert.equal(el.note.textContent,'Press MOSH first.');
  // PRO's ON THE BEAT: the same.
  el.edit.click();el.onBeat.value='bar';el.onBeat.onchange();
  await late('spinClip');assert.equal(el.note.textContent,'Loaded '+el.spinClip.textContent+'. Playing. All processing stays in this browser.');
});

test('SIMPLE in landscape: the picture takes the height its column leaves, the note counted at its two lines; from 1000 px the PREVIEW line is in the header\'s',async()=>{
  const {read}=mock();await settle();
  // The page's rules: only SIMPLE's, only in landscape; never narrower than 560 px (or the column).
  const rule='main[data-view=simple] #picture>canvas{width:min(100%,max(560px,calc((100vh - var(--around,340px))*var(--ar))))}';
  const landscape=html.split('@media(min-width:741px) and (min-height:560px) and (orientation:landscape){')[1].split('\n}')[0];
  assert(landscape.includes(rule),'in the landscape rules');assert(html.includes(rule.replace('100vh','100svh')),'and by the small viewport where there is one');
  const wide=html.split('@media(min-width:1000px) and (min-height:560px) and (orientation:landscape){')[1].split('\n}')[0];
  assert(wide.includes('grid-template-areas:"head head" "pic sound"')&&wide.includes('main[data-view=simple]>.bar{grid-area:head;'),'the PREVIEW line in the header\'s');
  // What is around the picture: above it the header (or the PREVIEW line on its own row) and the gap; under it what is in
  // its column, the note at its two lines; and the page's foot.
  const around=b=>read(`(()=>{const b=${JSON.stringify(b)};
    document.querySelector=s=>({'main>header':{getBoundingClientRect:()=>({bottom:b.head})},'main>.bar':{getBoundingClientRect:()=>({bottom:b.bar})}})[s]||null;
    window.getComputedStyle=e=>({minHeight:e===$('note')?'36px':'0px',paddingBottom:e===$('app')?'12px':'0px',marginTop:e===$('picture')?'8px':'0px'});
    window.scrollY=0;let set=null;$('app').style.setProperty=(k,v)=>{if(k==='--around')set=v};
    $('picture').offsetHeight=b.pic;$('screen').offsetHeight=b.screen;$('note').offsetHeight=b.note;fitPicture();return set})()`);
  assert.equal(around({head:64,bar:40,pic:810,screen:398,note:36}),(64+8+(810-398)+12+1)+'px');
  assert.equal(around({head:64,bar:40,pic:828,screen:398,note:54}),(64+8+(810-398)+12+1)+'px','a note of three lines leaves the picture as it is');
  assert.equal(around({head:80,bar:125,pic:810,screen:398,note:36}),(125+8+(810-398)+12+1)+'px','the PREVIEW line on its own row: under it');
});

test('FACE (PRO): off, the face is drawn at rest and its sliders keep their values; FACE, a face slider or its CC turns it on; looks leave it',async()=>{
  const {el,read,frame,uniform}=mock();await settle();let t=0;const tick=n=>{for(let i=0;i<n;i++)frame(t+=33)};
  el.edit.click();el.vhs.click();el.play.click();tick(2);
  const rest=faceDrawn(uniform);
  assert.equal(el.face['aria-pressed'],'false','off by default: nothing to show');
  el.face.click();assert.equal(el.note.textContent,'FACE: its sliders are at rest.');assert.equal(read('faceOff'),false);
  const set=(k,v)=>{el[k].value=String(v);el[k].oninput({target:el[k]})};
  set('halation',70);set('mask',3);tick(2);const on=faceDrawn(uniform);assert.notEqual(on,rest);assert.equal(el.face['aria-pressed'],'true');
  el.face.click();tick(2);assert.equal(el.note.textContent,'FACE off: HALATION, MASK TYPE kept.');assert.equal(el.face['aria-pressed'],'false');
  assert.equal(faceDrawn(uniform),rest,'drawn at rest');assert.equal(read('model.current().halation'),70);assert.equal(read('model.current().mask'),3);
  el.tape.click();tick(2);assert.equal(faceDrawn(uniform),rest,'a look leaves it off');el.vhs.click();tick(2);
  el.face.click();tick(2);assert.equal(faceDrawn(uniform),on,'on again, as it was');assert.equal(el.note.textContent,'FACE on: HALATION, MASK TYPE.');
  el.face.click();set('halation',72);tick(2);assert.equal(read('faceOff'),false,'a face slider turns it on');assert.equal(el.face['aria-pressed'],'true');
  el.face.click();el.converge.value='20';el.converge.oninput({target:el.converge});assert.equal(read('faceOff'),false);
  assert(read('actions.includes("face")'),'FACE learns as a note');
  // What the mask keeps of a magnet is not drawn while FACE is off, and is there again when it is on.
  for(const k of ['halation','converge','mask'])set(k,0);set('magnet',60);tick(3);assert(uniform.magnetLand[1]>0,'the mask keeps the field');
  el.face.click();tick(2);assert.equal(faceDrawn(uniform),rest,'drawn at rest, the kept field too');
  el.face.click();tick(1);assert(uniform.magnetLand[1]>0,'the kept field back');
  el.face.click();el.degauss.click();tick(2);assert.equal(faceDrawn(uniform),rest,'nor DEGAUSS\'s ripple');
  // A motion lane on a face slider counts as the face moved, though the slider is at rest.
  set('magnet',0);el.degauss.click();el.motionBars.value='4';el.motionRec.click();set('halation',50);tick(20);set('halation',0);
  for(let i=0;i<200&&read('motion.state')==='recording';i++)tick(1);assert.equal(read('motion.state'),'playing');
  assert.equal(read('model.current().halation'),0);el.face.click();assert.equal(el.note.textContent,'FACE off: HALATION kept.');
});
test('RESET in SIMPLE names only what acts: AUDIO while MOD hears a band, INTERLACED with CAMERA (and kept on), MOD with MOD on, a B still loading',async()=>{
  const go=async f=>{const m=mock();await settle();const {el}=m;el.edit.click();el.tunnel.click();el.play.click();let t=0;for(let i=0;i<3;i++)m.frame(t+=33);
    const set=(id,v)=>{el[id].value=v;(el[id].onchange||el[id].oninput)?.({target:el[id]})};f(m,set);el.note.textContent='';el.perform.click();const entry=el.note.textContent;el.reset.click();return [m,entry,el.note.textContent]};
  let [m,entry,said]=await go((m,set)=>{set('audioSens','150');set('mode','bass')});
  assert.equal(entry,'Still on from PRO: AUDIO.');assert.equal(said,'RESET: TUNNEL back to its own settings.');
  [m,entry,said]=await go((m,set)=>{set('audioSens','150');set('mode','pulse')});assert.equal(entry,'');
  [m,entry,said]=await go((m,set)=>{set('audioSens','150');m.el.synth.click()});assert.equal(entry,'Still on from PRO: AUDIO.','SYNTH hears the sound');
  [m,entry,said]=await go((m,set)=>m.el.interlace.click());
  assert.equal(entry,'');assert.equal(said,'RESET: TUNNEL back to its own settings.');assert.equal(m.read('model.current().interlace'),1,'INTERLACED left: it acts only with CAMERA');
  [m,entry,said]=await go((m,set)=>{m.el.camera.click();m.el.interlace.click()});
  assert.equal(entry,'Still on from PRO: CAMERA, INTERLACED. RESET turns it off.');
  assert.equal(said,'RESET: TUNNEL back to its own settings. Off from PRO: CAMERA, INTERLACED; their settings are kept in PRO.');
  assert.equal(m.read('model.current().camera'),0);assert.equal(m.read('model.current().interlace'),1,'INTERLACED kept on, for CAMERA');
  [m,entry,said]=await go((m,set)=>{set('target','feedback');set('depth','70')});
  assert.equal(entry,'');assert.equal(said,'RESET: TUNNEL back to its own settings.');assert.equal(m.read('$("target").value+$("depth").value'),'amount36','MOD set back all the same');
  [m,entry,said]=await go((m,set)=>m.read('bus.pending={}'));
  assert.equal(entry,'Still on from PRO: SOURCE B. RESET turns it off.');assert.match(said,/ SOURCE B taken off\.$/);assert.equal(m.read('bus.pending'),null);
});
// OUTPUT's window as a browser gives it (window.open): its document, frames and timers (run by hand), and events.
function outputWindow({w=960,h=540,dpr=2,clock=null}={}){
  const ev={},dev={},raf=[],timers=[],draws=[],media=[],locks=[];let full=false;
  const classList={list:new Set(),add(k){this.list.add(k)},remove(k){this.list.delete(k)},contains(k){return this.list.has(k)}};
  const canvas={tagName:'CANVAS',width:300,height:150,style:{},getContext:(kind,options)=>({kind,options,drawImage:(...a)=>draws.push(a),fillRect:(...a)=>draws.push(['fill',...a])})};
  const doc={title:'',hidden:false,head:{append(s){doc.style=s}},body:{tagName:'BODY',classList,replaceChildren(...k){this.kids=k}},
    documentElement:{requestFullscreen(){full=true;return Promise.resolve()}},get fullscreenElement(){return full?doc.documentElement:null},
    exitFullscreen(){full=false;return Promise.resolve()},createElement:t=>t==='canvas'?canvas:{tagName:t.toUpperCase(),textContent:''},addEventListener:(k,f)=>dev[k]=f};
  // Its clock starts 0.5 s after the console's.
  const win={document:doc,innerWidth:w,innerHeight:h,devicePixelRatio:dpr,closed:false,performance:{timeOrigin:1500,now:()=>(clock?.T??0)-500},
    matchMedia:q=>({media:q,addEventListener:(k,f)=>media.push(f)}),
    navigator:{wakeLock:{request:k=>{const l={kind:k,released:false,release(){this.released=true;return Promise.resolve()}};locks.push(l);return Promise.resolve(l)}}},
    addEventListener:(k,f)=>(ev[k]||=[]).push(f),requestAnimationFrame:f=>raf.push(f),
    setTimeout:(f,ms)=>timers.push({f,ms}),clearTimeout:i=>{if(timers[i-1])timers[i-1].f=null},
    close(){if(win.closed)return;win.closed=true;for(const f of ev.pagehide||[])f({})}};
  const key=k=>({key:k,target:doc.body,preventDefault(){},stopPropagation(){}});
  return {win,doc,canvas,draws,raf,timers,dev,ev,media,locks,fire:(k,e={})=>{for(const f of ev[k]||[])f(e)},key,frame:t=>raf.shift()?.(t),full:()=>full};
}
// The console's clock, set by hand (the output's frames are told apart from the console's by it).
const handClock=()=>{const c={T:0,timeOrigin:1000,now:()=>c.T};return c};
test('OUTPUT: shown on a Mac; not where windows cannot open, nor where the device has a touch screen (iPadOS, phones)',async()=>{
  const open=()=>null,coarse=q=>({matches:q==='(pointer:coarse)'});
  assert.equal(mock().el.output.hidden,true,'no window.open');
  assert.equal(mock({platform:'MacIntel',maxTouchPoints:0},{open}).el.output.hidden,false,'a Mac');
  assert.equal(mock({platform:'MacIntel',maxTouchPoints:5},{open}).el.output.hidden,true,'iPadOS');
  assert.equal(mock({platform:'iPhone',maxTouchPoints:5},{open,matchMedia:coarse}).el.output.hidden,true,'a phone');
});
test('OUTPUT: the picture alone in a window of its own, at its device pixels, letterboxed in black; blocked, the note says so',async()=>{
  let m=mock({platform:'MacIntel'},{open:()=>null});await settle();
  m.el.output.click();assert.equal(m.el.note.textContent,'The browser blocked the OUTPUT window. Allow pop-ups for this page, then press OUTPUT again.');
  assert.notEqual(m.el.output['aria-pressed'],'true');assert.equal(m.read('output.win'),null);
  const clock=handClock(),o=outputWindow({clock}),calls=[];
  m=mock({platform:'MacIntel'},{open:(...a)=>{calls.push(a);return o.win}},{performance:clock});await settle();
  const {el,read,frame,uniform}=m;frame(clock.T+=33);
  const preview=[el.screen.width,el.screen.height];
  el.output.click();
  assert.deepEqual(calls,[['','_blank','popup,width=960,height=540']]);
  assert.equal(o.doc.title,'CLUB66 OUTPUT');assert.match(o.doc.style.textContent,/html,body\{margin:0;height:100%;background:#000;overflow:hidden\}/);
  assert.deepEqual(o.doc.body.kids,[o.canvas],'the picture, and nothing else');assert.equal(el.output['aria-pressed'],'true');
  assert.match(el.note.textContent,/^OUTPUT: the picture in its own window\./);
  assert.deepEqual([o.canvas.width,o.canvas.height],[1920,1080],'960 x 540 at 2x');
  assert.deepEqual([el.screen.width,el.screen.height],[1920,1080],'the screen\'s buffer takes its size');
  o.frame(clock.T+=33);assert.deepEqual(uniform.size,[1920,1080],'the glass drawn at the output\'s pixels');
  assert.deepEqual(o.draws.at(-1),[el.screen,0,0,1920,1080],'and copied across whole');
  // Another shape of window, then another FORMAT: centred, in whole device pixels.
  Object.assign(o.win,{innerWidth:1000,innerHeight:500,devicePixelRatio:1});o.fire('resize');
  assert.deepEqual([o.canvas.width,o.canvas.height,o.canvas.style.left,o.canvas.style.top],[889,500,'55px','0px']);
  assert.deepEqual([el.screen.width,el.screen.height],[889,500]);
  // Past 4K: drawn at 3840 x 2160, and the window scales it up.
  Object.assign(o.win,{innerWidth:2560,innerHeight:1440,devicePixelRatio:2});o.fire('resize');
  assert.deepEqual([o.canvas.width,o.canvas.height,o.canvas.style.width,el.screen.width],[3840,2160,'2560px',3840]);
  Object.assign(o.win,{innerWidth:960,innerHeight:540,devicePixelRatio:2});o.fire('resize');
  el.format.value='9:16';el.format.onchange();
  assert.deepEqual([o.canvas.width,o.canvas.height,o.canvas.style.width,o.canvas.style.left],[608,1080,'304px','328px'],'9:16, black either side');
  el.format.value='16:9';el.format.onchange();assert.deepEqual([o.canvas.width,o.canvas.height],[1920,1080]);
  // Moved to a screen of another pixel ratio: refitted.
  o.win.devicePixelRatio=1;o.media.shift()();assert.deepEqual([o.canvas.width,o.canvas.height],[960,540]);o.win.devicePixelRatio=2;o.media.shift()();
  assert.deepEqual([o.canvas.width,o.canvas.height],[1920,1080]);
  // Paused, opening and closing keep the picture (the glass is drawn again at the new size; the source is not).
  const uploads=()=>m.gl.allocs.filter(([unit])=>unit===m.gl.TEXTURE0).length;
  // A take and a still are RENDER's, open or not.
  read('gpu.take()');assert.deepEqual([read('takeCanvas.width'),read('takeCanvas.height')],[768,432]);assert.deepEqual(uniform.size,[1920,1080],'the screen drawn again after it');
  // SAVE PNG's own draw, of a change made while paused, reaches the output too.
  el.vhs.click();const s=o.draws.length;try{el.still.click()}catch{}assert.equal(o.draws.length,s+1,'SAVE PNG\'s picture shown');
  frame(clock.T+=33);const held=uploads(),glass=o.draws.length;
  // Closed with OUTPUT: the screen goes back to its own size.
  el.output.click();frame(clock.T+=33);frame(clock.T+=33);assert.equal(uploads(),held,'the paused picture kept, not drawn again from its source');
  void glass;assert.equal(o.win.closed,true);assert.equal(el.output['aria-pressed'],'false');assert.equal(el.note.textContent,'OUTPUT closed.');
  assert.deepEqual([el.screen.width,el.screen.height],preview);
  o.win.closed=false;el.output.click();frame(clock.T+=33);assert.equal(uploads(),held,'nor on opening');
  assert.deepEqual(o.draws.at(-1),[el.screen,0,0,1920,1080],'and shown at once');el.output.click();
  const n=o.draws.length;frame(clock.T+=33);el.play.click();frame(clock.T+=33);frame(clock.T+=33);assert.equal(o.draws.length,n,'nothing goes to a closed window');
  // Closed in a way its page is not told of: the console's next frame notices.
  o.win.closed=false;el.output.click();assert.equal(el.output['aria-pressed'],'true');o.win.closed=true;frame(clock.T+=33);
  assert.equal(el.output['aria-pressed'],'false');assert.deepEqual([el.screen.width,el.screen.height],preview);
  // Pressed while the picture is still starting (its stills decoding): drawing once it is up.
  const o2=outputWindow(),m2=mock({platform:'MacIntel'},{open:()=>o2.win});m2.el.output.click();o2.frame(0);await settle();
  assert.deepEqual([o2.canvas.width,o2.canvas.height,m2.el.screen.width],[1920,1080,1920]);
  const k=o2.draws.length;o2.frame(40);assert.equal(o2.draws.length,k+1,'its frames drive the set');
  // A window closed and another opened at once: the old one's last events and frames touch nothing of the new one's.
  const o3=outputWindow();m2.read('window').open=()=>o3.win;
  m2.el.output.click();m2.el.output.click();assert.equal(m2.read('output.win'),o3.win);
  o2.fire('pagehide');o2.fire('keydown',o2.key('b'));
  assert.equal(m2.read('output.win'),o3.win,'still open');assert.equal(m2.read('model.bypass'),false);
  const d3=o3.draws.length;o2.frame(80);assert.equal(o2.raf.length,0,'its frames stopped');assert.equal(o3.draws.length,d3);
  // The graphics lost: the output goes black with the preview.
  m2.el.screen.webglcontextlost({preventDefault(){}});assert.deepEqual(o3.draws.at(-1),['fill',0,0,1920,1080]);
  // Where the preview cannot start, there is no OUTPUT.
  const m3=mock({platform:'MacIntel'},{open:()=>outputWindow().win},{},html.replace('function initGL(){','function initGL(){throw new Error(\'WebGL is off.\');'));
  await settle();assert.equal(m3.el.meter.textContent,'PREVIEW UNAVAILABLE');assert.equal(m3.el.output.hidden,true);
});
test('OUTPUT: its frames drive the set while it draws, the console\'s when it stops; no frame is drawn twice; hidden, the console runs on',async()=>{
  const clock=handClock(),o=outputWindow({clock}),m=mock({platform:'MacIntel'},{open:()=>o.win},{performance:clock});await settle();
  const {el,read,frame,gl,ev}=m;let t=0;
  el.output.click();el.play.click();
  const draws=()=>o.draws.length;
  o.frame((t+=33)-500);clock.T=t;const a=draws();
  for(let i=0;i<6;i++){t+=33;clock.T=t;o.frame(t-500);frame(t)}   // (its clock starts 0.5 s after the console's)
  assert.equal(draws()-a,6,'one draw a frame: the output\'s, the console\'s standing down');
  const before=gl.count;frame(t);assert.equal(gl.count,before,'the console\'s frame in the same moment draws nothing');
  // Its frames a little later than the console's: still the output's that draw, the console's standing down.
  for(let i=0;i<4;i++){clock.T=t+31;const n=draws();frame(t+31);assert.equal(draws(),n,'not the console\'s');t+=33;clock.T=t;o.frame(t-500);assert.equal(draws(),n+1)}
  // The output's frames stop (hidden): after a tenth of a second the console's draw.
  clock.T=t+=150;frame(t);assert.equal(draws()-a,11);clock.T=t+=33;frame(t);assert.equal(draws()-a,12);
  // Its frames stop: the console's stand in within 60 ms of its last.
  t+=33;clock.T=t;o.frame(t-500);const b=draws(),c0=read('clock');clock.T=t+61;frame(t+61);assert.equal(draws(),b+1);t+=61;
  assert(Math.abs(read('clock')-c0-.061)<1e-6,'one clock across the hand-over: '+(read('clock')-c0));
  // A frame's time behind the last draw's (two clocks a hair apart): counted from there, not held until it catches up.
  const c=draws();frame(t-1000);frame(t-967);assert.equal(draws(),c+1);frame(t);
  // The console hidden while the output is on screen: the set runs on. Both hidden: it pauses, as the console alone does.
  read('document.hidden=true');ev.visibilitychange();assert.equal(read('run'),true,'runs on behind the output');
  o.doc.hidden=true;o.dev.visibilitychange();assert.equal(read('run'),false,'both hidden: paused');
  o.doc.hidden=false;read('document.hidden=false');el.play.click();
  // Closed by its own window while the console is hidden: paused, as the console alone is.
  read('document.hidden=true');ev.visibilitychange();assert.equal(read('run'),true);o.win.close();assert.equal(read('run'),false);
  assert.equal(el.output['aria-pressed'],'false');
  // The output hidden first (minimised), then the console: paused.
  read('document.hidden=false');const o2=outputWindow({clock});read('window').open=()=>o2.win;el.output.click();el.play.click();
  o2.doc.hidden=true;o2.dev.visibilitychange();assert.equal(read('run'),true,'the console on screen plays on');
  read('document.hidden=true');ev.visibilitychange();assert.equal(read('run'),false);
});
test('OUTPUT: the screen is kept on from the window on screen while the set plays',async()=>{
  const clock=handClock(),o=outputWindow({clock}),m=mock({platform:'MacIntel'},{open:()=>o.win},{performance:clock});await settle();
  const {el,read,ev}=m;
  read('locks=[];window.navigator.wakeLock={request:k=>{const l={kind:k,released:false,release(){this.released=true;return Promise.resolve()}};locks.push(l);return Promise.resolve(l)}}');
  el.output.click();el.play.click();await settle();assert.equal(read('locks.length'),1,'the console asks');
  // Hidden behind the output: the browser lets go of the console's lock, and the output's window asks.
  read('document.hidden=true;document.visibilityState="hidden"');ev.visibilitychange();read('locks[0].onrelease()');await settle();
  assert.equal(o.locks.length,1,'asked from the output');assert.equal(o.locks[0].kind,'screen');
  // Shown again: the output's holds. Closed: the console asks again.
  read('document.hidden=false;document.visibilityState="visible"');ev.visibilitychange();await settle();assert.equal(read('locks.length'),1);
  el.output.click();await settle();assert(o.locks[0].released,'the output\'s let go');assert.equal(read('locks.length'),2,'the console asks again');
  el.play.click();await settle();assert(read('locks[1].released'),'paused: let go');
  // The console's own refused, then hidden: the output's asks. The output's refused, then the console shown: it asks.
  read('refuse=true;window.navigator.wakeLock.request=k=>refuse?Promise.reject(new Error("no")):(locks.push({kind:k,release(){return Promise.resolve()}}),Promise.resolve(locks.at(-1)))');
  const o2=outputWindow({clock});read('window').open=()=>o2.win;el.output.click();el.play.click();await settle();assert.equal(read('locks.length'),2);
  read('document.hidden=true;document.visibilityState="hidden"');ev.visibilitychange();await settle();assert.equal(o2.locks.length,1,'asked from the output');
  el.play.click();el.play.click();await settle();o2.win.navigator.wakeLock.request=()=>Promise.reject(new Error('no'));
  el.play.click();el.play.click();await settle();
  read('refuse=false;document.hidden=false;document.visibilityState="visible"');ev.visibilitychange();await settle();assert.equal(read('locks.length'),3,'the console asks once shown');
});
test('OUTPUT: the console\'s keys work there, F or a double-click puts it full screen, the pointer hides after 2 s still; closing the console closes it',async()=>{
  const o=outputWindow(),m=mock({platform:'MacIntel'},{open:()=>o.win});await settle();
  const {el,read,ev}=m;el.output.click();
  o.fire('keydown',o.key('b'));assert.equal(read('model.bypass'),true,'B: BYPASS');
  o.fire('keydown',o.key(' '));assert.equal(read('run'),true,'Space: PLAY');
  assert.equal(read('spaced'),true);o.fire('keyup',o.key(' '));assert.equal(read('spaced'),false,'and let go there');
  o.fire('keydown',o.key('f'));assert.equal(o.full(),true,'F: full screen');assert.equal(read('model.bypass'),true);
  o.fire('keydown',o.key('F'));assert.equal(o.full(),false,'F again: back');
  o.fire('dblclick');assert.equal(o.full(),true,'a double-click');o.fire('dblclick');assert.equal(o.full(),false);
  const due=o.timers.filter(x=>x.f&&x.ms===2000);assert.equal(due.length,1);due[0].f();
  assert(o.doc.body.classList.contains('still'),'the pointer hidden');
  o.fire('mousemove');assert(!o.doc.body.classList.contains('still'),'and shown as it moves');
  assert.equal(o.timers.filter(x=>x.f&&x.ms===2000).length,1,'one timer at a time');
  assert.deepEqual(Object.keys(o.ev).sort(),['dblclick','keydown','keyup','mousemove','pagehide','resize'],'the mouse there bends nothing');
  assert.deepEqual(Object.keys(o.dev),['visibilitychange']);
  ev.pagehide();assert.equal(o.win.closed,true,'the console closed or reloaded closes it');
});
