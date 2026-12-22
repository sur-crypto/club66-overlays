// Short, timestamped source buffer. No audio, encoded media or shader output.
function sampler(capacity=48){
  // Frames dropped by a reset are kept to be drawn over again, so the store never makes more than capacity of them.
  const frames=[],spare=[];
  let mode='forward', start=0, span=0, scrub=1, last=-Infinity;
  const drop=()=>{for(const f of frames)spare.push(f.value);frames.length=0};
  function reset(){
    drop();last=-Infinity;mode='forward';
  }
  function push(t,capture){
    if(!['forward','delay','echo'].includes(mode)||t-last<1/30-.00001)return;
    if(t-last>.25)drop();
    const reuse=frames.length===capacity?frames.shift().value:spare.pop()??null;
    frames.push({t,value:capture(reuse)});last=t;
  }
  function select(next,t,bpm,beats){
    if(next==='forward'){reset();return true}
    if(!frames.length)return false;
    const duration=60*beats/bpm;
    if(next!=='freeze'&&last-frames[0].t+.00001<duration)return false;
    mode=next;start=t;span=duration;return true;
  }
  // How far behind the newest frame the store is playing at time t, in seconds; null when it shows the live picture.
  function behind(t){
    if(mode==='forward'||!frames.length)return null;
    if(mode==='scratch')return (1-scrub)*(last-frames[0].t);
    if(mode==='delay'||mode==='echo')return last-frames[0].t+.00001<span?null:span;
    if(mode==='repeat'||mode==='reverse'){
      const phase=((t-start)%span+span)%span;
      return mode==='repeat'?span-phase:phase;
    }
    return 0;
  }
  function read(t){const o=behind(t);return o===null?null:at(o)}
  // The frame stored age seconds before the newest, or the oldest there is.
  function at(age){
    if(!frames.length)return null;
    for(let i=frames.length-1;i>=0;i--)if(frames[i].t<=last-age+1e-6)return frames[i].value;
    return frames[0].value;
  }
  return {push,select,read,reset,at,behind,get mode(){return mode},get length(){return frames.length},
    get span(){return frames.length?last-frames[0].t:0},
    scrub(x){scrub=Math.min(1,Math.max(0,x))}};
}
if(typeof module==='object')module.exports={sampler};
