// Tempo and beat phase of a loaded track, from its onsets (no network, no library). The track is taken to mono at
// about 11 kHz; spectral flux of 512-point frames every 128 samples gives an onset envelope at about 86 per second.
// The flux is averaged within eight log-spaced bands and the bands summed, so a kick counts as much as a hi-hat.
// Its autocorrelation, weighted towards 120 BPM, picks the tempo; then a comb of beats is slid over the envelope at
// fine tempo and phase steps, and the best fit gives the BPM to a hundredth and the time of the first beat. A slow
// candidate whose half-beats are nearly as strong as its beats (a snare on 2 and 4) is taken at double time.
function detectTempo(channel,rate){
  const N=512,HOP=128,step=Math.max(1,Math.round(rate/11025)),sr=rate/step;
  // At most 120 s, from 5 s in when the track is long enough to skip an intro.
  const skip=channel.length>125*rate?Math.round(5*rate):0;
  const n=Math.min(Math.floor((channel.length-skip)/step),Math.round(120*sr));
  if(n<N*8)return null;
  const x=new Float32Array(n);
  for(let i=0;i<n;i++){let s=0;for(let k=0;k<step;k++)s+=channel[skip+i*step+k];x[i]=s/step}
  // Radix-2 FFT tables.
  const bits=Math.log2(N),rev=new Uint16Array(N),cos=new Float32Array(N/2),sin=new Float32Array(N/2),hann=new Float32Array(N);
  for(let i=0;i<N;i++){let r=0;for(let b=0;b<bits;b++)r|=((i>>b)&1)<<(bits-1-b);rev[i]=r;hann[i]=.5-.5*Math.cos(2*Math.PI*i/N)}
  for(let i=0;i<N/2;i++){cos[i]=Math.cos(2*Math.PI*i/N);sin[i]=-Math.sin(2*Math.PI*i/N)}
  const re=new Float32Array(N),im=new Float32Array(N),prev=new Float32Array(N/2),frames=Math.floor((n-N)/HOP);
  const band=new Uint8Array(N/2),width=new Float32Array(8),rise=new Float32Array(8);
  for(let k=1;k<N/2;k++){band[k]=Math.min(7,Math.floor(8*Math.log(k)/Math.log(N/2)));width[band[k]]++}
  const flux=new Float32Array(frames);
  for(let f=0;f<frames;f++){
    for(let i=0;i<N;i++){re[rev[i]]=x[f*HOP+i]*hann[i];im[rev[i]]=0}
    for(let size=2;size<=N;size*=2){
      const half=size/2,stride=N/size;
      for(let s=0;s<N;s+=size)for(let j=0;j<half;j++){
        const a=s+j,b=a+half,c=cos[j*stride],d=sin[j*stride];
        const tr=re[b]*c-im[b]*d,ti=re[b]*d+im[b]*c;
        re[b]=re[a]-tr;im[b]=im[a]-ti;re[a]+=tr;im[a]+=ti;
      }
    }
    rise.fill(0);
    for(let k=1;k<N/2;k++){
      const m=Math.log1p(100*Math.hypot(re[k],im[k]));
      if(f)rise[band[k]]+=Math.max(0,m-prev[k]);
      prev[k]=m;
    }
    let sum=0;for(let b=0;b<8;b++)if(width[b])sum+=rise[b]/width[b];
    flux[f]=sum;
  }
  // Remove the slow level (half a second) and keep the rises.
  const fps=sr/HOP,w=Math.round(fps/2),env=new Float32Array(frames);
  let acc=0;
  for(let f=0;f<frames;f++){
    acc+=flux[f]-(f>=2*w+1?flux[f-2*w-1]:0);
    const c=f-w;
    if(c>=0)env[c]=Math.max(0,flux[c]-acc/Math.min(f+1,2*w+1));
  }
  // Coarse tempo: autocorrelation over 60 to 200 BPM, weighted by a log-normal prior at 120 BPM (0.6 octave).
  let best=0,bestBpm=120;
  for(let lag=Math.floor(fps*60/200);lag<=Math.ceil(fps*60/60);lag++){
    let s=0;for(let f=lag;f<frames;f++)s+=env[f]*env[f-lag];
    const bpm=60*fps/lag,score=s/(frames-lag)*Math.exp(-.5*(Math.log2(bpm/120)/.6)**2);
    if(score>best){best=score;bestBpm=bpm}
  }
  // Fine tempo and phase: slide a comb of beats over the envelope, in tenths of a BPM, then hundredths.
  const at=t=>{const i=Math.floor(t);return i<0||i+1>=frames?0:env[i]+(t-i)*(env[i+1]-env[i])};
  const comb=(b,p)=>{const period=60*fps/b,beats=Math.floor((frames-1-p)/period);let s=0;for(let k=0;k<beats;k++)s+=at(p+k*period);return s/beats};
  function fit(lo,hi,db,phases){
    let top=-1,bpm=lo,phase=0;
    for(let b=lo;b<=hi+1e-9;b+=db)for(const p of phases(60*fps/b)){const s=comb(b,p);if(s>top){top=s;bpm=b;phase=p}}
    return {top,bpm,phase};
  }
  const every=step=>period=>{const out=[];for(let p=0;p<period;p+=step)out.push(p);return out};
  // The autocorrelation can lock to a related tempo (half, double, 2/3, 3/2, 3/4, 4/3). Each candidate is fitted and
  // scored on its metre: the onsets on its beats, half its weight on its eighths, a quarter on its sixteenths.
  const prior=b=>Math.exp(-.5*(Math.log2(b/120)/.6)**2);
  const metre=(b,p)=>comb(b,p)+.5*comb(2*b,p)+.25*comb(4*b,p);
  // A tempo at 3:2, 2:3, 4:3 or 3:4 to the one found is off its beat, not on every other one: it is taken only where
  // its beats fit the onsets better than those of the tempo found, its double and its half (so 190 BPM four to the
  // floor is not read as 126.67 for the prior's sake).
  const tried=[];
  for(const k of [1,2,.5,1.5,2/3,4/3,.75]){
    const c=bestBpm*k;if(c<60||c>200)continue;
    const f=fit(c*.985,c*1.015,.1,every(1));
    tried.push({...f,k,score:metre(f.bpm,f.phase)*prior(f.bpm)});
  }
  const off=t=>t.k!==1&&t.k!==2&&t.k!==.5,on=Math.max(...tried.filter(t=>!off(t)).map(t=>t.top));
  let r=tried.filter(t=>!off(t)||t.top>on).reduce((a,b)=>b.score>a.score?b:a);
  const around=r.phase;
  r=fit(r.bpm-.15,r.bpm+.15,.01,()=>{const out=[];for(let p=around-2;p<=around+2;p+=.25)out.push(p);return out});
  let mean=0;for(let f=0;f<frames;f++)mean+=env[f];mean/=frames;
  const {top}=r;let {bpm,phase}=r;
  // Refine: the strongest onset within a sixth of a beat of each predicted beat, placed between frames by a parabola,
  // then a straight line through them weighted by strength. Its slope is the beat period, its intercept the phase.
  const period=60*fps/bpm;let sw=0,sk=0,st=0,skk=0,skt=0;
  for(let k=0;phase+k*period<frames-2;k++){
    const c=phase+k*period,lo=Math.max(1,Math.round(c-period/6)),hi=Math.min(frames-2,Math.round(c+period/6));
    let m=lo;for(let f=lo;f<=hi;f++)if(env[f]>env[m])m=f;
    const a=env[m-1],b=env[m],d=env[m+1],den=a-2*b+d;
    if(b<=2*mean)continue;
    const t=m+(den<0?.5*(a-d)/den:0);
    sw+=b;sk+=b*k;st+=b*t;skk+=b*k*k;skt+=b*k*t;
  }
  const slope=(sw*skt-sk*st)/(sw*skk-sk*sk);
  if(Number.isFinite(slope)&&Math.abs(slope/period-1)<.01){bpm=60*fps/slope;phase=(st-slope*sk)/sw}
  // A frame's flux peaks when its onset is about 0.7 of the way into the frame (measured on synthetic drums).
  const beat=60/bpm,t0=skip/rate+(phase*HOP+.7*N)/sr;
  // The first beat, taken as the first of a bar: within half a beat of the start (a kick at 0 s read a hair early is
  // the first beat, not the second).
  let first=((t0%beat)+beat)%beat;if(first>=beat/2)first-=beat;
  return {bpm:Math.round(bpm*100)/100,first,confidence:mean?top/mean:0};
}
// The analysis on its own thread; in line where no worker starts.
function tempoThread(){
  let worker=null,job=0;const waiting=new Map();
  try{
    const source=`const detectTempo=${detectTempo};onmessage=e=>postMessage({id:e.data.id,result:detectTempo(new Float32Array(e.data.samples),e.data.rate)})`;
    worker=new Worker(URL.createObjectURL(new Blob([source],{type:'text/javascript'})));
    worker.onmessage=e=>{waiting.get(e.data.id)?.(e.data.result);waiting.delete(e.data.id)};
    worker.onerror=e=>{e.preventDefault?.();worker=null;for(const done of waiting.values())done(null);waiting.clear()};
  }catch{worker=null}
  return samples=>new Promise(done=>{
    if(!worker)return done(detectTempo(samples.data,samples.rate));
    const id=++job;waiting.set(id,done);
    worker.postMessage({id,samples:samples.data.buffer,rate:samples.rate},[samples.data.buffer]);
  });
}
if(typeof module==='object')module.exports={detectTempo,tempoThread};
