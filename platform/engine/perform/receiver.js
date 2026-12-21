// 512 samples/row. Synthetic four-phase composite signal, not calibrated NTSC.
// Process left to right so a clipped sample can excite later samples in its row.
function receiver(w=512,h=288){
  const {sin,cos,exp,sqrt,imul,min,max,floor,round,abs}=Math;
  const bus=new Float32Array(w), lum=new Float32Array(w), rgb=new Float32Array(w*3);
  const output=new Uint8ClampedArray(w*h*4);
  const cs=[1,0,-1,0],sn=[0,1,0,-1],tau=2*Math.PI;
  const soft=x=>x/sqrt(1+x*x);
  return function scan(input,v,t){
    const gain=1+v.drive*.068, amt=v.amount*.01, feedback=v.loopGain*.002;
    const delay=1+round(v.loopDelay*.11),limit=.13+.008*v.clipLevel;
    const radius=.64+.00345*v.resonance, coeff=2*radius*cos(.44+.022*v.freq);
    const bands=tau*(9+.41*v.bands)/w, react=v.react*.085;
    const sat=v.chroma*.01, blend=v.waves*.01;
    let seed=1+(floor(t*24)&65535);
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
      const bottom=fy*fy,roll=fy-.48-.3*sin(t*.83);
      const weave=sin(fy*18+1.4*t+1.1*sin(fy*31-t));
      const fast=sin(124*fy+weave*3+3*t+1.15*sin(fy*61+2*t));
      const slip=v.syncAmt*.27*exp(-roll*roll*280);
      const shift=v.bend*(.43*weave+(.06+.41*bottom)*fast)+slip;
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
        const k=min(w-1,max(0,round(x+shift)));
        const z=row+4*k;
        const original=(.299*input[z]+.587*input[z+1]+.114*input[z+2])/255;
        const l=.42*lum[k]+.58*original;
        track+=.22*(l-track);
        const p=row+4*x;
        const a=x*bands+phase+react*track+.042*shift+2.4*(l-track)+1.04*sin(.038*x+4*track+t)+.59*sin(.18*x*track+2*t);
        const osc=sin(a),quad=cos(a);
        const key=soft((track+.45*(l-track)+.145*bottom+.085*osc-.478)*11);
        const red=.378+(.345-.248*key)*soft(1.6*(quad+.23*osc+.84*(rgb[3*k]-l)))+.14*(l-track);
        const green=.5+.52*key;
        const blue=.52-.54*key-.095*quad;
        seed=(imul(seed,1664525)+1013904223)|0;
        const flare=min(.52,max(0,abs(l-track)-.038)*1.48);
        const noise=(seed/4294967296)*v.noiseAmt*.006+flare;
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
if(typeof module==='object')module.exports={receiver};
