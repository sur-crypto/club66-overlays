// Scene snapshots contain settings only. Never persist media or momentary offsets.
const knobs = ['drive','chroma','bend','syncAmt','decay','noiseAmt','wet'];
const macroKeys=['amount','freq','drive','feedback','timebase','speed','wet'];
// SYNTH (synth.frag, synth.js): the picture source made from nothing, its generators' knobs and how far the sound
// reaches them. OSC: FREQ (0.5 to 90 cycles a picture height), ANGLE (-90 to 90 degrees), WAVE (sine to square),
// SPREAD (its colours apart), CROSS (with its perpendicular), MOTION (cycles a beat: 0 still, 50 one a bar, 100 two a
// beat). NOISE: SCALE (1 to 32 cells a height), WARP, NOISE (over the picture). SHAPE: SIDES (2, a circle; 3 to 8), SIZE,
// KEY, FM. BASS zooms the picture, MIDS bend it (WARP) and HATS lay the noise on it; PUSH is how far each hit pushes the
// motion ahead (x1 to x2.5). Kept across looks; the defaults are the first patch's.
const synthRanges={synthFreq:[0,100,40],synthAngle:[-100,100,0],synthWave:[0,100,75],synthSpread:[0,100,45],synthCross:[0,100,0],
  synthRate:[0,100,50],synthScale:[0,100,40],synthWarp:[0,100,0],synthNoise:[0,100,0],synthSides:[2,8,2],synthSize:[0,100,0],
  synthKey:[0,100,0],synthFm:[0,100,0],synthBass:[0,100,40],synthMids:[0,100,30],synthHats:[0,100,25],synthPush:[0,100,60]};
// Sliders MIDI can learn as a CC: SIMPLE's, and the set's bending and hold controls (across each one's own range).
const ccKeys=[...macroKeys,'bend','vbend','vhold','hhold','tapeNoise','tapeSpeed','deviation','halation','converge','purity','magnet','hAudio','vAudio','shuttle','eht','sharpness','mask','bentSignal','rfBeat','killer','fbGain','lag','iris',...Object.keys(synthRanges)];
const dspRanges={amount:[0,100,0],freq:[0,100,42],feedback:[0,100,0],speed:[0,100,50],
  resonance:[0,100,65],clipLevel:[0,100,58],zoom:[-100,100,40],spin:[-100,100,0],
  tint:[-100,100,0],flow:[0,100,0],fbGain:[0,100,0]};
const tubeRanges={bands:[0,100,39],waves:[0,100,100],react:[0,100,68],
  loopGain:[0,100,38],loopDelay:[0,100,32],glass:[0,100,64]};
// Tape timebase error, applied to the composite signal (signal.js). TIMEBASE sets how much and is off unless a look
// brings it (looks.py); WOW is the slow drift and sway, JITTER the uneven slips of lines and the head switch.
// TAPE NOISE, TAPE SPEED and DEVIATION play the picture through the tape's FM path (signal.js, raster).
const timebaseRanges={timebase:[0,100,0],wow:[0,100,50],jitter:[0,100,50],tapeNoise:[0,100,0],tapeSpeed:[0,100,0],deviation:[0,100,0]};
// Faults on the signal, and the television's own settings: how fast its flywheel follows (AFC) and how far its
// oscillators run from the signal when they lose it (V HOLD sets roll speed, H HOLD the slant of a tear). V HOLD
// below 0 runs the vertical oscillator fast, so the picture rolls the other way. V BEND bends the vertical deflection.
const signalRanges={snow:[0,100,0],weakSync:[0,100,0],ghost:[0,100,0],hum:[0,100,0],tracking:[0,100,0],rfBeat:[0,100,0],
  afc:[0,100,30],vhold:[-100,100,30],hhold:[0,100,30],sharpness:[0,100,0],bentSignal:[0,100,0],killer:[0,3,0],vbend:[0,100,0],hAudio:[0,100,0],vAudio:[0,100,0],shuttle:[-100,100,0]};
// A camera filming the set (camera.frag). CAMERA switches it on; the rest is how it films: SHUTTER (exposure),
// FPS, READOUT (rolling-shutter readout as a share of the frame period; 0 is a global shutter), FRAMING (how much
// of the frame the screen fills), TILT (tenths of a degree), FOCUS and HANDHELD. Kept across looks.
const cameraRanges={camera:[0,1,0],shutter:[0,100,20],fps:[24,60,30],readout:[0,100,95],framing:[0,100,20],
  tilt:[-100,100,12],focus:[0,100,85],handheld:[0,100,35],lag:[0,100,0],iris:[0,100,0],interlace:[0,1,0]};
// PAINT (analog.frag): a keyer switches between the picture and a loop of the set filmed by a camera on the monitor.
// KEY CLIP is the comparator's level on the input's luma, KEY GAIN how hard it switches, KEY INVERT keys the dark
// parts instead. TRAIL is how long the loop keeps what it holds (100 holds it); the loop's camera zooms, spins and
// drifts on its own. Kept across looks.
const paintRanges={paint:[0,1,0],keyClip:[0,100,55],keyGain:[0,100,60],keyInvert:[0,1,0],trail:[0,100,60],
  paintZoom:[-100,100,0],paintSpin:[-100,100,0],paintDrift:[0,100,0]};
// COLOUR (signal.js): a colorizer ahead of the encoder. BANDS comparators at even steps of luma each add their colour
// from the PALETTE; COLOUR SOFT is how far each comparator's edge spreads; STEP turns the palette on the beat (0
// off, then once a bar, 1/2, 1/4, 1/8, 1/16). Kept across looks.
const colourRanges={colourMix:[0,100,0],palette:[0,3,0],colourBands:[2,8,4],colourSoft:[0,100,15],colourRate:[0,5,0]};
// SCAN (scan.js): the set's picture drives a vector display. LINES sweeps; HEIGHT is how far brightness deflects them
// (below 0, down); PERSIST the phosphor's time constant, 0.02 s to 2 s; BEAM its brightness; PHOSPHOR 0 the picture's
// own colour, 1 P31 green, 2 P4 white, 3 P7 (a blue flash over a long yellow-green afterglow). Kept across looks.
const scanRanges={scan:[0,1,0],scanLines:[16,160,64],scanHeight:[-100,100,40],scanPersist:[0,100,35],scanBeam:[0,100,60],scanPhosphor:[0,3,0]};
// The tube's face (app.js faceOf, glass.frag, camera.frag): HALATION, the faceplate's internal reflection; CONVERGE,
// the guns landing apart; PURITY, the beams landing on their neighbours' stripes; MAGNET, a magnet at the glass. Off
// until turned up; kept across looks, as the set is the same set.
const faceRanges={halation:[0,100,0],converge:[0,100,0],purity:[0,100,0],magnet:[0,100,0],eht:[0,100,0],mask:[0,3,0]};
const carried=[...Object.keys(synthRanges),...Object.keys(faceRanges),...Object.keys(cameraRanges),...Object.keys(paintRanges),...Object.keys(colourRanges),...Object.keys(scanRanges)];
const ranges = {...dspRanges,...tubeRanges,...faceRanges,...timebaseRanges,...signalRanges,...cameraRanges,...paintRanges,...colourRanges,...scanRanges,...synthRanges,hue:[-180,180,0], sat:[0,200,100], bri:[-50,50,0], con:[0,200,100],
                density:[0,100,85], curvature:[0,100,40], segments:[2,16,6]};
const clamp = (x,a,b) => Math.max(a,Math.min(b,x));
function controller(presets,patches={}) {
  let xy=[0,0], scene, bypass=false;
  const memory=new Map();
  const named=k=>typeof k==='string'&&/^P:[^\x00-\x1f]{1,32}$/.test(k)&&k.slice(2).trim().length>0;
  const names=()=>[...memory.keys()].filter(named);
  function release(){ xy=[0,0]; }
  function select(name){
    if(!Object.hasOwn(presets,name)) throw Error('Unknown look');
    const filming=scene&&Object.fromEntries(carried.map(k=>[k,scene[k]]));
    scene={name,shape:name==='PRISM'?2:0};
    for(const [i,k] of knobs.entries()) scene[k]=presets[name][i];
    for(const [k,v] of Object.entries(ranges)) scene[k]=v[2];
    Object.assign(scene,patches[name],filming);
    release();
  }
  function adjust(key,x){
    if(!Number.isFinite(x)) throw Error('Control must be a number');
    const limits=knobs.includes(key)?[0,100]:key==='shape'?[0,2]:ranges[key];
    if(!Array.isArray(limits)) throw Error('Unknown control');
    scene[key]=clamp(Math.round(x),limits[0],limits[1]);
  }
  select('MONITOR');
  return {
    select,release,adjust,
    get xy(){return [...xy]},
    get bypass(){return bypass},
    toggle(){release();bypass=!bypass},
    move(x,y){
      if(!Number.isFinite(x)||!Number.isFinite(y)) return release();
      xy=[clamp(x,0,1),clamp(y,0,1)];
    },
    serialize(){return JSON.stringify({version:25,slots:Object.fromEntries(memory)})},
    restore(json){
      const bank=JSON.parse(json);
      if(![1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25].includes(bank?.version)||!bank.slots||typeof bank.slots!=='object'||Array.isArray(bank.slots))throw Error('Invalid bank');
      const valid=new Map();
      for(const [slot,s] of Object.entries(bank.slots)){
        if((!['A','B'].includes(slot)&&!named(slot))||typeof s?.name!=='string'||!Object.hasOwn(presets,s.name))throw Error('Unknown scene');
        const clean={name:s.name};
        for(const k of [...knobs,'shape',...Object.keys(ranges)]){
          const [lo,hi]=ranges[k]||(k==='shape'?[0,2]:[0,100]);
          if(bank.version<3&&Object.hasOwn(tubeRanges,k)){clean[k]=tubeRanges[k][2];continue}
          // Looks saved before TIMEBASE stay exactly as they were: none of it.
          if(bank.version<4&&Object.hasOwn(timebaseRanges,k)){clean[k]=k==='timebase'?0:timebaseRanges[k][2];continue}
          if(bank.version<5&&Object.hasOwn(signalRanges,k)){clean[k]=signalRanges[k][2];continue}
          if(bank.version<6&&Object.hasOwn(cameraRanges,k)){clean[k]=cameraRanges[k][2];continue}
          if(bank.version<7&&(Object.hasOwn(paintRanges,k)||Object.hasOwn(colourRanges,k))){clean[k]=ranges[k][2];continue}
          if(bank.version<8&&Object.hasOwn(scanRanges,k)){clean[k]=ranges[k][2];continue}
          if(bank.version<9&&k==='interlace'){clean[k]=0;continue}
          // Versions 7 to 9 kept COLOUR's bands under BENT TV's key, so BENT TV's own BANDS was lost: it gets its default.
          if(bank.version<10&&k==='scanPhosphor'){clean[k]=0;continue}
          if(bank.version<11&&(k==='vbend'||k==='tapeNoise'||Object.hasOwn(faceRanges,k))){clean[k]=0;continue}
          if(bank.version<12&&(k==='tapeSpeed'||k==='deviation')){clean[k]=0;continue}
          if(bank.version<13&&(k==='purity'||k==='magnet')){clean[k]=0;continue}
          if(bank.version<14&&(k==='hAudio'||k==='vAudio')){clean[k]=0;continue}
          if(bank.version<15&&k==='shuttle'){clean[k]=0;continue}
          if(bank.version<16&&k==='eht'){clean[k]=0;continue}
          if(bank.version<17&&k==='sharpness'){clean[k]=0;continue}
          if(bank.version<18&&k==='mask'){clean[k]=0;continue}
          if(bank.version<19&&k==='bentSignal'){clean[k]=0;continue}
          if(bank.version<20&&k==='rfBeat'){clean[k]=0;continue}
          if(bank.version<21&&k==='lag'){clean[k]=0;continue}
          if(bank.version<22&&k==='iris'){clean[k]=0;continue}
          if(bank.version<23&&k==='killer'){clean[k]=0;continue}
          if(bank.version<24&&k==='fbGain'){clean[k]=0;continue}
          if(bank.version<25&&Object.hasOwn(synthRanges,k)){clean[k]=synthRanges[k][2];continue}
          if(bank.version>=7&&bank.version<10&&k==='bands'){clean[k]=tubeRanges.bands[2];continue}
          if(bank.version>=7&&bank.version<10&&k==='colourBands'){clean[k]=Number.isInteger(s.bands)&&s.bands>=2&&s.bands<=8?s.bands:4;continue}
          if(bank.version===1&&Object.hasOwn(dspRanges,k)){clean[k]=dspRanges[k][2];continue}
          if(!Number.isInteger(s[k])||s[k]<lo||s[k]>hi)throw Error('Invalid parameter');
          clean[k]=s[k];
        }
        valid.set(slot,clean);
      }
      if([...valid.keys()].filter(named).length>32)throw Error('Too many presets');
      if(!valid.size)throw Error('Empty bank');
      memory.clear();
      for(const [k,v] of valid)memory.set(k,v);
      return [...memory.keys()];
    },
    names,
    forget(slot){if(named(slot))memory.delete(slot)},
    store(slot){
      if(!['A','B'].includes(slot)&&(!named(slot)||(!memory.has(slot)&&names().length>=32)))throw Error('Invalid slot');
      memory.set(slot,{...scene});
    },
    // A scene or preset as stored now (ON THE BEAT keeps it from the press to the line), and recalled from it.
    stored(slot){return memory.has(slot)?{...memory.get(slot)}:null},
    recall(slot,kept){const v=kept||memory.get(slot);if(v){release();scene={...v}}},
    current(){
      const v={...scene};
      v.bend+=(100-v.bend)*xy[0]; v.chroma+=(100-v.chroma)*xy[1];
      return v;
    }
  }
}
function pulse(seconds,bpm){
  const phase=seconds*bpm/60;
  return Math.exp(-5*(phase-Math.floor(phase)));
}
// MOD and BASS, MIDS and HATS: a knob pushed toward its top as the level rises (SYNTH's generators as well).
const modTargets=['bend','chroma','drive','syncAmt','feedback','amount','freq','synthFreq','synthAngle','synthWave','synthSpread',
  'synthCross','synthRate','synthScale','synthWarp','synthNoise','synthSides','synthSize','synthKey','synthFm'];
function modulate(v,key,depth,level){
  if(!modTargets.includes(key)||!Number.isFinite(depth*level))return v;
  const top=ranges[key]?.[1]??100;
  return {...v,[key]:v[key]+(top-v[key])*clamp(depth/100,0,1)*clamp(level,0,1)};
}
function band(values,rate,low,high){
  const first=Math.max(1,Math.ceil(low*2*values.length/rate));
  const end=Math.min(values.length,Math.ceil(high*2*values.length/rate));
  let sum=0;
  for(let i=first;i<end;i++)sum+=values[i]**2;
  return clamp((Math.sqrt(sum/Math.max(1,end-first))/255-.2)*1.8,0,1);
}
// TAP: the beat interval is a straight line through the taps of the run (up to 32), so the BPM firms up, to a
// hundredth, as the taps go on. A tap well off the run's interval (under 0.6 or over 1.6 of it), or the first after
// a pause, begins a new run.
function tempo(taps,now){
  const n=taps.length,gap=now-taps.at(-1),interval=n>=2?(taps.at(-1)-taps[0])/(n-1):0;
  if(interval?gap<.6*interval||gap>1.6*interval:!(gap>=240&&gap<=1250))taps.length=0;
  taps.push(now);
  if(taps.length>32)taps.shift();
  const m=taps.length;
  if(m<2)return null;
  let sk=0,st=0,skk=0,skt=0;
  for(let k=0;k<m;k++){const t=taps[k]-taps[0];sk+=k;st+=t;skk+=k*k;skt+=k*t}
  return clamp(Math.round(6e6*(m*skk-sk*sk)/(m*skt-sk*st))/100,50,200);
}
// MIDI clock: 24 pulses a quarter note. The tempo is the mean pulse interval over the last two beats (less while
// the first beats arrive). START puts the next pulse on beat 1; a song position pointer (in sixteenths) moves the
// count; a gap of half a second starts the estimate again. Each pulse reports whether it begins a beat.
// STOP holds the song position (the pulses still give the tempo) until CONTINUE, or START from the top.
// It also gives a steady reading, over the last eight beats, for the BPM shown.
function midiClock(){
  const times=[],long=[];let count=-1,last=-Infinity,stopped=false;
  return {
    start(){count=-1;stopped=false},
    stop(){stopped=true},
    resume(){stopped=false},
    get stopped(){return stopped},
    locate(sixteenths){count=6*sixteenths-1},
    // TAP: the pulse nearest the tap begins a bar, as START would, the clock running on at its tempo.
    place(at){
      if(times.length<7||stopped)return false;
      const interval=(times.at(-1)-times[0])/(times.length-1);
      count=Math.max(-1,Math.round((times.at(-1)-at)/interval));return true;
    },
    pulse(now){
      if(now-last>500)times.length=long.length=0;
      last=now;times.push(now);if(times.length>49)times.shift();long.push(now);if(long.length>193)long.shift();
      const span=now-times[0],bpm=times.length>=7&&span>0?60000*(times.length-1)/(24*span):null;
      const steady=bpm&&long.length>49?60000*(long.length-1)/(24*(now-long[0])):bpm;
      if(stopped)return {beat:false,index:Math.floor(Math.max(count,0)/24),bpm,steady};
      count++;
      return {beat:count%24===0,index:Math.floor(count/24),bpm,steady};
    },
  };
}
if(typeof module==='object') module.exports={controller,knobs,ranges,synthRanges,modTargets,modulate,pulse,band,tempo,midiClock};
