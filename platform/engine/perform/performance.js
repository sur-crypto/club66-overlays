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
function passBeats(){return Math.max(1,Math.round(trackLength()*grid.bpm/60))}
let gridHeld=-Infinity;
function position(){
  if(!sound)return clock;
  if(loopsOf!==sound){loopsOf=sound;loops=0;lastAt=0}
  const t=sound.currentTime,d=trackLength();
  if(d&&t<lastAt-d/2)loops++;
  lastAt=t;return t+loops*d;
}
// The beat grid of the loaded track (tempo.js), when one was found: its BPM to a hundredth and the time of its first
// beat. TAP, a typed BPM and MIDI clock replace it.
let grid=null,tempoJob=0;
const analyse=tempoThread();
// TAP, a typed BPM and MIDI clock drop the grid, and any analysis still running.
function dropGrid(){if(grid&&sound)rebeat(false);grid=null;tempoJob++;gridHeld=-Infinity}
function bpmNow(){return grid?grid.bpm:clamp(Number($('bpm').value)||126,50,200)}
// Where the music is, in beats, counting on from the start of the set: from the track's grid, or from the last TAP or
// clock beat at the BPM then. The track's grid starts again with each pass, a whole number of beats on. A clock beat,
// a new BPM or the grid carry the count on and never take it back, so the bar, the LFOs, TAKE and the motion recorder
// never jump back; TAP puts the beat where it is struck, the nearest whole beat.
// Under a running MIDI clock the count waits at the next beat rather than run ahead of it (beatCap).
let beatBase=0,originBpm=126,gridBase=0,beatCap=Infinity;
function beatPosition(){
  if(grid&&sound){position();return gridHeld=Math.max(gridHeld,gridBase+loops*passBeats()+(sound.currentTime-grid.first)*grid.bpm/60)}
  return Math.min(beatCap,beatBase+(position()-origin)*originBpm/60);
}
// Restart the count's reference here (ahead by lead seconds): on a whole beat when a beat was struck, or on the count
// given (a MIDI clock beat is exactly one more than the last).
function rebeat(whole,lead=0,count){
  const b=beatPosition()+lead*originBpm/60;
  beatBase=count??(whole?Math.round(b):b);origin=position()+lead;originBpm=bpmNow();beatCap=Infinity;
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
    return analyse({data,rate:buffer.sampleRate});
  }).then(r=>{
    if(sound!==m||job!==tempoJob||!r)return;
    // The count goes on from where it was, moved on by less than a beat onto the track's grid.
    const was=beatPosition();position();
    grid={bpm:r.bpm,first:r.first};
    gridBase=Math.ceil(was-loops*passBeats()-(m.currentTime-r.first)*r.bpm/60-1e-6);gridHeld=-Infinity;$('bpm').value=Math.round(r.bpm);barGroup=null;dirty=true;
    note((run?'':'Press Play for sound. ')+'Track tempo '+r.bpm.toFixed(2)+' BPM, beat grid set. TAP or type a BPM to override.');
  }).catch(()=>{});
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
$('tap').onclick=()=>{
  if(follow&&clockAlive)return note('Following MIDI clock: it sets the beat. Press CLOCK to release it, then TAP.');
  dropGrid();
  const value=tempo(taps,performance.now());
  if(value)$('bpm').value=value;
  rebeat(true);$('mode').value='pulse';dirty=true;
  note(value?'Pulse aligned at '+value+' BPM.':'Tap again on the next beat.');
};
$('mode').onchange=()=>{
  envelope=0;dirty=true;
  if(['bass','high'].includes($('mode').value)&&!sound)note('Choose 126 LOOP or load an audio file for reactive motion.');
};
$('bpm').onchange=()=>{
  if(follow&&clockAlive){$('bpm').value=Math.round(originBpm);return note('Following MIDI clock: it sets the BPM. Press CLOCK to release it, then type a BPM.')}
  dropGrid();
  $('bpm').value=clamp(Math.round(+$('bpm').value||126),50,200);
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
    // the picture runs on. Only a refused play (no gesture yet) stops the set, so picture and sound start together.
    if(current.error||e?.name==='NotSupportedError')return;
    if(sound===current&&run){setRun(false);note('Audio unavailable. Try a different file or remove the track.')}
  });
}
// The picture runs on when a track is removed or replaced; only the sound stops (and the new track starts, if playing).
function removeSound(){
  dropGrid();
  if(sound){
    const b=beatPosition();
    sound.pause();link.disconnect();sound.onerror=null;sound.removeAttribute('src');sound.load();
    sound=null;beatBase=b;origin=position();
  }
  // The count goes on at the BPM shown, not a removed track's fractional tempo.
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
    const b=beatPosition();sound=m;beatBase=b;origin=position();
    m.onerror=()=>{if(sound===m){removeSound();note('Audio could not be decoded. Try WAV or MP3.')}};
    m.src=file?(songURL=URL.createObjectURL(file)):assets.beat;
    $('trackName').textContent=file?file.name:'126 / DUB LOOP';
    $('removeAudio').disabled=false;
    $('mode').value=file?'bass':'pulse';
    if(!file){$('bpm').value='126';rebeat(false)}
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
  if(!ready||!canvas.captureStream||!window.MediaRecorder)return note('Recording unavailable here. Use a browser with canvas recording.');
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
    stream=canvas.captureStream(30);
    if(sound){
      audioTap=ac.createMediaStreamDestination();analyser.connect(audioTap);
      stream.addTrack(audioTap.stream.getAudioTracks()[0]);
    }
    // H.264 High with AAC first: what Instagram, TikTok and phones take. Noise and strobes need bits, so about 0.2 bits
    // a pixel a frame (12 Mbit/s at 1080p) rather than the browser's default of about 2.5.
    const type=['video/mp4;codecs="avc1.640028,mp4a.40.2"','video/mp4;codecs=avc1,mp4a.40.2','video/mp4','video/webm;codecs=vp8,opus','video/webm']
      .find(t=>MediaRecorder.isTypeSupported(t));
    const rate={videoBitsPerSecond:Math.min(16e6,Math.round(canvas.width*canvas.height*30*.2)),audioBitsPerSecond:192000};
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
