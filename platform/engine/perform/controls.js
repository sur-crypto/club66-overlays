// Scene snapshots contain settings only. Never persist media or momentary offsets.
const knobs = ['drive','chroma','bend','syncAmt','decay','noiseAmt','wet'];
const ranges = {hue:[-180,180,0], sat:[0,200,100], bri:[-50,50,0], con:[0,200,100],
                density:[0,100,85], curvature:[0,100,40], segments:[2,16,6]};
const clamp = (x,a,b) => Math.max(a,Math.min(b,x));
function controller(presets) {
  let xy=[0,0], scene, bypass=false;
  const memory=new Map();
  function release(){ xy=[0,0]; }
  function select(name){
    if(!Object.hasOwn(presets,name)) throw Error('Unknown look');
    scene={name,shape:0};
    for(const [i,k] of knobs.entries()) scene[k]=presets[name][i];
    for(const [k,v] of Object.entries(ranges)) scene[k]=v[2];
    release();
  }
  function adjust(key,x){
    if(!Number.isFinite(x)) throw Error('Control must be a number');
    const limits=knobs.includes(key)?[0,100]:key==='shape'?[0,2]:ranges[key];
    if(!Array.isArray(limits)) throw Error('Unknown control');
    scene[key]=clamp(Math.round(x),limits[0],limits[1]);
  }
  select('MONITOR');
  return {
    select,release,adjust,
    get xy(){return [...xy]},
    get bypass(){return bypass},
    toggle(){release();bypass=!bypass},
    move(x,y){
      if(!Number.isFinite(x)||!Number.isFinite(y)) return release();
      xy=[clamp(x,0,1),clamp(y,0,1)];
    },
    store(slot){memory.set(slot,{...scene})},
    recall(slot){if(memory.has(slot)){release();scene={...memory.get(slot)}}},
    current(){
      const v={...scene};
      v.bend+=(100-v.bend)*xy[0]; v.chroma+=(100-v.chroma)*xy[1];
      return v;
    }
  }
}
if(typeof module==='object') module.exports={controller,knobs,ranges};
