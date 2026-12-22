// CLUB66 composite signal chain. See README.md, "Signal".
// Each frame is encoded as one field of composite video: horizontal sync, colour burst, a vertical interval of
// equalising and broad pulses, and active video with colour on a subcarrier sampled at four times its frequency.
// Faults act on that signal: a tape deck's timing error, head switching, mistracking and dropout compensation,
// then a link with sync crush, ghosts, loss of carrier, snow and hum. A modeled television then has to lock to
// whatever arrives: AGC, a sync separator, a horizontal flywheel (AFC), a vertical oscillator with a hold
// control, a burst-locked colour reference with automatic colour control and a colour killer, a notch Y/C
// separator and a demodulator. Rolls, tears, snow, ghosts and colour loss are the receiver's response to the
// signal; nothing is drawn over the picture. NTSC-like timing (910 samples a line, 262 lines a field), a
// creative model rather than a calibrated broadcast simulation.
const signalField=910*262+2;
function signalChain(){
  const LINE=910, LINES=262, FIELD=signalField;        // +2 samples: half a subcarrier cycle, so dots crawl
  const SYNC=67, BURST0=76, BURSTN=36, ACTIVE0=138, ACTIVE=752, FIRST=21, ROWS=240;
  const VIEW0=146, W=736, VOFF=16, PAD=64, TIP=-.4, EDGE=1;
  const SIN=[0,1,0,-1], COS=[1,0,-1,0];
  const {floor,exp,sin,cos,atan2,hypot,min,max,round,PI}=Math;
  const buf=new Float32Array(4*FIELD), tmp=new Float32Array(FIELD+3*PAD), taus=new Float32Array(LINES);
  const Y=new Float32Array(ACTIVE*ROWS), U=new Float32Array(ACTIVE*ROWS), V=new Float32Array(ACTIVE*ROWS);
  const yl=new Float32Array(W+16), ul=new Float32Array(W+16), vl=new Float32Array(W+16);
  const screen=new Uint8ClampedArray(W*ROWS*4);
  const gauss=new Float32Array(65536);
  let seed=7;
  const rand=()=>((seed=(Math.imul(seed,1664525)+1013904223)|0)>>>0)/4294967296;
  for(let i=0;i<65536;i+=2){
    const r=Math.sqrt(-2*Math.log(1-rand())),a=2*PI*rand();
    gauss[i]=r*cos(a);gauss[i+1]=r*sin(a);
  }
  const hash=(a,b)=>{const s=sin(a*12.9898+b*78.233)*43758.5453;return s-floor(s)};
  const wander=t=>{const i=floor(t);let f=t-i;f=f*f*(3-2*f);return 2*(hash(i,17)+(hash(i+1,17)-hash(i,17))*f)-1};
  const wrap=a=>a-2*PI*round(a/(2*PI));
  // Receiver state. `phase` is the subcarrier phase of buf[0], so the carrier stays continuous when the buffer moves.
  let len=0,phase=0,hPos=0,freq=0,vCount=0,vI=0,gain=1,psi=0,burstAmp=.2,killer=80,colour=true,hum=0,fresh=true;
  let report={lockedLines:0,syncLines:0,lines:0,retraces:0,colour:true,gain:1};

  // Source picture to luminance and colour difference, through the tape's narrower bandwidth when there is a tape.
  function raster(rgba,tape){
    const ay=tape?.62:1, ac=tape?.13:.55;
    for(let r=0;r<ROWS;r++){
      let yy=0,uu=0,vv=0,o=r*ACTIVE;
      for(let x=0;x<ACTIVE;x++){
        const p=4*(o+x),R=rgba[p]/255,G=rgba[p+1]/255,B=rgba[p+2]/255;
        const l=.299*R+.587*G+.114*B;
        yy+=ay*(l-yy);uu+=ac*(.492*(B-l)-uu);vv+=ac*(.877*(R-l)-vv);
        Y[o+x]=x?yy:(yy=l);U[o+x]=uu;V[o+x]=vv;
      }
    }
  }
  // One field of composite video at buf[s0...]. roll removes vertical sync, tear removes horizontal sync.
  function encode(s0,roll,tear){
    buf.fill(0,s0,s0+FIELD);
    for(let l=0;l<LINES;l++){
      const ls=s0+l*LINE;
      if(l<9&&!roll){
        if(l>=3&&l<6){buf.fill(TIP,ls,ls+388);buf.fill(TIP,ls+455,ls+843)}
        else{buf.fill(TIP,ls,ls+33);buf.fill(TIP,ls+455,ls+488)}
        continue;
      }
      if(!tear)buf.fill(TIP,ls,ls+SYNC);
      if(l>=9)for(let i=ls+BURST0;i<ls+BURST0+BURSTN;i++)buf[i]=-.2*SIN[(phase+i)&3];
      if(l>=FIRST&&l<FIRST+ROWS){
        const o=(l-FIRST)*ACTIVE,a=ls+ACTIVE0;
        for(let x=0;x<ACTIVE;x++){const k=(phase+a+x)&3;buf[a+x]=Y[o+x]+U[o+x]*SIN[k]+V[o+x]*COS[k]}
      }
    }
  }
  // The deck's timing error, line by line: wow and flutter, uneven slips, a hair of jitter, and the step where the
  // heads switch six lines before vertical sync. The whole line moves, sync and burst included.
  function timebase(s0,p,t){
    const tb=p.timebase/100,wow=p.wow/100,jit=p.jitter/100;
    if(!tb){taus.fill(0);return false}
    const moment=t*11+.8*wander(t*1.7+31),slot=floor(moment),size=2+floor(9*hash(slot,3)),ease=(1-(moment-slot))**2;
    const step=(4+7*hash(floor(t*60),9))*(hash(floor(t*60),13)<.5?-1:1);
    for(let l=0;l<LINES;l++){
      const tl=t+l/15734,y=l/LINES;
      const drift=.65*wander(tl*.37)+.35*wander(tl*1.13+5),sway=wander(tl*.23+11)*(y-.5);
      const flutter=.6*sin(y*23+tl*2.1+3*wander(tl*.6))+.3*sin(y*61-tl*3.7);
      const band=floor((l+20*hash(slot,7))/size);
      const slip=hash(band,slot)>.86?(hash(band,slot+.5)-.5)*ease:0;
      const hair=hash(l,floor(t*60))-.5;
      taus[l]=tb*(wow*(14*drift+22*sway+6*flutter)+jit*(48*slip+2.4*hair+(l>=LINES-6?step:0)));
    }
    tmp.set(buf.subarray(s0-PAD,s0+FIELD),0);tmp.fill(0,FIELD+PAD);
    for(let l=0;l<LINES;l++){
      const tau=max(-PAD+2,min(PAD-2,taus[l])),ls=s0+l*LINE,j0=floor(PAD-tau),f=PAD-tau-j0;
      for(let x=0;x<LINE;x++){const j=j0+l*LINE+x;buf[ls+x]=tmp[j]+f*(tmp[j+1]-tmp[j])}
    }
    // Switching transient on the line where the heads change over.
    const hs=s0+(LINES-6)*LINE;
    for(let x=0;x<40;x++)buf[hs+x]+=jit*tb*.5*gauss[(seed+x*31)&65535];
    return true;
  }
  // Mistracking: the playback RF falls in a band. The FM demodulator clicks (white and black streaks with a tail),
  // and where RF is lost the dropout compensator repeats the line above.
  function tracking(s0,amount,t){
    if(amount<=0)return;
    const centre=LINES*(.74+.12*wander(t*.3)),half=4+26*amount;
    let n=floor(rand()*65536);
    for(let l=0;l<LINES;l++){
      const d=(l-centre)/half,env=1-amount*(.18+.82*exp(-d*d));
      if(env>.985)continue;
      const ls=s0+l*LINE,sigma=min(.6,.22*(1/max(env,.15)-1));
      for(let x=0;x<LINE;x++)buf[ls+x]+=sigma*gauss[(n+=7)&65535];
      for(let c=floor(rand()*14*(1-env)**1.5);c>0;c--){
        const at=ls+floor(rand()*LINE),amp=(rand()<.72?1:-1)*(.55+.6*rand()),tail=6+44*rand();
        for(let k=0;k<tail*3&&at+k<s0+FIELD;k++)buf[at+k]+=amp*exp(-k/tail);
      }
      if(env<.62)for(let c=floor(rand()*5*(.62-env)/.62*3);c>0;c--){
        const at=ls+floor(rand()*LINE),span=30+floor(rand()*280);
        for(let k=0;k<span&&at+k<s0+FIELD;k++)buf[at+k]=buf[at+k-LINE];
      }
    }
  }
  // The link: sync crushed by an overdriven amplifier, multipath ghosts, carrier level and receiver noise, hum.
  function link(s0,end,p,rf){
    const crush=p.weakSync/100,ghost=p.ghost/100,snow=p.snow/100,humAmp=.2*p.hum/100;
    if(crush>0){const floorLevel=TIP+.37*crush;for(let i=s0;i<end;i++)if(buf[i]<floorLevel)buf[i]=floorLevel}
    if(ghost>0){
      const d1=18+round(30*ghost),d2=2*d1+11,a1=.5*ghost,a2=-.22*ghost;
      for(let i=end-1;i>=s0;i--)buf[i]+=a1*buf[i-d1]+a2*buf[i-d2];
    }
    // The tuner. Negative modulation: sync tip is full carrier, white about an eighth. Its AGC holds the carrier
    // level, so as the carrier fades the gain rises and so does the noise; with no carrier the detector puts out
    // its own noise envelope, which reads as bright snow, and the odd noise peak looks like sync.
    const sigma=.008+.24*snow;
    let n=floor(rand()*65536);
    if(rf<1||snow>0){
      const g=1/Math.sqrt(rf*rf+7.3*sigma*sigma);   // with no carrier: noise envelope about 0.37 of full scale
      for(let i=s0;i<end;i++){
        const a=rf*(1-.625*(buf[i]-TIP))*g+sigma*g*gauss[(n+=13)&65535],q=sigma*g*gauss[(n+=13)&65535];
        buf[i]=(1-Math.sqrt(a*a+q*q))/.625+TIP;
      }
    }else for(let i=s0;i<end;i++)buf[i]+=sigma*gauss[(n+=13)&65535];
    if(humAmp>0){
      for(let i=s0,l=0;i<end;i+=LINE,l++){
        const a=hum+2*PI*1.001*l/LINES,o=humAmp*(.6*sin(a)+.4*sin(2*a));
        for(let k=i;k<min(end,i+LINE);k++)buf[k]+=o;
      }
    }
    hum=(hum+2*PI*1.001*(end-s0)/FIELD)%(2*PI);
  }
  function append(p,t,g){
    const s0=len,tape=p.timebase>0||p.tracking>0||g.track;
    if(g.gap>0){                                             // a tuner between stations: no signal at all
      const n=min(floor(g.gap),FIELD);buf.fill(0,len,len+n);link(len,len+n,p,0);len+=n;
    }
    const f0=len;
    encode(f0,g.roll,g.tear);
    timebase(f0,p,t);
    tracking(f0,g.track?1:p.tracking/100,t);
    link(f0,f0+FIELD,p,g.rf);
    len=f0+FIELD;
    return s0;
  }
  // The television, line by line, at its own timing.
  function receive(p){
    const afc=p.afc/100,kp=.012+.35*afc,ki=kp*kp*.3;
    const hFree=LINE+2+.35*p.hhold,vFree=LINES+6+.4*p.vhold;
    let tipSum=0,tipN=0,lines=0,locked=0,synced=0,retraces=0;
    while(hPos+LINE+2*PAD<len){
      const b=floor(hPos),frac=hPos-b;
      // Sync separator: a low-pass and a slicer. The flywheel compares the leading edge of the first pulse in its
      // window (a run of a dozen samples, so a noise spike is not a pulse) with where it expected one.
      let avg=buf[b-110]*gain,run=0,start=0,edge=NaN,lineTip=0;
      for(let k=-110;k<LINE;k++){
        const x=buf[b+k]*gain;avg+=.45*(x-avg);
        if(avg<-.2){
          if(!run++)start=k;
          if(run===12&&edge!==edge&&start>-110&&start<=110)edge=start;   // a pulse already under way is not an edge
          if(k>=0)lineTip++;
        }else run=0;
      }
      let err=NaN;
      if(edge===edge){
        err=max(-60,min(60,edge-EDGE));synced++;if(Math.abs(err)<3)locked++;
        // Keyed AGC: the tip level is measured only inside a pulse the separator accepted.
        for(let k=edge+10;k<edge+SYNC-10;k++){tipSum+=buf[b+k]*gain;tipN++}
      }
      // Colour: the burst gate opens at this line's own timing.
      let bu=0,bv=0;
      for(let i=b+BURST0+4;i<b+BURST0+BURSTN-4;i++){const x=buf[i]*gain,k=(phase+i)&3;bu+=x*SIN[k];bv+=x*COS[k]}
      bu*=2/(BURSTN-8);bv*=2/(BURSTN-8);
      const amp=hypot(bu,bv),slip=wrap(atan2(-bv,-bu)-psi);
      burstAmp+=.25*(amp-burstAmp);
      if(amp>.07)psi=wrap(psi+.3*slip);
      // The killer averages burst presence (right size, steady phase; noise has neither) over about a field,
      // so colour comes back a field or so after the picture locks.
      killer+=.004*((amp>.1&&Math.abs(slip)<.6?100:0)-killer);
      if(killer>60)colour=true;else if(killer<25)colour=false;
      const row=vCount-VOFF;
      if(row>=0&&row<ROWS)scanline(b,frac,row);
      // Horizontal flywheel: a phase and frequency loop that holds its last frequency, then leaks back to free run.
      if(err===err){freq=max(-40,min(40,freq+ki*err));hPos+=hFree+freq+kp*err}
      else{freq*=.985;hPos+=hFree+freq}
      // Vertical: the integrated sync triggers retrace only inside the oscillator's lock window.
      vI+=.35*(lineTip/LINE-vI);
      if((vI>.42&&vCount>=vFree-60)||vCount>=vFree){vCount=0;retraces++}else vCount++;
      lines++;
    }
    // Video AGC on the sync tip level of accepted pulses; with none to measure it holds.
    if(tipN>LINE)gain=max(.6,min(4,gain*(1+.25*(TIP/min(-.02,tipSum/tipN)-1))));
    report={lines,lockedLines:locked,syncLines:synced,retraces,colour,gain,burst:burstAmp,vCount,killer,psi};
  }
  function scanline(b,frac,row){
    const s0=b+VIEW0-6,n=W+12;
    const acc=colour?min(3,.2/max(burstAmp,.03)):0,cp=cos(psi),sp=sin(psi);
    let u4=0,v4=0,ua=0,va=0;
    const uh=[0,0,0,0],vh=[0,0,0,0];
    for(let j=0;j<n;j++){
      const i=s0+j,x0=buf[i]*gain,yv=(buf[i-2]*gain+2*x0+buf[i+2]*gain)*.25,c=x0-yv,k=(phase+i)&3;
      const u=2*c*SIN[k],v=2*c*COS[k],q=j&3;
      u4+=u-uh[q];uh[q]=u;v4+=v-vh[q];vh[q]=v;
      ua+=.4*(.25*u4-ua);va+=.4*(.25*v4-va);
      yl[j]=yv;ul[j]=acc*(ua*cp+va*sp);vl[j]=acc*(va*cp-ua*sp);
    }
    // The luminance delay line lines up with the slower colour path (about three samples).
    let o=row*W*4;
    for(let x=0;x<W;x++,o+=4){
      const j=6+x,yy=yl[j]+frac*(yl[j+1]-yl[j]),uu=ul[j+3]+frac*(ul[j+4]-ul[j+3]),vv=vl[j+3]+frac*(vl[j+4]-vl[j+3]);
      screen[o]=255*(yy+1.14*vv);screen[o+1]=255*(yy-.395*uu-.581*vv);screen[o+2]=255*(yy+2.032*uu);screen[o+3]=255;
    }
  }
  function compact(){
    if(hPos<FIELD)return;
    const drop=floor(hPos)-LINE-2*PAD-200;           // keep a line of history for the dropout compensator
    buf.copyWithin(0,drop,len);len-=drop;hPos-=drop;phase=(phase+drop)&3;
  }
  return {
    width:W,height:ROWS,
    // rgba: the source at 752 x 240. p: controls. t: effect time in seconds. g: roll, tear, track, rf (0..1), gap.
    process(rgba,p,t,g){
      const tape=p.timebase>0||p.tracking>0||g.track;
      raster(rgba,tape);
      if(fresh){
        // Start locked: two fields in, the receiver positioned at the first line of the second.
        len=PAD+200;buf.fill(0,0,len);phase=0;
        append(p,t-1/30,{...g,gap:0,rf:1});append(p,t,{...g,gap:0});
        hPos=len-FIELD;freq=-(2+.35*p.hhold);vCount=LINES-5;vI=0;gain=1;psi=0;burstAmp=.2;killer=100;colour=true;
        fresh=false;
      }else append(p,t,g);
      receive(p);compact();
      if(len>3*FIELD){const drop=len-2*FIELD;buf.copyWithin(0,drop,len);len-=drop;hPos=max(PAD+120,hPos-drop);phase=(phase+drop)&3}
      return screen;
    },
    reset(){fresh=true},
    get report(){return report},
  };
}
// The chain on its own thread, so a live performance keeps its frame rate. One field in flight at a time; the
// picture is the latest field back, a frame behind the source. Where a worker cannot start, it runs in line.
const signalKeys=['timebase','wow','jitter','snow','weakSync','ghost','hum','tracking','afc','vhold','hhold'];
function signalThread(){
  let worker=null,chain=null,last=null,fresh=false,busy=false,gen=0,running=false;
  const local=()=>{worker=null;busy=false;chain=chain||signalChain()};
  try{
    const source=`const signalField=${signalField};const signalChain=${signalChain};const chain=signalChain();
onmessage=e=>{const m=e.data;if(m.reset)return chain.reset();
  const screen=chain.process(new Uint8ClampedArray(m.rgba),m.p,m.t,m.g).slice();postMessage({gen:m.gen,screen},[screen.buffer])}`;
    worker=new Worker(URL.createObjectURL(new Blob([source],{type:'text/javascript'})));
    worker.onmessage=e=>{busy=false;if(e.data.gen===gen){last=e.data.screen;fresh=true}};
    worker.onerror=e=>{e.preventDefault?.();local()};
  }catch{local()}
  return {
    width:736,height:240,
    get busy(){return busy},
    submit(rgba,v,t,g){
      const p={};for(const k of signalKeys)p[k]=v[k];
      running=true;
      if(worker){busy=true;worker.postMessage({gen,rgba:rgba.buffer,p,t,g},[rgba.buffer])}
      else{last=chain.process(rgba,p,t,g);fresh=true}
    },
    // The latest field, and whether it is new since the last call.
    take(){const n=fresh;fresh=false;return {screen:last,fresh:n}},
    reset(){
      if(!running)return;
      running=false;gen++;last=null;fresh=false;
      if(worker)worker.postMessage({reset:true});else chain.reset();
    },
  };
}
if(typeof module==='object')module.exports={signalChain,signalThread};
