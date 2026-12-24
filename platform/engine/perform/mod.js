// CLUB66 modulation: two LFOs and a motion recorder, locked to the beat. See README.md, "Modulation".
// These are control voltages: they move the instrument's own knobs when the picture is drawn. Scenes never change.
const lfoTargets=['bend','vbend','chroma','drive','amount','freq','feedback','timebase','wet','hue','snow','ghost','zoom','spin','tint',
  'keyClip','paintZoom','colourMix','scanHeight','scanPersist','framing','tilt','focus',
  // SYNTH's generators.
  'synthFreq','synthAngle','synthWave','synthSpread','synthCross','synthRate','synthScale','synthWarp','synthNoise','synthSides','synthSize','synthKey','synthFm'];
// Beats a cycle: 4 bars, 2 bars, a bar, 1/2, 1/4, 1/8, 1/16.
const lfoRates=[16,8,4,2,1,.5,.25];
const lfoShapes=['sine','triangle','up','down','square','random'];
const modClamp=(x,a,b)=>Math.max(a,Math.min(b,x));
function modLimits(key){
  if(typeof ranges==='object'&&ranges[key])return ranges[key];
  return [0,100];
}
// One LFO's output, -1 to 1, at `phase` cycles. RANDOM holds a new value each cycle, the same each time it comes round.
function lfoValue(shape,phase){
  const cycle=Math.floor(phase),u=phase-cycle;
  if(shape==='sine')return Math.sin(2*Math.PI*u);
  if(shape==='triangle')return u<.25?4*u:u<.75?2-4*u:4*u-4;
  if(shape==='up')return 2*u-1;
  if(shape==='down')return 1-2*u;
  if(shape==='square')return u<.5?1:-1;
  const s=Math.sin(cycle*12.9898+78.233)*43758.5453;
  return 2*(s-Math.floor(s))-1;
}
// An LFO swings its knob either side of where the performer left it: DEPTH 100 spans the knob's whole range.
function applyLFO(v,lfo,beat){
  if(!lfo?.on||!(lfo.depth>0)||!Object.hasOwn(v,lfo.target))return v;
  const [lo,hi]=modLimits(lfo.target),beats=lfoRates[lfo.rate]??4;
  const s=lfoValue(lfo.shape,beat/beats);
  return {...v,[lfo.target]:modClamp(v[lfo.target]+lfo.depth/100*(hi-lo)/2*s,lo,hi)};
}
// The motion recorder. REC starts at the beat it is pressed nearest and runs for 1, 2 or 4 bars; every knob moved during
// that time, the XY pad's BEND and CHROMA included, is written 24 times a beat. Then it loops on the beat until
// CLEAR. A knob the performer moves while it plays is handed back to them; the pad held live wins over its lanes.
// Kept (RESET in SIMPLE): recording or playing stops, and the take is kept, as it was, to play again (resume).
function motionRecorder(keys){
  const STEPS=24;
  let state='idle',origin=0,length=4,base=null,lanes=new Map(),last=-1,look='';
  function play(beat,v,padLive){
    const steps=length*STEPS,i=((Math.floor((beat-origin)*STEPS)%steps)+steps)%steps,out={...v};
    for(const [k,a] of lanes)if(!(padLive&&(k==='bend'||k==='chroma')))out[k]=a[i];
    return out;
  }
  function finish(){
    for(const a of lanes.values()){const end=a[Math.max(0,last)];for(let j=last+1;j<a.length;j++)a[j]=end}
    state=lanes.size?'playing':'idle';
  }
  // Pressed again while recording, or the look changed: the loop is what was recorded so far, to the nearest whole beat.
  function stop(beat){
    const beats=Math.max(1,Math.min(length,Math.round(beat-origin)));
    if(beats<length){for(const [k,a] of lanes)lanes.set(k,a.slice(0,beats*STEPS));length=beats;last=Math.min(last,beats*STEPS-1)}
    finish();
  }
  return {
    get state(){return state},
    get lanes(){return [...lanes.keys()]},
    get length(){return length},
    // Pressed just before a beat, the take starts on it (the moment before it is not recorded), not a beat early.
    arm(beat,beats,v){state='recording';origin=Math.round(beat);length=beats;base={...v};lanes=new Map();last=-1;look=v.name},
    clear(){state='idle';lanes=new Map()},
    stop(beat){if(state!=='recording')return this.clear();stop(beat)},
    keep(beat){if(state==='recording')stop(beat);if(state==='playing')state='kept'},
    resume(){if(state==='kept')state='playing'},
    release(key){if(state!=='playing')return;lanes.delete(key);if(!lanes.size)state='idle'},
    step(beat,v,padLive){
      if(state==='recording'){
        const t=beat-origin;
        if(t>=length)finish();else if(v.name!==look)stop(beat);
        else if(t>=0){
          const i=Math.min(length*STEPS-1,Math.floor(t*STEPS));
          for(const k of keys){
            if(!lanes.has(k)){
              if(v[k]===base[k])continue;
              const a=new Float32Array(length*STEPS).fill(base[k]);lanes.set(k,a);
            }
            const a=lanes.get(k);for(let j=Math.max(0,last+1);j<=i;j++)a[j]=v[k];
          }
          last=Math.max(last,i);
        }
        return v;
      }
      return state==='playing'?play(beat,v,padLive):v;
    },
    // What the lanes play at a beat, recording nothing (for the signal chain's field, shown a tick later).
    peek(beat,v,padLive){return state==='playing'?play(beat,v,padLive):v},
  };
}
if(typeof module==='object')module.exports={lfoTargets,lfoRates,lfoShapes,lfoValue,applyLFO,motionRecorder};
