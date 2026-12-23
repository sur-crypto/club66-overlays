// Local playback and optional export. Audio is opt-in, never sourced from a camera or mic.
let ac, analyser, bins, sound, songURL, link, capture, savedURL, stopTimer;
let origin=0, envelope=0, audioTap=null;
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
// set's coupling filters), each the mean of the samples in its line; nothing while no track plays.
// (At 88.2 kHz and over the analyser holds less than two fields: the lines before it are 0.)
const yokeLines=new Float32Array(526);let yokeWave=null,yokeBytes=null;
const trackOn=()=>!!(sound&&analyser&&run&&!sound.paused&&ac?.state!=='suspended');
function yokeAudio(){
  if(!trackOn())return null;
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
function animated(v,dt){
  const mode=$('mode').value;
  const bpm=bpmNow();
  if(mode==='off'||model.bypass||!v.wet)envelope=0;
  else if(mode==='pulse')envelope=pulse(beatPosition()*60/bpm,bpm);
  else if(sound&&analyser&&run){
    analyser.getByteFrequencyData(bins);
    const level=mode==='bass'?band(bins,ac.sampleRate,35,155):band(bins,ac.sampleRate,4600,9600);
    envelope=Math.max(level,envelope*Math.exp(-9*dt));
  }else envelope=0;
  $('motionLevel').style.width=(100*envelope)+'%';
  return modulate(v,$('target').value,+$('depth').value,envelope);
}
// TAP acts as it is struck: on the press, not the lift (Space, Enter and a MIDI note on the key). The first tap of a
// run is the first beat of a bar; each tap after it, the whole beat it falls nearest.
function tapAt(at){
  if(follow&&clockAlive)return placeClock(at);
  if(document.activeElement===$('bpm'))$('bpm').blur?.();   // a BPM being typed is applied first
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
  if(['bass','high'].includes($('mode').value)&&!sound)note('Choose 126 LOOP or load an audio file for reactive motion.');
};
$('bpm').onchange=()=>{
  if(follow&&clockAlive){$('bpm').value=Math.round(originBpm);return note('Following MIDI clock: it sets the BPM. Press CLOCK to release it, then type a BPM.')}
  dropGrid();
  tempoSet=clamp(Math.round((+$('bpm').value||126)*100)/100,50,200);$('bpm').value=bpmText(tempoSet);
  rebeat(false);dirty=true;note('BPM '+$('bpm').value+'.');
};
$('target').onchange=$('depth').oninput=()=>{$('depth').style.setProperty('--v',$('depth').value+'%');dirty=true};
function transport(next){
  if(!next){
    stopTake();sound?.pause();return;
  }
  if(!sound)return;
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
function removeSound(){
  stall=null;pcm=null;
  dropGrid();
  if(sound){
    const b=beatPosition();
    sound.pause();link.disconnect();sound.onerror=null;sound.removeAttribute('src');sound.load();
    sound=null;beatBase=b;origin=position();
  }
  // The count goes on at the BPM the field shows.
  rebeat(false);
  if(songURL)URL.revokeObjectURL(songURL);
  songURL=null;envelope=taps.length=0;
  $('trackName').textContent='NO TRACK';$('removeAudio').disabled=true;
  $('mode').value='off';dirty=true;
}
function loadSound(file){
  removeSound();
  try{
    if(!ac){
      ac=new (window.AudioContext||window.webkitAudioContext)();
      analyser=ac.createAnalyser();analyser.fftSize=2048;analyser.smoothingTimeConstant=.32;
      bins=new Uint8Array(analyser.frequencyBinCount);
      analyser.connect(ac.destination);
      // WebKit suspends the audio for a dialog (and an interruption) and leaves it so: the track goes silent, BASS and
      // HATS freeze and a take records nothing. It is resumed as soon as it stops while the set plays.
      ac.onstatechange=resumeAudio;
    }
    const m=new Audio();
    m.loop=true;m.preload='auto';m.onseeking=()=>{if(sound===m)position()};
    link=ac.createMediaElementSource(m);link.connect(analyser);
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
    $('mode').value=file?'bass':'pulse';
    if(!file){tempoSet=126;$('bpm').value='126';rebeat(false)}
    if(run)transport(true);
    note((run?'':'Press Play for sound. ')+'BASS and HATS follow the audio. PULSE follows the BPM. Finding the tempo.');
    findTempo(m,file);
  }catch{removeSound();note('Web Audio unavailable in this browser. Use TAP for silent motion.')}
}
$('demoBeat').onclick=()=>loadSound(null);
$('removeAudio').onclick=()=>{removeSound();note('Audio removed.')};
$('song').onchange=e=>{
  const f=e.target.files[0];e.target.value='';
  if(f)loadSound(f);
};
function recordingUI(on){
  pressed('capture',on);
  $('capture').textContent=on?'STOP REC':'RECORD';
  // Sources are cut during a take as on a mixer; the raster and the track it is recording are not changed.
  for(const id of ['resolution','format','song','demoBeat'])$(id).disabled=on;
  $('removeAudio').disabled=on||!sound;
}
function resumeAudio(){if(ac&&run&&sound&&ac.state!=='running'&&ac.state!=='closed')ac.resume?.().catch(()=>{})}
// A track or clip the browser would not start without a tap (Safari; iPadOS in Low Power Mode) stays in the set and
// the next tap or key starts it, while the set plays on.
const owed=new Set();
function owe(m){owed.add(m)}
function payOwed(e){
  if(!e?.isTrusted||!owed.size)return;
  for(const m of owed){owed.delete(m);if(run&&(m===sound||m===media||m===bus.item))m.play?.().catch(()=>{})}
  resumeAudio();
}
// The screen stays on while the set plays, so a stretch on MIDI or AUTO FX does not lock the iPad (Screen Wake Lock).
let wake=null;
function keepAwake(on){
  const api=window.navigator?.wakeLock;
  if(on&&api&&!wake&&document.visibilityState!=='hidden'){
    wake='asking';
    api.request('screen').then(lock=>{
      if(!run||wake!=='asking'){lock.release?.();if(wake==='asking')wake=null;return}
      wake=lock;lock.onrelease=()=>{if(wake===lock)wake=null};
    }).catch(()=>{if(wake==='asking')wake=null});
  }else if(!on&&wake){if(wake!=='asking')wake.release?.().catch?.(()=>{});wake=null}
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
    if(sound){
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
    note('Recording '+(sound?'the picture and selected audio':'a silent picture')+'. Stop or pause to finish. Limit 60 s.');
  }catch{finish();note('Could not start local recording. Try a different browser.')}
}
$('capture').onclick=startTake;
boot();
