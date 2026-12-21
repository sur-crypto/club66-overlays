// Drive the same sampler as the browser with frame numbers in place of textures.
const {sampler}=require('./sampler.js');
const s=sampler();
let old='';
const trace=[];
for(let i=0;i<366;i++){
  const t=i/24,beat=t*126/60;
  const mode=beat<3?'forward':beat<5?'reverse':beat<6?'freeze':beat<10?'forward':
    beat<12?'repeat':beat<14?'forward':beat<16?'scratch':beat<18?'forward':
    beat<22?'echo':beat<26?'forward':beat<28?'reverse':beat<30?'repeat':'forward';
  if([92,183,275].includes(i))s.reset();
  if(mode!==old){
    if(!s.select(mode,t,126,mode==='repeat'?.5:1))throw Error(i+' '+mode);
    old=mode;
  }
  s.push(t,()=>i);
  s.scrub(.5+.49*Math.cos((beat-14)*Math.PI*2));
  const cut=[8,16,24].reduce((v,b)=>Math.max(v,1-Math.abs(beat-b)*2),0);
  const frame=s.read(t)??i;
  trace.push({frame,cut,mode});
}
console.log(JSON.stringify(trace));
