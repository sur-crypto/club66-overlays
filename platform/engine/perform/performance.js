// Sound and optional export. Sound is opt-in: a track played here, or (chosen at SOURCE) a live input or the station's
// master bus, which are analysed only and never played out.
let ac, analyser, wide, bins, sound, songURL, link, capture, savedURL, stopTimer, source='track', trackFile=null, kept=null;
let origin=0, envelope=0, audioTap=null, phaseDebt=0;
const taps=[], bankKey='club66.analog.scenes.1';
function persist(slot){
  try{
    localStorage.setItem(bankKey,model.serialize());
    note(slot+' saved in this browser. Export a copy for other devices.');
  }catch{note(slot+' saved for this session. Export to keep a copy.')}
}
function loadBank(text){
  const slots=model.restore(text);library();
  for(const s of ['A','B'])$('recall'+s).disabled=!slots.includes(s);
}
try{
  const previous=localStorage.getItem(bankKey);
  if(previous)loadBank(previous);
}catch{/* Private storage can be unavailable. The export controls still work. */}
$('exportBank').onclick=()=>{
  if(!model.names().length&&$('recallA').disabled&&$('recallB').disabled)return note('Store a scene first.');
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([model.serialize()],{type:'application/json'}));
  a.download='CLUB66-scenes.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);note('Downloading CLUB66-scenes.json.');
};
$('importBank').onchange=async e=>{
  const file=e.target.files[0];e.target.value='';
  if(!file)return;
  if(file.size>65536)return note('That file is too large for a scene bank.');
  try{
    const text=await file.text();
    if(!ask('Replace all named presets and scenes A and B with this bank?'))return;
    loadBank(text);persist('Bank');
  }catch{note('Invalid scene bank. Existing scenes were kept.')}
};
// Seconds on the track, counting its loops (a looping track keeps counting up), or the effect clock with no track.
// A loop is seen as the time going back: each frame, and when the track seeks back to its start (so loops are counted
// while the page is not drawing).
let loopsOf=null,loops=0,lastAt=0;
// A stream the browser does not know the length of uses the length its audio decoded to (findTempo).
let decoded={of:null,length:0};
function trackLength(){const d=sound?.duration;return Number.isFinite(d)&&d>0?d:decoded.of===sound?decoded.length:0}
// The beats a pass of a looping track moves the count on: its length in beats to the nearest whole beat, so each pass
// lands on the track's own beat and bar. A track a little longer than that (end padding, a tempo read a hair fast)
// would take the count back at the loop point; the count holds there instead (gridHeld), for that fraction of a beat.
function passBeats(){
  const beats=trackLength()*grid.bpm/60;
  if(beats<3.5)return Math.max(1,Math.round(beats));
  const bars=Math.round(beats/4);return 4*(beats>4*bars+.5?bars+1:bars);
}
let gridHeld=-Infinity;
function position(){
  if(!sound)return clock;
  if(loopsOf!==sound){loopsOf=sound;loops=0;lastAt=0}
  const t=sound.currentTime,d=trackLength();
  if(d&&t<lastAt-d/2)loops++;
  lastAt=t;return t+loops*d+lagNow();
}
function lagNow(){return lag.of===sound?lag.s:0}
// A media element's clock can run behind the sound it sends through Web Audio: WebKit's currentTime reaches a kick
// about 100 ms after the graph has rendered it (Chrome's, within 3 ms). Once the track plays, the latest 8192 samples
// the graph rendered are matched against the decoded track near currentTime, a few times; the median of the matches
// that agree is how far behind it runs, and the count reads the track that much later on. A frame shown, like the sound
// heard, comes a little after the graph renders, so neither latency is added.
let lag={of:null,s:0},pcm=null,lagJob=null;
function measureLag(m){
  if(!ac||!pcm||pcm.of!==m||lag.of===m||lagJob===m)return;
  const an=ac.createAnalyser();
  if(!an.getFloatTimeDomainData){pcm=null;return}
  an.fftSize=8192;link.connect(an);
  const x=new Float32Array(8192),sr=ac.sampleRate,R=pcm.rate,data=pcm.data,found=[];let tries=0;
  const L=Math.floor(8192*R/sr),y=new Float32Array(L);
  lagJob=m;
  const done=s=>{lagJob=null;try{link.disconnect(an)}catch{}if(s!=null&&sound===m){position();lag={of:m,s};dirty=true}if(pcm?.of===m)pcm=null};
  const again=()=>setTimeout(look,230);
  const look=()=>{
    if(sound!==m)return done(null);
    if(!run||m.paused)return again();
    if(++tries>24)return done(null);
    const at=m.currentTime;an.getFloatTimeDomainData(x);
    for(let j=0;j<L;j++){const u=j*sr/R,i=Math.floor(u),f=u-i;y[j]=i+1<8192?x[i]+f*(x[i+1]-x[i]):x[8191]}
    let e=0;for(let j=0;j<L;j++)e+=y[j]*y[j];
    if(e/L<1e-5)return again();   // silence matches anything
    // The rendered window ends at currentTime + lag: lags from -30 to +250 ms, by 4 samples, then each sample near the best.
    const score=k=>{const s0=Math.round((at)*R)+k-L;if(s0<0||s0+L>data.length)return -1;let c=0,d=0;for(let j=0;j<L;j++){c+=y[j]*data[s0+j];d+=data[s0+j]*data[s0+j]}return d>0?c/Math.sqrt(d*e):-1};
    let best=-1,bk=0;for(let k=Math.round(-.03*R);k<=Math.round(.25*R);k+=4){const s=score(k);if(s>best){best=s;bk=k}}
    for(let k=bk-4;k<=bk+4;k++){const s=score(k);if(s>best){best=s;bk=k}}
    if(best>=.8)found.push(bk/R);
    if(found.length>=3){
      const sorted=[...found].sort((a,b)=>a-b),mid=sorted[sorted.length>>1];
      if(sorted.filter(v=>Math.abs(v-mid)<.003).length>=3)return done(clamp(mid,0,.25));
    }
    again();
  };
  again();
}
// The beat grid of the loaded track (tempo.js), when one was found: its BPM to a hundredth and the time of its first
// beat. TAP, a typed BPM and MIDI clock replace it.
let grid=null,tempoJob=0;
const analyse=tempoThread();
// TAP, a typed BPM and MIDI clock drop the grid, and any analysis still running.
function dropGrid(){if(grid&&sound)rebeat(false);grid=null;tempoJob++;gridHeld=-Infinity}
// The tempo the count runs at: the clock's as measured, the track's grid, or the one TAP or a typed BPM set (to a
// hundredth). The field shows it to a tenth; a value put in the field otherwise is taken as it stands.
let tempoSet=126,clockBpm=null;
const bpmText=v=>String(Math.round(v*10)/10);
function bpmNow(){
  if(clockBpm)return clockBpm;
  if(grid)return grid.bpm;
  const f=Number($('bpm').value);
  return f&&Math.abs(f-tempoSet)<.051?tempoSet:clamp(f||126,50,200);
}
// Where the music is, in beats, counting on from the start of the set: from the track's grid, or from the last TAP or
// clock beat at the BPM then. The track's grid starts again with each pass, a whole number of beats on. A new BPM
// carries the count on. Locking onto a bar (a grid landing, the first TAP, a clock's START or song position) moves the
// count to the nearest bar line, at most two beats either way, the least it can move; TAP puts the beat where it is
// struck, the nearest whole beat. AUTO FX turns each bar line once, so a count put back over one does not turn again.
// Under a running MIDI clock the count waits at the next beat rather than run ahead of it (beatCap).
let beatBase=0,originBpm=126,gridBase=0,beatCap=Infinity;
// A track stopped by the system, opening or buffering: the count runs on from the effect clock at the track's tempo
// until it plays again, and goes back on the track's time once that has moved (WebKit says playing a few frames
// before it moves; from is where it stood).
let stall=null;
function resync(){
  const v=stall.count+(clock-stall.at)*bpmNow()/60;stall=null;
  // Back on the track's own beat, by whole bars with a grid so the bar stays the track's: the nearest, the least move.
  if(grid){position();const raw=beatPosition();gridBase+=4*Math.round((v-raw)/4);gridHeld=-Infinity}
  else{beatBase=v;origin=position();originBpm=bpmNow();beatCap=Infinity}
  dirty=true;
}
function beatPosition(){
  if(stall&&!(stall.from!=null&&sound&&sound.currentTime!==stall.from))return stall.count+(clock-stall.at)*bpmNow()/60;
  if(stall)resync();
  if(grid&&sound){position();return gridHeld=Math.max(gridHeld,gridBase+loops*passBeats()+(sound.currentTime+lagNow()-grid.first)*grid.bpm/60)}
  return Math.min(beatCap,beatBase+(position()-origin)*originBpm/60);
}
// Restart the count's reference here (ahead by lead seconds): on a whole beat when a beat was struck, or on the count
// given (a MIDI clock beat is exactly one more than the last).
function rebeat(whole,lead=0,count){
  const b=beatPosition()+lead*originBpm/60;
  beatBase=count??(whole?Math.round(b):b);origin=position()+lead;originBpm=bpmNow();beatCap=Infinity;
  // A beat placed (TAP, a BPM, the clock, a new tempo) lets go of what the live tempo had left to draw in.
  phaseDebt=0;
  // A stopped track's count runs on from here.
  if(stall)stall={...stall,count:beatBase,at:clock+lead};
}
function findTempo(m,file){
  const job=++tempoJob;
  const Offline=window.OfflineAudioContext||window.webkitOfflineAudioContext;
  if(!Offline)return;
  Promise.resolve().then(()=>file?file.arrayBuffer():Uint8Array.from(atob(assets.beat.split(',')[1]),c=>c.charCodeAt(0)).buffer)
  .then(b=>new Offline(1,1,22050).decodeAudioData(b)).then(buffer=>{
    if(sound===m)decoded={of:m,length:buffer.duration};
    const n=Math.min(buffer.length,Math.round(126*buffer.sampleRate)),data=new Float32Array(n);
    for(let c=0;c<buffer.numberOfChannels;c++){const ch=buffer.getChannelData(c);for(let i=0;i<n;i++)data[i]+=ch[i]/buffer.numberOfChannels}
    // A copy (the analysis takes the samples to its thread) for measureLag, until it is done.
    if(sound===m&&lag.of!==m){pcm={of:m,data:data.slice(),rate:buffer.sampleRate};if(run&&!m.paused)measureLag(m)}
    return analyse({data,rate:buffer.sampleRate});
  }).then(r=>{
    if(sound!==m||job!==tempoJob||!r)return;
    if(r.confidence>=7)steadyTrack=m;
    // No steady beat (noise, a pad, speech; measured: loops 11.6 to 17.7, steady passages of real sets 7.6 and up, room
    // noise 2.2 to 5.1): no grid, and the BPM stays as it was.
    if(!(r.confidence>=7))return note('No steady beat found in the track: the BPM stays at '+bpmText(bpmNow())+'. TAP or type a BPM to set one.');
    // The count goes from where it was onto the track's grid and its bars (its first beat is bar 1): to the nearest of
    // the track's beats that is the same beat of the bar, at most two beats either way.
    const was=beatPosition();position();
    grid={bpm:r.bpm,first:r.first};
    gridBase=4*Math.round((was-loops*passBeats()-(m.currentTime+lagNow()-r.first)*r.bpm/60)/4);gridHeld=-Infinity;
    tempoSet=r.bpm;$('bpm').value=bpmText(r.bpm);barGroup=null;dirty=true;
    note((run?owed.has(m)?'Tap any control to start the track. ':'':'Press Play for sound. ')+'Track tempo '+r.bpm.toFixed(2)+' BPM, beat grid set. TAP or type a BPM to override.');
  }).catch(()=>{});
}
// H AUDIO and V AUDIO: the track's waveform for the yoke, a value a line for the last two fields (the first warms the
// set's coupling filters), each the mean of the samples in its line; nothing while no sound plays.
// (At 88.2 kHz and over the analyser holds less than two fields: the lines before it are 0.)
const yokeLines=new Float32Array(526);let yokeWave=null,yokeBytes=null;
// Sound reaching the analyser: the track playing, the live input open, or the master bus delivering.
const soundOn=()=>!!(analyser&&run&&ac?.state!=='suspended'&&(source==='track'?sound&&!sound.paused:source==='live'?liveNode:busFlowing()));
function yokeAudio(){
  if(!soundOn())return null;
  const n=analyser.fftSize;
  if(!yokeWave||yokeWave.length!==n)yokeWave=new Float32Array(n);
  if(analyser.getFloatTimeDomainData)analyser.getFloatTimeDomainData(yokeWave);
  else if(analyser.getByteTimeDomainData){
    if(!yokeBytes||yokeBytes.length!==n)yokeBytes=new Uint8Array(n);
    analyser.getByteTimeDomainData(yokeBytes);for(let i=0;i<n;i++)yokeWave[i]=(yokeBytes[i]-128)/128;
  }else return null;
  const per=ac.sampleRate/(59.94*262.5);
  for(let l=0;l<526;l++){
    const a=n-(526-l)*per;let s=0,c=0;
    for(let i=Math.max(0,Math.ceil(a));i<a+per&&i<n;i++){s+=yokeWave[i];c++}
    yokeLines[l]=c?s/c:0;
  }
  return yokeLines;
}
// What BASS, MIDS and HATS hear (listen.js), once a frame, from whatever sound is chosen; nothing while none plays.
// PRO's AUDIO settings are the engine's; SIMPLE leaves them as they open (HYBRID, the reference's release and curve).
const ears=listener(),quiet={bass:0,mids:0,hats:0,gate:0};let spectrum=null,heard=quiet;
const listening=()=>soundOn();
// A steady beat holds the gate open against everything but silence (listen.js). A track holds it once its tempo reads
// 7 or more (findTempo), for as long as it is the track. A live sound (LIVE INPUT, MASTER BUS) holds it for 20 s after
// the follower last took a reading (two windows of 7 or more agreeing). Steady passages of real sets read 7.6 and up;
// noise has read at most 5.9. Under 7, or before a reading lands, the crest gate works alone, as it opens a live sound
// early.
const HOLD=20000;let steadyTrack=null,steadyAt=-Infinity;
const gateHeld=()=>source==='track'?!!sound&&steadyTrack===sound:performance.now()-steadyAt<HOLD;
function audioSettings(){
  const n=(id,d)=>{const v=+$(id).value;return Number.isFinite(v)&&$(id).value!==''?v:d};
  return {sens:n('audioSens',100)/100,attack:n('audioAttack',0)/1000,release:n('audioRelease',167)/1000,sharp:n('audioSharp',175)/100,
    response:{bass:$('bassResponse').value,mids:$('midsResponse').value,hats:$('hatsResponse').value},hold:gateHeld()};
}
// PRO's AUDIO moved off how it opens: SIMPLE shows none of it, so going to SIMPLE says so (app.js, stillOn).
const audioMoved=()=>{const a=audioSettings();return a.sens!==1||a.attack!==0||a.release!==.167||a.sharp!==1.75||Object.values(a.response).some(r=>(r||'hybrid')!=='hybrid')};
function hear(dt){
  if(!listening()||!analyser.getFloatFrequencyData){if(heard!==quiet){ears.reset();heard=quiet}return heard}
  if(!spectrum||spectrum.length!==analyser.frequencyBinCount)spectrum=new Float32Array(analyser.frequencyBinCount);
  analyser.getFloatFrequencyData(spectrum);
  return heard=ears.step(spectrum,ac.sampleRate,dt,audioSettings());
}
function animated(v,dt){
  followBeat(dt);
  const mode=$('mode').value,bpm=bpmNow(),h=hear(dt);
  if(mode==='off'||model.bypass||!v.wet)envelope=0;
  else if(mode==='pulse')envelope=pulse(beatPosition()*60/bpm,bpm);
  else envelope=h[mode==='high'?'hats':mode]||0;
  $('motionLevel').style.width=(100*envelope)+'%';
  return audioMod(v);
}
// MOD, then PRO's three bands, each on its own knob, together with MOD: none until a knob is chosen.
function audioMod(v){
  let out=modulate(v,$('target').value,+$('depth').value,envelope);
  if(!model.bypass&&v.wet)for(const k of ['bass','mids','hats']){const key=$(k+'Target').value;if(key!=='none')out=modulate(out,key,+$(k+'Depth').value,heard[k])}
  return out;
}
for(const id of ['bassDepth','midsDepth','hatsDepth','audioSens','audioAttack','audioRelease','audioSharp']){
  const show=()=>{const e=$(id);$(id+'Out').textContent=id==='audioSharp'?(+e.value/100).toFixed(2):e.value;e.style.setProperty('--v',100*(e.value-e.min)/(e.max-e.min)+'%')};
  $(id).oninput=()=>{show();dirty=true};show();
}
// ×2 and ÷2 (PRO): a tempo read at half or double time (174 reads as 87). The count carries on from where it is.
// A track's grid keeps its first beat, and the count goes to the nearest bar line of the new grid, as a grid landing does.
function scaleTempo(f){
  if(follow&&clockAlive)return note('Following MIDI clock: it sets the BPM. Press CLOCK to release it first.');
  const next=bpmNow()*f;
  if(next<50||next>200)return note('BPM '+bpmText(next)+' is out of range: 50 to 200.');
  // Following a live sound, the follower's readings are scaled from now on; otherwise it is an override (PRO).
  if(source!=='track'&&byEar)liveScale*=f;else overrideEar();
  if(grid&&sound){
    // A track stopped or opening counts from the effect clock: anchored here first, so the new tempo counts from now.
    if(stall)stall={...stall,count:beatPosition(),at:clock};
    const was=beatPosition();grid={...grid,bpm:next};gridHeld=-Infinity;
    gridBase+=4*Math.round((was-beatPosition())/4);gridHeld=-Infinity;tempoSet=next;barGroup=null;
  }else{if(sound)tempoJob++;tempoSet=Math.round(next*100)/100;$('bpm').value=bpmText(tempoSet);rebeat(false)}
  $('bpm').value=bpmText(next);dirty=true;note('BPM '+bpmText(next)+'.');
}
$('bpmHalf').onclick=()=>scaleTempo(.5);
$('bpmDouble').onclick=()=>scaleTempo(2);
// TAP acts as it is struck: on the press, not the lift (Space, Enter and a MIDI note on the key). The first tap of a
// run is the first beat of a bar; each tap after it, the whole beat it falls nearest.
function tapAt(at){
  if(follow&&clockAlive)return placeClock(at);
  if(document.activeElement===$('bpm'))$('bpm').blur?.();   // a BPM being typed is applied first
  overrideEar();
  dropGrid();
  const value=tempo(taps,at);
  if(value){tempoSet=value;$('bpm').value=bpmText(value)}
  // Placed at the press: with a track the count is read on the track's clock, now; without one, at the last frame.
  const lead=sound?clamp((at-performance.now())/1000,-.1,0):run&&stamp?clamp((at-stamp)/1000,0,.1):0;
  const b=beatPosition()+lead*originBpm/60;
  rebeat(true,lead,taps.length===1?4*Math.round(b/4):undefined);
  $('mode').value='pulse';barGroup=null;dirty=true;
  note(value?'Pulse aligned at '+value+' BPM.':'Tap again on the next beat.');
}
$('tap').onpointerdown=e=>{if(e.button===0)tapAt(performance.now())};
$('tap').onclick=e=>{if(!(e?.isTrusted&&e.detail>0))tapAt(performance.now())};
$('mode').onchange=()=>{
  envelope=0;dirty=true;
  if(['bass','mids','high'].includes($('mode').value)&&!sound&&source==='track')note('Choose 126 LOOP or load an audio file for reactive motion.');
};
$('bpm').onchange=()=>{
  if(follow&&clockAlive){$('bpm').value=Math.round(originBpm);return note('Following MIDI clock: it sets the BPM. Press CLOCK to release it, then type a BPM.')}
  dropGrid();overrideEar();
  tempoSet=clamp(Math.round((+$('bpm').value||126)*100)/100,50,200);$('bpm').value=bpmText(tempoSet);
  rebeat(false);dirty=true;note('BPM '+$('bpm').value+'.');
};
$('target').onchange=$('depth').oninput=()=>{$('depth').style.setProperty('--v',$('depth').value+'%');dirty=true};
function transport(next){
  if(!next){
    stopTake();sound?.pause();return;
  }
  if(!sound){if(ac&&source!=='track')ac.resume?.().catch(()=>{});return}
  const current=sound;
  Promise.all([ac.resume(),current.play()]).catch(e=>{
    // A file that cannot be decoded is dealt with by its error event (WebKit refuses play before it fires one), and
    // the picture runs on. A play refused for want of a tap keeps the set playing: the next tap starts the track.
    if(current.error||e?.name==='NotSupportedError'||e?.name==='AbortError'||sound!==current||!run)return;
    // Until then the beat runs on from the effect clock (stall), as for a track the system stopped.
    if(e?.name==='NotAllowedError'){
      owe(current);if(!stall)stall={count:beatPosition(),at:clock};
      return note('The browser wants a tap to start the track: tap any control.');
    }
    setRun(false);note('Audio unavailable. Try a different file or remove the track.');
  });
}
// The picture runs on when a track is removed or replaced; only the sound stops (and the new track starts, if playing).
function removeSound(keepMode){
  // The count as it stands (a track opening or stopped by the system counts from the effect clock) goes on from there.
  const b=sound?beatPosition():0;
  stall=null;pcm=null;trackFile=null;
  grid=null;tempoJob++;gridHeld=-Infinity;
  if(sound){
    sound.pause();link.disconnect();sound.onerror=null;sound.removeAttribute('src');sound.load();
    sound=null;beatBase=b;origin=position();
  }
  // The count goes on at the BPM the field shows.
  rebeat(false);
  if(songURL)URL.revokeObjectURL(songURL);
  songURL=null;envelope=taps.length=0;
  $('trackName').textContent='NO TRACK';$('removeAudio').disabled=true;
  if(!keepMode)$('mode').value='off';
  dirty=true;beatButtons();
}
// A track loaded, or 126 LOOP pressed, makes the source TRACK. keepMode: TRACK chosen again, MOD left as it is.
function loadSound(file,keepMode){
  const switched=leaveSource('track');kept=null;
  removeSound(keepMode);
  try{
    if(!ensureAudio())throw new Error('no Web Audio');
    const m=new Audio();
    m.loop=true;m.preload='auto';m.onseeking=()=>{if(sound===m)position()};
    link=ac.createMediaElementSource(m);link.connect(analyser);link.connect(ac.destination);trackFile=file;
    // Loaded while the set plays, the count runs on from the effect clock until the track moves (stall), not held at
    // its first frame while it opens.
    const b=beatPosition();sound=m;beatBase=b;origin=position();if(run)stall={count:b,at:clock};
    m.onerror=()=>{if(sound===m){removeSound();note('Audio could not be decoded. Try WAV or MP3.')}};
    // Stopped by the system (a call, Siri, another app taking the audio) while the set plays: the beat runs on at the
    // track's tempo, and the next tap starts the track again, back on its own beat (stall).
    m.onpause=()=>{
      if(sound!==m||!run||(stall&&stall.from==null))return;
      if(stall)delete stall.from;else stall={count:beatPosition(),at:clock};
      owe(m);dirty=true;
      note('The track was stopped by the system. The beat runs on: tap any control to restart the track.');
    };
    m.onwaiting=()=>{if(sound===m&&run){if(stall)delete stall.from;else stall={count:beatPosition(),at:clock}}};
    m.onplaying=()=>{if(sound!==m)return;if(stall)stall.from=m.currentTime;measureLag(m)};
    m.src=file?(songURL=URL.createObjectURL(file)):assets.beat;
    $('trackName').textContent=file?file.name:'126 / DUB LOOP';
    $('removeAudio').disabled=false;
    if(!keepMode)$('mode').value=file?'bass':'pulse';
    if(!file){tempoSet=126;$('bpm').value='126';rebeat(false)}
    if(run)transport(true);
    beatButtons();
    note((switched?'Source: TRACK. ':'')+(run?'':'Press Play for sound. ')+'BASS, MIDS and HATS follow the audio. PULSE follows the BPM. Finding the tempo.');
    findTempo(m,file);
  }catch{removeSound();note('Web Audio unavailable in this browser. Use TAP for silent motion.')}
}
$('demoBeat').onclick=()=>loadSound(null);
$('removeAudio').onclick=()=>{removeSound();kept=null;note('Audio removed.')};
// SOURCE: what the picture listens to. TRACK: the 126 LOOP or a file, played here. LIVE INPUT: an input of this device
// (a DJ mixer's record out, a line in, a microphone), opened when chosen and closed when another is. MASTER BUS: the
// station's speaker feed, as the bus helper on this Mac (bus.py) receives it. LIVE INPUT and MASTER BUS are analysed
// only: neither is ever connected to the speakers, so nothing howls or plays twice. All three feed the one analyser, so
// MOD, the AUDIO bands, H AUDIO, V AUDIO, the tempo, ON THE BEAT, AUTO FX and the LFOs work alike on each. A set setting:
// a view, a look or a scene never changes it, and changing it never stops the picture, the look or the count.
function ensureAudio(){
  if(ac)return true;
  try{
    ac=new (window.AudioContext||window.webkitAudioContext)();
    // 2048 points (43 ms at 48 kHz), unsmoothed: listen.js reads each frame's rise. Against 4096 (85 ms, the window
    // extract_frame_envelope uses), measured: the kick stands further clear on every sound and peaks 20 ms sooner.
    // The analysers have no output (the browsers run them all the same): a track reaches the speakers on its own path.
    // The wide one (8192, 171 ms) gives the live tempo its samples, so a frame drawn late leaves no gap.
    analyser=ac.createAnalyser();analyser.fftSize=2048;analyser.smoothingTimeConstant=0;
    wide=ac.createAnalyser();wide.fftSize=8192;analyser.connect(wide);
    // WebKit suspends the audio for a dialog (and an interruption) and leaves it so: the track goes silent, BASS and
    // HATS freeze and a take records nothing. It is resumed as soon as it stops while the set plays.
    ac.onstatechange=resumeAudio;
    return true;
  }catch{ac=null;return false}
}
const runsOn=()=>' The beat runs on at '+bpmText(bpmNow())+' BPM.';
// Leaving TRACK keeps the track in mind (not its place) and takes it back when TRACK is chosen again.
function leaveSource(next){
  const was=source;if(was===next)return false;
  if(was==='track'){kept=sound?{file:trackFile}:null;if(sound)removeSound(true)}
  if(was==='live')dropLive();
  if(was==='bus')stopBus();
  source=next;$('source').value=next;
  ears.reset();follower.reset();heardGen++;steadyAt=-Infinity;steadyTrack=null;heardPos=-1;phaseDebt=0;byEar=true;heardLock=false;heardPhased=false;liveScale=1;
  $('trackName').textContent=next==='track'?'NO TRACK':next==='live'?'LIVE INPUT':'MASTER BUS';
  return true;
}
$('source').onchange=()=>{
  const next=$('source').value;
  if(!leaveSource(next))return;
  if(next==='track'){
    if(kept){const k=kept;kept=null;loadSound(k.file,true)}
    else note('Source: TRACK. Choose 126 LOOP or load an audio file.');
  }else{
    // SIMPLE: choosing the source is all it takes. PRO leaves MOD and the AUDIO bands as they are set.
    if(!proView()&&['off','pulse'].includes($('mode').value))$('mode').value='bass';
    if(next==='live')openLive();else openBus();
  }
  beatButtons();dirty=true;
};
let live=null,liveNode=null,liveJob=0,liveLost=false,lostId='',inputId='';
async function openLive(again){
  const job=++liveJob,want=again&&lostId||inputId;
  if(!window.isSecureContext||!window.navigator?.mediaDevices?.getUserMedia){
    $('trackName').textContent='NO INPUT';
    return note('LIVE INPUT needs a secure page (https, or the file opened on this device): on a plain http link the browser offers no input.'+runsOn());
  }
  if(!ensureAudio())return note('Web Audio unavailable in this browser.'+runsOn());
  if(run)ac.resume?.().catch(()=>{});
  let stream;
  try{
    // The signal as it is: no echo cancelling, noise suppression or level riding, which would hollow out a mix.
    stream=await window.navigator?.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false,...(want?{deviceId:{exact:want}}:{})}});
  }catch(e){
    if(job!==liveJob||source!=='live')return;
    // Refused: not asked again until LIVE INPUT is chosen again. Missing or busy: tried again when the inputs change.
    const n=e?.name,missing=n==='NotFoundError'||n==='OverconstrainedError',refused=n==='NotAllowedError'||n==='SecurityError';
    liveLost=!refused;$('trackName').textContent='NO INPUT';
    if(again&&missing)return;
    return note((refused?'LIVE INPUT refused: allow audio input for this page in the browser, then choose LIVE INPUT again.':
      missing?'No audio input found. LIVE INPUT picks one up when it is plugged in.':'LIVE INPUT could not '+(again?'reopen':'open')+' ('+(n||'error')+'). It tries again when an input is plugged in or out.')+runsOn());
  }
  if(job!==liveJob||source!=='live'){stream.getTracks().forEach(t=>t.stop());return}
  live=stream;liveNode=ac.createMediaStreamSource(stream);liveNode.connect(analyser);liveLost=false;lostId='';
  const track=stream.getAudioTracks()[0],name=track?.label||'the default input',id=track?.getSettings?.().deviceId||'';
  if(track){
    track.onended=()=>{if(live!==stream)return;dropLive();liveLost=true;lostId=id;$('trackName').textContent='NO INPUT';note('LIVE INPUT lost: unplugged, or taken by another app. It comes back when the input does.'+runsOn())};
    track.onmute=()=>{if(live===stream)note('LIVE INPUT muted by the system.'+runsOn())};
    track.onunmute=()=>{if(live===stream)note('LIVE INPUT back: '+name+'.')};
  }
  $('trackName').textContent=name.toUpperCase().slice(0,28);
  note((again?'LIVE INPUT back: ':'LIVE INPUT: ')+name+'. Analysed only, never played out. The tempo comes from the sound in about 12 s.');
  listInputs();
}
function dropLive(){liveJob++;live?.getTracks().forEach(t=>t.stop());liveNode?.disconnect();live=liveNode=null;heardPos=-1}
// PRO's INPUT menu: the inputs the browser names once one has been allowed. SIMPLE takes the system default.
async function listInputs(){
  try{
    const all=(await window.navigator?.mediaDevices.enumerateDevices()).filter(d=>d.kind==='audioinput'&&d.deviceId&&d.deviceId!=='default');
    $('inputDevice').replaceChildren(option('','DEFAULT INPUT'),...all.map(d=>option(d.deviceId,(d.label||'INPUT').toUpperCase().slice(0,40))));
    $('inputDevice').value=all.some(d=>d.deviceId===inputId)?inputId:'';
  }catch{}
}
$('inputDevice').onchange=()=>{inputId=$('inputDevice').value;if(source==='live'){dropLive();openLive()}};
// An input unplugged comes back when it is plugged in again (allowed already, so the browser does not ask again).
// It is the input that was lost (by the id the browser gave it), not the next default, such as a built-in microphone.
window.navigator?.mediaDevices?.addEventListener?.('devicechange',async()=>{
  if(source==='live'&&liveLost&&!live){
    if(lostId&&!(await window.navigator.mediaDevices.enumerateDevices().catch(()=>[])).some(d=>d.deviceId===lostId))return;
    if(source==='live'&&liveLost&&!live)openLive(true);
  }
  if(live)listInputs();
});
// MASTER BUS: 16-bit mono PCM at 48 kHz from the page's own origin, where the bus helper serves this page. Played into
// the analyser only, about a quarter second behind what the helper has, to ride out the network. Retried quietly while
// the feed is missing or dropped; the status line says what is wrong, once.
let busJob=0,busNodes=[],busAt=0,busLast=-Infinity,busCarry=null,busState='',busAbort=null;
const busFlowing=()=>performance.now()-busLast<1000;
const busText={connecting:'connecting to the feed.','no-feed':'no feed: the station is not sending, or cannot be reached.','bad-passphrase':'the feed refused the passphrase.',rejected:'the feed refused the connection.',dropped:'the feed dropped.',stalled:'the feed stopped arriving.',busy:'the helper already serves four pages: close one.','no-config':'the helper has no feed settings.'};
function openBus(){
  if(!/^https?:$/.test(window.location?.protocol||''))return busSay();
  if(!ensureAudio())return note('Web Audio unavailable in this browser.'+runsOn());
  if(run)ac.resume?.().catch(()=>{});
  busLoop(++busJob);
}
function busSay(){$('trackName').textContent='NO BUS';note('MASTER BUS needs the console opened from the bus helper on this Mac (bus.py prints the address).'+runsOn())}
function stopBus(){busJob++;busAbort?.abort();busAbort=null;for(const s of busNodes.splice(0)){try{s.stop()}catch{}s.disconnect()}busCarry=null;busState='';busLast=-Infinity;heardPos=-1}
async function busLoop(job){
  let wait=1;
  while(job===busJob){
    let said='';
    try{
      busAbort=window.AbortController?new window.AbortController():null;
      const r=await fetch('bus',{cache:'no-store',signal:busAbort?.signal});
      if(job!==busJob){r.body?.cancel?.().catch?.(()=>{});return}
      if(r.status===404)return busSay();
      if(!r.ok||!r.body){said=busText[(await r.json().catch(()=>({}))).state]||busText['no-feed'];throw 0}
      const reader=r.body.getReader();busAt=0;
      for(;;){
        // Nothing for 3 s on an open connection (a half-open network link) is a feed stopped, not a quiet one.
        let timer;const next=await Promise.race([reader.read(),new Promise(r=>{timer=setTimeout(()=>r({stalled:true}),3000)})]);clearTimeout(timer);
        if(job!==busJob){reader.cancel().catch(()=>{});return}
        if(next.stalled){reader.cancel().catch(()=>{});said=busText.stalled;break}
        if(next.done){said=busText.dropped;break}
        busFeed(next.value);wait=1;
        if(busState!=='on'){busState='on';$('trackName').textContent='MASTER BUS';note('MASTER BUS on: the station\'s speaker feed, analysed only, never played out.')}
      }
    }catch{said=said||'the bus helper is not answering.'}
    if(job!==busJob)return;
    if(busState!==said){busState=said;$('trackName').textContent='NO BUS';note('MASTER BUS: '+said+' Retrying.'+runsOn())}
    // It asks the helper on this Mac (or this network), not the station: at most 2 s apart, so a feed or a helper back
    // is followed within about 2 s (with 8 s, measured against the SRT stand-in, it took 8).
    await new Promise(r=>setTimeout(r,wait*1000));wait=Math.min(2,wait*2);
  }
}
function busFeed(bytes){
  // While the audio is suspended (an interruption, a dialog) the feed is let go, not piled up to play all at once.
  if(ac.state!=='running'){busCarry=null;busAt=0;return}
  let b=bytes;
  if(busCarry){b=new Uint8Array(busCarry.length+bytes.length);b.set(busCarry);b.set(bytes,busCarry.length);busCarry=null}
  const n=b.length>>1;if(b.length&1)busCarry=b.slice(-1);
  if(!n)return;
  const view=new DataView(b.buffer,b.byteOffset,2*n),buf=ac.createBuffer(1,n,48000),ch=buf.getChannelData(0);
  for(let i=0;i<n;i++)ch[i]=view.getInt16(2*i,true)/32768;
  // A quarter second ahead; behind, or over a second ahead (the station's clock running faster), it starts again.
  const now=ac.currentTime;if(busAt<now+.05||busAt>now+1)busAt=now+.25;
  const s=ac.createBufferSource();s.buffer=buf;s.connect(analyser);s.start(busAt);busAt+=n/48000;busLast=performance.now();
  busNodes.push(s);s.onended=()=>{s.disconnect();const i=busNodes.indexOf(s);if(i>=0)busNodes.splice(i,1)};
}
// The tempo and beat of a live sound (LIVE INPUT, MASTER BUS): the follower's readings (listen.js) set the BPM, and the
// count is drawn onto the heard beat a little at a time, at most 12% faster or slower, never jumped. In PRO, TAP, a typed
// BPM (or ×2, ÷2) takes over until AUTO BPM hands it back; in SIMPLE they set the beat and the follower carries on from
// it. MIDI clock, while followed, leads. Under the floor the tempo holds.
const follower=tempoFollower();let byEar=true,liveScale=1,heardWave=null,heardPos=-1,heardBusy=false,heardLock=false,heardPhased=false,heardGen=0;
function followBeat(dt){
  if(source==='track'||!soundOn()){heardPos=-1;phaseDebt=0;return}
  const n=wide.fftSize,rate=ac.sampleRate,pos=Math.round(ac.currentTime*rate),t=performance.now();
  if(!heardWave||heardWave.length!==n)heardWave=new Float32Array(n);
  wide.getFloatTimeDomainData?.(heardWave);
  // Listening again after a pause or a change: the window starts afresh, so none spans the gap.
  if(heardPos<0){follower.reset();heardGen++;steadyAt=-Infinity}
  const fresh=heardPos<0?n:pos-heardPos;heardPos=pos;
  if(fresh>0)follower.push(heardWave.subarray(n-Math.min(n,fresh)),rate,t,Math.max(0,fresh-n));
  const w=!heardBusy&&follower.take(t);
  // A reading that comes back after the source changed, or the window started afresh, is dropped.
  if(w){heardBusy=true;const gen=heardGen;analyse({data:w.data,rate:w.rate}).then(r=>{heardBusy=false;if(gen===heardGen)tempoHeard(r,w)},()=>{heardBusy=false})}
  if(phaseDebt&&dt>0){const most=.12*dt*bpmNow()/60,s=clamp(phaseDebt,-most,most);beatBase+=s;phaseDebt-=s}
}
function tempoHeard(r,w){
  const got=follower.read(r,bpmNow()/liveScale,w);
  // A reading the follower takes (two windows of 7 or more agreeing within 0.5%) holds the gate, whoever has the tempo.
  // One window alone does not: those spanning silence into steady noise read 6.6 to 31.6, each at another tempo.
  if(got&&source!=='track')steadyAt=performance.now();
  if(!got||source==='track'||!byEar||clockBpm||follow&&clockAlive)return;
  const bpm=got.bpm*liveScale;
  if(bpm<50||bpm>200)return;
  if(Math.abs(bpm-bpmNow())>.02){tempoSet=Math.round(bpm*100)/100;$('bpm').value=bpmText(tempoSet);rebeat(false)}
  // The window's last beat (two readings agreeing on it), and where the count stood then: drawn to the nearest whole beat.
  // Once the count is on the sound's beat, a move of more than a quarter beat (the off-beat, say) waits for a third
  // reading to agree: two in a row once put a dub loop's count on its off-beat for 5 s in Chrome.
  if(got.beat!=null){const count=beatBase+(clock+(got.beat-stamp)/1000-origin)*originBpm/60,d=Math.round(count)-count;
    if(!heardPhased||Math.abs(d)<=.25||got.run>=3){phaseDebt=d;heardPhased=true}}
  dirty=true;
  if(!heardLock){heardLock=true;note('Tempo from the sound: '+bpmText(bpm)+' BPM.'+(proView()?' TAP or a typed BPM takes over; AUTO BPM hands it back.':''))}
}
function overrideEar(){if(source!=='track'&&byEar&&proView()){byEar=false;phaseDebt=0;beatButtons()}}
// AUTO BPM (PRO; in SIMPLE too while PRO has taken the tempo over): lit while the tempo comes from the sound. Pressed
// with a track, it finds the track's tempo again; with a live source, it hands the tempo back to the sound, or holds it.
function beatButtons(){
  const pro=proView(),heard=source!=='track';
  $('byEar').hidden=!(pro&&(heard||sound)||heard&&!byEar);
  pressed('byEar',heard?byEar:!!grid);
}
$('byEar').onclick=()=>{
  if(source==='track'){
    if(!sound)return note('Choose 126 LOOP or load an audio file first.');
    if(grid)return note('The tempo is the track\'s: '+bpmText(grid.bpm)+' BPM.');
    findTempo(sound,trackFile);return note('Finding the track\'s tempo.');
  }
  byEar=!byEar;phaseDebt=0;follower.reset();heardGen++;steadyAt=-Infinity;heardLock=false;heardPhased=false;beatButtons();
  note(byEar?'The tempo comes from the sound again, in about 12 s.':'Tempo held at '+bpmText(bpmNow())+' BPM.');
};

$('song').onchange=e=>{
  const f=e.target.files[0];e.target.value='';
  if(f)loadSound(f);
};
function recordingUI(on){
  pressed('capture',on);
  $('capture').textContent=on?'STOP REC':'RECORD';
  // Sources are cut during a take as on a mixer; the raster and the track it is recording are not changed.
  for(const id of ['resolution','format','song','demoBeat','source'])$(id).disabled=on;
  $('removeAudio').disabled=on||!sound;
}
function resumeAudio(){if(ac&&run&&(sound||source!=='track')&&ac.state!=='running'&&ac.state!=='closed')ac.resume?.().catch(()=>{})}
// A track or clip the browser would not start without a tap (Safari; iPadOS in Low Power Mode) stays in the set and
// the next tap or key starts it, while the set plays on.
const owed=new Set();
function owe(m){owed.add(m)}
function payOwed(e){
  // A live source chosen from a menu (not a tap, to some browsers) listens from the next tap.
  if(e?.isTrusted&&source!=='track'&&ac?.state==='suspended')resumeAudio();
  if(!e?.isTrusted||!owed.size)return;
  for(const m of owed){owed.delete(m);if(run&&(m===sound||m===media||m===bus.item))m.play?.().catch(()=>{})}
  resumeAudio();
}
// The screen stays on while the set plays, so a stretch on MIDI or AUTO FX does not lock the iPad (Screen Wake Lock).
// The window on screen asks: the console, or OUTPUT's while it carries the set behind a hidden console (a browser lets
// go of a hidden page's lock; let go while OUTPUT is open, it is asked for again from whichever is on screen).
let wake=null;
function keepAwake(on){
  if(on&&!wake){
    const host=document.visibilityState!=='hidden'?window:outputShown()?output.win:null,api=host?.navigator?.wakeLock;
    if(!api)return;
    wake='asking';
    api.request('screen').then(lock=>{
      if(!run||wake!=='asking'){lock.release?.();if(wake==='asking')wake=null;return}
      wake=lock;lock.onrelease=()=>{if(wake===lock){wake=null;if(run&&output.win)keepAwake(true)}};
    }).catch(()=>{if(wake==='asking')wake=null});
  }else if(!on&&wake){if(wake!=='asking')try{wake.release?.().catch?.(()=>{})}catch{}wake=null}
}
// A dialog, then the audio resumed: confirm() for SAVE over a name, DELETE and IMPORT.
function ask(text){const ok=confirm(text);resumeAudio();return ok}
// A recorder that has stopped delivering (WebKit, after its audio was suspended) never says it has stopped: after
// 2.5 s the take is finished with what it has, so RECORD and the menus come back.
function stopTake(){
  const rec=capture;if(!rec)return;
  try{if(rec.state!=='inactive')rec.stop()}catch{}
  setTimeout(()=>{if(capture===rec){const done=rec.onstop;rec.onstop=null;done?.()}},2500);
}
function startTake(){
  if(capture)return stopTake();
  if(!ready||!takeCanvas.captureStream||!window.MediaRecorder)return note('Recording unavailable here. Use a browser with canvas recording.');
  if(!run)return note('Press PLAY first, then RECORD. Takes stop after 60 seconds.');
  let stream,rec,failed=false;
  const parts=[];
  function finish(){
    clearTimeout(stopTimer);
    if(audioTap){analyser.disconnect(audioTap);audioTap=null}
    stream?.getTracks().forEach(track=>track.stop());
    capture=null;recordingUI(false);
  }
  try{
    // The take's own canvas, at RENDER (app.js): filled each frame while recording, and once now.
    gpu.take();stream=takeCanvas.captureStream(30);
    // The sound the picture hears goes in the take: the track, or a live input or the master bus (said so).
    var heardBy=sound?'track':source==='live'&&liveNode||source==='bus'&&busFlowing()?source:'';
    if(heardBy){
      audioTap=ac.createMediaStreamDestination();analyser.connect(audioTap);
      stream.addTrack(audioTap.stream.getAudioTracks()[0]);
    }
    // H.264 High with AAC first: what Instagram, TikTok and phones take. Noise and strobes need bits, so about 0.2 bits
    // a pixel a frame (12 Mbit/s at 1080p) rather than the browser's default of about 2.5.
    const type=['video/mp4;codecs="avc1.640028,mp4a.40.2"','video/mp4;codecs=avc1,mp4a.40.2','video/mp4','video/webm;codecs=vp8,opus','video/webm']
      .find(t=>MediaRecorder.isTypeSupported(t));
    const rate={videoBitsPerSecond:Math.min(16e6,Math.round(takeCanvas.width*takeCanvas.height*30*.2)),audioBitsPerSecond:192000};
    rec=new MediaRecorder(stream,type?{mimeType:type,...rate}:rate);
    rec.ondataavailable=e=>{if(e.data.size)parts.push(e.data)};
    rec.onerror=()=>{failed=true;note('Recording failed. Try a lower resolution.')};
    rec.onstop=()=>{
      finish();
      if(failed||!parts.length)return note('Recording did not produce a usable file.');
      const mime=parts[0].type||rec.mimeType||'video/webm';
      const ext=mime.includes('mp4')?'mp4':'webm';
      if(savedURL)URL.revokeObjectURL(savedURL);
      savedURL=URL.createObjectURL(new Blob(parts,{type:mime}));
      const a=$('download');a.href=savedURL;a.download='CLUB66-take-'+formatTag()+'.'+ext;
      a.textContent='SAVE '+ext.toUpperCase();a.hidden=false;
      note('Save your take now. A new completed take replaces this link.');
    };
    rec.start(1000);capture=rec;recordingUI(true);
    stopTimer=setTimeout(stopTake,60000);
    note('Recording '+({track:'the picture and selected audio',live:'the picture with the live input\'s sound',bus:'the picture with the master bus sound'}[heardBy]||'a silent picture')+'. Stop or pause to finish. Limit 60 s.');
  }catch{finish();note('Could not start local recording. Try a different browser.')}
}
$('capture').onclick=startTake;
boot();
