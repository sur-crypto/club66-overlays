// CLUB66 composite signal chain. See README.md, "Signal".
// Each frame is encoded as one field of composite video: horizontal sync, colour burst, a vertical interval of
// equalising and broad pulses, and active video with colour on a subcarrier sampled at four times its frequency.
// Faults act on that signal: a studio frame synchroniser that glitches, a tape deck's timing error, head
// switching, a creased tape, mistracking and dropout compensation, then a link with sync crush, ghosts, impulse
// interference, loss of carrier, snow and hum. A modeled television then has to lock to
// whatever arrives: AGC, a sync separator, a horizontal flywheel (AFC), a vertical oscillator with a hold
// control, a burst-locked colour reference with automatic colour control and a colour killer, a notch Y/C
// separator and a demodulator. Rolls, tears, snow, ghosts and colour loss are the receiver's response to the
// signal; nothing is drawn over the picture. NTSC-like timing (910 samples a line, 262 lines a field), a
// creative model rather than a calibrated broadcast simulation.
const signalField=910*262+2;
function signalChain(){
  const LINE=910, LINES=262, FIELD=signalField;        // +2 samples: half a subcarrier cycle, so dots crawl
  const SYNC=67, BURST0=76, BURSTN=36, ACTIVE0=138, ACTIVE=752, FIRST=21, ROWS=240;
  const VIEW0=146, W=736, VOFF=16, PAD=256, TIP=-.4, EDGE=1;
  const LOCKED=5;                                       // locked, the vertical retrace comes this many lines into the field
  const SIN=[0,1,0,-1], COS=[1,0,-1,0], BENDGAIN=1.5;
  const {floor,exp,sin,cos,atan2,hypot,min,max,round,sqrt,PI}=Math;
  const RING=Float64Array.from({length:90},(_,k)=>cos(.08*k));     // an impulse's ringing tail, sample by sample
  const UNIT=Float64Array.from({length:256},(_,i)=>i/255);          // a byte as a level, 0 to 1
  // Each fault's top 30: the same up to 70, then on to its physical extreme at 100, past where the set can follow
  // (over is 0 up to 70 and 1 at 100). deep(x,k) takes x to (1+k) times itself at 100.
  const over=x=>max(0,(x-.7)/.3)**2,deep=(x,k)=>x*(1+k*over(x));
  const buf=new Float32Array(4*FIELD), tmp=new Float32Array(FIELD+3*PAD), taus=new Float32Array(LINES);
  const Y=new Float32Array(ACTIVE*ROWS), U=new Float32Array(ACTIVE*ROWS), V=new Float32Array(ACTIVE*ROWS);
  const sY=new Float32Array(ACTIVE*ROWS), sU=new Float32Array(ACTIVE*ROWS), sV=new Float32Array(ACTIVE*ROWS);
  // The tape path's FM (README.md, "TAPE"): the phase the carrier turns each sample, per level from its centre
  // (one megahertz from sync tip to peak white at 4fsc); emphasis (1.3 us, lifting the fine detail by 1 + FM_G);
  // the head's band either side of the carrier (two poles at 2 MHz); the noise; the spacing loss's edge and fall.
  // H AUDIO and V AUDIO: the track's waveform in the yoke, a value a line of the field (yoke() below).
  const yokeH=new Float32Array(263),yokeV=new Float32Array(263);
  // SHUTTLE: the tape's last fields as recorded (luminance, and the colour at the quarter rate the colour under keeps),
  // so a field read across the tracks shows each band from its own field; made the first time the tape shuttles. 26
  // fields (search at x25 reads 25 bands), held to 16 bits (a step of 1/16384 of white, under the tape's own noise).
  const SHUTTLE_FIELDS=26,HIST_Y=ACTIVE*ROWS,HIST_C=(ACTIVE/4)*ROWS,HIST_F=HIST_Y+2*HIST_C,HIST_S=16384,SHUT_OFF=.03;
  let tapeHist=null,histAt=0,histN=0,shutC=0,shutPhi=.5,shutSkew=0,shutIdle=0;
  const keep=v=>v<=-.5?0:v>=3.49?65535:(v+.5)*HIST_S+.5|0;
  const shutEnv=new Float32Array(ROWS);
  const pickup=new Float32Array(ACTIVE*ROWS/2), tc=new Float32Array(ACTIVE*ROWS/2), ts=new Float32Array(ACTIVE*ROWS/2);
  const spare=new Float32Array(ACTIVE*ROWS), spare2=new Float32Array(ACTIVE*ROWS);
  const QUARTER=ACTIVE/4, nu=new Float32Array(QUARTER), nv=new Float32Array(QUARTER), lastU=new Float32Array(QUARTER), lastV=new Float32Array(QUARTER);
  const HALF=ACTIVE/2, FM_K0=2*PI/1.4/14.318, FM_A=1-exp(-1/9.3), FM_G=1.5, FM_BC=1-exp(-2*PI*2/7.159);
  const FM_FLOOR=.02, FM_N70=.038, FM_K=7, FM_CFLOOR=.02, FM_EDGE=2*PI*1/7.159, FM_FALL=7.159/(2*PI*.6);
  const COSQ=[1,0,-1,0], SINQ=[0,1,0,-1];
  let stored=false, gn=0;
  const yl=new Float32Array(W+16), ul=new Float32Array(W+16), vl=new Float32Array(W+16), yk=new Float32Array(W+16);
  // SHARPNESS: the set's peaking (gain, delay in samples, coring and the stage's white rail), set each field in receive.
  let peak=0,peakD=3,peakCore=0,peakClip=1.25;
  const screen=new Uint8ClampedArray(W*ROWS*4);
  // Where the vertical deflection is bent (V BEND) or the vertical oscillator runs faster than the fields (V HOLD below
  // the set's range), the lines are gathered in light: each lands where the deflection puts it, shared between the two
  // rows it falls between. Where lines bunch the picture is brighter, where they spread it is dimmer and the gaps show,
  // where sweeps overlap they add, and a row no line reached is dark.
  const lightOf=new Float32Array(256),toLevel=new Uint8ClampedArray(4097);
  for(let i=0;i<256;i++)lightOf[i]=(i/255)**2.2;
  for(let i=0;i<=4096;i++)toLevel[i]=round(255*(i/4096)**(2/2.2));   // indexed by the square root of the light, so shadows keep their steps
  const gathered=new Float32Array(W*ROWS*3),lineLight=new Float32Array(W*3);
  let vFast=0,vSlow=0,centre=0;
  // When the beam crosses each row, for the camera filming the set and for STROBE on its beam: the sweep's period in
  // fields, its shift from a locked set's timing (fields), whether V BEND moves rows, then each row's delay (lines).
  const sweep=new Float32Array(3+ROWS),crossW=new Float32Array(ROWS),crossD=new Float32Array(ROWS);
  sweep[0]=1;
  let fieldStart=0,sweepStart=0,lastSweep=LINES,meanSweep=LINES,syncedSweep=true,prevY=NaN;
  const reached=new Uint8Array(ROWS);                  // rows the beam passed in this field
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
  let len=0,phase=0,hPos=0,freq=0,vCount=0,vI=0,gain=1,psi=0,burstAmp=.2,killer=80,colour=true,hum=0,fresh=true,bent=0;
  // RF BEAT: the second carrier's phase against the vision carrier's (as a unit phasor).
  let beatC=1,beatS=0,other=null,otherW=0,otherAt=0,otherOn=false;
  // Past 70 the frame synchroniser and the tracking band run faster: the extra is added up field by field, so turning
  // the knob changes how fast they go from now on, not where they are (t only ever grows).
  let lastT=null,fsAhead=0,trackAhead=0;
  let report={lockedLines:0,syncLines:0,lines:0,retraces:0,colour:true,gain:1};

  // COLOUR: a colorizer ahead of the encoder. A bank of comparators on the picture's luma at even steps; past each one,
  // its band's colour is added. Each edge is a linear ramp `soft` wide in luma, the comparator's finite gain, and the
  // encoder's own filters smear the colours along the line as composite does. The palette is turned by a sequencer:
  // `step` is where it stands at the first active line and `stepRate` how fast it turns, so a step that falls
  // during the field changes the colours from that line down.
  const PALETTES=[
    [[.02,.012,.06],[.035,.035,.89],[1,.008,.48],[.51,1,.015]],          // CLUB66: the brief's violet, magenta and lime
    [[0,0,0],[.5,0,.05],[1,.35,0],[1,.9,.1],[1,1,1]],                    // HEAT
    [[0,.02,.08],[0,.2,.9],[0,.85,1],[.9,1,1]],                          // ICE
    [[.1,.9,.1],[1,0,.8],[1,1,0],[0,0,1]],                               // ACID
  ], LINE_S=LINE/(4*315e6/88), bandsColour=new Float32Array(27), lut=new Float32Array(3*1024);
  let coloured=null,lutKey='';
  function colourise(rgba,p){
    const mix=(p.colourMix||0)/100;
    if(mix<=0)return rgba;
    const pal=PALETTES[p.palette|0]||PALETTES[0],n=max(2,min(8,p.colourBands|0||4)),soft=.004+.25*(p.colourSoft||0)/100;
    if(!coloured||coloured.length!==rgba.length)coloured=new Uint8ClampedArray(rgba.length);
    for(let r=0;r<ROWS;r++){
      const step=floor((p.colourStep||0)+r*LINE_S*(p.colourRate||0)),key=pal.length+':'+n+':'+soft+':'+step+':'+(p.palette|0);
      if(key!==lutKey){
        // The bank's output for every luma, worked out when the palette, its step or the bank changes.
        lutKey=key;
        for(let k=0;k<n;k++){const c=pal[(((k+step)%pal.length)+pal.length)%pal.length];bandsColour[3*k]=c[0];bandsColour[3*k+1]=c[1];bandsColour[3*k+2]=c[2]}
        for(let i=0;i<1024;i++){
          const l=i/1020;let cr=bandsColour[0],cg=bandsColour[1],cb=bandsColour[2];
          for(let k=1;k<n;k++){
            const s=min(1,max(0,(l-k/n)/soft+.5));
            if(s<=0)break;
            cr+=s*(bandsColour[3*k]-bandsColour[3*k-3]);cg+=s*(bandsColour[3*k+1]-bandsColour[3*k-2]);cb+=s*(bandsColour[3*k+2]-bandsColour[3*k-1]);
          }
          lut[3*i]=255*cr;lut[3*i+1]=255*cg;lut[3*i+2]=255*cb;
        }
      }
      for(let x=0,o=4*r*ACTIVE;x<ACTIVE;x++,o+=4){
        const R=rgba[o],G=rgba[o+1],B=rgba[o+2],i=3*((306*R+601*G+117*B)>>8);
        coloured[o]=R+mix*(lut[i]-R);coloured[o+1]=G+mix*(lut[i+1]-G);coloured[o+2]=B+mix*(lut[i+2]-B);coloured[o+3]=255;
      }
    }
    return coloured;
  }
  // The vision mixer, ahead of the colorizer and the encoder. A is the set's source; B a second source through its own
  // frame synchroniser, so the two are locked. MIX dissolves. NAM, the non-additive mix, takes whichever of A and B
  // is brighter, each at its gain from the fader (both full at the middle). KEY keys B in by its own luma, the fader lowering the clip from above
  // white to below black. WIPE and IRIS compare the wipe generator's ramp and circle with the fader, a few percent soft.
  let mixed=null;
  function mixer(a,b,p){
    const f=(p.fader||0)/100,mode=p.bMode|0;
    if(!b||b.length!==a.length||f<=0)return a;
    if(!mixed||mixed.length!==a.length)mixed=new Uint8ClampedArray(a.length);
    // IRIS opens by area, so its radius goes with the square root of the fader.
    const aspect=p.aspect||16/9,reach=Math.hypot(aspect/2,.5)+.05,clip=1.1-1.2*f,edge=1.1*f-.05,radius=Math.sqrt(f)*(reach+.03)-.015;
    // NAM: each source at its gain from the fader (both full at the middle), and the brighter one wins, whole pixel.
    const gA=min(1,2-2*f),gB=min(1,2*f),lum=(c,o)=>(.299*c[o]+.587*c[o+1]+.114*c[o+2])/255;
    for(let r=0;r<ROWS;r++){
      const v=(r+.5)/ROWS-.5;
      for(let x=0,o=4*r*ACTIVE;x<ACTIVE;x++,o+=4){
        if(mode===1){
          const s=lum(b,o)*gB>lum(a,o)*gA,c=s?b:a,g=s?gB:gA;
          mixed[o]=c[o]*g;mixed[o+1]=c[o+1]*g;mixed[o+2]=c[o+2]*g;mixed[o+3]=255;continue;
        }
        let k=f;
        // KEY: B's brightness, through the keyer's own bandwidth along the line, cuts B in over A.
        if(mode===2)k=((x?.25*lum(b,o-4):.25*lum(b,o))+.5*lum(b,o)+(x<ACTIVE-1?.25*lum(b,o+4):.25*lum(b,o))-clip)*12+.5;
        else if(mode===3)k=(edge-(x+.5)/ACTIVE)/.03+.5;
        else if(mode===4)k=(radius-Math.hypot(((x+.5)/ACTIVE-.5)*aspect,v))/.03+.5;
        k=min(1,max(0,k));
        mixed[o]=a[o]+k*(b[o]-a[o]);mixed[o+1]=a[o+1]+k*(b[o+1]-a[o+1]);mixed[o+2]=a[o+2]+k*(b[o+2]-a[o+2]);mixed[o+3]=255;
      }
    }
    return mixed;
  }
  // Source picture to luminance and colour difference, through the tape's narrower bandwidth when there is a tape.
  let tapeSeed=91;
  function raster(source,tape,p,b,t){
    const rgba=colourise(mixer(source,b,p),p);
    const ay=tape?.62:1, ac=tape?.13:.55;
    for(let r=0;r<ROWS;r++){
      let yy=0,uu=0,vv=0,o=r*ACTIVE;
      for(let x=0;x<ACTIVE;x++){
        const p=4*(o+x),R=UNIT[rgba[p]],G=UNIT[rgba[p+1]],B=UNIT[rgba[p+2]];
        const l=.299*R+.587*G+.114*B;
        yy+=ay*(l-yy);uu+=ac*(.492*(B-l)-uu);vv+=ac*(.877*(R-l)-vv);
        Y[o+x]=x?yy:(yy=l);U[o+x]=uu;V[o+x]=vv;
      }
    }
    // The tape path, when the tape is played back (TAPE NOISE, TAPE SPEED or DEVIATION up). A VHS-type deck records
    // luminance as FM: pre-emphasis lifts the fine detail, a deviation limiter clips the overshoots that leaves at
    // edges (white clip and dark clip), and the level sets the carrier's frequency, sync tip to peak white one
    // megahertz apart. On playback the head picks up the track's carrier through its own narrow band, with the
    // track next to it (crosstalk, which azimuth recording keeps down while the head is no wider than the track) and
    // the tape and head's noise; the demodulator reads the carrier's frequency from how far its phase turns each
    // sample, and de-emphasis takes the fine detail down again, and the FM noise, which rises with frequency, with it.
    // Where the carrier sinks to the noise, or the band cuts a sideband away at a hard edge, the phase slips a whole
    // turn: the demodulator clicks, a white or black spark. Colour is recorded under it, as AM at about 630 kHz, its
    // phase turned a quarter cycle line by line, so the track next to it comes back with its phase flipping line to
    // line; a one-line comb (this line with the one before) cancels that, and halves the colour's vertical detail.
    // TAPE NOISE: the tape's RF falls (a worn tape, clogged heads); at 70 luminance noise 2% of white and colour
    // streaks, and past 70 the carrier nears the noise, so by 100 the picture is mostly clicks. TAPE SPEED: SP at 0,
    // LP at 35, EP at 70, each track narrower and fainter, with more crosstalk; past 70, slower still, the head
    // reads its neighbours nearly as strongly as its own track. DEVIATION: the record level and emphasis set too
    // hot; the limiter clips more and the playback's de-emphasis no longer matches, so edges streak and outline; past
    // 70 the carrier swings out of the head's band, so hard edges and peak whites spark and tear, blacks sink toward
    // sync and whites burn out.
    const tn=(p.tapeNoise||0)/100,sp=(p.tapeSpeed||0)/100,dv=(p.deviation||0)/100,shut=shuttle((p.shuttle||0)/100,t);
    if(tn>0||sp>0||dv>0||shut){
      const w=(1/(1+2*min(sp,.7)/.7))*(1-.55*over(sp));                  // the track's width: 1 at SP, 1/3 at EP
      const sigma=Math.hypot(FM_FLOOR*w**-.7,FM_N70*tn/.7*(1+FM_K*over(tn)));
      const cl=.05*(1/w-1)+.4*over(sp),cc=min(.9,.25+.15*(1/w-1)+.6*over(sp));
      const gRec=FM_G*(1+1.6*dv)*(1+over(dv)),clipW=1.8-.5*dv,clipD=-.75+.2*dv,dev=1+.15*dv+2*over(dv);
      const a=FM_A,g=FM_G,dn=1/(1+g-g*a),aa=1-a,ga=(1+g)*(1-a),bc=FM_BC,ks=2*FM_K0*dev,back=1/(2*FM_K0*dev**.8);
      // The carrier is worked at half the line's rate, 7.16 MHz, which holds its band (the luminance recorded is
      // already within 2.2 MHz); the colour under it at a quarter, which holds its half megahertz.
      // Record: emphasis, limiter, and how far the carrier turns each step: its cosine and sine (a series exact to a
      // part in 10^5 out to the limiter's farthest, 2 rad), and the spacing loss (above a megahertz over the centre
      // the head picks up less and less of the carrier).
      for(let r=0;r<ROWS;r++){
        const o=r*ACTIVE,h=r*HALF,er=shut?shutEnv[r]:1;let lp=.5*(Y[o]+Y[o+1]);   // er: how much of its track the head reads
        for(let x=0;x<HALF;x++){
          const L=.5*(Y[o+2*x]+Y[o+2*x+1]);lp+=a*(L-lp);
          let e=L+gRec*(L-lp);e=e>clipW?clipW:e<clipD?clipD:e;
          const at=h+x,d=ks*(e-.3),dd=d*d;
          tc[at]=1-dd*(.5-dd*(1/24-dd*(1/720-dd*(1/40320-dd/3628800))));
          ts[at]=d*(1-dd*(1/6-dd*(1/120-dd*(1/5040-dd*(1/362880-dd/39916800)))));
          let u=(d-FM_EDGE)*FM_FALL;if(u>0){u=1+u*u;pickup[at]=er/(u*u)}else pickup[at]=er;
        }
      }
      // Playback, a line at a time.
      for(let r=0;r<ROWS;r++){
        const o=r*ACTIVE,h=r*HALF,hn=(r+1<ROWS?r+1:r-1)*HALF;
        let k=(tapeSeed=(Math.imul(tapeSeed,1664525)+1013904223)|0)>>>16;
        let zr=1,zi=0,nr=COSQ[k&3],ni=SINQ[k&3],c1r=1,c1i=0,c2r=1,c2i=0,pr=1,pi=0;
        let lx=.5*(Y[o]+Y[o+1]),ly=lx;                                     // from the level recorded, so a line starts clean
        for(let x=-12;x<HALF;x++){
          const at=h+(x<0?0:x),c=tc[at],s=ts[at];                         // the carrier turns this step
          let t=zr*c-zi*s;zi=zr*s+zi*c;zr=t;
          const m=1.5-.5*(zr*zr+zi*zi);zr*=m;zi*=m;                         // the carrier's amplitude stays 1
          let sr=pickup[at]*zr,si=pickup[at]*zi;
          if(cl>0){
            const an=hn+(x<0?0:x),cn=tc[an],sn=ts[an];
            t=nr*cn-ni*sn;ni=nr*sn+ni*cn;nr=t;const mn=1.5-.5*(nr*nr+ni*ni);nr*=mn;ni*=mn;
            const A=cl*pickup[an];sr+=A*nr;si+=A*ni;
          }
          // The head and replay amplifier's band (two poles either side of the carrier), then their noise.
          c1r+=bc*(sr-c1r);c1i+=bc*(si-c1i);c2r+=bc*(c1r-c2r);c2i+=bc*(c1i-c2i);
          const qr=c2r+sigma*gauss[(k+=7)&65535],qi=c2i+sigma*gauss[(k+=11)&65535];
          // How far the phase turned since the last sample: the angle of q times p's conjugate.
          const py=qi*pr-qr*pi,px=qr*pr+qi*pi;pr=qr;pi=qi;
          if(x<0)continue;
          let an;
          if(px>0&&py<px&&-py<px){const q=py/px,q2=q*q;an=((-.0464964749*q2+.15931422)*q2-.327622764)*q2*q+q}   // under 45 degrees
          else{
            const ax=px<0?-px:px,ay=py<0?-py:py,sw=ay>ax,q=sw?ax/ay:ay/(ax+1e-30),q2=q*q;
            an=((-.0464964749*q2+.15931422)*q2-.327622764)*q2*q+q;
            if(sw)an=1.5707963268-an;if(px<0)an=3.1415926536-an;if(py<0)an=-an;
          }
          // De-emphasis. The replay amplifier's output stage clips the deepest swings (below a quarter of the way
          // from black to sync tip, and far above white).
          const L=an*back+.3,y=dn*(L-aa*lx+ga*ly);lx=L;ly=y;
          spare[h+x]=y<-.1?-.1:y>1.4?1.4:y;
        }
        // Back to the full rate; drawing it up is the replay low-pass.
        for(let x=0;x<HALF;x++){const v=spare[h+x];Y[o+2*x]=v;Y[o+2*x+1]=x+1<HALF?.5*(v+spare[h+x+1]):v}
      }
      // Colour under, at a quarter of the rate: the track next to it (its phase flipping line to line), the tape's
      // noise, band-limited, then the comb: each line with the one before. Drawn back up to the full rate.
      const sc=.55*Math.hypot(FM_CFLOOR*w**-.7,.35*tn*(1+3*over(tn))),a4=1-(1-ac)**4,b4=1-.92**4;
      for(let r=0;r<ROWS;r++){
        const o=r*ACTIVE,on=(r+1<ROWS?r+1:r-1)*ACTIVE,x1=(r&1?-1:1)*cc,scr=shut?sc/max(.15,Math.sqrt(shutEnv[r])):sc;
        let k=(tapeSeed=(Math.imul(tapeSeed,1664525)+1013904223)|0)>>>16,u1=0,u2=0,v1=0,v2=0;
        // (The colour's automatic gain holds its level as the head leaves its track, and lifts the noise with it.)
        for(let j=0;j<QUARTER;j++){
          u1+=a4*(gauss[(k+=11)&65535]*scr-u1);u2+=b4*(u1-u2);v1+=a4*(gauss[(k+=13)&65535]*scr-v1);v2+=b4*(v1-v2);
          const at=4*j+1,xu=U[o+at]+x1*U[on+at]+u2,xv=V[o+at]+x1*V[on+at]+v2;
          // The first line's comb partner is the blanking line before it, which carried the same colour.
          if(r){nu[j]=.5*(xu+lastU[j]);nv[j]=.5*(xv+lastV[j])}else{nu[j]=U[o+at]+u2;nv[j]=V[o+at]+v2}
          lastU[j]=xu;lastV[j]=xv;
        }
        // Each quarter-rate sample sits at 4j + 1; the rows below still read U and V as recorded, so the result waits
        // in spare until the field is done.
        for(let x=0;x<ACTIVE;x++){const j=x>>2,f=((x&3)-1)*.25,i0=f<0?(j?j-1:0):j,i1=f<0?j:(j+1<QUARTER?j+1:j),ff=f<0?f+1:f;
          spare[o+x]=nu[i0]+ff*(nu[i1]-nu[i0]);spare2[o+x]=nv[i0]+ff*(nv[i1]-nv[i0])}
      }
      U.set(spare);V.set(spare2);
    }
  }
  // SHUTTLE: the tape runs at k times its play speed (0 is play, so k = 1). The heads still scan a field a turn, so
  // each drifts k - 1 track pitches across the tracks in a field: where it rides the next track (the other head's,
  // recorded at the other azimuth) it reads almost nothing, and the FM demodulator, its carrier in the noise, makes a
  // noise bar. Between the bars the head reads one track after another, each a later field (forward) or an earlier
  // one (reverse); the deck adds its own vertical sync, so the picture holds. The heads' phase against the tracks
  // moves on k - 1 pitches a field, so the bars crawl (and stand still at whole speeds), starting on the track. Up to
  // 70: from reverse x7 through still (at about -17) and play to search x9 (at 70), eight noise bars, the speed
  // easing away from play; past 70, x25 forward and x23 back by 100, the bars crowding the picture out. As each band
  // is read, the track's timing slides against the head's, so its lines slip sideways and jump back at the bar
  // (shutSkew, in the timebase), as far as the speed is from play, up to a pitch.
  function shuttle(s,t){
    if(!s){if(++shutIdle>2){histN=0;shutPhi=.5}shutC=shutSkew=0;return false}
    shutIdle=0;
    const m=Math.abs(s),q=min(1,m/.7),k=1+Math.sign(s)*(8*q*Math.sqrt(q)+16*over(m)),c=Math.abs(k-1);
    shutC=c;shutPhi=((shutPhi+k-1)%1+1)%1;shutSkew=min(1,c)*(3+.6*c)*(1+3*over(m))*(k>1?1:-1);
    if(!tapeHist)tapeHist=new Uint16Array(SHUTTLE_FIELDS*HIST_F);
    // Record this field into the ring: luminance whole, colour at the samples the colour under is read at.
    const at=histAt*HIST_F;
    for(let i=0;i<HIST_Y;i++)tapeHist[at+i]=keep(Y[i]);
    for(let r=0,q=at+HIST_Y;r<ROWS;r++)for(let j=0,o=r*ACTIVE+1;j<QUARTER;j++,o+=4,q++){tapeHist[q]=keep(U[o]);tapeHist[q+HIST_C]=keep(V[o])}
    histAt=(histAt+1)%SHUTTLE_FIELDS;histN=min(SHUTTLE_FIELDS,histN+1);
    // Each row from the field its track holds: its own band's (counted from the last band read, forward, or the
    // first, reverse). The head is narrower than a track (a search head, 0.6 of the SP pitch): it reads all of its
    // track near the band's centre and none of it across the next (the other azimuth's, 3% through), at the bar,
    // where the band changes.
    const top=floor(shutPhi),bottom=floor(c+shutPhi);
    for(let r=0;r<ROWS;r++){
      const y=(FIRST+r)/262.5,u=c*y+shutPhi,band=floor(u),x=2*Math.abs(u-band-.5),ov=x<.2?1:x>.8?0:(.8-x)/.6;
      shutEnv[r]=SHUT_OFF+(1-SHUT_OFF)*ov;
      const d=min(histN-1,k>1?bottom-band:band-top);
      if(d<=0)continue;
      const from=((histAt-1-d)%SHUTTLE_FIELDS+SHUTTLE_FIELDS)%SHUTTLE_FIELDS*HIST_F,o=r*ACTIVE;
      for(let i=0,h=from+o;i<ACTIVE;i++,h++)Y[o+i]=tapeHist[h]/HIST_S-.5;
      for(let j=0,q=from+HIST_Y+r*QUARTER,x=o+1;j<QUARTER;j++,q++,x+=4){U[x]=tapeHist[q]/HIST_S-.5;V[x]=tapeHist[q+HIST_C]/HIST_S-.5}
    }
    return true;
  }
  // A digital frame synchroniser in the studio path, glitching. It writes each line of the picture into memory and
  // reads it out against its own clean reference, so the set stays locked whatever happens inside. Seven times a
  // second, some of its 23 bands of lines go wrong: the write address slips (the band wraps sideways, as circular
  // line memory does), luminance and colour are stored separately and slip by different amounts (colour comes off
  // the picture), or the write is inhibited and the band holds what it had.
  function framestore(amount,t){
    if(amount<=0){stored=false;return}
    if(!stored){sY.set(Y);sU.set(U);sV.set(V);stored=true}
    // Past 70 it goes wrong faster (up to 30 times a second), in more of its bands, and its read address slips rows too,
    // so bands come up from elsewhere in the picture.
    const o=over(amount),tick=floor(7*t+fsAhead),BANDS=23;
    for(let b=0;b<BANDS;b++){
      const r0=floor(b*ROWS/BANDS),r1=floor((b+1)*ROWS/BANDS),seed=hash(b,tick);
      const s=Math.max(0,Math.min(1,(seed-.58+.45*o)/.4)),cut=amount*s*s*(3-2*s);
      if(cut<=0){sY.set(Y.subarray(r0*ACTIVE,r1*ACTIVE),r0*ACTIVE);sU.set(U.subarray(r0*ACTIVE,r1*ACTIVE),r0*ACTIVE);
        sV.set(V.subarray(r0*ACTIVE,r1*ACTIVE),r0*ACTIVE);continue}
      if(hash(b+.5,tick)<.45*cut)continue;                       // write inhibited: the band holds
      const shY=round((hash(tick,seed)-.5)*cut*.48*ACTIVE),shC=shY+round((hash(seed,tick+.3)-.5)*cut*.11*ACTIVE);
      const dv=o>0?round((hash(seed,tick+.9)-.5)*o*cut*ROWS*.6):0;
      const y0=(((-shY)%ACTIVE+ACTIVE)%ACTIVE)|0,c0=(((-shC)%ACTIVE+ACTIVE)%ACTIVE)|0;   // |0: a time that is not a number holds
      for(let r=r0;r<r1;r++){
        const o=r*ACTIVE,from=(((r-dv)%ROWS+ROWS)%ROWS)*ACTIVE;
        // Circular line memory: each line read from its slipped address, wrapping round (two straight copies each).
        sY.set(Y.subarray(from+y0,from+ACTIVE),o);sY.set(Y.subarray(from,from+y0),o+ACTIVE-y0);
        sU.set(U.subarray(from+c0,from+ACTIVE),o);sU.set(U.subarray(from,from+c0),o+ACTIVE-c0);
        sV.set(V.subarray(from+c0,from+ACTIVE),o);sV.set(V.subarray(from,from+c0),o+ACTIVE-c0);
      }
    }
    Y.set(sY);U.set(sU);V.set(sV);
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
  // heads switch six lines before vertical sync. The whole line moves, sync and burst included. A crease in the
  // tape lifts it off the heads as it passes: the lines it crosses jump sideways, and the crease runs down the
  // picture field by field. With a crease the head switch also sits early, up in the picture, and steps harder,
  // so the bottom lines skew while the set's flywheel catches up.
  // Past 70 each of TIMEBASE, WOW and JITTER doubles by 100, so the lines move up to a quarter of a line: far past
  // what the set's flywheel can follow, and the picture tears. The crease's jump, its width and how early the switch
  // sits triple.
  function timebase(s0,p,t){
    const tb=deep(p.timebase/100,1),wow=deep(p.wow/100,1),jit=deep(p.jitter/100,1),crease=(p.crease||0)/100,cr=deep(crease,2);
    taus.fill(0);
    if(!tb&&!crease&&!shutC)return false;
    // SHUTTLE: each band's lines slide sideways as the head crosses its track, and jump back at the bar.
    if(shutC)for(let l=0;l<LINES;l++){const u=shutC*l/262.5+shutPhi;taus[l]+=shutSkew*(u-floor(u)-.5)}
    const switchLine=LINES-6-round(22*cr),swing=(hash(floor(t*60),13)<.5?-1:1);
    const jump=cr*(10+24*hash(floor(t*60),21))*swing;
    if(crease){
      const centre=FIRST+ROWS*(((.78+.13*t)%1+1)%1),half=3+6*cr,tick=floor(t*18);
      for(let l=0;l<LINES;l++){
        const d=(l-centre)/half;
        if(Math.abs(d)<3)taus[l]+=cr*exp(-d*d)*(18+34*(hash(l,tick)-.5));
        if(l>=switchLine)taus[l]+=jump+cr*5*(hash(l,tick+.7)-.5);
      }
    }
    if(tb){
    const moment=t*11+.8*wander(t*1.7+31),slot=floor(moment),size=2+floor(9*hash(slot,3)),ease=(1-(moment-slot))**2;
    const step=(4+7*hash(floor(t*60),9))*(hash(floor(t*60),13)<.5?-1:1);
    for(let l=0;l<LINES;l++){
      const tl=t+l/15734,y=l/LINES;
      const drift=.65*wander(tl*.37)+.35*wander(tl*1.13+5),sway=wander(tl*.23+11)*(y-.5);
      const flutter=.6*sin(y*23+tl*2.1+3*wander(tl*.6))+.3*sin(y*61-tl*3.7);
      const band=floor((l+20*hash(slot,7))/size);
      const slip=hash(band,slot)>.86?(hash(band,slot+.5)-.5)*ease:0;
      const hair=hash(l,floor(t*60))-.5;
      taus[l]+=tb*(wow*(14*drift+22*sway+6*flutter)+jit*(48*slip+2.4*hair+(l>=switchLine?step:0)));
    }
    }
    tmp.set(buf.subarray(s0-PAD,s0+FIELD),0);tmp.fill(0,FIELD+PAD);
    for(let l=0;l<LINES;l++){
      const tau=max(-PAD+2,min(PAD-2,taus[l])),ls=s0+l*LINE,j0=floor(PAD-tau),f=PAD-tau-j0;
      for(let x=0;x<LINE;x++){const j=j0+l*LINE+x;buf[ls+x]=tmp[j]+f*(tmp[j+1]-tmp[j])}
    }
    // Switching transient on the line where the heads change over.
    const hs=s0+switchLine*LINE;
    for(let x=0;x<40+200*crease;x++)buf[hs+x]+=(jit*tb*.5+.8*crease)*gauss[(seed+x*31)&65535];
    return true;
  }
  // The crease also starves the heads of RF on the lines it crosses, and the switch line is noisy.
  function creaseLoss(s0,p,t){
    const crease=(p.crease||0)/100,cr=deep(crease,2);
    if(!crease)return;
    const centre=FIRST+ROWS*(((.78+.13*t)%1+1)%1),half=3+6*cr,switchLine=LINES-6-round(22*cr);
    for(let l=0;l<LINES;l++){
      const d=(l-centre)/half,env=1-crease*(.92*exp(-d*d)+(l>=switchLine&&l<switchLine+3?.5:0));
      if(env<.985)rfLine(s0,l,env);
    }
  }
  // Mistracking: the playback RF falls in a band. The FM demodulator clicks (white and black streaks with a tail),
  // and where RF is lost the dropout compensator repeats the line above. Past 70 the heads ride further off the
  // track: by 100 the band is four times as wide, most of the picture, and wanders three times as fast.
  function tracking(s0,amount,t){
    if(amount<=0)return;
    const o=over(amount),centre=LINES*(.74+.12*wander(.3*t+trackAhead)),half=(4+26*amount)*(1+3*o);
    for(let l=0;l<LINES;l++){
      const d=(l-centre)/half,env=1-amount*(.18+.82*exp(-d*d));
      if(env<.985)rfLine(s0,l,env);
    }
  }
  // One line played back with only env of its RF: FM noise, clicks, and the dropout compensator.
  function rfLine(s0,l,env){
    const ls=s0+l*LINE,sigma=min(.6,.22*(1/max(env,.15)-1));
    for(let x=0;x<LINE;x++)buf[ls+x]+=sigma*gauss[(gn+=7)&65535];
    for(let c=floor(rand()*14*(1-env)**1.5);c>0;c--){
      const at=ls+floor(rand()*LINE),amp=(rand()<.72?1:-1)*(.55+.6*rand()),tail=6+44*rand();
      for(let k=0;k<tail*3&&at+k<s0+FIELD;k++)buf[at+k]+=amp*exp(-k/tail);
    }
    if(env<.62)for(let c=floor(rand()*5*(.62-env)/.62*3);c>0;c--){
      const at=ls+floor(rand()*LINE),span=30+floor(rand()*280);
      for(let k=0;k<span&&at+k<s0+FIELD;k++)if(at+k>=LINE)buf[at+k]=buf[at+k-LINE];
    }
  }
  // Impulse interference from an appliance on the mains: bursts that drift up through the picture, and strays
  // between them. Picked up at the aerial, so the tuner sees extra carrier: negative modulation turns each impulse
  // toward black and sync, with a ringing tail. Impulses that land just ahead of a sync pulse look like sync to the
  // separator, and the flywheel pulls the line early: the picture tears where the burst is.
  function interference(s0,end,amount,t){
    if(amount<=0)return;
    // Past 70 the appliance gets worse: by 100 three times the impulses, three times as strong, over three times the band.
    // An impulse takes the carrier no further than none at all (TIP + 1.6), reached at 100; up to 70 the limit is above
    // anything an impulse can reach, so nothing changes there. A sample already past it (a saturated colour, a ghost) is
    // left where it was.
    const o=over(amount),strong=deep(amount,2),centre=LINES*(1-(((t*.21+.3)%1)+1)%1),half=16*(1+2*o),cap=TIP+1.6+4*(1-o);
    for(let ls=s0,l=0;ls<end;ls+=LINE,l++){
      let d=l-centre;d-=LINES*round(d/LINES);d/=half;
      for(let c=floor(rand()+strong*(.06+6*exp(-d*d)));c>0;c--){
        const at=ls+floor(rand()*LINE),a=strong*(.5+.9*rand()),tau=6+22*rand();
        for(let k=0;k<3*tau&&at+k<end;k++){const was=buf[at+k];buf[at+k]=min(max(was,cap),max(TIP-.08,was-a*exp(-k/tau)*RING[k]))}
      }
    }
  }
  // The link: sync crushed by an overdriven amplifier, multipath ghosts, carrier level and receiver noise, hum.
  // Past 70: the overdriven amplifier clips the whites too (down to 40% by 100); the reflection comes from further
  // off (up to 15 us late) and nearly as strong as the signal; the carrier sinks into the receiver's noise; the hum
  // grows to four times, deep enough to take sync out at its troughs.
  function link(s0,end,p,rf,t,between){
    const crush=p.weakSync/100,ghost=p.ghost/100,snow=p.snow/100,humAmp=.2*deep(p.hum/100,3);
    if(crush>0){
      // Past 70 the overdriven amplifier clips the whites too: from above the highest the signal reaches (saturated
      // colour, 1.35) at 70 down to 40% at 100, so it comes in smoothly.
      const o=over(crush),floorLevel=TIP+.37*crush,top=o>0?1.35-.95*o:Infinity;
      for(let i=s0;i<end;i++){if(buf[i]<floorLevel)buf[i]=floorLevel;else if(buf[i]>top)buf[i]=top}
    }
    if(ghost>0){
      const o=over(ghost),d1=18+round(30*ghost+170*o),d2=2*d1+11,a1=.5*ghost+.35*o,a2=-.22*ghost-.2*o;
      for(let i=end-1;i>=max(s0,d2);i--)buf[i]+=a1*buf[i-d1]+a2*buf[i-d2];
    }
    interference(s0,end,(p.interference||0)/100,t);
    // The tuner. Negative modulation: sync tip is full carrier, white about an eighth. Its AGC holds the carrier
    // level, so as the carrier fades the gain rises and so does the noise; with no carrier the detector puts out
    // its own noise envelope, which reads as bright snow, and the odd noise peak looks like sync.
    const sigma=.008+.24*snow+.5*over(snow);
    let n=floor(rand()*65536);
    // RF BEAT: a second carrier in the channel (a transmitter's harmonic, a neighbour's oscillator), 1.25 MHz above
    // the vision carrier and drifting 40 kHz either way over about 20 s of the effect's clock. The detector takes the
    // envelope of the two together, so the picture carries their beat: fine bars that lean and slide as it drifts.
    // At 70 the second carrier is 8% of the vision carrier's peak. Past 70 it rises to a third at 85 and more than the
    // vision carrier by 100, and it is another transmitter: it carries the same programme (with its own sync, a fixed
    // part of a line and a slowly rolling part of a field away from this one's) and its frequency slides down toward
    // the vision carrier (to 15 kHz above it by 100), so the bars coarsen into broad bands that sweep through, the
    // keyed AGC pumps on the sync tips the beat lifts and sinks, and the other station's picture and sync come up
    // through it to fight this one's.
    // Between stations (a gap) the tuner is off the channel, and the second carrier with it; when the station fades
    // or drops (SIGNAL LOSS) it stays, and the AGC turns up for it: it comes up through the fade and quiets the snow.
    const beat=p.rfBeat>0&&!between?.08/.7*deep(p.rfBeat/100,9):0,ob=over(p.rfBeat/100);
    if(rf<1||snow>0||beat>0){
      const g=1/Math.sqrt(rf*rf+7.3*sigma*sigma+beat*beat);   // with no carrier: noise envelope about 0.37 of full scale
      if(beat>0){
        const slide=Math.exp(Math.log(15e3/1.25e6)*ob),R=2*FIELD;
        const w=2*PI*(1.25e6+4e4*sin(2*PI*t/19.7))*slide/(4*3.579545e6),cw=cos(w),sw=sin(w),r=beat*g;   // drifting with time
        const late=floor(FIELD*(((t/23+.37)%1+1)%1))+floor(LINE*(.31+.04*sin(2*PI*t/11)));
        let c=beatC,s=beatS;
        if(ob>0){
          const k=r*ob*.625,r0=r+k*TIP;let j=((otherAt-late)%R+R)%R;
          for(let i=s0;i<end;i++){
            const e=r0-k*other[j];if(++j===R)j=0;
            const a=rf*(1-.625*(buf[i]-TIP))*g+sigma*g*gauss[(n+=13)&65535]+e*c,q=sigma*g*gauss[(n+=13)&65535]+e*s;
            buf[i]=(1-Math.sqrt(a*a+q*q))/.625+TIP;
            const c2=c*cw-s*sw;s=s*cw+c*sw;c=c2;
          }
        }else for(let i=s0;i<end;i++){
          const a=rf*(1-.625*(buf[i]-TIP))*g+sigma*g*gauss[(n+=13)&65535]+r*c,q=sigma*g*gauss[(n+=13)&65535]+r*s;
          buf[i]=(1-Math.sqrt(a*a+q*q))/.625+TIP;
          const c2=c*cw-s*sw;s=s*cw+c*sw;c=c2;
        }
        const m=1/Math.sqrt(c*c+s*s);beatC=c*m;beatS=s*m;
      }else for(let i=s0;i<end;i++){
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
  // BENT SIGNAL (README.md, "BENT TV in both views"): the circuit wired into the set's video amplifier, after the
  // detector and ahead of the sync separator, the AGC and the colour decoder. The circuit is the one FREQ, DRIVE,
  // RESONANCE, CLIP, LOOP GAIN and DELAY set: a two-pole resonator kicked by every step in the signal and fed back, a
  // DELAY later, from the line as it leaves (BENT SIGNAL's mix of the stage and the clean signal, as BENT TV's circuit
  // returns its own), so it rings after each edge, sync's and the burst's among them; DRIVE sets how hard the ring drives
  // the stage. The stage has rails either side of its bias, CLIP apart, so the sync tips and the brightest colour crush
  // first. It sits after the AGC's gain (the IF's, ahead of the detector: buf holds the signal before it), so the AGC
  // drives it harder into its rails and cannot lift what comes out past them. BENT SIGNAL is the share of the line that
  // goes through it. The set then does what it does with what comes out: a crushed or ringing sync pulse slices late or
  // not at all, the keyed AGC turns the gain up on a small tip, and a burst the resonator rings on shifts the hue or
  // kills the colour.
  // How far BENT SIGNAL goes: the share of the line through the stage rises quickly (two thirds by 30, all of it by 70),
  // and the stage's own gain rises with it (1.7 times by 70), so the bend is plain by 30 and strong by 70. Past 70 the
  // loop's gain rises to ten times by 100 and the ring drives the stage three times as hard, so the circuit oscillates.
  // It squegs: the oscillation's own swing charges the stage's coupling (fast, within a few cycles) and biases it back
  // (over about six lines), which cuts the loop's gain until the oscillation dies, the charge leaks away and it starts
  // again. So it comes in bursts, and between them the blanking still gets through: the black blanking bars of the
  // unlocked picture rake across it (unquenched, the stage holds in oscillation and the top end is a flat moiré).
  let bR1=0,bR2=0,bPrev=0,bQ=0;
  function bentStage(s0,end,p){
    const x=p.bentSignal/100,o=over(x),BIAS=.3,u=min(x/.7,1),share=1-(1-u)*(1-u);
    const g=(1+(p.drive||0)*.068)*(1+.7*u)*(1+2*o),rail=.25+.0085*(p.clipLevel||0);
    const radius=.64+.00345*(p.resonance||0),coeff=2*radius*cos(.44+.022*(p.freq||0)),r2c=radius*radius;
    const fb=(p.loopGain||0)*.002*(1+9*o),delay=1+round((p.loopDelay||0)*.11);
    // The coupling's charge follows the swing's size (its peak, as a sine's, from its power over each 32 samples): it
    // charges with a time constant of about 20 samples (a few cycles) and leaks away over six lines.
    const charge=1-.95**32,leak=(1-1/(6*LINE))**32;
    // Both soft clips are cubic: unity for small signals, flat from 1.5 (at 1), and only multiplies in the loop.
    let r1=bR1,r2=bR2,prev=bPrev,q=bQ;const inv=1/rail,G=gain,iG=1/gain;
    for(let c0=s0;c0<end;c0+=32){
      const fq=fb/(1+6*q),c1=min(end,c0+32);let peak=0;
      for(let i=c0;i<c1;i++){                                // i-delay is always inside buf (s0 is past the PAD)
        const s=buf[i]*G,back=buf[i-delay]*G-BIAS;
        let pole=coeff*r1-r2c*r2+.65*(s-prev)+fq*back;
        pole=pole>1.5?1.5:pole<-1.5?-1.5:pole;
        r2=r1;r1=pole-.14814815*pole*pole*pole;prev=s;
        peak+=r1*r1;
        let y=(s-BIAS+g*r1)*inv;
        y=y>1.5?1.5:y<-1.5?-1.5:y;
        buf[i]=(s+share*(BIAS+rail*(y-.14814815*y*y*y)-s))*iG;
      }
      peak=Math.sqrt(2*peak/(c1-c0));q=peak>q?q+charge*(peak-q):q*leak;
    }
    bR1=r1;bR2=r2;bPrev=prev;bQ=q;
  }
  function append(p,t,g){
    const s0=len;
    if(g.gap>0){                                             // a tuner between stations: no signal at all
      const n=min(floor(g.gap),FIELD);buf.fill(0,len,len+n);link(len,len+n,p,0,t,true);len+=n;
    }
    const f0=len;
    encode(f0,g.roll,g.tear);
    // RF BEAT's other transmitter carries this programme: the last two fields as this set's source encodes them (with
    // what the deck and ROLL and TEAR do to it; ahead of TIMEBASE, TRACKING, the crease and the link). Kept only while
    // RF BEAT is up; turned up again, both fields start from this one, so nothing older comes back.
    if(p.rfBeat>0){
      const f=buf.subarray(f0,f0+FIELD);
      if(!other)other=new Float32Array(2*FIELD);
      if(!otherOn){other.set(f,0);other.set(f,FIELD)}
      otherAt=otherW;other.set(f,otherW);otherW=otherW?0:FIELD;
    }
    otherOn=p.rfBeat>0;
    timebase(f0,p,t);
    tracking(f0,g.track?1:p.tracking/100,t);
    creaseLoss(f0,p,t);
    link(f0,f0+FIELD,p,g.rf,t);
    if(p.bentSignal>0)bentStage(s0,f0+FIELD,p);
    len=f0+FIELD;
    return s0;
  }
  // The television, line by line, at its own timing. BEND couples a waveform into its horizontal oscillator,
  // locked to its own vertical scan (as when the vertical deflection leaks into it) and drifting slowly: the
  // oscillator is pulled sideways line by line and the AFC pulls back, so slow bends are held down, fast ripples
  // pass, and a hard bend can pull the set out of lock altogether.
  function receive(p,t){
    const killMode=p.killer|0,killHold=killMode===2?1:killMode===1?0:
      min(1,max(0,((p.bentSignal||0)/100-.5)/.12,((p.rfBeat||0)/100-.78)/.12));
    const afc=p.afc/100,kp=.012+.35*afc,ki=kp*kp*.3;
    // Past 70, H HOLD and V HOLD turn the oscillators beyond the range the flywheel and the vertical lock can pull in:
    // by 100 the lines run 120 samples off (the picture breaks into slanted bars) and the field 150 lines long (it
    // rolls with sync present). BEND past 70 couples in up to four times as much by 100. V HOLD below 0 turns the
    // vertical oscillator the other way: below about -15 it runs faster than the fields, so it retraces before sync
    // comes and the picture rolls the other way; past -70 it runs up to three times as fast by -100, retracing three
    // times a field, so three pictures roll over one another. A shortened sweep is a shorter ramp (the ramp charges at
    // the same rate), and the yoke's coupling capacitor centres it, so the pictures pile into a band across the middle
    // with the screen dark above and below. (A lengthened sweep keeps running off the bottom, as before.)
    const vhold=p.vhold,hFree=LINE+2+.35*p.hhold+120*over(p.hhold/100),
      vFree=LINES+6+.4*vhold+150*over(vhold/100)-140*over(-vhold/100);
    const bend=deep((p.bend||0)/100,3)*BENDGAIN,swing=p.swing?32:0;
    // V BEND couples into the vertical deflection the mains (a wave a field long and the rectifier's ripple at twice it,
    // drifting as mains and field rates beat) and the picture's own level, through the deflection's low-pass and its coupling capacitor (bright lines push
    // the ones after them down): the raster stretches and squashes. Up to 70 the lines spread and bunch; past it, by
    // 100, four times as much, so they fold back over one another.
    // H AUDIO and V AUDIO sum the track's waveform into the yoke's own current, after the oscillators, so neither the
    // flywheel nor the vertical lock pulls it back. It comes through a coupling capacitor (20 Hz); the vertical yoke's
    // inductance passes the bass (to 300 Hz), the horizontal output stage more (to 2.5 kHz). Each line is moved by the
    // waveform as it is drawn, in the order it is drawn: at 70, across by 42 samples or down by 21 lines for a
    // full-scale signal; past 70, four times as much by 100 (240 and 120), so lines are thrown across the screen and
    // fold over one another, and rows the raster leaves go dark. No track, no effect.
    // SHARPNESS: at 70 the peaking doubles the detail at 2.4 MHz (+6 dB; on a mid-grey edge an overshoot and an
    // undershoot of 11% and 17% of the step); by 100 5.7 times that gain, at a delay of 5.5 samples (1.3 MHz), with no
    // coring and the white rail at 110%.
    {const s=(p.sharpness||0)/100;peak=.5/.7*deep(s,3);peakD=3+2.5*over(s);peakCore=.012*(1-over(s));peakClip=1.25-.15*over(s)}
    const ha=deep((p.hAudio||0)/100,3)*60,va=deep((p.vAudio||0)/100,3)*30,aud=(ha>0||va>0)&&p.audio?p.audio:null,vy=aud&&va>0;
    if(aud)yoke(aud);
    const vbend=deep((p.vbend||0)/100,3),gather=vbend>0||vFree<LINES||vy;
    if(gather){gathered.fill(0);crossW.fill(0);crossD.fill(0);reached.fill(0);prevY=NaN}else centre=0;
    const pull=row=>{
      const y=row/ROWS,wave=sin(16.7*y+1.25*t),ripple=sin(104*y-2.3*t+2*wave);
      return bend*(45*wave+16*ripple+swing*sin(178*y+4*wave+3*t));
    };
    let tipSum=0,tipN=0,lines=0,locked=0,synced=0,retraces=0;
    const reachH=aud&&ha>0?Math.ceil(1.5*ha)+2:0;        // a line H AUDIO moves across reads that much further
    while(hPos+LINE+128+reachH<len){
      const b=floor(hPos),frac=hPos-b,li=lines<263?lines:262,sh=aud&&ha>0?ha*yokeH[li]:0;
      // Where the yoke puts the line: moved across by H AUDIO (the signal read that much earlier).
      const hd=sh?max(2,hPos-sh):hPos,bd=sh?floor(hd):b,fd=sh?hd-bd:frac;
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
      // so colour comes back a field or so after the picture locks. KILLER is a bend on its line: held (HELD, or by
      // the bends' wire: BENT SIGNAL's from 50, fully by 62; RF BEAT's from 78, fully by 90) the decoder runs on whatever the gate finds, a ruined burst, a stray
      // oscillation or noise, at whatever gain the ACC gives it; tied off (KILLS) the set is black and white.
      killer+=.004*((amp>.1&&Math.abs(slip)<.6?100:0)-killer);
      if(killMode===3)colour=false;else if(killer>60-100*killHold)colour=true;else if(killer<25-100*killHold)colour=false;
      const row=vCount-VOFF;
      if(gather){
        const at=row+centre,reach=1+100*vbend+(vy?1.5*va+1:0);
        if(at>-reach&&at<ROWS+reach){
          const level=scanline(bd,fd,row,true),yv=at/ROWS;
          const y=at+(vbend?vbend*(10*sin(6.2832*yv+.6*t)+5*sin(12.566*yv+1.2*t)+8*(vFast-vSlow)):0)+(vy?va*yokeV[li]:0);
          // The rows the beam passed between this line and the last (a gap between spread lines is dark; a row it did
          // not reach this field keeps its light, as on the direct path).
          {const a=prevY===prevY&&Math.abs(y-prevY)<6?min(y,prevY):y,z=prevY===prevY&&Math.abs(y-prevY)<6?max(y,prevY):y;
           // (Under V AUDIO only the rows the line's light lands on: a line on a row's centre does not reach the next.)
           for(let r=max(0,floor(a)),e=min(ROWS-1,vy?Math.ceil(z):floor(z)+1);r<=e;r++)reached[r]=1}
          prevY=y;
          if(y>-1&&y<ROWS){
            splat(y);
            const r0=floor(y),f=y-r0;
            if(r0>=0){crossW[r0]+=1-f;crossD[r0]+=(1-f)*(at-y)}
            if(r0+1<ROWS){crossW[r0+1]+=f;crossD[r0+1]+=f*(at-y)}
          }
          const lv=min(1.2,max(0,level));vFast+=.15*(lv-vFast);vSlow+=.004*(lv-vSlow);
        }else prevY=NaN;
      }else if(row>=0&&row<ROWS)scanline(bd,fd,row);
      // Horizontal flywheel: a phase and frequency loop that holds its last frequency, then leaks back to free run.
      if(err===err){freq=max(-40,min(40,freq+ki*err));hPos+=hFree+freq+kp*err}
      else{freq*=.985;hPos+=hFree+freq}
      // Vertical: the integrated sync triggers retrace only inside the oscillator's lock window.
      vI+=.35*(lineTip/LINE-vI);
      if((vI>.42&&vCount>=vFree-60)||vCount>=vFree){
        // The sweep was vCount + 1 lines long.
        centre+=.3*(max(0,(LINES-1-vCount)/2)-centre);
        lastSweep=vCount+1;meanSweep+=.3*(lastSweep-meanSweep);syncedSweep=vI>.42&&vCount>=vFree-60;
        sweepStart=(hPos-fieldStart)/FIELD;prevY=NaN;
        vCount=0;retraces++;
      }else vCount++;
      const next=bend?pull(vCount-VOFF):0;hPos+=next-bent;bent=next;
      lines++;
    }
    // A row the beam passed shows what it drew; one inside the sweep's span that it did not reach in this call (a sweep
    // longer than a field) keeps its light, as on the direct path; one outside the span (a shortened sweep's) is dark.
    // (Under V AUDIO with the sweep locked to the field, every row is the beam's to reach this call: one it was thrown
    // off is dark.)
    const thrown=vy&&syncedSweep&&lastSweep>=LINES-1&&lastSweep<=LINES+1;
    if(gather){const sp=23*vbend+(vy?1:0),lo=centre-VOFF-sp,hi=vFree-1-VOFF+centre+sp;for(let row=0;row<ROWS;row++){
      if(!reached[row]&&row>=lo&&row<=hi&&!thrown)continue;
      for(let i=row*W*3,o=row*W*4,e=i+W*3;i<e;i+=3,o+=4){
        const r=gathered[i],g=gathered[i+1],bl=gathered[i+2];
        screen[o]=toLevel[r>=1?4096:sqrt(r)*4096+.5|0];screen[o+1]=toLevel[g>=1?4096:sqrt(g)*4096+.5|0];screen[o+2]=toLevel[bl>=1?4096:sqrt(bl)*4096+.5|0];screen[o+3]=255;
      }
    }}
    // Video AGC on the sync tip level of accepted pulses; with none to measure it holds.
    if(tipN>LINE)gain=max(.6,min(4,gain*(1+.25*(TIP/min(-.02,tipSum/tipN)-1))));
    report={lines,lockedLines:locked,syncLines:synced,retraces,colour,gain,burst:burstAmp,vCount,killer,psi,sweepStart};
    // Locked to sync, the beam keeps a locked set's timing exactly. Free running, it sweeps every meanSweep lines (the
    // recent sweeps' mean: sync or an impulse can cut one short), from where its last sweep began, row r at its
    // (r + VOFF - centre)th line; the camera's row r is at line FIRST + r of a locked field. At least 0.2 of a field.
    const held=syncedSweep&&lastSweep>=LINES-1&&lastSweep<=LINES+1,period=held?1:max(.2,meanSweep/LINES);
    let shift=held?0:sweepStart+(VOFF-FIRST-(gather?centre:0))/LINES;
    shift-=period*round(shift/period);
    const moved=vbend>0||vy;sweep[0]=period;sweep[1]=shift;sweep[2]=moved?1:0;
    for(let r=0;r<ROWS;r++)sweep[3+r]=moved&&crossW[r]>1e-3?crossD[r]/crossW[r]:0;
  }
  // gather: the line's light into lineLight (returns its mean level) rather than onto its row.
  // The yoke's audio for this field: the two fields of waveform (a value a line) through the coupling capacitor and
  // each yoke's band; the first field warms the filters, which start from the two fields' mean (the capacitor's charge).
  // Held to 1.5 of full scale, so a line stays within the reach the loop leaves for it.
  function yoke(a){
    const n=a.length,half=n-263,hp=1-exp(-2*PI*20/15734),lh=1-exp(-2*PI*2500/15734),lv=1-exp(-2*PI*300/15734);
    let dc=0;for(let i=0;i<n;i++)dc+=a[i];dc/=n;
    let h=a[0]-dc,v=h;
    for(let i=0;i<n;i++){
      dc+=hp*(a[i]-dc);const x=a[i]-dc;h+=lh*(x-h);v+=lv*(x-v);
      if(i>=half){yokeH[i-half]=h>1.5?1.5:h<-1.5?-1.5:h;yokeV[i-half]=v>1.5?1.5:v<-1.5?-1.5:v}
    }
  }
  // SHARPNESS's peaking of the line just decoded (yl, n samples) into yk. Kept out of scanline, so that function stays
  // small enough for the engines' optimising compilers.
  function peakLine(n){
    const i0=peakD|0,f=peakD-i0,lo=i0+1,end=n-lo,gain=peak,core=peakCore,rail=peakClip;
    for(let j=0;j<lo;j++)yk[j]=yl[j];
    for(let j=end;j<n;j++)yk[j]=yl[j];
    if(f===0)for(let j=lo;j<end;j++){
      const y0=yl[j];let h=y0-.5*(yl[j-i0]+yl[j+i0]);h=h>core?h-core:h<-core?h+core:0;
      const y=y0+gain*h,top=y0>rail?y0:rail,bot=y0<-.3?y0:-.3;yk[j]=y>top?top:y<bot?bot:y;
    }else for(let j=lo;j<end;j++){
      const y0=yl[j],a=yl[j-i0]+f*(yl[j-i0-1]-yl[j-i0]),c=yl[j+i0]+f*(yl[j+i0+1]-yl[j+i0]);
      let h=y0-.5*(a+c);h=h>core?h-core:h<-core?h+core:0;
      const y=y0+gain*h,top=y0>rail?y0:rail,bot=y0<-.3?y0:-.3;yk[j]=y>top?top:y<bot?bot:y;
    }
    return yk;
  }
  function scanline(b,frac,row,gather=false){
    const s0=b+VIEW0-6,n=W+13;   // (one past the last sample read, so SHARPNESS's longest delay still reaches it)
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
    // SHARPNESS: the set's peaking, a transversal filter on the luminance. The line, less the mean of itself a delay early
    // and a delay late, is added back: with the delay at 210 ns (3 samples) the boost peaks at 2.4 MHz, where the
    // chroma trap has taken most of the detail, and every edge gets an overshoot and an undershoot. The smallest steps,
    // mostly noise, are cored (not boosted); noise above the coring is lifted with the detail. The boosted signal clips
    // at the stage's rails. Past 70 the stage is overdriven: the gain rises, the delay lengthens (the outlines stand
    // off the edges, a second ring), the coring goes and the white rail comes down. The rails limit the boost only: a
    // sample already past one (saturated colour, a ghost) is left no further out than it was.
    const L=peak>0?peakLine(n):yl;
    // The luminance delay line lines up with the slower colour path (about three samples).
    if(gather){
      let level=0;
      for(let x=0,o=0;x<W;x++,o+=3){
        const j=6+x,yy=L[j]+frac*(L[j+1]-L[j]),uu=ul[j+3]+frac*(ul[j+4]-ul[j+3]),vv=vl[j+3]+frac*(vl[j+4]-vl[j+3]);
        const r=255*(yy+1.14*vv),g=255*(yy-.395*uu-.581*vv),bl=255*(yy+2.032*uu);
        lineLight[o]=lightOf[r<0?0:r>255?255:r+.5|0];lineLight[o+1]=lightOf[g<0?0:g>255?255:g+.5|0];lineLight[o+2]=lightOf[bl<0?0:bl>255?255:bl+.5|0];
        level+=yy;
      }
      return level/W;
    }
    let o=row*W*4;
    for(let x=0;x<W;x++,o+=4){
      const j=6+x,yy=L[j]+frac*(L[j+1]-L[j]),uu=ul[j+3]+frac*(ul[j+4]-ul[j+3]),vv=vl[j+3]+frac*(vl[j+4]-vl[j+3]);
      screen[o]=255*(yy+1.14*vv);screen[o+1]=255*(yy-.395*uu-.581*vv);screen[o+2]=255*(yy+2.032*uu);screen[o+3]=255;
    }
    return 0;
  }
  // A gathered line's light, at y (in rows), shared between the two rows it falls between.
  function splat(y){
    const r0=floor(y),f=y-r0;
    if(r0>=0&&r0<ROWS&&f<1){const w=1-f,o=r0*W*3;for(let i=0;i<W*3;i++)gathered[o+i]+=w*lineLight[i]}
    if(r0+1>=0&&r0+1<ROWS&&f>0){const o=(r0+1)*W*3;for(let i=0;i<W*3;i++)gathered[o+i]+=f*lineLight[i]}
  }
  function compact(){
    if(hPos<FIELD)return;
    const drop=floor(hPos)-LINE-2*PAD-200;           // keep a line of history for the dropout compensator
    buf.copyWithin(0,drop,len);len-=drop;hPos-=drop;phase=(phase+drop)&3;fieldStart-=drop;
  }
  return {
    width:W,height:ROWS,
    // rgba: the source at 752 x 240. p: controls. t: effect time in seconds. g: roll, tear, track, rf (0..1), gap.
    process(rgba,p,t,g,b){
      const dt=lastT===null?0:min(.1,max(0,t-lastT));lastT=t;
      fsAhead+=dt*23*over((p.framesync||0)/100);trackAhead+=dt*.6*over(g.track?1:p.tracking/100);
      const tape=p.timebase>0||p.tracking>0||p.crease>0||p.tapeNoise>0||p.tapeSpeed>0||p.deviation>0||!!p.shuttle||g.track;
      raster(rgba,tape,p,b,t);
      framestore((p.framesync||0)/100,t);
      if(fresh){
        // Start locked: two fields in, the receiver positioned at the first line of the second.
        len=PAD+200;buf.fill(0,0,len);phase=0;bR1=bR2=bPrev=bQ=0;otherOn=false;
        append(p,t-1/30,{...g,gap:0,rf:1});fieldStart=len;append(p,t,{...g,gap:0});sweepStart=LOCKED/LINES-1;lastSweep=LINES;syncedSweep=true;
        hPos=len-FIELD;freq=-(2+.35*p.hhold);vCount=LINES-5;vI=0;gain=1;psi=0;burstAmp=.2;killer=100;colour=true;bent=0;vFast=vSlow=.35;centre=0;meanSweep=LINES;prevY=NaN;
        fresh=false;
      }else{sweepStart-=(len-fieldStart)/FIELD;fieldStart=len;append(p,t,g)}
      receive(p,t);compact();
      if(len>3*FIELD){const drop=len-2*FIELD;buf.copyWithin(0,drop,len);len-=drop;hPos=max(PAD+120,hPos-drop);phase=(phase+drop)&3;fieldStart-=drop}
      return screen;
    },
    reset(){fresh=true;histN=0;shutPhi=.5},
    get report(){return report},
    get sweep(){return sweep},
  };
}
// The chain on its own thread, so a live performance keeps its frame rate. One field in flight at a time; the
// picture is the latest field back, a frame behind the source. Where a worker cannot start, it runs in line.
const signalKeys=['timebase','wow','jitter','snow','weakSync','ghost','hum','tracking','afc','vhold','hhold',
  'crease','framesync','interference','bend','vbend','tapeNoise','tapeSpeed','deviation','hAudio','vAudio','audio','shuttle','sharpness','bentSignal','rfBeat','killer','drive','freq','resonance','clipLevel','loopGain','loopDelay','swing','colourMix','palette','colourBands','colourSoft','colourStep','colourRate','fader','bMode','aspect'];
function signalThread(){
  let worker=null,chain=null,last=null,lastSweep=null,fresh=false,busy=false,gen=0,running=false,onfree=null,sentAt=0;
  // The last four round trips: the thread counts as slower than a draw only if even the quickest of them is.
  const trips=[0,0,0,0];let tripAt=0;
  const local=()=>{worker=null;busy=false;chain=chain||signalChain()};
  try{
    const source=`const signalField=${signalField};const signalChain=${signalChain};const chain=signalChain();
onmessage=e=>{const m=e.data;if(m.reset)return chain.reset();
  const screen=chain.process(new Uint8ClampedArray(m.rgba),m.p,m.t,m.g,m.b?new Uint8ClampedArray(m.b):null).slice(),sweep=chain.sweep.slice();
  postMessage({gen:m.gen,screen,sweep},[screen.buffer,sweep.buffer])}`;
    worker=new Worker(URL.createObjectURL(new Blob([source],{type:'text/javascript'})));
    worker.onmessage=e=>{busy=false;trips[tripAt++&3]=performance.now()-sentAt;if(e.data.gen===gen){last=e.data.screen;lastSweep=e.data.sweep;fresh=true}onfree?.()};
    worker.onerror=e=>{e.preventDefault?.();local()};
  }catch{local()}
  return {
    width:736,height:240,
    get busy(){return busy},
    // On its own thread, a field comes back a tick after it is sent.
    get threaded(){return !!worker},
    // How long a field takes to come back, in ms: the quickest of the last four (a stall does not count).
    get trip(){return Math.min(trips[0],trips[1],trips[2],trips[3])},
    // Called as each field comes back, so the next can be sent at once rather than at the next draw.
    set onfree(f){onfree=f},
    // rgba: A at 752 x 240; b: B, the same size, or nothing.
    submit(rgba,v,t,g,b){
      const p={};for(const k of signalKeys)p[k]=v[k];
      running=true;
      if(worker){busy=true;sentAt=performance.now();worker.postMessage({gen,rgba:rgba.buffer,p,t,g,b:b?.buffer},b?[rgba.buffer,b.buffer]:[rgba.buffer])}
      else{last=chain.process(rgba,p,t,g,b||null);lastSweep=chain.sweep;fresh=true}
    },
    // The latest field, and whether it is new since the last call.
    // sweep: when the beam crosses each row (the chain's sweep).
    take(){const n=fresh;fresh=false;return {screen:last,sweep:lastSweep,fresh:n}},
    reset(){
      if(!running)return;
      running=false;gen++;last=null;lastSweep=null;fresh=false;
      if(worker)worker.postMessage({reset:true});else chain.reset();
    },
  };
}
if(typeof module==='object')module.exports={signalChain,signalThread};
