// CLUB66 listening: what BASS, MIDS and HATS hear in a sound, from the analyser's spectrum (dB a bin) each frame drawn.
// Causal: nothing looks ahead, and a running reference stands in for a whole track's peak, so a quiet feed and a hot
// one move the picture alike. Three responses a band:
// - HIT: the rise of the band's log spectrum from the frame before (falls ignored), against its running peak. A
//   sustained bassline does not rise, so the kick stands clear of it.
// - LEVEL: the band's level against its running peak, as an amplitude.
// - HYBRID: 65% HIT and 35% LEVEL, after the "hybrid" envelope of extract_frame_envelope in Kentskooking's
//   ComfyUI-MiniMaxH3-Experiment (sampling/audio_lora.py, MIT), made causal.
// Then an instant attack (ATTACK slows it), a release to 10% in RELEASE seconds (167 ms: four frames at 24 fps), and a
// power curve (SHARP: higher makes hits sharper). A gate keeps silence and steady noise (a room, hum, hiss) from
// moving anything: the sound must be above a floor, and its onsets must stand out from their own average, as music's do.
const listenBands={bass:[30,180],mids:[250,2000],hats:[4600,9600]};
const listenDefaults={sens:1,attack:0,release:.167,sharp:1.75,response:{bass:'hybrid',mids:'hybrid',hats:'hybrid'}};
function listener(){
  const FLOOR=-110,keys=Object.keys(listenBands);
  let prev=null,gate=0,slow=FLOOR,onAll=0,onMean=0,onPeak=0,binsOf=0;
  const band={};
  for(const k of keys)band[k]={i0:0,i1:0,onRef:0,lvRef:FLOOR,env:0,hit:0,level:0,out:0};
  const edges=(len,rate)=>{
    const hz=rate/(2*len);
    for(const k of keys){const [lo,hi]=listenBands[k];band[k].i0=Math.max(1,Math.ceil(lo/hz));band[k].i1=Math.min(len,Math.max(band[k].i0+1,Math.ceil(hi/hz)))}
    binsOf=len;prev=new Float32Array(len).fill(FLOOR);
  };
  // A band's level (dB, from its mean power) and onset (mean rise, dB) this frame.
  function measure(spec,i0,i1){
    let p=0,rise=0;
    for(let i=i0;i<i1;i++){
      const v=spec[i]>FLOOR?spec[i]:FLOOR;p+=10**(v/10);
      if(v>prev[i])rise+=v-prev[i];
    }
    const n=i1-i0;return [10*Math.log10(p/n+1e-30),rise/n];
  }
  return {
    get gate(){return gate},
    get crest(){return onPeak/(onMean+1e-6)},
    get slow(){return slow},
    band:k=>band[k],
    reset(){prev=null;gate=0;slow=FLOOR;onAll=onMean=onPeak=0;for(const k of keys)Object.assign(band[k],{onRef:0,lvRef:FLOOR,env:0,hit:0,level:0,out:0})},
    // spec: the analyser's dB a bin; rate: its sample rate; dt: seconds since the last frame; o: listenDefaults' keys.
    step(spec,rate,dt,o=listenDefaults){
      // The first frame only sets where the next rises from (from nothing, it would be one huge rise).
      if(!prev||binsOf!==spec.length){edges(spec.length,rate);for(let i=0;i<spec.length;i++)prev[i]=spec[i]>FLOOR?spec[i]:FLOOR;return {bass:0,mids:0,hats:0,gate}}
      dt=Math.min(Math.max(dt,0),.25);
      const hz=rate/(2*spec.length),[all,rise]=measure(spec,Math.max(1,Math.ceil(30/hz)),Math.min(spec.length,Math.ceil(16000/hz)));
      // The gate: above the floor (a slow level, about a second), and onsets that stand out from their own average.
      slow=10*Math.log10(10**(slow/10)+(10**(all/10)-10**(slow/10))*(1-Math.exp(-dt/1))+1e-30);
      // From the first frame, so a steady noise does not open the gate while the averages fill.
      onAll=rise;if(!onMean&&!onPeak)onMean=onPeak=onAll;
      onMean+=(onAll-onMean)*(1-Math.exp(-dt/2));onPeak=Math.max(onAll,onPeak*Math.exp(-dt/3));
      // Measured: steady noise 1.0 to 1.2; music 1.6 and up (quiet passages excepted). Silence: under the floor.
      const crest=onPeak/(onMean+1e-6),open=slow>-105&&crest>1.6?1:slow<-110||crest<1.35?0:gate>.5?1:0;
      gate+=(open-gate)*(1-Math.exp(-dt/(open>gate?.15:.6)));
      const decay=Math.exp(-dt*Math.LN10/Math.max(.02,o.release??.167));
      for(const k of keys){
        const b=band[k],[level,on]=measure(spec,b.i0,b.i1);
        // Running references: the onset's peak lets go over about 4 s, the level's by 2 dB a second; both have a floor
        // so the noise under a quiet sound is not raised to full. 1.2 of the peak is full, so most hits are not pinned.
        b.onRef=Math.max(on,b.onRef*Math.exp(-dt/4),.6);
        b.lvRef=Math.max(level,b.lvRef-2*dt,-90);
        b.hit=Math.min(1,on/(1.2*b.onRef));
        b.level=Math.min(1,10**((level-b.lvRef)/20)/1.12);
        const r=o.response?.[k]||'hybrid',raw=r==='hit'?b.hit:r==='level'?b.level:.65*b.hit+.35*b.level;
        const x=Math.min(1,raw*(o.sens??1));
        if(x>b.env)b.env=o.attack>0?b.env+(x-b.env)*(1-Math.exp(-dt/o.attack)):x;
        else b.env=Math.max(x,b.env*decay);
        b.out=gate*b.env**(o.sharp??1.75);
      }
      for(let i=0;i<spec.length;i++)prev[i]=spec[i]>FLOOR?spec[i]:FLOOR;
      return {bass:band.bass.out,mids:band.mids.out,hats:band.hats.out,gate};
    },
  };
}
// The tempo of a live sound: the last 8 s of it (at about 11 kHz, as detectTempo reads it), read every 2 s off the
// main thread. A reading is taken once two in a row agree within 0.5%, three when it is more than 4% from the tempo the
// count runs at (a hard passage of a real set read 102 at 7.4 to 7.6 for 6 s, against 128); one under the floor (7:
// steady passages of real sets read 7.6 and up, room noise 2.2 to 5.1, silence 0) is held: the tempo stays as it was.
// The beat (the window's last, as a time) is taken only when it agrees with the reading before within 40 ms: at 44.1 kHz
// some windows read the 126 dub loop's off-beat (offline 5 in 205; in Chrome about one in eight; at 48 kHz none did, and
// the windows the page gathers match the sound throughout). run: how many readings in a row have agreed on the beat.
function tempoFollower({seconds=8,every=2,floor=7,agree=.005}={}){
  let rate=0,step=1,ring=null,filled=0,at=0,acc=0,accN=0,end=0,last=-Infinity,run=[],beatWas=null,beatRun=0;
  const put=v=>{acc+=v;if(++accN===step){ring[at]=acc/step;at=(at+1)%ring.length;if(filled<ring.length)filled++;acc=accN=0}};
  return {
    reset(){filled=at=acc=accN=0;run=[];last=-Infinity;beatWas=null;beatRun=0},
    // The newest samples, the last at t (ms); a gap the frames missed, as silence, so the window keeps its time.
    push(x,sampleRate,t,gap=0){
      if(sampleRate!==rate){rate=sampleRate;step=Math.max(1,Math.round(rate/11025));ring=new Float32Array(Math.round(seconds*rate/step));filled=at=acc=accN=0}
      for(let i=0;i<gap&&i<rate*seconds;i++)put(0);
      for(let i=0;i<x.length;i++)put(x[i]);
      end=t;
    },
    get filled(){return ring?filled/ring.length:0},
    // A window when one is due: its samples, their rate, the time of its last sample (ms) and its length (s).
    take(t){
      if(!ring||filled<ring.length||t-last<every*1000)return null;
      last=t;const data=new Float32Array(ring.length);data.set(ring.subarray(at));data.set(ring.subarray(0,at),ring.length-at);
      return {data,rate:rate/step,end,length:ring.length*step/rate};
    },
    // r: detectTempo's reading of the window w take() gave; now: the tempo the count runs at.
    read(r,now,w){
      if(!r||!(r.confidence>=floor)){run=[];beatWas=null;beatRun=0;return null}
      const p=60/r.bpm,k=Math.floor((w.length-r.first)/p),beat=w.end-(w.length-r.first-k*p)*1000;
      let d=beatWas?(beat-beatWas)/(1000*p):1;d-=Math.round(d);
      const agreed=beatWas!=null&&Math.abs(d)*p<.04;beatWas=beat;beatRun=agreed?beatRun+1:1;
      run=run.length&&Math.abs(r.bpm/run[run.length-1].bpm-1)<agree?[...run.slice(-2),r]:[r];
      const need=now&&Math.abs(r.bpm/now-1)>.04?3:2;
      if(run.length<need)return null;
      const last=run.slice(-need);
      return {bpm:last.reduce((s,x)=>s+x.bpm,0)/need,beat:agreed?beat:null,run:beatRun,confidence:r.confidence};
    },
  };
}
if(typeof module==='object')module.exports={listener,listenBands,listenDefaults,tempoFollower};
