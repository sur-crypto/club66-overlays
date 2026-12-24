// The source keeps running underneath the loop. Bypass dumps it; a new source is cut in underneath it, as into a
// hardware frame store, so a loop or FREEZE holds the old picture until LIVE.
const cache=sampler(), modes=['freeze','repeat','reverse','delay','echo','scratch'];
let lossAt=-10, nextChannel=0;
function showMode(){
  for(const id of modes)pressed(id,cache.mode===id);
  pressed('forward',cache.mode==='forward');
  $('timing').textContent=cache.mode==='forward'?'LIVE':cache.mode.toUpperCase();
  dirty=true;
}
function normal(){
  cache.reset();lossAt=-10;
  $('seek').value=100;$('seek').style.setProperty('--v','100%');cache.scrub(1);showMode();clearTrail();
}
function timeMode(mode){
  if(mode==='forward'||mode===cache.mode){normal();return note('LIVE: the current frame.')}
  if(model.bypass||!model.current().wet)return note(firstLook('the sampler replays the set\'s frames'));
  const bpm=bpmNow(), beats=+$('division').value||1;
  if(!cache.select(mode,clock,bpm,beats))return note('Play a little longer to fill the buffer, or select a shorter beat.');
  showMode();clearTrail();
  note('Video only. Press LIVE to return to the current frame.');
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
  // Refused (no look, or too little in the store): the slider goes back to now.
  if(cache.mode!=='scratch'){$('seek').value=100;$('seek').style.setProperty('--v','100%');return}
  cache.scrub(x);dirty=true;
};
$('seek').onchange=()=>{if(cache.mode==='scratch')normal()};
$('seek').onpointercancel=()=>{if(cache.mode==='scratch')normal()};
// The source's codec first (MOSH), then the sampler, SLIT SCAN, and HOLD on whatever they show.
function sourceFX(){moshFX();sampleFX();holdFX()}
// MOSH (mosh.js): the source decoded by a codec that loses its key frames. KEY sends one on the beat (0: never).
// The codec runs in a worker, a frame behind the source; until its first frame is back the source shows.
const mosh={on:false,bloom:false,key:0,thread:null,live:false,grab:null,shown:null,image:null,lastKey:null,seen:-1};
// A clip presents its own frames (24 or 25 a second, say) while the set ticks at up to 30: the codec codes a frame only
// when the clip has shown a new one, as a camera or a player feeding an encoder would. A repeated frame would be coded
// as a P frame with no motion, and BLOOM would then repeat nothing. DUSK and stills are coded every tick, as are clips
// in a browser without requestVideoFrameCallback.
const presented={item:null,count:0};
function newFrame(){
  if(media?.tagName!=='VIDEO'||!media.requestVideoFrameCallback)return true;
  if(presented.item!==media){
    const item=media;presented.item=item;presented.count++;
    const on=()=>{if(presented.item===item){presented.count++;item.requestVideoFrameCallback(on)}};
    item.requestVideoFrameCallback(on);
  }
  return presented.count!==mosh.seen;
}
function moshFX(){
  if(!mosh.on||model.bypass||!model.current().wet){if(mosh.live){mosh.thread.reset();mosh.live=false}return}
  const [cw,ch]=moshSize(base.width,base.height);
  mosh.thread||=moshThread();
  if(!mosh.live||mosh.shown.width!==cw||mosh.shown.height!==ch){
    for(const k of ['grab','shown']){mosh[k]=document.createElement('canvas');mosh[k].width=cw;mosh[k].height=ch}
    mosh.image=mosh.shown.getContext('2d',{alpha:false}).createImageData(cw,ch);
    mosh.thread.reset();mosh.live=true;mosh.lastKey=null;
  }
  // Paused, the decoder holds its picture.
  if((run||!mosh.thread.started)&&!mosh.thread.busy&&(newFrame()||!mosh.thread.started)){
    mosh.seen=presented.count;
    // Kept in memory for reading: read back from the GPU instead, Safari stalls for 20 ms or more a frame.
    const grab=mosh.grab.getContext('2d',{alpha:false,willReadFrequently:true});
    grab.drawImage(base,0,0,cw,ch);
    let keyNow=false;
    if(mosh.key>0){const k=Math.floor(beatPosition()/mosh.key);keyNow=mosh.lastKey!==null&&k!==mosh.lastKey;mosh.lastKey=k}
    mosh.thread.submit(grab.getImageData(0,0,cw,ch).data,cw,ch,{keyNow,bloom:mosh.bloom});
  }
  const got=mosh.thread.take();
  if(got.fresh){
    mosh.image.data.set(got.out);mosh.shown.getContext('2d',{alpha:false}).putImageData(mosh.image,0,0);
  }
  if(mosh.thread.started)ctx.drawImage(mosh.shown,0,0,base.width,base.height);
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
  // SLIT SCAN reads the store from where the sampler is playing, so it works on whatever the sampler shows.
  const behind=cache.behind(clock),slitting=slitReady();
  if(slitting&&cache.mode!=='echo')return slitFX(behind??0);
  if(slitting)slitFX(0);
  const sample=cache.read(clock);
  if(!sample)return;
  if(cache.mode==='echo'){
    ctx.save();ctx.globalCompositeOperation='lighten';ctx.globalAlpha=.65;
  }
  if(slitting)slitFX(behind);else ctx.drawImage(sample,0,0,base.width,base.height);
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
function slitReady(){return slit.on&&!model.bypass&&model.current().wet&&cache.length>=2&&cache.span>0}
// behind: where in the store the sampler is playing, seconds behind its newest frame.
function slitFX(behind){
  const depth=Math.min(cache.span,60*slit.beats/bpmNow());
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
  const half=cache.length>1?cache.span/(cache.length-1)/2:0;
  for(let i=0;i<bands;i++){
    // Every band, the newest too, comes from the store, so the picture has one resolution with no seam.
    // The nearest stored frame to each band's moment, so the newest band shows the newest frame.
    const age=behind+slitDelay(slit.mode,(i+.5)/bands,beat)*depth,next=cache.at(age-half);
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
  if(model.bypass||!model.current().wet)return note(firstLook('SIGNAL LOSS drops the set\'s signal'));
  if(!run)return note('Press PLAY first: SIGNAL LOSS needs the picture running.');
  lossAt=clock;clearTrail();note('SIGNAL LOSS: the carrier drops for 0.3 s, then the set relocks.');
};
// The bundled clips, then SYNTH.
const channels=[...Object.keys(assets.clips),'synth'];
$('channel').onclick=()=>{
  if(!channels.length)return;
  const cue=arm('source','channel');if(cue==='cancelled')return;
  const was=nextChannel,id=channels[nextChannel++%channels.length];
  if(cue){cue.undo=()=>nextChannel=was;cue.name='CH + ('+$(id).textContent+')'}
  if(id==='synth'){
    // As a clip tuned in: dead air for a moment, then a signal at its own timing that the set has to find.
    const go=()=>{
      generation++;swap(synth,'','SYNTH',!run);if(!run)return;
      if(!model.bypass&&model.current().wet){lossAt=clock;retune=1+Math.floor(Math.random()*signalField)}
      note(sound?'Channel changed. Audio continues.':'Channel changed.');
    };
    // Armed, it lets go of a clip still opening at once, as the SYNTH button does.
    if(cue){generation++;cue.act=go}else go();
    return;
  }
  openMedia({name:$(id).textContent,type:'video/mp4'},assets.clips[id],true,cue);
};
showMode();
