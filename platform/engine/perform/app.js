const $=id=>document.getElementById(id);
const model=controller(assets.presets), canvas=$('screen');
const note=s=>{$('note').textContent=s};
const labels={syncAmt:'Sync',noiseAmt:'Noise',wet:'Mix',sat:'Color',bri:'Light',con:'Contrast',density:'Mask',curvature:'Curve',segments:'Sides'};
const looks=Object.keys(assets.presets), shapes=['flat','mirror','kaleido'];
const controls=[...knobs,...Object.keys(ranges)];
let gpu,ready=false,run=false,dirty=true,historyValid=false,frameCount=0;
let pointer=null, stamp=0, sampleTime=0, clock=0, media=null, mediaURL='', generation=0;
const base=document.createElement('canvas'),ctx=base.getContext('2d',{alpha:false});
const back=new Image(),front=new Image();
function pressed(id,value){$(id).setAttribute('aria-pressed',String(value))}
function clearTrail(){historyValid=false;dirty=true}
function cancelGesture(){pointer=null;model.release()}
function refresh(){
  const v=model.current(),[x,y]=model.xy;
  for(const name of looks) pressed(name.toLowerCase(),name===v.name);
  shapes.forEach((id,i)=>pressed(id,v.shape===i));
  pressed('bypass',model.bypass);
  $('point').style.left=x*100+'%'; $('point').style.bottom=y*100+'%';
  $('readout').textContent=Math.round(100*x)+' / '+Math.round(100*y);
  $('title').textContent='PREVIEW / '+(model.bypass||!v.wet?'CLEAN':v.name+(v.shape?' + '+shapes[v.shape].toUpperCase():''));
  for(const k of controls){
    const el=$(k);
    el.value=Math.round(v[k]);
    el.style.setProperty('--v',100*(+el.value-el.min)/(el.max-el.min)+'%');
    $(k+'Out').textContent=el.value;
  }
  dirty=true;
}
for(const k of controls){
  const [min,max]=ranges[k]||[0,100];
  const box=document.createElement('div');
  box.className='mix';
  box.innerHTML='<label for="'+k+'">'+(labels[k]||k).toUpperCase()+'<output id="'+k+'Out"></output></label>'+
    '<input id="'+k+'" type="range" min="'+min+'" max="'+max+'">';
  $(ranges[k]?'expert':'mixers').append(box);
  $(k).oninput=ev=>{
    model.adjust(k,+ev.target.value);
    if(k==='wet'&&model.current().wet===0) clearTrail();
    refresh();
  };
}
function choose(name){
  cancelGesture(); model.select(name); clearTrail();refresh();
  note(model.bypass?'Bypass remains on. Press BYPASS to see the selected look.':'Hold and drag to perform. Release to restore the selected look.');
}
for(const name of looks) $(name.toLowerCase()).onclick=()=>choose(name);
shapes.forEach((id,i)=>$(id).onclick=()=>{model.adjust('shape',i);clearTrail();refresh()});
$('reset').onclick=()=>choose(model.current().name);
$('bypass').onclick=()=>{cancelGesture();model.toggle();clearTrail();refresh();note(model.bypass?'Clean picture. Press BYPASS again to restore effects.':'Effects restored.')};
for(const slot of ['A','B']){
  $('store'+slot).onclick=()=>{model.store(slot);$('recall'+slot).disabled=false;persist(slot)};
  $('recall'+slot).onclick=()=>{cancelGesture();model.recall(slot);clearTrail();refresh();note('Scene '+slot+' recalled.'+(model.bypass?' Bypass remains on.':''))};
}
function view(master){
  $('master').hidden=!master;
  pressed('perform',!master);pressed('edit',master);
}
$('perform').onclick=()=>view(false);
$('edit').onclick=()=>view(true);
function release(){cancelGesture();refresh()}
for(const el of [canvas,$('pad')]){
  function track(e){
    if(pointer!==e.pointerId) return;
    const r=el.getBoundingClientRect();
    model.move((e.clientX-r.left)/r.width,(r.bottom-e.clientY)/r.height);
    refresh();
  }
  el.onpointerdown=e=>{
    if(pointer!==null||e.button!==0)return;
    el.setPointerCapture(e.pointerId);pointer=e.pointerId;track(e);
  };
  el.onpointermove=track;
  el.onpointerup=el.onpointercancel=el.onlostpointercapture=e=>{if(pointer===e.pointerId)release()};
}
$('pad').onkeydown=e=>{
  if(!e.key.startsWith('Arrow')) return;
  e.preventDefault();
  const [x,y]=model.xy;
  model.move(x+.08*((e.key==='ArrowRight')-(e.key==='ArrowLeft')),y+.08*((e.key==='ArrowUp')-(e.key==='ArrowDown')));
  refresh();
};
$('pad').onkeyup=e=>{if(e.key.startsWith('Arrow'))release()};
$('pad').onblur=release;
window.addEventListener('blur',release);
document.addEventListener('visibilitychange',()=>{if(document.hidden){release();setRun(false)}});
document.addEventListener('keydown',e=>{
  if(e.repeat||e.ctrlKey||e.altKey||e.metaKey||/INPUT|BUTTON|SELECT|A/.test(e.target.tagName))return;
  if(e.key===' '){e.preventDefault();$('play').click()}
  if(e.key.toLowerCase()==='b')$('bypass').click();
  if(['1','2','3'].includes(e.key))choose(looks[+e.key-1]);
});
function initGL(){
  const g=canvas.getContext('webgl',{antialias:false,alpha:false,preserveDrawingBuffer:true,depth:false});
  if(!g)throw Error('WebGL unavailable. Open the downloaded HTML in a WebGL-enabled browser.');
  const p=g.createProgram();
  for(const [type,src] of [[g.VERTEX_SHADER,assets.vert],[g.FRAGMENT_SHADER,assets.frag]]){
    const shader=g.createShader(type);
    g.shaderSource(shader,src);g.compileShader(shader);
    if(!g.getShaderParameter(shader,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(shader));
    g.attachShader(p,shader);
  }
  g.bindAttribLocation(p,0,'pos');g.linkProgram(p);
  if(!g.getProgramParameter(p,g.LINK_STATUS))throw Error(g.getProgramInfoLog(p));
  g.useProgram(p);
  g.bindBuffer(g.ARRAY_BUFFER,g.createBuffer());
  g.bufferData(g.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),g.STATIC_DRAW);
  g.vertexAttribPointer(0,2,g.FLOAT,false,0,0);g.enableVertexAttribArray(0);
  const uniforms={};
  for(const k of [...controls,'size','look','clock','shape','tex','history'])uniforms[k]=g.getUniformLocation(p,k);
  const u=uniforms;
  for(let i=0;i<2;i++){
    g.activeTexture(g.TEXTURE0+i);g.bindTexture(g.TEXTURE_2D,g.createTexture());
    for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.LINEAR);
    for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
  }
  g.uniform1i(u.tex,0);g.uniform1i(u.history,1);
  g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL,true);
  function resize(){
    canvas.width=base.width=+$('resolution').value;
    canvas.height=base.height=canvas.width*9/16;
    g.viewport(0,0,base.width,base.height);g.uniform2f(u.size,base.width,base.height);
    g.activeTexture(g.TEXTURE1);
    g.texImage2D(g.TEXTURE_2D,0,g.RGBA,base.width,base.height,0,g.RGBA,g.UNSIGNED_BYTE,null);
    clearTrail();
  }
  function draw(dt){
    const v=animated(model.current(),dt),clean=model.bypass||v.wet===0;
    g.activeTexture(g.TEXTURE0);
    g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,base);
    g.uniform1i(u.look,looks.indexOf(v.name));g.uniform1i(u.shape,v.shape);
    g.uniform1f(u.clock,clock);
    for(const k of controls)g.uniform1f(u[k],v[k]/(['hue','segments'].includes(k)?1:100));
    g.uniform1f(u.wet,clean?0:v.wet/100);
    g.uniform1f(u.decay,historyValid&&!clean&&dt>0&&dt<=.125?Math.pow(.78*v.decay/100,Math.max(.5,30*dt)):0);
    g.drawArrays(g.TRIANGLE_STRIP,0,4);
    g.activeTexture(g.TEXTURE1);
    // Overwrite the previous texture even on bypass.
    g.copyTexSubImage2D(g.TEXTURE_2D,0,0,0,0,0,base.width,base.height);
    historyValid=!clean;
  }
  return {resize,draw};
}
function drawSource(){
  const w=base.width,h=base.height;
  if(media){
    const mw=media.videoWidth||media.naturalWidth,mh=media.videoHeight||media.naturalHeight;
    const scale=Math.min(w/mw,h/mh);
    ctx.fillStyle='black';ctx.fillRect(0,0,w,h);
    ctx.drawImage(media,(w-mw*scale)/2,(h-mh*scale)/2,mw*scale,mh*scale);
  }else{
    const motion=.5-.5*Math.cos(.29*clock+1.14);
    ctx.drawImage(back,150*motion,0,768,432,0,0,w,h);
    ctx.drawImage(front,949*motion,0,768,432,0,0,w,h);
  }
}
function setRun(next){
  transport(next);
  run=next;stamp=sampleTime=frameCount=0;dirty=true;
  $('play').textContent=next?'PAUSE':'PLAY';
  if(media?.tagName==='VIDEO'){
    const m=media;
    if(run)m.play().catch(()=>{if(m===media&&run){setRun(false);note('Playback unavailable. Try another local clip.')}});
    else m.pause();
  }
}
function swap(next,url,name){
  setRun(false);cancelGesture();
  if(mediaURL)URL.revokeObjectURL(mediaURL);
  media=next;mediaURL=url;clock=0;clearTrail();refresh();
  $('filename').textContent=name;
  note('Loaded '+name+'. Press Play. All processing stays in this browser.');
}
$('play').onclick=()=>setRun(!run);
$('demo').onclick=()=>{generation++;swap(null,'','Dusk / 01')};
$('file').onchange=e=>{
  const file=e.target.files[0];e.target.value='';
  if(!file)return;
  const token=++generation;
  const video=file.type.startsWith('video/');
  if(!video&&!['image/png','image/jpeg','image/webp'].includes(file.type)){note('Select a video, PNG, JPG or WebP.');return}
  note('Opening local file…');
  const item=video?document.createElement('video'):new Image(),url=URL.createObjectURL(file);
  if(video){
    item.muted=true;item.playsInline=true;item.loop=true;item.preload='auto';
    item.onseeking=()=>{if(media===item)clearTrail()};
  }
  item[video?'onloadeddata':'onload']=()=>{
    item[video?'onloadeddata':'onload']=null;
    if(token!==generation){URL.revokeObjectURL(url);return}
    swap(item,url,file.name);
  };
  item.onerror=()=>{
    if(item===media)swap(null,'','Dusk / 01');
    URL.revokeObjectURL(url);
    if(token===generation)note('Cannot decode that file. Try H.264 MP4 or a still image.');
  };
  item.src=url;
};
$('resolution').onchange=()=>{if(!capture)gpu?.resize()};
$('still').onclick=()=>{
  if(!ready)return;
  if(dirty){drawSource();gpu.draw(0);dirty=false}
  canvas.toBlob(blob=>{
    if(!blob)return;
    const a=document.createElement('a');
    a.href=URL.createObjectURL(blob);a.download='CLUB66-ANALOG.png';a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  });
};
function tick(time){
  if(!ready)return;
  if((dirty&&!run)||(run&&time-stamp>=31)){
    const dt=run&&stamp?(time-stamp)/1000:0;
    stamp=time;clock+=dt;
    try{
      drawSource();gpu.draw(dt);dirty=false;
      const info=base.width+' × '+base.height;
      if(!run)$('meter').textContent=info+' / PAUSED';
      else if(!sampleTime){sampleTime=time;frameCount=0;$('meter').textContent=info}
      else if(++frameCount&&time-sampleTime>=1000){
        $('meter').textContent=info+' / '+Math.round(1000*frameCount/(time-sampleTime))+' FPS';
        sampleTime=time;frameCount=0;
      }
    }catch(err){setRun(false);clearTrail();dirty=false;note('Preview paused. '+err.message)}
  }
  requestAnimationFrame(tick);
}
canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();ready=false;setRun(false);release();clearTrail();note('Graphics context lost. Reload the file to restart.')});
async function boot(){
  refresh();
  try{
    gpu=initGL();gpu.resize();
    back.src=assets.back;front.src=assets.front;
    await Promise.all([back.decode(),front.decode()]);
    ready=true;requestAnimationFrame(tick);
  }catch(e){note(e.message);$('meter').textContent='PREVIEW UNAVAILABLE'}
}

