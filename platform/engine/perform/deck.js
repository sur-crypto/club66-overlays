// The source keeps running underneath the loop. Bypass and source changes dump it.
const cache=sampler(), modes=['freeze','repeat','reverse','delay','echo','scratch'];
let lossAt=-10, nextChannel=0;
function showMode(){
  for(const id of modes)pressed(id,cache.mode===id);
  pressed('forward',cache.mode==='forward');
  $('timing').textContent=cache.mode==='forward'?'SOURCE':cache.mode.toUpperCase();
  dirty=true;
}
function normal(){
  cache.reset();lossAt=-10;
  $('seek').value=100;$('seek').style.setProperty('--v','100%');cache.scrub(1);showMode();clearTrail();
}
function timeMode(mode){
  if(mode==='forward'||mode===cache.mode){normal();return}
  if(model.bypass||!model.current().wet)return note('Enable FX and raise MIX first.');
  const bpm=bpmNow(), beats=+$('division').value||1;
  if(!cache.select(mode,clock,bpm,beats))return note('Play a little longer to fill the buffer, or select a shorter beat.');
  showMode();clearTrail();
  note('Video only. Press SOURCE to return to the current frame.');
}
for(const id of [...modes,'forward'])$(id).onclick=()=>timeMode(id);
$('division').onchange=()=>{
  const mode=cache.mode;
  if(!['forward','scratch','freeze'].includes(mode)){
    if(!cache.select(mode,clock,bpmNow(),+$('division').value))
      note('Not enough frames for this length. Previous length retained.');
  }
};
$('seek').oninput=()=>{
  const x=+$('seek').value/100;
  $('seek').style.setProperty('--v',x*100+'%');
  if(cache.mode!=='scratch')timeMode('scratch');
  cache.scrub(x);dirty=true;
};
$('seek').onchange=()=>{if(cache.mode==='scratch')normal()};
$('seek').onpointercancel=()=>{if(cache.mode==='scratch')normal()};
// The source's codec first (MOSH), then the sampler, SLIT SCAN, and HOLD on whatever they show.
function sourceFX(){moshFX();sampleFX();slitFX();holdFX()}
// MOSH (mosh.js): the source decoded by a codec that loses its key frames. KEY sends one on the beat (0: never).
const mosh={on:false,bloom:false,key:0,codec:null,canvas:null,pixels:null,lastKey:null};
function moshFX(){
  if(!mosh.on||model.bypass||!model.current().wet){mosh.codec=null;return}
  const [cw,ch]=moshSize(base.width,base.height);
  if(!mosh.codec||mosh.codec.width!==cw||mosh.codec.height!==ch){
    mosh.canvas=document.createElement('canvas');mosh.canvas.width=cw;mosh.canvas.height=ch;
    mosh.pixels=mosh.canvas.getContext('2d',{alpha:false,willReadFrequently:true});mosh.codec=moshCodec(cw,ch);mosh.lastKey=null;
  }
  // Paused, the decoder holds its picture.
  if(run||!mosh.codec.started){
    mosh.pixels.drawImage(base,0,0,cw,ch);
    const frame=mosh.pixels.getImageData(0,0,cw,ch);
    let keyNow=false;
    if(mosh.key>0){const k=Math.floor(beatPosition()/mosh.key);keyNow=mosh.lastKey!==null&&k!==mosh.lastKey;mosh.lastKey=k}
    frame.data.set(mosh.codec.frame(frame.data,{keyNow,bloom:mosh.bloom}));
    mosh.pixels.putImageData(frame,0,0);
  }
  ctx.drawImage(mosh.canvas,0,0,base.width,base.height);
}
function sampleFX(){
  if(model.bypass||!model.current().wet)return;
  cache.push(clock,old=>{
    // About 512 x 288 worth of pixels, in the frame's shape.
    const c=old||document.createElement('canvas'),cw=Math.round(Math.sqrt(147456*base.width/base.height)),ch=Math.round(147456/cw);
    if(c.width!==cw||c.height!==ch){c.width=cw;c.height=ch}
    c.getContext('2d',{alpha:false}).drawImage(base,0,0,c.width,c.height);
    return c;
  });
  const sample=cache.read(clock);
  if(!sample)return;
  if(cache.mode==='echo'){
    ctx.save();ctx.globalCompositeOperation='lighten';ctx.globalAlpha=.65;
  }
  ctx.drawImage(sample,0,0,base.width,base.height);
  if(cache.mode==='echo')ctx.restore();
}
// SLIT SCAN: the frame store read with its address offset band by band, so each band of lines (or of columns) is
// from its own moment: DOWN has the top now and the bottom DEPTH ago, UP the reverse, ACROSS runs left to right, and
// WAVE rolls the delay down the picture once a bar. Frames are stored 30 a second, so the delay steps a frame at a time.
const slit={on:false,mode:'down',beats:1};
function slitDelay(mode,u,beat){
  if(mode==='up')return 1-u;
  if(mode==='wave')return .5-.5*Math.cos(2*Math.PI*(u-beat/4));
  return u;
}
function slitFX(){
  if(!slit.on||model.bypass||!model.current().wet||cache.length<2)return;
  const depth=Math.min(cache.span,60*slit.beats/bpmNow());
  if(!(depth>0))return;
  const w=base.width,h=base.height,across=slit.mode==='across',size=across?w:h,beat=beatPosition();
  const bands=Math.min(120,Math.max(8,Math.round(size/6)));
  // Neighbouring bands from the same stored frame are copied as one.
  let from=0,frame=null;
  const copy=to=>{
    if(!frame)return;
    const a=Math.round(from*size/bands),b=Math.round(to*size/bands),fw=frame.width,fh=frame.height;
    if(across)ctx.drawImage(frame,a*fw/w,0,(b-a)*fw/w,fh,a,0,b-a,h);
    else ctx.drawImage(frame,0,a*fh/h,fw,(b-a)*fh/h,0,a,w,b-a);
  };
  for(let i=0;i<bands;i++){
    const age=slitDelay(slit.mode,(i+.5)/bands,beat)*depth,next=age<1/30?null:cache.at(age);
    if(next!==frame){copy(i);from=i;frame=next}
  }
  copy(bands);
}
// STROBE HOLD: a frame store grabs the picture at the start of each hit and shows it for the hit's share.
let held=null,heldHit=null;
function holdFX(){
  if(!strobe.on||strobe.mode!=='hold'||model.bypass||!model.current().wet){heldHit=null;return}
  const position=beatPosition()*strobe.hits,hit=Math.floor(position);
  if(!held||held.width!==base.width||held.height!==base.height){held=document.createElement('canvas');held.width=base.width;held.height=base.height;heldHit=null}
  if(hit!==heldHit){heldHit=hit;held.getContext('2d',{alpha:false}).drawImage(base,0,0)}
  if(position-hit<strobe.duty)ctx.drawImage(held,0,0,base.width,base.height);
}
$('loss').onclick=()=>{
  if(!run||model.bypass||!model.current().wet)return note('Press PLAY with FX enabled for signal loss.');
  lossAt=clock;clearTrail();
};
const channels=Object.keys(assets.clips);
$('channel').disabled=!channels.length;
$('channel').onclick=()=>{
  if(!channels.length)return;
  const id=channels[nextChannel++%channels.length];
  openMedia({name:$(id).textContent,type:'video/mp4'},assets.clips[id],true);
};
showMode();
