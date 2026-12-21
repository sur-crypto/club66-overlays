// Short, timestamped source buffer. No audio, encoded media or shader output.
function sampler(capacity=48){
  const frames=[];
  let mode='forward', start=0, span=0, scrub=1, last=-Infinity;
  function reset(){
    frames.length=0;last=-Infinity;mode='forward';
  }
  function push(t,capture){
    if(!['forward','delay','echo'].includes(mode)||t-last<1/30-.00001)return;
    if(t-last>.25)frames.length=0;
    const reuse=frames.length===capacity?frames.shift().value:null;
    frames.push({t,value:capture(reuse)});last=t;
  }
  function select(next,t,bpm,beats){
    if(next==='forward'){reset();return true}
    if(!frames.length)return false;
    const duration=60*beats/bpm;
    if(next!=='freeze'&&last-frames[0].t+.00001<duration)return false;
    mode=next;start=t;span=duration;return true;
  }
  function read(t){
    if(mode==='forward'||!frames.length)return null;
    let offset=0;
    if(mode==='scratch')offset=(1-scrub)*(last-frames[0].t);
    if(mode==='delay'||mode==='echo'){
      offset=span;
      if(last-frames[0].t+.00001<span)return null;
    }
    if(mode==='repeat'||mode==='reverse'){
      const phase=((t-start)%span+span)%span;
      offset=mode==='repeat'?span-phase:phase;
    }
    for(let i=frames.length-1;i>=0;i--)if(frames[i].t<=last-offset+1e-6)return frames[i].value;
    return frames[0].value;
  }
  return {push,select,read,reset,get mode(){return mode},get length(){return frames.length},
    scrub(x){scrub=Math.min(1,Math.max(0,x))}};
}
if(typeof module==='object')module.exports={sampler};
