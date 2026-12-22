// 512 samples/row. Synthetic four-phase composite signal, not calibrated NTSC.
// Process left to right so a clipped sample can excite later samples in its row.
function receiver(w=512,h=288){
  const {sin,cos,exp,sqrt,imul,min,max,floor,round,abs}=Math;
  const bus=new Float32Array(w), lum=new Float32Array(w), rgb=new Float32Array(w*3);
  const output=new Uint8ClampedArray(w*h*4);
  const cs=[1,0,-1,0],sn=[0,1,0,-1],tau=2*Math.PI;
  const soft=x=>x/sqrt(1+x*x);
  // Interpolated sine table for the per-pixel oscillators: within 4e-7 of Math.sin, and several times faster.
  const N=4096,S=new Float32Array(N+2),toTable=N/tau;
  for(let k=0;k<=N+1;k++)S[k]=sin(k/toTable);
  const fsin=a=>{let u=a*toTable;u-=floor(u/N)*N;const i=u|0;return S[i]+(u-i)*(S[i+1]-S[i])};
  return function scan(input,v,t){
    const gain=1+v.drive*.068, amt=v.amount*.01, feedback=v.loopGain*.002;
    const delay=1+round(v.loopDelay*.11),limit=.13+.008*v.clipLevel;
    const radius=.64+.00345*v.resonance, coeff=2*radius*cos(.44+.022*v.freq);
    const bands=tau*(9+.41*v.bands)/w, react=v.react*.085;
    const sat=v.chroma*.01, blend=v.waves*.01;
    for(let y=0;y<h;y++){
      const row=w*y*4, fy=y/h;
      let i=0,q=0,prev=0,r1=0,r2=0,mean=0;
      for(let x=0;x<w;x++){
        const p=row+4*x;
        const r=input[p]/255,g=input[p+1]/255,b=input[p+2]/255;
        const l=.299*r+.587*g+.114*b;
        i+=.44*(.596*r-.274*g-.322*b-i);
        q+=.36*(.211*r-.523*g+.312*b-q);
        const ph=(x+2*(y&1))&3;
        const signal=l+i*cs[ph]+q*sn[ph];
        const returned=x>=delay?bus[x-delay]-.42:0;
        const pole=coeff*r1-radius*radius*r2+.65*(signal-prev)+feedback*returned;
        r2=r1;r1=soft(pole);prev=signal;
        const bent=.42+.63*soft((signal-.42+gain*r1)*.48/limit);
        bus[x]=signal+amt*(bent-signal);
        mean+=l;
      }
      const bottom=fy*fy;
      const weave=sin(fy*18+1.4*t+1.1*sin(fy*31-t));
      const fast=sin(124*fy+weave*3+3*t+1.15*sin(fy*61+2*t));
      // BEND, SYNC and NOISE no longer move or speckle this circuit's picture: they act on the signal it is fed
      // (signal.js). The weave and fast terms still drive its colour phase.
      const phase=1.7*t+.13*sin(287*fy+2*t)+.32*weave+bottom*1.22*fast+mean/w*1.48;
      let ci=0,cq=0;
      for(let x=0;x<w;x++){
        const a=bus[max(0,x-2)],b=bus[max(0,x-1)],c=bus[x];
        const d=bus[min(w-1,x+1)],e=bus[min(w-1,x+2)];
        const l=(a+4*b+6*c+4*d+e)/16;
        const ph=(x+2*(y&1))&3;
        ci+=.32*(2*(c-l)*cs[ph]-ci);cq+=.32*(2*(c-l)*sn[ph]-cq);
        lum[x]=l;
        rgb[3*x]=l+sat*(.956*ci+.621*cq);
        rgb[3*x+1]=l-sat*(.272*ci+.647*cq);
        rgb[3*x+2]=l+sat*(-1.106*ci+1.703*cq);
      }
      let track=lum[0];
      for(let x=0;x<w;x++){
        const k=x;
        const z=row+4*k;
        const original=(.299*input[z]+.587*input[z+1]+.114*input[z+2])/255;
        const l=.42*lum[k]+.58*original;
        track+=.22*(l-track);
        const p=row+4*x;
        const a=x*bands+phase+react*track+2.4*(l-track)+1.04*fsin(.038*x+4*track+t)+.59*fsin(.18*x*track+2*t);
        const osc=fsin(a),quad=fsin(a+tau/4);
        const key=soft((track+.45*(l-track)+.145*bottom+.085*osc-.478)*11);
        const red=.378+(.345-.248*key)*soft(1.6*(quad+.23*osc+.84*(rgb[3*k]-l)))+.14*(l-track);
        const green=.5+.52*key;
        const blue=.52-.54*key-.095*quad;
        const flare=min(.52,max(0,abs(l-track)-.038)*1.48);
        const noise=flare;
        const power=(.94+.19*soft((track-.16)*9))*(1-.76*bottom*max(0,-key)) + .37*max(0,l-.6);
        const m=blend*sat*(.81+.19*soft(7*abs(track-.46)));
        output[p]=255*(rgb[k*3]*(1-m)+power*red*m+noise);
        output[p+1]=255*(rgb[k*3+1]*(1-m)+power*green*m+noise);
        output[p+2]=255*(rgb[k*3+2]*(1-m)+power*blue*m+noise);
        output[p+3]=255;
      }
    }
    return output;
  };
}
// Bilinear scale of an RGBA picture to W x H (the decoded 736 x 240 field to BENT TV's 512 x 288).
function fitTo(src,sw,sh,dst,W,H){
  if(sw===W&&sh===H){dst.set(src);return dst}
  for(let y=0;y<H;y++){
    const fy=Math.max(0,(y+.5)*sh/H-.5),y0=fy|0,y1=Math.min(sh-1,y0+1),wy=fy-y0;
    for(let x=0;x<W;x++){
      const fx=Math.max(0,(x+.5)*sw/W-.5),x0=fx|0,x1=Math.min(sw-1,x0+1),wx=fx-x0;
      const a=4*(y0*sw+x0),b=4*(y0*sw+x1),c=4*(y1*sw+x0),d=4*(y1*sw+x1),o=4*(y*W+x);
      for(let k=0;k<3;k++){
        const top=src[a+k]+wx*(src[b+k]-src[a+k]),bottom=src[c+k]+wx*(src[d+k]-src[c+k]);
        dst[o+k]=top+wy*(bottom-top);
      }
      dst[o+3]=255;
    }
  }
  return dst;
}
// BENT TV's circuit on its own thread, so the instrument keeps its frame rate. One picture in flight; the result
// is a frame behind its input. The first picture of a run is made in line, so the look never opens on an empty or
// stale frame, and a picture still in flight from an earlier run is dropped. Where a worker cannot start, it all
// runs in line.
const receiverKeys=['amount','bands','chroma','clipLevel','drive','freq','loopDelay','loopGain','react','resonance','waves'];
function receiverThread(){
  let worker=null,scan=null,last=null,fresh=false,busy=false,run=0;
  const fitted=new Uint8ClampedArray(512*288*4);
  const local=()=>{worker=null;busy=false;scan=scan||receiver()};
  try{
    const source=`const receiver=${receiver};const fitTo=${fitTo};const scan=receiver(),fitted=new Uint8ClampedArray(512*288*4);
onmessage=e=>{const m=e.data;const out=scan(fitTo(new Uint8ClampedArray(m.rgba),m.w,m.h,fitted,512,288),m.v,m.t).slice();
  postMessage({out,run:m.run},[out.buffer])}`;
    worker=new Worker(URL.createObjectURL(new Blob([source],{type:'text/javascript'})));
    worker.onmessage=e=>{busy=false;if(e.data.run===run){last=e.data.out;fresh=true}};
    worker.onerror=e=>{e.preventDefault?.();local()};
  }catch{local()}
  const pick=v=>{const p={};for(const k of receiverKeys)p[k]=v[k];return p};
  return {
    get busy(){return busy},
    // A new run: its first picture in line, now.
    start(rgba,w,h,v,t){
      run++;scan=scan||receiver();
      last=scan(fitTo(rgba,w,h,fitted,512,288),pick(v),t);fresh=true;
    },
    // rgba is handed over (its buffer moves to the worker): pass a copy of anything still needed.
    submit(rgba,w,h,v,t){
      if(worker){busy=true;worker.postMessage({rgba:rgba.buffer,w,h,v:pick(v),t,run},[rgba.buffer])}
      else{last=scan(fitTo(rgba,w,h,fitted,512,288),pick(v),t);fresh=true}
    },
    take(){const n=fresh;fresh=false;return {picture:last,fresh:n}},
  };
}
if(typeof module==='object')module.exports={receiver,receiverThread,fitTo};
