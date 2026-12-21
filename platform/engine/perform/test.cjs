// Local logic plus a DOM/WebGL API simulation. Real shader tests live in check_gl.py.
const assert=require('node:assert/strict');
const {test}=require('node:test');
const vm=require('node:vm');
const {execFileSync}=require('node:child_process');
const {controller}=require('./controls.js');
const html=execFileSync('python3',['-c','from build import build;print(build())'],{encoding:'utf8'});
const js=html.split('<script>')[1].split('</script>')[0];
const data=JSON.parse(js.split('const assets=')[1].split(';\n')[0]);
function mock(){
  const elements={},events={},uniform={},raf=[],videos=[];
  const gl=new Proxy({
    TEXTURE0:1, getShaderParameter:()=>true,getProgramParameter:()=>true,getUniformLocation:(_,k)=>k,
    uniform1f:(k,v)=>uniform[k]=v,uniform1i:(k,v)=>uniform[k]=v,
    drawArrays(){gl.count=(gl.count||0)+1},count:0
  },{get:(o,k)=>k in o?o[k]:()=>{}});
  function element(tag='div'){
    return {
      tagName:tag.toUpperCase(),style:{setProperty(){}},addEventListener(n,cb){this[n]=cb},
      setAttribute(k,v){this[k]=v},getContext:()=>gl,click(){this.onclick()},
      getBoundingClientRect:()=>({left:0,bottom:100,width:100,height:100}),setPointerCapture(){},
      append(box){for(const id of box.innerHTML.matchAll(/ id="(\w+)"/g))elements[id[1]]=element()},
      async decode(){},pause(){},async play(){},
    };
  }
  for(const item of html.split('<script>')[0].matchAll(/<(\w+) [^>]*?\bid="(\w+)"/g)){
    assert(!elements[item[2]],item[2]);elements[item[2]]=element(item[1]);
  }
  elements.resolution.value='768';
  const ctx={document:{getElementById:id=>elements[id],createElement:tag=>{const obj=element(tag);if(tag==='video')videos.push(obj);return obj},addEventListener:(k,v)=>events[k]=v},
    requestAnimationFrame:f=>raf.push(f),Image:function(){return element('img')},
    window:{addEventListener:(k,v)=>events[k]=v},URL:{createObjectURL:f=>f.name,revokeObjectURL(){}}};
  vm.runInNewContext(js,ctx);
  return {el:elements,ev:events,uniform,gl,videos,frame:t=>raf.shift()(t),state:()=>vm.runInNewContext('model.current()',ctx)};
}
test('self-contained build with local sources only',()=>{
  assert(!html.includes('/*ASSETS*/'));
  assert(html.includes("connect-src 'none'"));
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
test('embedded controls and render loop preserve view state and bypass',async()=>{
  const {el,frame,state,ev,uniform,gl}=mock();await settle();
  frame(1);assert.equal(gl.count,1);assert.equal(uniform.look,0);
  el.play.click();frame(100);frame(140);assert(uniform.decay>0);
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
  el.resolution.value='1280';el.resolution.onchange();frame(340);assert.equal(el.screen.height,720);
  el.reset.click();assert.deepEqual(state(),v);
  el.screen.webglcontextlost({preventDefault(){}});frame(380);assert.match(el.note.textContent,/lost/);
});
test('stale local loads cannot replace a new choice',async()=>{
  const {el,videos}=mock();await settle();
  const file={name:'demo.mp4',type:'video/mp4'};
  el.file.onchange({target:{files:[file]}});
  el.demo.click();videos[0].onloadeddata();assert.equal(el.filename.textContent,'Dusk / 01');
  el.file.onchange({target:{files:[file]}});videos[1].onloadeddata();
  assert.equal(el.filename.textContent,file.name);assert.equal(videos[1].muted,true);
  assert.equal(el.play.textContent,'PLAY');
  el.file.onchange({target:{files:[{type:'image/svg+xml'}]}});
  assert.match(el.note.textContent,/Select a video/);
});
