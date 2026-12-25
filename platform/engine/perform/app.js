const $=id=>document.getElementById(id);
const model=controller(assets.presets,assets.patches), canvas=$('screen');
// Local clips (a build option) ride outside this script, in inert elements: inside it, they added about 50 MB to WebKit's
// page process (macOS footprint), outside it about 30 MB (measured; why, not established). Each is read once as it starts into
// the data URL the built-in clips play from (from a Blob URL, WebKit took 0.7 to 2.2 s to cut one in, against 0.2 to
// 0.3 s), and its element is let go. One whose element is gone (a copy of the page saved as it ran) is left out.
for(const [id,src] of Object.entries(assets.clips)){
  if(src[0]!=='#')continue;
  const box=$(src.slice(1));
  if(!box){delete assets.clips[id];continue}
  assets.clips[id]='data:video/mp4;base64,'+box.textContent;box.remove();
}
// The status line. Where it shows over the controls (a phone, a short window) it fades a few seconds after it changes.
let noteTimer=0;
function firstLook(what){return (model.bypass?'BYPASS is on: press BYPASS first. '+what[0].toUpperCase()+what.slice(1):'Choose a look first: '+what)+'.'}
let noted=0;
const note=s=>{noted++;const n=$('note');n.textContent=s;n.classList?.remove('quiet');clearTimeout(noteTimer);noteTimer=setTimeout(()=>n.classList?.add('quiet'),6000)};
const labels={keyClip:'Key clip',keyGain:'Key gain',trail:'Trail',paintZoom:'Loop zoom',paintSpin:'Loop spin',paintDrift:'Loop drift',
  colourMix:'Colour mix',colourSoft:'Colour soft',scanHeight:'Height',scanPersist:'Persist',scanBeam:'Beam',shutter:'Shutter',fps:'FPS',readout:'Readout',framing:'Framing',tilt:'Tilt',focus:'Focus',handheld:'Handheld',snow:'Snow',weakSync:'Weak sync',ghost:'Ghost',hum:'Hum',tracking:'Tracking',afc:'AFC',vhold:'V hold',vbend:'V bend',tapeSpeed:'Tape speed',deviation:'Deviation',purity:'Purity',eht:'EHT',magnet:'Magnet',hAudio:'H audio',vAudio:'V audio',shuttle:'Shuttle',sharpness:'Sharpness',mask:'Mask type',bentSignal:'Bent signal',rfBeat:'RF beat',killer:'Killer',fbGain:'FB gain',bentHit:'Bent hit',rfHit:'RF hit',lag:'Lag',iris:'Auto iris',halation:'Halation',converge:'Converge',tapeNoise:'Tape noise',hhold:'H hold',timebase:'Timebase',wow:'Wow',jitter:'Jitter',loopGain:'Loop gain',loopDelay:'Delay',syncAmt:'Sync',noiseAmt:'Noise',wet:'Mix',clipLevel:'Clip',freq:'Freq',spin:'Rotation',tint:'Hue step',sat:'Color',bri:'Light',con:'Contrast',density:'Mask',curvature:'Curve',segments:'Sides'};
Object.assign(labels,{synthFreq:'Synth freq',synthAngle:'Synth angle',synthWave:'Synth wave',synthSpread:'Synth spread',
  synthCross:'Synth cross',synthRate:'Synth motion',synthScale:'Synth scale',synthWarp:'Synth warp',synthNoise:'Synth noise',
  synthSides:'Synth sides',synthSize:'Synth size',synthKey:'Synth key',synthFm:'Synth FM',synthBass:'Bass zoom',
  synthMids:'Mids warp',synthHats:'Hats noise',synthPush:'Hit push'});
const looks=Object.keys(assets.presets), shapes=['flat','mirror','kaleido'];
const controls=[...knobs,...Object.keys(ranges)];
// Switches and steps set from the bank of buttons and menus (SIMPLE), not sliders.
const switches=['camera','paint','keyInvert','palette','colourBands','colourRate','scan','scanLines','scanPhosphor','interlace'];
// LFO A and B and the motion recorder (mod.js): performer state, kept across looks, not stored in scenes.
const lfos={A:{on:false,target:'bend',shape:'sine',rate:3,depth:40},B:{on:false,target:'hue',shape:'triangle',rate:1,depth:40}};
// BENT HIT and RF HIT (beside BENT SIGNAL and RF BEAT) are recorded as lanes of their own, so a hit is played back
// where it fell and the slider keeps its own lane.
const hitKeys={bentHit:'bentSignal',rfHit:'rfBeat'};
const motion=motionRecorder([...controls.filter(k=>!switches.includes(k)),...Object.keys(hitKeys)]);
// Any change made to a knob, by slider, button or menu, hands its recorded lane back.
// AUTO FX and the opening state set MIX themselves (set), which leaves a recorded MIX lane playing.
const set=model.adjust.bind(model);
model.adjust=(k,value)=>{motion.release(k);return set(k,value)};
// Sliders moved in PRO (stillOn, beside view): a look, scene or preset sets them all again.
let knobsMoved=false;
// OUTPUT's window, while it is open (below, after the draw loop). size: its picture's buffer, in device pixels.
const output={win:null,canvas:null,ctx:null,size:null,seen:-Infinity,shift:0,idle:0};
// FACE (PRO, beside MASK): off, the set's face is drawn at rest whatever its sliders (or a motion lane on them) say, and
// what the mask keeps of a magnet is not drawn; the sliders keep their values, and the mask its field, until DEGAUSS or
// RESET. RESET in SIMPLE turns it off; FACE, or any face slider moved (by hand or MIDI), turns it on. The set's, like
// POWER: looks, presets and RECALL leave it as it is, and it is not stored.
let faceOff=false;
const faceAtRest=Object.fromEntries(Object.entries(faceRanges).map(([k,r])=>[k,r[2]]));
const faceMoved=()=>Object.keys(faceRanges).filter(k=>model.current()[k]!==faceRanges[k][2]||motion.state==='playing'&&motion.lanes.includes(k)).map(k=>(labels[k]||k).toUpperCase());
for(const k of ['select','recall']){const own=model[k].bind(model);model[k]=(...a)=>{knobsMoved=false;return own(...a)}}
let motionShown='',lanesShown='';
// The recorded lanes let go of their knobs (a scene or preset recalled sets them all); a loop being recorded is dropped,
// as the recall would be recorded into it.
function handBack(){if(motion.state==='recording')motion.clear();for(const k of motion.lanes)motion.release(k);showMotion()}
function showMotion(){
  const lanes=motion.lanes.map(k=>(labels[k]||k).toUpperCase()).join(', ');
  if(motion.state===motionShown&&lanes===lanesShown)return;
  const was=motionShown;motionShown=motion.state;lanesShown=lanes;pressed('motionRec',motionShown==='recording'||motionShown==='playing');
  $('motionRec').textContent={idle:'REC MOTION',recording:'RECORDING',playing:'MOTION ON',kept:'PLAY MOTION'}[motionShown];
  if(motionShown==='playing')note('Motion loops on the beat: '+lanes+'. Move a knob to take it back.');
  else if(motionShown==='idle'&&was==='recording')note('Nothing moved, so nothing was recorded.');
  else if(motionShown==='idle'&&was==='playing')note('Motion off. Every knob is yours again.');
}
// The knobs as moved by the motion lanes and the LFOs, now or `ahead` beats on (read only: nothing is recorded).
function moved(v,ahead=0){
  const beat=beatPosition()+ahead,padLive=model.xy.some(Boolean)||pointer!==null;
  const live={...v,...liveHits()};
  let out=ahead?motion.peek(beat,live,padLive):motion.step(beat,live,padLive);
  for(const k in hitKeys)if(live[k]>out[k])out={...out,[k]:live[k]};   // a hit held now wins over its lane
  if(!ahead)showMotion();
  for(const l of Object.values(lfos))out=applyLFO(out,l,beat);
  // A hit held (live or from its lane) puts its slider at the top; let go, the slider is where it was.
  for(const [k,to] of Object.entries(hitKeys))if(out[k]>0)out={...out,[to]:ranges[to][1]};
  return out;
}
// Source B and the vision mixer (signal.js). Performer state, kept across looks, not stored in scenes.
const bus={on:false,item:null,choice:'none',fileItem:null,fileURL:'',pending:null,mode:0,fader:0,take:null};
const bRaster=document.createElement('canvas');bRaster.width=752;bRaster.height=240;
const bPixels=bRaster.getContext('2d',{alpha:false,willReadFrequently:true});
// TAKE runs the fader to the other side over a bar, on the beat.
function faderNow(){
  if(bus.take){
    const u=clamp((beatPosition()-bus.take.start)/4,0,1);
    bus.fader=bus.take.from+(bus.take.to-bus.take.from)*u;
    if(u>=1)bus.take=null;
    showFader();
  }
  return bus.fader;
}
function showFader(){
  $('fader').value=String(Math.round(bus.fader));$('fader').style.setProperty('--v',bus.fader+'%');
  $('faderOut').textContent=bus.fader<=0?'A':bus.fader>=100?'B':String(Math.round(bus.fader));
  $('fader').setAttribute('aria-valuetext',bus.fader<=0?'A':bus.fader>=100?'B':Math.round(bus.fader)+' toward B');
  pressed('take',!!bus.take);
}
// PAINT's loop motions, as LOOP ZOOM, SPIN and DRIFT.
const motions={still:[0,0,0],in:[15,0,0],out:[-15,0,0],spin:[0,25,0],drift:[0,0,50]};
let gpu,ready=false,run=false,dirty=true,historyValid=false,frameCount=0;
let scanned=false;
let pointer=null, bentBy=null, stamp=0, sampleTime=0, clock=0, media=null, mediaURL='', generation=0;
const order=['FOLD','GREEN','GLITCH','ACID','MONITOR','VHS','TAPE','PRISM','CIRCUIT','TUNNEL','LIQUID','SPIRAL','RECEIVER'];
const display={RECEIVER:'BENT TV',FOLD:'SIGNAL',GREEN:'GREEN CRT',MONITOR:'CRT',PRISM:'KALEIDO'};
let fxTime=0,frameNo=0;
let auto=false, hit=false;
// Momentary signal faults (signal.js): ROLL removes vertical sync, TEAR horizontal sync, TRACK detunes the tape.
const fault={roll:false,tear:false,track:false},faultBy={roll:new Set(),tear:new Set(),track:new Set()};
// Who holds BENT HIT and RF HIT: pointers, the keyboard and MIDI keys. A hit lets go when the last of them does.
const hitBy={bentHit:new Set(),rfHit:new Set()};
// Every knob that used to draw damage now acts on the signal. SYNC breaks it in the look's own way: tape looks
// crease and switch heads badly, GLITCH's frame synchroniser slips, everything else picks up impulse interference.
// NOISE is snow at the tuner, on top of SNOW. BEND is pulled into the set's horizontal oscillator; GREEN CRT and
// SIGNAL add a fast swing to it.
const syncFault={VHS:'crease',TAPE:'crease',GLITCH:'framesync'};
const routed=v=>{
  const r={crease:0,framesync:0,interference:0};r[syncFault[v.name]||'interference']=v.syncAmt;
  return {...v,...r,snow:Math.min(100,v.snow+v.noiseAmt/3),swing:['GREEN','FOLD'].includes(v.name)?1:0};
};
let retune=0, signalUntil=-1;
// STROBE: the set's beam on the beat (camera.frag), or HOLD, a frame store that freezes the picture (deck.js).
const strobe={on:false,mode:'cut',hits:2,duty:.5};
const strobeModes={cut:0,flash:1,double:2};
// The instrument opens on the clean picture (MIX 0, no look lit) until a look, scene or MIX is chosen.
let fresh=true;
function rotate(enabled){
  auto=enabled;barGroup=null;turnedAt=-Infinity;pressed('auto',auto);
}
$('auto').onclick=()=>{
  rotate(!auto);
  note(auto?'Rotating FX during playback at the displayed BPM. Bypass freezes rotation.':'FX rotation off.');
};
$('period').onchange=()=>{barGroup=null;turnedAt=-Infinity};
const idle=()=>!auto||model.bypass||hit||pointer!==null||model.xy.some(Boolean);
let barGroup=null,turnedAt=-Infinity;
// AUTO FX turns on the beat count's bars (the track's grid, TAP or the BPM); following MIDI clock, on the clock's
// (mapping.js). A turn that falls while the pad or HOLD FX is held, or the set is bypassed, is skipped.
function advance(){
  if(follow&&clockAlive)return;
  // Each bar line turns once: the count put back onto its bar (up to two beats) does not turn the same line again.
  const group=Math.floor(beatPosition()/(4*(+$('period').value||8))),turn=barGroup!==null&&group>barGroup&&group>turnedAt;
  barGroup=group;if(turn){turnedAt=group;next()}
}
function next(){
  if(idle())return;
  const v=model.current();
  model.select(order[(order.indexOf(v.name)+1)%order.length]);
  if(!fresh)set('wet',v.wet);   // from the clean opening, the first look comes in at its own MIX
  clearTrail();refresh();
}
function punch(active){
  hit=active;pressed('hit',active);dirty=true;
  if(!active)clearTrail();
}
const hold=$('hit');
// The fingers holding HOLD FX (or a fault): it lets go when the last of them lifts.
const holdBy=new Set();
hold.onpointerdown=e=>{
  if(e.button!==0||needsLook('HOLD FX pushes the set\'s controls'))return;
  hold.setPointerCapture(e.pointerId);holdBy.add(e.pointerId);punch(true);
};
hold.onkeydown=e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();if(!e.repeat&&!needsLook('HOLD FX pushes the set\'s controls'))punch(true)}};
// Only the key that holds it lets go of it from the keyboard: a shortcut pressed meanwhile does not.
hold.onkeyup=e=>{if([' ','Enter'].includes(e.key))punch(false)};
hold.onpointercancel=hold.onpointerup=hold.onlostpointercapture=e=>{
  if(e?.pointerId==null)holdBy.clear();else holdBy.delete(e.pointerId);
  if(!holdBy.size)punch(false);
};
hold.onblur=()=>{holdBy.clear();punch(false)};
for(const id of Object.keys(fault)){
  const by=faultBy[id],set=on=>{
    if(on&&(model.bypass||!model.current().wet))return note(firstLook('the signal faults act on the effect path'));
    if(!on)by.clear();
    fault[id]=on;pressed(id,on);dirty=true;
  },button=$(id);
  button.onpointerdown=e=>{if(e.button!==0)return;button.setPointerCapture(e.pointerId);by.add(e.pointerId);set(true)};
  button.onkeydown=e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();set(true)}};
  button.onkeyup=e=>{if([' ','Enter'].includes(e.key))set(false)};
  button.onpointercancel=button.onpointerup=button.onlostpointercapture=e=>{
    if(e?.pointerId==null)by.clear();else by.delete(e.pointerId);
    if(!by.size)set(false);
  };
  button.onblur=()=>set(false);
}
// BENT HIT and RF HIT are held like the faults; MIDI holds them by its key (mapping.js calls onhold). Pressed while
// its lane plays, the hit is the performer's again.
// The hits as held now: 1 while anything holds them (the recorder starts from these, and writes them as they change).
function liveHits(){const o={};for(const k in hitKeys)o[k]=hitBy[k].size?1:0;return o}
function holdHit(id,by,on){
  const was=hitBy[id].size>0;
  if(on){
    if(!was&&(model.bypass||!model.current().wet))return note(firstLook('the signal faults act on the effect path'));
    hitBy[id].add(by);if(!was){motion.release(id);showMotion()}
  }else hitBy[id].delete(by);
  pressed(id,hitBy[id].size>0);dirty=true;
}
// Lets go of every holder of a hit that `which` picks (the pointers, or all but MIDI).
function dropHit(id,which){for(const b of [...hitBy[id]])if(which(b))hitBy[id].delete(b);pressed(id,hitBy[id].size>0);dirty=true}
function wireHit(id){
  const button=$(id);
  button.onpointerdown=e=>{if(e.button!==0)return;button.setPointerCapture(e.pointerId);holdHit(id,'pointer '+e.pointerId,true)};
  button.onkeydown=e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();if(!e.repeat)holdHit(id,'key',true)}};
  button.onkeyup=e=>{if([' ','Enter'].includes(e.key))holdHit(id,'key',false)};
  button.onpointercancel=button.onpointerup=button.onlostpointercapture=e=>{
    if(e?.pointerId==null)dropHit(id,b=>b.startsWith('pointer'));else holdHit(id,'pointer '+e.pointerId,false);
  };
  button.onblur=()=>dropHit(id,b=>!b.startsWith('midi'));
  button.onhold=(key,on)=>holdHit(id,'midi '+key,on);
}
const base=document.createElement('canvas'),ctx=base.getContext('2d',{alpha:false});
const card=new Image(),back=new Image(),front=new Image();
// SYNTH as a source (A or B): drawn in the draw (initGL), into the source canvas or B's, as a clip is drawn there.
const synth=Object.freeze({synth:true}),synthMove=synthMotion();
// Opening state: every effect amount at zero (FREQ and SPEED are rates and keep their values).
function blank(){model.select('RECEIVER');for(const k of ['amount','drive','feedback','timebase','wet'])set(k,0)}
media=card;blank();
function pressed(id,value){$(id).setAttribute('aria-pressed',String(value))}
function clearTrail(){historyValid=false;scanned=false;dirty=true}
// Leaving the window or the page lets go of what fingers and keys hold (keepMidi): a MIDI key still held lets go of
// its hit with its own release.
function cancelGesture(keepMidi=false){
  pointer=null;bentBy=null;model.release();holdBy.clear();if(hit)punch(false);
  for(const id in fault){faultBy[id].clear();if(fault[id]){fault[id]=false;pressed(id,false)}}
  for(const id in hitBy)if(hitBy[id].size)dropHit(id,b=>!keepMidi||!b.startsWith('midi'));
}
// A look, scene or preset chosen with another finger keeps what the first holds: the pad's bend goes onto the new
// look, and HOLD FX and the faults let go when their own finger lifts. A clean picture, BYPASS and RESET let go of all.
const arrows=new Set();   // the arrow keys held on the pad
function keepHeld(change){
  const xy=pointer!==null||arrows.size?[...model.xy]:null;change();
  if(!model.current().wet)cancelGesture();else if(xy)model.move(...xy);
}
function refresh(){
  const v=model.current(),[x,y]=model.xy;
  $('tube').hidden=v.name!=='RECEIVER';
  if(v.wet)fresh=false;
  for(const name of looks) pressed(name.toLowerCase(),!fresh&&name===v.name);
  shapes.forEach((id,i)=>pressed(id,v.shape===i));
  pressed('bypass',model.bypass);pressed('camera',v.camera>0);pressed('paint',v.paint>0);pressed('colour',v.colourMix>0);pressed('scan',v.scan>0);pressed('interlace',v.interlace>0);pressed('face',!faceOff&&faceMoved().length>0);
  // A count of lines set in PRO that the menu does not list shows as itself.
  const lines=$('scanLines');
  if(lines.options&&![...lines.options].some(o=>!o.hidden&&o.value===String(v.scanLines))){
    let own=[...lines.options].find(o=>o.hidden);
    if(!own){own=document.createElement('option');own.hidden=true;lines.append(own)}
    own.value=String(v.scanLines);own.textContent=v.scanLines+' LINES';
  }
  for(const k of ['keyInvert','palette','colourBands','colourRate','scanLines','scanPhosphor'])$(k).value=String(v[k]);
  $('scanLift').value=[20,40,70,-40].includes(v.scanHeight)?String(v.scanHeight):'';
  $('paintMotion').value=Object.keys(motions).find(m=>motions[m].every((x,i)=>x===v[['paintZoom','paintSpin','paintDrift'][i]]))||'';
  $('trailMode').value=[25,60,100].includes(v.trail)?String(v.trail):'';
  $('synthPatch').value=Object.keys(synthPatches).find(n=>Object.entries(synthPatches[n]).every(([k,x])=>v[k]===x))||'';
  $('synthPatch').hidden=!(media===synth||bus.on&&bus.item===synth);
  $('point').style.left=x*100+'%'; $('point').style.bottom=y*100+'%';
  $('xyOut').textContent=Math.round(100*x)+' / '+Math.round(100*y);
  // The pad is read as a slider: its value is BEND, and its text gives both axes.
  $('pad').setAttribute('aria-valuenow',String(Math.round(100*x)));
  $('pad').setAttribute('aria-valuetext','BEND '+Math.round(100*x)+', CHROMA '+Math.round(100*y));
  $('title').textContent='PREVIEW / '+(model.bypass||!v.wet?'CLEAN':(v.name==='PRISM'&&v.shape!==2?'PRISM':display[v.name]||v.name)+(v.shape&&v.name!=='PRISM'?' + '+shapes[v.shape].toUpperCase():''));
  for(const k of controls){
    if(switches.includes(k))continue;
    const el=$(k);
    el.value=Math.round(v[k]);
    el.style.setProperty('--v',100*(+el.value-el.min)/(el.max-el.min)+'%');
    $(k+'Out').textContent=k==='mask'?['GRILLE','SLOT','DELTA','MONO'][v.mask|0]:k==='killer'?['BEND','WORKS','HELD','KILLS'][v.killer|0]:k==='shutter'?'1/'+Math.round(1/exposureFor(v)):k==='tilt'?(v.tilt/10).toFixed(1)+'°':el.value;
    // What the slider shows, for a screen reader too, where it is not the number the slider holds.
    if(k==='mask')el.setAttribute('aria-valuetext',['grille','slot','delta','mono'][v.mask|0]);
    if(k==='killer')el.setAttribute('aria-valuetext',['held with the bend','works','held','kills'][v.killer|0]);
    if(k==='shutter'||k==='tilt')el.setAttribute('aria-valuetext',k==='shutter'?'1/'+Math.round(1/exposureFor(v))+' s':(v.tilt/10).toFixed(1)+' degrees');
  }
  dirty=true;
}
for(const k of [...macroKeys,...controls.filter(k=>!macroKeys.includes(k)&&!switches.includes(k))]){
  const [min,max]=ranges[k]||[0,100];
  const box=document.createElement('div');
  box.className='mix';
  // The slider is named by its label alone; the value beside it is not announced on every change.
  box.innerHTML='<label for="'+k+'"><span id="'+k+'Name">'+(labels[k]||k).toUpperCase()+'</span><output id="'+k+'Out" aria-live="off"></output></label>'+
    '<input id="'+k+'" type="range" min="'+min+'" max="'+max+'" aria-labelledby="'+k+'Name">';
  $(macroKeys.includes(k)?'macros':Object.hasOwn(synthRanges,k)?'synthParams':Object.hasOwn(cameraRanges,k)?'cameraParams':Object.hasOwn(paintRanges,k)?'paintParams':
    Object.hasOwn(colourRanges,k)?'colourParams':Object.hasOwn(scanRanges,k)?'scanParams':Object.hasOwn(tubeRanges,k)?'tubeParams':Object.hasOwn(dspRanges,k)?'circuitParams':
    Object.hasOwn(signalRanges,k)||Object.hasOwn(timebaseRanges,k)?'signalParams':ranges[k]?'expert':'mixers').append(box);
  // DEGAUSS, beside MAGNET: the coil's field takes what the mask keeps, and anything still on it as it dies.
  if(k==='magnet'){const d=document.createElement('div');d.className='mix';d.innerHTML='<button id="degauss">DEGAUSS</button>';$('expert').append(d)}
  // POWER, beside EHT: the set switched off (the raster collapses to a line, then a spot) and on (the cathodes warm).
  if(k==='eht'){const d=document.createElement('div');d.className='mix';d.innerHTML='<button id="power">POWER</button>';$('expert').append(d)}
  if(k==='mask'){const d=document.createElement('div');d.className='mix';d.innerHTML='<button id="face" aria-pressed="false">FACE</button>';$('expert').append(d)}
  // BENT HIT and RF HIT, beside their sliders: held, the slider's bend is at the top; let go, it is where it was.
  for(const [h,to] of Object.entries({bentHit:'bentSignal',rfHit:'rfBeat'}))if(k===to){
    const d=document.createElement('div');d.className='mix';
    d.innerHTML='<button id="'+h+'" aria-pressed="false">'+(h==='bentHit'?'BENT HIT':'RF HIT')+'</button>';$('signalParams').append(d);wireHit(h);
  }
  $(k).oninput=ev=>{
    if(proView()&&!carried.includes(k))knobsMoved=true;
    motion.release(k);showMotion();
    if(!macroKeys.includes(k))rotate(false);   // a Pro parameter ends AUTO FX; SIMPLE's sliders do not
    if(k==='feedback'&&+ev.target.value===0)clearTrail();
    if(Object.hasOwn(faceRanges,k))faceOff=false;
    model.adjust(k,+ev.target.value);
    if(k==='wet'&&model.current().wet===0)normal();
    refresh();
  };
}
{
  $('degauss').onclick=()=>{degaussFrom=maskKept+degaussFrom*degaussLeft();maskKept=0;degaussAt=clock;dirty=true;note('Degaussing.')};
  $('power').onclick=()=>{
    if(model.bypass||model.current().wet===0)return note('POWER acts on the set: it is not shown in BYPASS or at MIX 0.');
    heatAt=heatNow();powerOn=!powerOn;powerAt=clock;pressed('power',!powerOn);dirty=true;note(powerOn?'Power on.':'Power off.');
  };
  $('face').onclick=()=>{
    const moved=faceMoved();
    if(!moved.length)return note('FACE: its sliders are at rest.');
    faceOff=!faceOff;dirty=true;refresh();note(faceOff?'FACE off: '+moved.join(', ')+' kept.':'FACE on: '+moved.join(', ')+'.');
  };
}
function choose(name){
  rotate(false);keepHeld(()=>model.select(name));clearTrail();refresh();
  note((model.bypass?'Bypass remains on. Press BYPASS to see the selected look.':'Hold and drag to perform. Release to restore the selected look.'));
}
// ON THE BEAT (beside BPM). OFF acts at once. On BEAT or BAR, while the set plays and is not bypassed, a source, a look
// (a scene or preset too) and the set's switches are armed for the next line of the beat count, and all that is armed
// lands together, in the order it was pressed, on the first frame drawn at or after it. A press up to LATE seconds
// after a line counts as on it. A clip cues the moment it is pressed; one not ready by the line takes what was armed
// with it on to the next line (a source lands a draw ahead while the chain runs: see land). Pressing the armed button again cancels it; a newer choice of its kind (a source, a look,
// each switch) replaces it. AUTO FX and REC MOTION pressed while a look is armed join it, so they come after it, as
// they would pressed after it. Pausing, BYPASS, RESET and a change of the menu drop all that is armed, unplayed.
// SIMPLE has no ON THE BEAT: there, once a sound has given the tempo (the track's found, or a live sound's taken) and is
// playing, sources and looks land on the next beat by themselves, and AUTO FX and REC MOTION pressed while a look waits
// join it. With no sound, or no tempo found, they act at once. ON THE BEAT (PRO) is the manual setting, in both views.
// What is armed keeps its line through a change of view; if the sound stops or its tempo is lost first, it lands at once.
const armed=new Map(),LATE=.04;
// The chain's field is shown a tick after it is made (two for one that waited): while the chain runs on its thread, all
// that is armed lands that much before the line, so the picture the chain makes changes on the first frame drawn at
// or after it, and what is drawn here (the glass, the looks without the chain) up to a frame before.
let armedLine=null,leadBeats=0,armedSeen=0,armedStep=0;
const manualStep=()=>({beat:1,bar:4})[$('onBeat').value]||0;
const soundBeat=()=>soundOn()&&(source==='track'?!!grid:heardLock);
const ownBeat=kind=>!proView()&&soundBeat()&&(kind==='source'||kind==='look'||armed.has('look'));
// The line's step: what is armed already, else ON THE BEAT, else SIMPLE's own beat.
const beatStep=kind=>armed.size?armedStep:manualStep()||(ownBeat(kind)?1:0);
const playing=()=>run&&!model.bypass&&bpmNow()>0;
const unset=(b,k)=>b.removeAttribute?b.removeAttribute(k):b.setAttribute(k,'');
function mark(id,on){
  const b=$(id);if(!b)return;
  if(on){b.setAttribute('data-armed',armedStep===4?'bar':'beat');b.setAttribute('aria-describedby','armedNote')}
  else{unset(b,'data-armed');unset(b,'aria-describedby')}
}
const armedName=e=>e.name||($(e.id)?.textContent||e.id).trim();
// Let go of one armed change without playing it: a cueing source is let go, and the count of CH + put back.
function disarm(kind){const e=armed.get(kind);if(!e)return;armed.delete(kind);mark(e.id,false);e.drop?.();e.undo?.();if(!armed.size)armedLine=null}
function dropArmed(say=false){
  if(!armed.size)return false;
  for(const k of [...armed.keys()])disarm(k);
  if(say)note('Armed changes dropped.');
  return true;
}
// An entry armed for the next line (null: act at once; 'cancelled': the same choice pressed again).
// A file is not cancelled by choosing it again: another file replaces it.
const again=id=>id==='file'?' Choose another to replace it.':' Press again to cancel.';
function arm(kind,id,name='',tag=''){
  const was=armed.get(kind);
  if(was&&was.id===id&&was.tag===tag){disarm(kind);note(armedName(was)+': cancelled.');return 'cancelled'}
  // At MIX 0 or bypassed a switch acts at once (and says it needs a look), unless it comes in with an armed look.
  const step=beatStep(kind);
  if(!step||!playing()||kind!=='source'&&kind!=='look'&&!model.current().wet&&!armed.has('look'))return null;
  if(was)disarm(kind);
  const pos=beatPosition();
  // A clip, a file or CH + cannot be cued on a line already passed: it takes the next. CLUB66, DUSK and SYNTH are ready.
  const cues=kind==='source'&&id!=='ident'&&id!=='demo'&&id!=='synth';
  if(armedLine===null){armedStep=step;armedLine=step*Math.ceil((pos-(cues?0:LATE*bpmNow()/60))/step-1e-9);armedSeen=pos+leadBeats}
  const e={kind,id,name,tag,ready:true,act:null};armed.set(kind,e);mark(id,true);
  $('armedNote').textContent='Armed: lands on the next '+(step===4?'bar':'beat')+'.'+again(id);
  note(armedName(e)+': armed for the next '+(step===4?'bar':'beat')+'.'+again(id));
  return e;
}
function onBeat(kind,id,act,name='',tag=''){const e=arm(kind,id,name,tag);if(e===null)act();else if(e!=='cancelled')e.act=act}
// At each draw while the set plays: what is armed lands once the count reaches the line. A source's picture goes
// through the signal chain, which on its thread shows it a draw later, so a source lands that much before the line
// (where the count will be when its picture is shown). A look, a scene or a switch is drawn at once, so it lands on the
// first draw at or after the line. A source and a look armed together are seen on the same frame.
function land(){
  if(!playing())return dropArmed(true);
  if(!manualStep()&&!soundBeat()){
    const waiting=armed.get('source');if(waiting&&!waiting.ready)return;
    const due=[...armed.values()];armed.clear();armedLine=null;
    for(const e of due){mark(e.id,false);e.act?.()}
    return;
  }
  const step=armedStep,now=beatPosition(),pos=now+leadBeats,next=step*Math.floor(pos/step+1e-9)+step;
  // The count put back (a bar found, a TAP, a clock's song position): the line is the next one from here. Put forward
  // past the line, or past it in a stall (over 100 ms since the last draw), it would land off the beat: the next line.
  const jumped=pos-armedSeen>.1*bpmNow()/60;armedSeen=pos;
  if(armedLine-pos>step+1e-9||jumped&&pos-armedLine>LATE*bpmNow()/60)armedLine=next;
  if(pos+1e-9<armedLine)return;
  const waiting=armed.get('source');
  // The note that a source was late gives way to its own (Loaded …) when it lands, unless a newer one came (openMedia).
  if(waiting&&!waiting.ready){armedLine=next;note(armedName(waiting)+' was not ready for the '+(step===4?'bar':'beat')+': it'+(armed.size>1?' and what was armed with it':'')+' lands on the next.');waiting.late=noted;return}
  const due=[...armed.values()].filter(e=>e.kind==='source'||now+1e-9>=armedLine);
  for(const e of due)armed.delete(e.kind);
  if(!armed.size)armedLine=null;
  for(const e of due){mark(e.id,false);e.act?.()}
}
$('onBeat').onchange=()=>{
  const dropped=dropArmed(),step=manualStep();
  note((step?'ON THE BEAT: sources, looks, scenes, presets and the set\'s switches land on the next '+(step===4?'bar':'beat')+'.':'ON THE BEAT off: everything acts at once.')+(dropped?' Armed changes dropped.':''));
};
for(const name of looks) $(name.toLowerCase()).onclick=()=>onBeat('look',name.toLowerCase(),()=>choose(name),display[name]||name);
shapes.forEach((id,i)=>$(id).onclick=()=>{rotate(false);knobsMoved=true;model.adjust('shape',i);clearTrail();refresh()});
// RESET in SIMPLE also turns off what PRO left on, which SIMPLE cannot show, each as its own button would, and keeps
// its settings (modes, rates, palettes, targets, depths) for PRO. Source B is taken off, the fader at A: loaded at A it
// leaves the picture as it is but runs the signal chain every field. REC MOTION stops and keeps its take, for PRO.
// MOD's target and DEPTH go back to how the page opens, as SIMPLE cannot set them (said only with MOD on). FACE goes
// off, its sliders kept. INTERLACED is CAMERA's, and acts only while it films: it is named with it and kept on.
// AUDIO's settings (how MOD hears the sound), ON THE BEAT, RENDER, FIELDS, MIDI, the sound and the count are left as
// they are. PRO's RESET is as it was.
function proOff(){
  const v=model.current(),off=[],also=[];
  for(const [id,on,name] of [['strobe',strobe.on,'STROBE'],['paint',v.paint>0,'PAINT'],['colour',v.colourMix>0,'COLOUR'],['slit',slit.on,'SLIT SCAN'],
    ['scan',v.scan>0,'SCAN'],['mosh',mosh.on,mosh.bloom?'MOSH, BLOOM':'MOSH'],['camera',v.camera>0,v.interlace>0?'CAMERA, INTERLACED':'CAMERA']])if(on){off.push(name);own[id]()}
  for(const id of ['A','B'])if(lfos[id].on){off.push('LFO '+id);$('lfo'+id).onclick()}
  if(motion.state==='recording'||motion.state==='playing'){off.push('REC MOTION');motion.keep(beatPosition());showMotion()}
  for(const b of ['bass','mids','hats'])if(($(b+'Target').value||'none')!=='none'){off.push(b.toUpperCase());$(b+'Target').value='none'}
  {const moved=faceMoved();if(!faceOff&&moved.length){off.push('FACE ('+moved.join(', ')+')');faceOff=true}}
  if(bus.on||bus.pending){also.push('SOURCE B taken off');bus.take=null;bus.fader=0;$('bSource').value='none';dropB()}
  if(($('target').value||'amount')!=='amount'||($('depth').value||'36')!=='36'){
    if(($('mode').value||'off')!=='off')also.push('MOD back to AMOUNT, DEPTH 36');$('target').value='amount';$('depth').value='36';$('depth').oninput();
  }
  if(!off.length&&!also.length)return '';
  dirty=true;
  const left=stillOn().keeps;
  return (off.length?' Off from PRO: '+off.join(', ')+'; their settings are kept in PRO.':'')+(also.length?' '+also.join('; ')+'.':'')+(left.length?' Left on: '+left.join(', ')+'.':'');
}
$('reset').onclick=()=>{
  dropArmed();maskKept=degaussFrom=0;keptHeight=1;degaussAt=-Infinity;powerOn=true;heatAt=1;powerAt=-Infinity;pressed('power',false);
  const said=proView()?'':proOff();
  if(!fresh){cancelGesture();choose(model.current().name);return note('RESET: '+(display[model.current().name]||model.current().name)+' back to its own settings.'+(model.bypass?' Bypass remains on.':'')+said)}
  rotate(false);cancelGesture();blank();clearTrail();refresh();   // still clean
  note('RESET: the clean picture, no effects.'+said);
};
const strobeNote=()=>note(strobe.on?'Strobe on the beat: '+$('strobeMode').selectedOptions?.[0]?.textContent+' '+$('strobeRate').selectedOptions?.[0]?.textContent+'.':'Strobe off.');
$('strobe').onclick=()=>{
  if(!strobe.on&&(model.bypass||!model.current().wet))return note(firstLook('the strobe acts on the set'));
  strobe.on=!strobe.on;pressed('strobe',strobe.on);dirty=true;strobeNote();
};
$('strobeMode').onchange=()=>{strobe.mode=$('strobeMode').value;dirty=true;if(strobe.on)strobeNote()};
$('slit').onclick=()=>{
  if(!slit.on&&needsLook('SLIT SCAN reads the set\'s frame store'))return;
  slit.on=!slit.on;pressed('slit',slit.on);dirty=true;
  slitNote();
};
// The depth is what the frame store holds at most (48 frames) when the beats asked for are longer.
const slitNote=()=>{
  const most=cache.length>1?cache.span/(cache.length-1)*47:1.6,asked=60*slit.beats/bpmNow();
  note(slit.on?'Slit scan: each band of the picture from its own moment, up to '+(asked>most?most.toFixed(1)+' s (all the frame store holds)':$('slitDepth').selectedOptions?.[0]?.textContent)+' ago.':'Slit scan off.');
};
$('slitMode').onchange=()=>{slit.mode=$('slitMode').value;dirty=true};
$('slitDepth').onchange=()=>{slit.beats=+$('slitDepth').value||1;dirty=true;if(slit.on)slitNote()};
$('strobeRate').onchange=()=>{strobe.hits=+$('strobeRate').value;dirty=true;if(strobe.on)strobeNote()};
$('strobeDuty').onchange=()=>{strobe.duty=+$('strobeDuty').value;dirty=true};
// PAINT and COLOUR act on the set: they need a look, and stay on across looks.
const needsLook=what=>{if(model.bypass||!model.current().wet){note(firstLook(what));return true}return false};
$('paint').onclick=()=>{
  const on=!(model.current().paint>0);
  if(on&&needsLook('PAINT keys the set into its loop'))return;
  model.adjust('paint',on?1:0);refresh();
  note(on?'PAINT: the '+($('keyInvert').value==='1'?'dark':'bright')+' parts of the picture paint into the loop.':'Paint off.');
};
$('colour').onclick=()=>{
  const on=!(model.current().colourMix>0);
  if(on&&needsLook('COLOUR colours the signal'))return;
  model.adjust('colourMix',on?100:0);refresh();
  note(on?'Colour: '+$('palette').selectedOptions?.[0]?.textContent+'.':'Colour off.');
};
for(const k of ['keyInvert','palette','colourBands','colourRate','scanLines','scanPhosphor'])$(k).onchange=()=>{
  model.adjust(k,+$(k).value);refresh();
  const v=model.current(),shown=$(k).selectedOptions?.[0]?.textContent;
  if(k==='palette'&&v.colourMix>0)note('Colour: '+shown+'.');
  else if(k==='keyInvert'&&v.paint>0)note('PAINT: the '+($('keyInvert').value==='1'?'dark':'bright')+' parts of the picture paint into the loop.');
  else if(k.startsWith('colour')&&v.colourMix>0)note(($(k).getAttribute?.('aria-label')||'Colour')+': '+shown+'.');
  else if(k.startsWith('scan')&&v.scan>0)note('SCAN: '+shown+'.');
};
$('scan').onclick=()=>{
  const on=!(model.current().scan>0);
  if(on&&needsLook('SCAN draws the set on a vector display'))return;
  if(on&&!gpu?.scanReady)return note('This browser cannot run SCAN: its WebGL has no vertex textures.');
  model.adjust('scan',on?1:0);refresh();
  note(on?'SCAN: the set drives a vector display; brightness '+(model.current().scanHeight<0?'pushes each line down.':'lifts each line.'):'Scan off.');
};
$('interlace').onclick=()=>{
  const on=!(model.current().interlace>0);
  model.adjust('interlace',on?1:0);refresh();
  note(on?'INTERLACED: the camera takes each frame as two fields, 1/'+2*model.current().fps+' s apart; motion combs.'+(model.current().camera>0?'':' Press CAMERA to film.'):'Progressive: one exposure a frame.');
};
$('mosh').onclick=()=>{
  if(!mosh.on&&needsLook('MOSH decodes the source the set is fed'))return;
  mosh.on=!mosh.on;pressed('mosh',mosh.on);dirty=true;
  if(!mosh.on){mosh.bloom=false;pressed('bloom',false)}
  $('bloom').setAttribute('aria-disabled',String(!mosh.on));
  note(mosh.on?'MOSH: key frames are lost. Change clip or press CH + and the new motion moves the old picture.':'Mosh off: the next frame is a key frame.');
};
$('bloom').onclick=()=>{
  if(!mosh.on)return note('Press MOSH first.');
  mosh.bloom=!mosh.bloom;pressed('bloom',mosh.bloom);dirty=true;
  note(mosh.bloom?'BLOOM: the last frame\'s motion repeats.':'Bloom off.');
};
$('moshKey').onchange=()=>{mosh.key=+$('moshKey').value||0;mosh.lastKey=null};
$('scanLift').onchange=()=>{if($('scanLift').value){model.adjust('scanHeight',+$('scanLift').value);refresh();if(model.current().scan>0)note('SCAN: brightness '+(model.current().scanHeight<0?'pushes each line down.':'lifts each line.'))}};
$('paintMotion').onchange=()=>{const m=motions[$('paintMotion').value];if(m){['paintZoom','paintSpin','paintDrift'].forEach((k,i)=>model.adjust(k,m[i]));refresh()}};
$('trailMode').onchange=()=>{if($('trailMode').value){model.adjust('trail',+$('trailMode').value);refresh()}};
const lfoNames={wet:'MIX',colourMix:'COLOUR'};
// SYNTH's patches (SIMPLE's menu beside SYNTH, while it is A or B): each sets every one of SYNTH's knobs. Moved off
// them in PRO, the menu shows CUSTOM.
for(const n of [...Object.keys(synthPatches),'']){const o=document.createElement('option');o.value=n;o.textContent=n||'CUSTOM';o.hidden=!n;$('synthPatch').append(o)}
$('synthPatch').onchange=()=>{
  const m=synthPatches[$('synthPatch').value];if(!m)return;
  for(const [k,x] of Object.entries(m))model.adjust(k,x);
  refresh();note('SYNTH: '+$('synthPatch').value+'.');
};
// SYNTH's generators as MOD's and the bands' targets too.
for(const id of ['target','bassTarget','midsTarget','hatsTarget'])for(const k of modTargets.filter(k=>Object.hasOwn(synthRanges,k))){
  const o=document.createElement('option');o.value=k;o.textContent=(labels[k]||k).toUpperCase();$(id).append(o);
}
for(const id of ['A','B']){
  const l=lfos[id],add=(sel,value,text)=>{const o=document.createElement('option');o.value=String(value);o.textContent=text;$(sel).append(o)};
  for(const k of lfoTargets)add('lfo'+id+'Target',k,lfoNames[k]||(labels[k]||k).toUpperCase());
  for(const s of lfoShapes)add('lfo'+id+'Shape',s,{up:'RAMP ↑',down:'RAMP ↓',triangle:'TRI'}[s]||s.toUpperCase());
  ['4 BARS','2 BARS','BAR','1/2','1/4','1/8','1/16'].forEach((t,i)=>add('lfo'+id+'Rate',i,t));
  $('lfo'+id+'Target').value=l.target;$('lfo'+id+'Shape').value=l.shape;$('lfo'+id+'Rate').value=String(l.rate);
  $('lfo'+id).onclick=()=>{l.on=!l.on;pressed('lfo'+id,l.on);dirty=true;
    const what=$('lfo'+id+'Target').selectedOptions?.[0]?.textContent;
    note(!l.on?'LFO '+id+' off.':run?'LFO '+id+' swings '+what+' on the beat.':'LFO '+id+' set on '+what+'. It moves with the beat once you press PLAY.')};
  $('lfo'+id+'Target').onchange=()=>{l.target=$('lfo'+id+'Target').value;dirty=true};
  $('lfo'+id+'Shape').onchange=()=>{l.shape=$('lfo'+id+'Shape').value;dirty=true};
  $('lfo'+id+'Rate').onchange=()=>{l.rate=+$('lfo'+id+'Rate').value;dirty=true};
  const depth=()=>{$('lfo'+id+'DepthOut').textContent=String(l.depth);$('lfo'+id+'Depth').style.setProperty('--v',l.depth+'%')};
  $('lfo'+id+'Depth').value=String(l.depth);depth();
  $('lfo'+id+'Depth').oninput=ev=>{l.depth=+ev.target.value;depth();dirty=true};
}
$('motionRec').onclick=()=>{
  if(motion.state==='idle'){
    if(!run)return note('Press PLAY first, then REC MOTION, and move the knobs or the pad.');
    motion.arm(beatPosition(),+$('motionBars').value||8,{...model.current(),...liveHits()});
    note('Recording knob and pad moves for '+$('motionBars').selectedOptions?.[0]?.textContent+'. Press again to stop early.');
  }else if(motion.state==='kept')motion.resume();   // a take RESET kept in SIMPLE plays again
  else motion.stop(beatPosition());
  showMotion();dirty=true;
};
function dropB(){
  if(bus.item?.tagName==='VIDEO')bus.item.pause();
  bus.on=false;bus.choice='none';bus.item=null;bus.pending=null;bus.take=null;showFader();dirty=true;refresh();
}
// choice: the menu's value for it, which the menu then shows.
function useB(item,choice){
  if(item===synth&&bus.item!==synth&&media!==synth)synthMove.reset();
  if(bus.item?.tagName==='VIDEO'&&bus.item!==item)bus.item.pause();
  bus.on=true;bus.item=item;bus.pending=null;bus.choice=choice;$('bSource').value=choice;dirty=true;refresh();
  if(item?.tagName==='VIDEO'&&run)item.play().catch(e=>{if(e?.name==='NotAllowedError')owe(item)});
}
// A clip goes on screen once it has presented a frame: WebKit's first draw of a local clip that has not yet blocks the
// page for about a second, which would stall the set, a take and the frame store. One that never says so (a hidden
// page) goes on after a second.
function presentedFrame(item){
  return new Promise(r=>{
    if(!item.requestVideoFrameCallback)return r();
    const late=setTimeout(r,1000);item.requestVideoFrameCallback(()=>{clearTimeout(late);r()});
  });
}
// WebKit marks some files' frames (VP9 WebM) as another site's: drawn, they would lock the picture for good, so a file
// whose pixels cannot be read is refused before it is shown.
function readable(item){
  try{const c=document.createElement('canvas');c.width=c.height=1;const x=c.getContext('2d');x.drawImage(item,0,0,1,1);x.getImageData(0,0,1,1);return true}
  catch{return false}
}
// A clip or file as B. A later choice made while it loads wins and this one is let go (gone); one that fails leaves B
// and the menu as they were; one that fails once it is showing takes B off.
function openB(src,video,choice,loaded,gone){
  const item=video?document.createElement('video'):new Image();
  if(video){item.muted=true;item.playsInline=true;item.loop=true;item.preload='auto'}
  bus.pending=item;
  item[video?'onloadeddata':'onload']=()=>{
    const go=()=>{
      if(bus.pending!==item){letGo(item);gone?.();return}
      if(!readable(item)){
        bus.pending=null;$('bSource').value=bus.choice;letGo(item);gone?.();
        return note('Cannot read that file as B in this browser. Try H.264 MP4 or a still image.');
      }
      loaded?.(item);useB(item,choice);
    };
    // While the set plays, a clip goes on as B once it is moving and has shown a frame.
    if(video&&run&&bus.pending===item)item.play().then(()=>presentedFrame(item)).then(go,go);else go();
  };
  item.onerror=()=>{
    if(bus.pending===item){
      bus.pending=null;$('bSource').value=bus.choice;gone?.();
      note('Cannot open that as B. Try H.264 MP4 or a still image.');
    }else if(bus.item===item){
      if(bus.fileItem===item){bus.fileItem=null;$('bSource').querySelector?.('option[value="file"]')?.remove()}
      dropB();$('bSource').value='none';gone?.();note('B stopped: it could not be read.');
    }else if(bus.fileItem!==item)gone?.();
  };
  item.src=src;
  // Started inside the choice that made it, for a browser that lets a muted clip play only after a gesture.
  if(video&&run)item.play().catch(()=>{});
}
for(const [id] of Object.entries(assets.clips)){
  const o=document.createElement('option');o.value=id;o.textContent='B: '+$(id).textContent;$('bSource').append(o);
}
$('bSource').onchange=()=>{
  const choice=$('bSource').value;
  if(choice==='none'){dropB();return note('B off.')}
  if(needsLook('B goes through the vision mixer to the set')){$('bSource').value=bus.choice;return}
  if(choice==='card')useB(card,choice);
  else if(choice==='dusk')useB(null,choice);
  else if(choice==='synth')useB(synth,choice);
  else if(choice==='file'&&bus.fileItem)useB(bus.fileItem,choice);
  else if(assets.clips[choice])openB(assets.clips[choice],true,choice);
  note('B: '+$('bSource').selectedOptions?.[0]?.textContent.slice(3)+'. Move the fader or press TAKE.');
};
$('fileB').onchange=e=>{
  const file=e.target.files[0];e.target.value='';
  if(!file)return;
  if(needsLook('B goes through the vision mixer to the set'))return;
  const video=file.type.startsWith('video/');
  if(!video&&!['image/png','image/jpeg','image/webp'].includes(file.type))return note('Select a video, PNG, JPG or WebP.');
  const url=URL.createObjectURL(file);
  openB(url,video,'file',item=>{
    if(bus.fileURL)URL.revokeObjectURL(bus.fileURL);
    bus.fileURL=url;bus.fileItem=item;
    let o=[...($('bSource').options||[])].find(x=>x.value==='file');
    if(!o){o=document.createElement('option');o.value='file';$('bSource').append(o)}
    o.textContent='B: '+file.name.toUpperCase().slice(0,18);fitMenu($('bSource'));
    note('B: '+file.name+'. It stays on this device.');
  },()=>{URL.revokeObjectURL(url);if(bus.fileURL===url)bus.fileURL=''});
  note('Opening B…');
};
$('bMode').onchange=()=>{bus.mode=+$('bMode').value;dirty=true};
$('fader').oninput=e=>{bus.take=null;bus.fader=+e.target.value;showFader();dirty=true};
$('take').onclick=()=>{
  if(!bus.on)return note('Choose a source B first.');
  if(needsLook('TAKE mixes the set to B'))return;
  if(!run)return note('Press PLAY: TAKE runs over a bar from the next beat.');
  bus.take={from:bus.fader,to:bus.fader<50?100:0,start:Math.ceil(beatPosition()-1e-6)};showFader();dirty=true;
  note('TAKE: to '+(bus.take.to?'B':'A')+' over a bar from the next beat.');
};
$('camera').onclick=()=>{
  const on=!model.current().camera;
  if(on&&(model.bypass||!model.current().wet))return note(firstLook('the camera films the set'));
  model.adjust('camera',on?1:0);refresh();
  note(on?'Camera on. Shutter, frame rate, framing and focus are in PRO.':'Camera off.');
};
// The set's switches change a section, so ON THE BEAT holds them too; each is armed on its own.
const own={};
for(const id of ['scan','mosh','paint','colour','slit','strobe','camera']){const act=own[id]=$(id).onclick;$(id).onclick=e=>onBeat(id,id,()=>act(e))}
// A look landing stops AUTO FX and lets go of a recording, as a look pressed by hand does: AUTO FX and REC MOTION
// pressed after it, while it waits, wait with it and come after it.
for(const id of ['auto','motionRec']){const act=$(id).onclick;$(id).onclick=e=>armed.has('look')||armed.has(id)?onBeat(id,id,()=>act(e)):act(e)}
$('bypass').onclick=()=>{dropArmed();cancelGesture();model.toggle();normal();refresh();note(model.bypass?'Clean picture. Press BYPASS again to restore effects.':fresh?'Bypass off. Choose a look to bring effects in.':'Effects restored.')};
for(const slot of ['A','B']){
  $('store'+slot).onclick=()=>{model.store(slot);$('recall'+slot).disabled=false;persist(slot)};
  // A recalled scene brings back every knob it stores, those a recording is playing too.
  // ON THE BEAT recalls the scene as it was stored when RECALL was pressed.
  $('recall'+slot).onclick=()=>{const kept=model.stored(slot);onBeat('look','recall'+slot,()=>{rotate(false);handBack();keepHeld(()=>model.recall(slot,kept));if(!model.current().wet)normal();clearTrail();refresh();note('Scene '+slot+' recalled.'+(model.bypass?' Bypass remains on.':''))})};
}
// SIMPLE shows the picture's sources, the sampler, the sound, the looks, AUTO FX, RESET, BYPASS and the READY presets;
// PRO adds the rest. The page opens on SIMPLE with these hidden, so they take no room, no focus and no Tab. Switching
// views changes nothing that plays, sounds or is set: what PRO left on carries on in SIMPLE, and the note says what.
const proOnly=['faults','xyRow','pad','camera','interlace','macros','strobes','painting','colouring','extras','target','depthBox',
  'onBeatBox','master','scenes','patchName','saveLook','deleteLook','midiRow','proKeys'];
function proView(){return $('master').hidden===false}
// The presets menu keeps each view's choice: SIMPLE lists the READY presets only (mapping.js).
const picked={};
function view(master){
  if(master===proView())return;
  picked[master?'simple':'pro']=$('library').value;
  for(const id of proOnly)$(id).hidden=!master;
  $('app').setAttribute('data-view',master?'pro':'simple');
  // ×2, ÷2 and AUTO BPM beside BPM are PRO's.
  $('bpmHalf').hidden=$('bpmDouble').hidden=!master;beatButtons();
  pressed('perform',!master);pressed('edit',master);library(picked[master?'pro':'simple']);
  fitPicture();
  const {clears,keeps}=master?{clears:[],keeps:[]}:stillOn(),all=[...clears,...keeps];
  if(all.length)note('Still on from PRO: '+all.join(', ')+'.'+(!clears.length?'':keeps.length?' RESET turns off all but '+keeps.join(', ')+'.':' RESET turns '+(all.length>1?'them':'it')+' off.'));
}
// What PRO has on that SIMPLE does not show (the device's settings, RENDER, FIELDS, INPUT and MIDI, aside): what RESET
// in SIMPLE turns off (clears), and what it leaves (keeps): ON THE BEAT, and AUDIO's settings while MOD hears a band or
// SYNTH, on screen, hears the sound (they act on nothing else once RESET has taken the bands off). Sliders count once moved in PRO, until a look, scene
// or preset sets them again; the face's, which looks carry, by their value while FACE is on.
function stillOn(){
  const v=model.current(),clears=[],keeps=[],val=(id,d)=>$(id).value||d;
  if(strobe.on)clears.push('STROBE');if(v.paint>0)clears.push('PAINT');if(v.colourMix>0)clears.push('COLOUR');if(slit.on)clears.push('SLIT SCAN');
  if(v.scan>0)clears.push('SCAN');if(mosh.on)clears.push(mosh.bloom?'MOSH, BLOOM':'MOSH');if(v.camera>0)clears.push(v.interlace>0?'CAMERA, INTERLACED':'CAMERA');
  for(const id of ['A','B'])if(lfos[id].on)clears.push('LFO '+id);
  if(bus.on||bus.pending)clears.push('SOURCE B');if(motion.state==='recording'||motion.state==='playing')clears.push('REC MOTION');
  for(const b of ['bass','mids','hats'])if(val(b+'Target','none')!=='none')clears.push(b.toUpperCase());
  if(val('mode','off')!=='off'&&(val('target','amount')!=='amount'||val('depth','36')!=='36'))clears.push('MOD '+($('target').selectedOptions?.[0]?.textContent||val('target','amount').toUpperCase()));
  {const moved=faceMoved();if(!faceOff&&moved.length)clears.push('FACE ('+moved.join(', ')+')')}
  if(knobsMoved)clears.push('SLIDERS');
  if(val('onBeat','off')!=='off')keeps.push('ON THE BEAT');
  const synthHears=(media===synth||bus.on&&bus.item===synth)&&['synthPush','synthBass','synthMids','synthHats'].some(k=>v[k]>0);
  if((['bass','mids','high'].includes(val('mode','off'))||synthHears)&&audioMoved())keeps.push('AUDIO');
  return {clears,keeps};
}
$('perform').onclick=()=>view(false);
$('edit').onclick=()=>view(true);
function release(){cancelGesture();refresh()}
// The pad and the picture bend the set with one finger. A finger on the pad takes over from one resting on the picture
// (a palm, say). Lifting it lets go of the bend only: HOLD FX and the faults let go when their own fingers lift.
function letPadGo(){pointer=null;bentBy=null;if(!arrows.size)model.release();refresh()}
for(const el of [canvas,$('pad')]){
  function track(e){
    if(pointer!==e.pointerId) return;
    const r=el.getBoundingClientRect();
    model.move((e.clientX-r.left)/r.width,(r.bottom-e.clientY)/r.height);
    refresh();
  }
  el.onpointerdown=e=>{
    // A mouse drag here never selects the page's text (Safari starts a selection even from unselectable content).
    if(e.pointerType==='mouse')e.preventDefault?.();
    if((pointer!==null&&!(el!==canvas&&bentBy===canvas))||e.button!==0||needsLook('dragging bends the set\'s controls'))return;
    el.setPointerCapture(e.pointerId);pointer=e.pointerId;bentBy=el;track(e);
  };
  el.onpointermove=track;
  el.onpointerup=el.onpointercancel=el.onlostpointercapture=e=>{if(pointer===e.pointerId)letPadGo()};
}
// The arrow keys held on the pad (arrows, above): the bend goes back when the last of them is let go.
$('pad').onkeydown=e=>{
  if(!e.key.startsWith('Arrow')) return;
  e.preventDefault();arrows.add(e.key);
  const [x,y]=model.xy;
  model.move(x+.08*((e.key==='ArrowRight')-(e.key==='ArrowLeft')),y+.08*((e.key==='ArrowUp')-(e.key==='ArrowDown')));
  refresh();
};
$('pad').onkeyup=e=>{if(e.key.startsWith('Arrow')){arrows.delete(e.key);if(!arrows.size&&pointer===null){model.release();refresh()}}};
// Leaving the pad lets go of its arrow-key bend only: a press on another control is not cancelled by it.
$('pad').onblur=()=>{arrows.clear();if(pointer===null){model.release();refresh()}};
window.addEventListener('blur',()=>{cancelGesture(true);refresh()});
// Hidden, the console pauses the set, unless OUTPUT's window is on screen: its frames then carry the set on (below), and
// the screen is kept on from there (keepAwake). Shown again with the set playing, the console asks for it itself.
document.addEventListener('visibilitychange',()=>{if(document.hidden){cancelGesture(true);refresh();if(!outputShown())setRun(false);else if(run)keepAwake(true)}else if(run)keepAwake(true)});
// Letters work wherever focus is, except where they are typed, or in a menu reached with the keyboard, where they
// choose an option. Space plays, except on a button or link reached with the keyboard. A menu or button last used with
// the pointer keeps focus, so the keys are taken here before it sees them. (The browser's own record of how focus
// came, :focus-visible, turns to the keyboard as soon as a key is pressed, so the last pointer press is kept here.)
const shortcuts={b:'bypass',s:'strobe',p:'paint',c:'colour',m:'motionRec',t:'slit',x:'scan',d:'mosh'};
let spaced=false,pointed=null;
// A tap with a second finger while another holds a control sends no click (the browsers click for one-finger taps
// only). So a touch on a button acts when its own finger lifts over it, and the browser's own click after it is
// cancelled: at that touch's own touchend, and, where a pen sends no touch events, by swallowing the pen's next click
// for half a second after the action has run. That click is aimed after the action, so it could land on whatever the
// action moved under the finger. A touch on anything else (a menu, a file button, a field) is the browser's as ever.
// A one-finger tap takes focus to the button, as the browser's tap does (a typed BPM is applied, Space no longer
// presses a button tapped before); a second finger's tap leaves focus where it is, so a held button stays held.
// The mouse, the keyboard and buttons held to apply (with their own pointer handling) keep the browser's click.
const touched=new Map(),downs=new Set(),sliding=new Map();let tapGuard=0,lastPointer='mouse',tappedBy=null;
// A finger landing on a slider's track (Chrome on Android moves the slider there at once) may be the start of a
// scroll. The slider's new value waits until the finger moves along the slider or lifts; if the page scrolls instead,
// the slider goes back to where it was and nothing has changed (no knob, no AUTO FX, no recorded lane).
const slideFrom=new Map();
document.addEventListener('pointerdown',e=>{
  downs.add(e.pointerId);
  const range=e.target?.closest?.('input[type=range]');if(range)sliding.set(e.pointerId,range);
  // A finger on a slider's track away from its thumb: Android moves the thumb there at once, before it knows whether the
  // finger slides or scrolls the page. Held until it slides along (or lifts); put back if the page takes it to scroll.
  if(range&&e.pointerType==='touch'){
    const r=range.getBoundingClientRect?.(),lo=+range.min||0,hi=+range.max||100,at=r?r.left+(range.value-lo)/(hi-lo||1)*r.width:e.clientX;
    if(Math.abs(e.clientX-at)>Math.max(24,r?.height||0))slideFrom.set(e.pointerId,{el:range,value:range.value,x:e.clientX,y:e.clientY,held:false,pending:null});
  }
  pointed=e.target?.closest?.('button,select,a,input,label')??null;lastPointer=e.pointerType||'mouse';
  if(!touched.size)tapGuard=0;
  const b=e.target?.closest?.('button');
  if(e.pointerType&&e.pointerType!=='mouse'&&b&&!b.disabled&&!b.onpointerdown)touched.set(e.pointerId,b);
},true);
// The value the finger put there is kept apart: the slider's own value is rewritten from the knob meanwhile (refresh).
function slideOn(id){const s=slideFrom.get(id);slideFrom.delete(id);if(s?.held){s.el.value=s.pending;s.el.oninput?.({target:s.el})}}
document.addEventListener('input',e=>{for(const s of slideFrom.values())if(s.el===e.target){s.held=true;s.pending=e.target.value;e.stopImmediatePropagation();return}},true);
document.addEventListener('pointermove',e=>{
  const s=slideFrom.get(e.pointerId),dx=Math.abs(e.clientX-s?.x),dy=Math.abs(e.clientY-s?.y);
  if(s&&dx>6&&dx>dy)slideOn(e.pointerId);
},true);
document.addEventListener('pointerup',e=>{
  slideOn(e.pointerId);payOwed(e);sliding.delete(e.pointerId);
  const b=touched.get(e.pointerId);touched.delete(e.pointerId);downs.delete(e.pointerId);
  if(!b||document.elementFromPoint?.(e.clientX,e.clientY)?.closest?.('button')!==b)return;
  if(!touched.size&&!downs.size&&pointer===null&&!arrows.size&&!hit&&!Object.values(fault).some(Boolean)&&!Object.values(hitBy).some(s=>[...s].some(b=>!b.startsWith('midi'))))b.focus?.({preventScroll:true,focusVisible:false});
  tappedBy=b;b.click();tapGuard=performance.now()+500;
},true);
document.addEventListener('pointercancel',e=>{
  touched.delete(e.pointerId);downs.delete(e.pointerId);sliding.delete(e.pointerId);
  // Put back as the knob is now (it may have moved meanwhile: AUTO FX, MIDI, a TAKE's fader).
  const s=slideFrom.get(e.pointerId);slideFrom.delete(e.pointerId);if(s?.held){s.el.value=s.value;refresh()}
},true);
document.addEventListener('touchend',e=>{
  if(tappedBy&&e.target?.closest?.('button')===tappedBy){tappedBy=null;if(e.cancelable)e.preventDefault()}
},{capture:true,passive:false});
document.addEventListener('click',e=>{
  if(e.isTrusted&&e.detail>0&&lastPointer==='pen'&&tapGuard>performance.now()){tapGuard=0;e.preventDefault();e.stopImmediatePropagation()}
},true);
// A menu or the BPM field changed by hand, with no note of its own, says what it is now set to.
let notedBefore=0;
document.addEventListener('change',()=>{notedBefore=noted},true);
document.addEventListener('change',e=>{
  const t=e.target;if(!e.isTrusted||noted!==notedBefore||t.tagName!=='SELECT')return;
  note((t.getAttribute('aria-label')||t.labels?.[0]?.firstChild?.textContent?.trim()||t.id)+': '+(t.selectedOptions?.[0]?.textContent||t.value)+'.');
});
// In a narrow window the picture stays at the top: what takes focus scrolls into view below it, not under it.
const stuck=()=>{const s=$('screen');document.documentElement?.style?.setProperty?.('--stuck',(window.getComputedStyle?.(s)?.position==='sticky'?s.offsetHeight+8:0)+'px')};
window.addEventListener?.('resize',stuck);if(window.ResizeObserver)new ResizeObserver(stuck).observe($('screen'));
// SIMPLE in landscape: the picture takes the height its column leaves (index.in.html, --around). What is around it is
// what sits above it (the header, the PREVIEW line when that has its own, the gap), what is under it in the picture's column
// (the sources, the clips, the note kept at its two lines, so a longer one does not shrink the picture, and the sampler)
// and the page's foot. None of it depends on the picture's own size, so the picture is sized once for each change.
function fitPicture(){
  const pic=$('picture'),c=$('screen'),n=$('note'),head=document.querySelector?.('main>header'),bar=document.querySelector?.('main>.bar');
  const style=window.getComputedStyle;if(!head?.getBoundingClientRect||!style||!pic.offsetHeight)return;
  const top=Math.max(head.getBoundingClientRect().bottom,bar?.getBoundingClientRect().bottom||0)+(window.scrollY||0)+(parseFloat(style(pic).marginTop)||0);
  const rest=pic.offsetHeight-c.offsetHeight-n.offsetHeight+(parseFloat(style(n).minHeight)||0);
  const around=Math.ceil(top+rest+(parseFloat(style($('app')).paddingBottom)||0))+1;
  $('app').style.setProperty('--around',around+'px');
}
window.addEventListener?.('resize',fitPicture);
if(window.ResizeObserver){const o=new ResizeObserver(()=>fitPicture());for(const id of ['clipRack','timebank'])o.observe($(id));o.observe(document.querySelector('main>header'));o.observe(document.querySelector('#picture>.tools'))}
function keyDown(e){
  payOwed(e);
  const t=e.target,keyed=t!==pointed&&!(pointed?.tagName==='LABEL'&&pointed.contains?.(t));
  // A file chooser's input (under OPEN CLIP and the like) is a button, not a text field.
  const typing=t.tagName==='TEXTAREA'||(t.tagName==='INPUT'&&!['range','file'].includes(t.type))||t.isContentEditable||(t.tagName==='SELECT'&&keyed);
  if(e.repeat||e.ctrlKey||e.altKey||e.metaKey||typing)return;
  const id=shortcuts[e.key.toLowerCase()];
  if(e.key===' '){if((/^(BUTTON|A)$/.test(t.tagName)||t.type==='file')&&keyed)return;spaced=true;$('play').click()}
  // In SIMPLE, a key for a control in PRO only says so. (MIDI works in both.)
  else if(id&&id!=='bypass'&&!proView())note($(id).textContent+' is in PRO.');
  else if(id)$(id).click();
  else if(/^[1-8]$/.test(e.key)){const name=order[+e.key-1];onBeat('look',name.toLowerCase(),()=>choose(name),display[name]||name)}
  else return;
  e.preventDefault();e.stopPropagation();
}
// The button under the pointer would also take Space as it is let go.
function keyUp(e){if(e.key===' '&&spaced){spaced=false;e.preventDefault();e.stopPropagation()}}
document.addEventListener('keydown',keyDown,true);document.addEventListener('keyup',keyUp,true);
// How strongly the tube's mask and lines show with the camera off (glass.frag), per unit of DENSITY, against the tube's
// own contrast: set so that at 1080p their strongest component matches the pixel pattern drawn before them (the
// grille's fundamental 0.116 at DENSITY 100, the lines' 0.10). They are drawn at the screen's own pixels, so they show
// at every RENDER, as finely as the screen can show them.
const MASK_SHOWN=.22,LINES_SHOWN=1.4,HALO_UNIT=5;
// HALATION and CONVERGE as the face's physical quantities. Up to 70: the ring takes up to 7% of the light and the near
// glow 8.4%, a ring 0.07 screen heights out; the guns land up to 0.21% of the width apart at the centre and 0.63% more
// at the corners. Past 70 (a thick, scattering faceplate; a yoke knocked off its neck) four times as much by 100, the
// ring 80% further out.
// PURITY, MAGNET and DEGAUSS as landing errors (in stripes, a third of a triad) and bends (in screen heights).
// - Up to 70, PURITY is a yoke and purity rings set wrong: the sides tinted, half a stripe out at the edge at 70.
//   MAGNET is a magnet brought up to the glass: a blotch of colour (2.4 stripes at its peak), the picture swirled
//   about it by 0.8% of the height.
// - Past 70, a yoke slid back along the neck: four times the error by 100, colour in bands across the face. And a
//   speaker magnet against the glass: three times the error in rings 40% tighter, the picture swirled by 5%.
// - The mask keeps 30% of the strongest landing error a magnet gave it, at the height of the field that gave it,
//   until DEGAUSS; while the magnet is held, the mask's field adds to its own (1.3 times as much at its peak). The
//   coil's field swings with the mains and dies away over 2.6 s, and takes what the mask kept with it.
const MASK_KEEPS=.3,DEGAUSS_TIME=2.6,DEGAUSS_TAU=.45,MAGNET_REST=[.7,.4];
let maskKept=0,keptHeight=1,degaussAt=-Infinity,degaussFrom=0;
const degaussLeft=()=>{const t=clock-degaussAt;return t>=0&&t<DEGAUSS_TIME?Math.exp(-t/DEGAUSS_TAU):0};
// EHT (README.md, "The face"): the beam current loads the set's high voltage, through the flyback's source resistance,
// so the electrons are slower and the deflection throws them further: the raster grows with the picture's light, and
// line by line beside a bright part (the supply's capacitance holds about 30 lines), and the light falls. The picture's
// light is measured on the GPU and kept there (halo.frag's mode 2), each frame from the last. Up to 70 a sound set's
// regulation (3% bigger and 8% dimmer for a white field at 70); past 70 a failing one, 17% bigger and 46% dimmer by 100.
const EHT_COLS=64,EHT_GRID=40,EHT_ROWS=20,EHT_TAU=.08,EHT_LINES=30,BEAM_SPOT=.004;
// POWER: off, the vertical deflection stops first (the raster closes to a line in a few hundredths of a second), then
// the horizontal (the line to a spot), while the tube's charge drains through the beam over seconds; the beam itself
// rises as the bias collapses, so even a black picture leaves a line and a spot. On, the cathodes warm (about 4 s from
// cold, sooner while they are still hot): the picture comes up out of black.
const POWER_UP=4,POWER_COOL=20,POWER_DOWN=6;
let powerOn=true,powerAt=-Infinity,heatAt=1;
const heatNow=()=>{const t=Math.max(0,clock-powerAt);return powerOn?Math.min(1,heatAt+t/POWER_UP):heatAt*Math.exp(-t/POWER_COOL)};
function powerOf(){
  const t=Math.max(0,clock-powerAt),warm=x=>{const w=Math.min(1,Math.max(0,(x-.15)/.85));return w*w*(3-2*w)};
  if(powerOn){const h=heatNow();return h>=1?null:{sx:1,sy:1,light:warm(h)}}
  // (The raster closes no smaller than the beam's spot, 0.4% of the height; the last of the light is gone by 6 s.)
  if(t>=POWER_DOWN)return {sx:BEAM_SPOT,sy:BEAM_SPOT,light:0};
  const sy=Math.max(BEAM_SPOT,Math.exp(-t/.035)),sx=Math.max(BEAM_SPOT,Math.exp(-Math.max(0,t-.06)/.22));
  return {sx,sy,light:warm(heatAt)*Math.exp(-t/1.1)*Math.min(40,1/(sx*sy))*Math.min(1,(POWER_DOWN-t)/2)};
}
function magnetOf(v,t){
  const o=x=>Math.max(0,(x-.7)/.3)**2,deep=(x,k)=>x*(1+k*o(x)),m=(v.magnet||0)/100,hand=m>0?1:0;
  // A hand holds it, so it wanders a little; where it is not, the mask keeps the field of where it rested.
  return {land:3.4*deep(m,2),bend:.012*deep(m,3),h:.32-.17*Math.min(m,.7)/.7-.06*o(m),
    x:MAGNET_REST[0]+hand*(.02*Math.sin(1.45*t)+.01*Math.sin(3.8*t+1)),y:MAGNET_REST[1]+hand*(.016*Math.sin(1.2*t+2)+.008*Math.sin(3.3*t))};
}
function faceOf(v,mg,kept,left,pw=null){
  const o=x=>Math.max(0,(x-.7)/.3)**2,deep=(x,k)=>x*(1+k*o(x)),h=(v.halation||0)/100,c=(v.converge||0)/100,p=(v.purity||0)/100,e=(v.eht||0)/100;
  const mask=v.mask|0;
  if(h<=0&&c<=0&&p<=0&&mg.land<=0&&kept<=0&&left<=0&&e<=0&&!pw&&!mask)return null;
  // EHT's size: the raster's growth for a white field (the dimming, and each line's width, scale with it).
  const k=.03/.7*deep(e,3);
  return {halation:[.10*deep(h,3),.12*deep(h,3),.07*(1+.8*o(h))],converge:mask===3?[0,0]:[.003*deep(c,3),.006*deep(c,3)],   // (a monochrome tube has one gun)
    purity:[.25*deep(p,3),.5*deep(p,3)],magnet:[mg.x,mg.y,mg.h,mg.bend],magnetLand:[mg.land,kept],keptAt:[...MAGNET_REST,keptHeight],
    degauss:left>0?[6*left,.02*left,.06*(clock-degaussAt)]:[0,0,0],
    eht:[k,pw?pw.light:1,pw?pw.sx:1,pw?pw.sy:1],ehtOn:e>0||pw?1:0,mask};
}
// Takes and stills: the picture at RENDER, with the tube's structure as RENDER's pixels can carry it, read back into a
// canvas of its own. It is what a take records and a still saves.
const takeCanvas=document.createElement('canvas'),takeCtx=takeCanvas.getContext?.('2d',{alpha:false});
function initGL(){
  const g=canvas.getContext('webgl',{antialias:false,alpha:false,preserveDrawingBuffer:true,depth:false});
  if(!g)throw Error('WebGL unavailable. Open the downloaded HTML in a WebGL-enabled browser.');
  const NO_FACE={purity:[0,0],magnet:[0,0,1,0],magnetLand:[0,0],keptAt:[0,0,1],degauss:[0,0,0],eht:[0,1,1,1],ehtOn:0,mask:0};
  function faceUniforms(us,f){
    const x=f||NO_FACE;g.uniform2f(us.purity,...x.purity);g.uniform4f(us.magnet,...x.magnet);g.uniform2f(us.magnetLand,...x.magnetLand);
    g.uniform3f(us.keptAt,...x.keptAt);g.uniform3f(us.degauss,...x.degauss);
    // (Without a unit for EHT's state, EHT does nothing; POWER still works.)
    g.uniform4f(us.eht,...(ehtUnit===null?[0,...x.eht.slice(1)]:x.eht));g.uniform1f(us.ehtOn,x.ehtOn);g.uniform1f(us.maskKind,x.mask);
  }
  function link(frag){
    const p=g.createProgram();
    for(const [type,src] of [[g.VERTEX_SHADER,assets.vert],[g.FRAGMENT_SHADER,frag]]){
      const shader=g.createShader(type);
      g.shaderSource(shader,src);g.compileShader(shader);
      if(!g.getShaderParameter(shader,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(shader));
      g.attachShader(p,shader);
    }
    g.bindAttribLocation(p,0,'pos');g.linkProgram(p);
    if(!g.getProgramParameter(p,g.LINK_STATUS))throw Error(g.getProgramInfoLog(p));
    return p;
  }
  const p=link(assets.frag);
  // The camera films the screen pass, which then draws into a texture on unit 4 instead of onto the canvas.
  const cam=link(assets.camera),cu={};
  const shown=['shown0','shown1','shown2','shown3'];
  for(const k of [...shown,'size','phase','rate','exposure','readout','scale','rot','offset','triads','lines','grilleGain','lineGain','density','frame',
    'filming','beat','beatRate','fieldNow','strobeMode','hits','duty','span','interlace','fieldGap','vector','upAt','vectorTau','stage','raw','rawLinear',
    'sweepPeriod','sweepShift','sweepBent','sweepTable','halo','halation','converge','aspect','purity','magnet','magnetLand','keptAt','degauss','eht','ehtOn','ehtState','maskKind','maskA','maskB','lag','lagPrior','lagCollect','irisOn','irisState'])
    cu[k]=g.getUniformLocation(cam,k);
  // The camera reads the set's pictures on units 8 to 11. Filming, it keeps the set's last four (ring), each with the
  // field it went up in, and films each camera frame once, when the last of its rows has closed, so every pass of the
  // beam it catches draws the picture the set showed then. Made on first use. A GPU with fewer than 12 units in all
  // films the set's picture as it is now, from unit 4.
  const many=g.getParameter(g.MAX_COMBINED_TEXTURE_IMAGE_UNITS)>=12,ring=[],spare=[];let filmedAt=-Infinity;
  g.useProgram(cam);shown.forEach((k,i)=>g.uniform1i(cu[k],many?8+i:4));
  // The set's sweep (signal.js) for the camera and the strobe: each row's delay under V BEND, on unit 12 where the GPU
  // has one (without it, the camera times the bent raster as the unbent one).
  const sweepUnit=12,sweepRows=g.getParameter(g.MAX_TEXTURE_IMAGE_UNITS)>sweepUnit&&g.getParameter(g.MAX_COMBINED_TEXTURE_IMAGE_UNITS)>sweepUnit?
    new Uint8Array(240):null;
  let sweepNow=null,sweepTex=null,sweepField=0;
  if(sweepRows){
    sweepTex=g.createTexture();g.activeTexture(g.TEXTURE0+sweepUnit);g.bindTexture(g.TEXTURE_2D,sweepTex);
    for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.LINEAR);
    for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
    g.texImage2D(g.TEXTURE_2D,0,g.LUMINANCE,240,1,0,g.LUMINANCE,g.UNSIGNED_BYTE,sweepRows.fill(128));
    g.uniform1i(cu.sweepTable,sweepUnit);
  }
  // The sweep's shift is from the start of the field its picture went up in (sweepField); the camera counts fields from
  // its frame's first (ref), the strobe from the current one. Locked, the timing is a locked set's whatever the count.
  function sweepUniforms(ref){
    const s=sweepNow,free=s&&s[0]!==1;
    g.uniform1f(cu.sweepPeriod,s?s[0]:1);g.uniform1f(cu.sweepShift,free?s[1]+sweepField-ref:0);g.uniform1f(cu.sweepBent,s&&s[2]>0&&sweepTex?1:0);
  }
  function forget(){for(const s of [...ring,...spare])g.deleteTexture(s.tex);ring.length=spare.length=0;filmedAt=-Infinity}
  function keep(at){
    let slot=ring.length>=4?ring.shift():spare.pop();
    g.activeTexture(g.TEXTURE0+6);
    if(!slot){
      slot={tex:g.createTexture()};g.bindTexture(g.TEXTURE_2D,slot.tex);
      for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.LINEAR);
      for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
      g.texImage2D(g.TEXTURE_2D,0,g.RGBA,W,H,0,g.RGBA,g.UNSIGNED_BYTE,null);
    }else g.bindTexture(g.TEXTURE_2D,slot.tex);
    g.bindFramebuffer(g.FRAMEBUFFER,film);g.copyTexSubImage2D(g.TEXTURE_2D,0,0,0,0,0,W,H);
    g.bindFramebuffer(g.FRAMEBUFFER,null);g.activeTexture(g.TEXTURE0);
    slot.at=at;ring.push(slot);
  }
  // RENDER's size: every pass but the glass draws at it. The set's picture (and SCAN's display) is drawn into film; the
  // camera's picture, or the strobed one, into frame; glass.frag draws whichever is shown onto the canvas at the
  // screen's device pixels, and at RENDER's for a take or a still (take()).
  let W=canvas.width,H=canvas.height;
  const film=g.createFramebuffer(),filmTexture=g.createTexture();let filmReady=false;
  const frameFb=g.createFramebuffer(),frameTex=g.createTexture();
  // The glass reads its picture on unit 7 (SCAN's this-frame sweeps, which SCAN binds again before it reads them).
  g.activeTexture(g.TEXTURE0+7);g.bindTexture(g.TEXTURE_2D,frameTex);
  for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.LINEAR);
  for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
  g.bindTexture(g.TEXTURE_2D,null);g.activeTexture(g.TEXTURE0);
  const glass=link(assets.glass),gu={};
  for(const k of ['frame','source','size','flip','tube','warped','curvature','triads','lines','grilleGain','lineGain','face','halo','halation','converge','aspect','purity','magnet','magnetLand','keptAt','degauss','eht','ehtOn','ehtState','maskKind','maskA','maskB'])
    gu[k]=g.getUniformLocation(glass,k);
  g.useProgram(glass);g.uniform1i(gu.frame,7);g.uniform1i(gu.halo,HALO_UNIT);
  g.useProgram(cam);g.uniform1i(cu.halo,HALO_UNIT);
  // HALATION's light (halo.frag), on a grid 90 texels high: the picture the face shows averaged in light, then spread
  // as the faceplate spreads it. The glass and the camera read one texel of it. Unit 5 is SCAN's, which binds its own
  // texture there before each use; nothing that draws into either grid samples unit 5.
  const haloProg=link(assets.halo),hu={};
  for(const k of ['frame','source','size','mode','halation','aspect','prior','ehtStep','irisPrior','irisFrames','irisStep'])hu[k]=g.getUniformLocation(haloProg,k);
  g.useProgram(haloProg);g.uniform1i(hu.frame,7);
  // EHT's state lives on unit 13, where the GPU has it (16 units on the iPad and most desktops).
  const ehtUnit=g.getParameter(g.MAX_TEXTURE_IMAGE_UNITS)>13&&g.getParameter(g.MAX_COMBINED_TEXTURE_IMAGE_UNITS)>13?13:null;
  if(ehtUnit!==null){g.uniform1i(hu.prior,ehtUnit);g.useProgram(glass);g.uniform1i(gu.ehtState,ehtUnit);g.useProgram(cam);g.uniform1i(cu.ehtState,ehtUnit)}
  // LAG: the tube camera's target, its charge in RAW and a second texture in turn (made the first time LAG films at a
  // size, in RAW's own format); the last frame's on lagUnit while this one is made. Without a fifteenth unit, no lag.
  const lagUnit=g.getParameter(g.MAX_TEXTURE_IMAGE_UNITS)>14&&g.getParameter(g.MAX_COMBINED_TEXTURE_IMAGE_UNITS)>14?14:null;
  if(lagUnit!==null){g.useProgram(cam);g.uniform1i(cu.lagPrior,lagUnit)}
  let rawFb2=null,rawTex2=null,lagSize='',lagNow=0,lagN=null,lagFresh=true;
  // AUTO IRIS: the light in the camera's view, from EHT's grid of the picture (made here when EHT is not up), and the
  // iris's state from it and from its own last (the halo program's mode 3, 1 x 1, two textures in turn), on irisUnit.
  // Without a sixteenth unit, no iris.
  const irisUnit=g.getParameter(g.MAX_TEXTURE_IMAGE_UNITS)>15&&g.getParameter(g.MAX_COMBINED_TEXTURE_IMAGE_UNITS)>15?15:null;
  if(irisUnit!==null){g.useProgram(haloProg);g.uniform1i(hu.irisPrior,irisUnit);g.useProgram(cam);g.uniform1i(cu.irisState,irisUnit)}
  let irisFbs=null,irisTexs=null,irisNow=0,irisAt=-Infinity,irisLive=false;
  let haloFbs=null,haloTex=null,haloSize=null;
  // EHT's measure and state, on the GPU (nothing is read back): the picture the face shows averaged in light on a grid
  // 64 x 40 (the halo program's mode 0: at 432p it reads every pixel's neighbourhood, so fine detail does not alias),
  // then the supply's state from it and from its own last (mode 2, 1 x 20, two textures in turn). The face reads the
  // newest on ehtUnit. The supply recovers over the time since the state was last made; after a gap (EHT turned up,
  // SCAN left) it starts from the picture as it is.
  let ehtFbs=null,ehtTexs=null,ehtNow=0,ehtAt=-Infinity;
  function ehtTarget(w,h,i){
    g.activeTexture(g.TEXTURE0+7);g.bindTexture(g.TEXTURE_2D,ehtTexs[i]);
    g.texImage2D(g.TEXTURE_2D,0,g.RGBA,w,h,0,g.RGBA,g.UNSIGNED_BYTE,i?Uint8Array.from({length:w*h*4},(_,j)=>j%4===0?128:j%4===3?255:0):null);   // no sag, no light yet
    for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,i?g.LINEAR:g.NEAREST);
    for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
    g.bindFramebuffer(g.FRAMEBUFFER,ehtFbs[i]);g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,ehtTexs[i],0);
  }
  function ehtGrid(src){
    if(ehtUnit===null)return false;
    if(!ehtFbs){
      ehtFbs=[0,1,2].map(()=>g.createFramebuffer());ehtTexs=[0,1,2].map(()=>g.createTexture());
      ehtTarget(EHT_COLS,EHT_GRID,0);ehtTarget(1,EHT_ROWS,1);ehtTarget(1,EHT_ROWS,2);ehtNow=1;
    }
    g.useProgram(haloProg);g.uniform2f(hu.source,W,H);
    g.activeTexture(g.TEXTURE0+ehtUnit);g.bindTexture(g.TEXTURE_2D,null);
    g.activeTexture(g.TEXTURE0+7);
    g.bindFramebuffer(g.FRAMEBUFFER,ehtFbs[0]);g.viewport(0,0,EHT_COLS,EHT_GRID);g.uniform2f(hu.size,EHT_COLS,EHT_GRID);g.uniform1f(hu.mode,0);
    g.bindTexture(g.TEXTURE_2D,src);g.drawArrays(g.TRIANGLE_STRIP,0,4);
    return true;
  }
  function ehtPass(src){
    if(!ehtGrid(src))return;
    const next=3-ehtNow;
    g.activeTexture(g.TEXTURE0+ehtUnit);g.bindTexture(g.TEXTURE_2D,ehtTexs[ehtNow]);g.activeTexture(g.TEXTURE0+7);
    g.bindFramebuffer(g.FRAMEBUFFER,ehtFbs[next]);g.viewport(0,0,1,EHT_ROWS);g.uniform2f(hu.size,1,EHT_ROWS);g.uniform1f(hu.mode,2);
    const since=clock-ehtAt;ehtAt=clock;
    g.uniform2f(hu.ehtStep,since>0&&since<.5?1-Math.exp(-since/EHT_TAU):1,Math.exp(-(240/EHT_ROWS)/EHT_LINES));
    g.bindTexture(g.TEXTURE_2D,ehtTexs[0]);g.drawArrays(g.TRIANGLE_STRIP,0,4);
    g.bindTexture(g.TEXTURE_2D,null);
    g.activeTexture(g.TEXTURE0+ehtUnit);g.bindTexture(g.TEXTURE_2D,ehtTexs[next]);ehtNow=next;
    g.activeTexture(g.TEXTURE0);g.bindFramebuffer(g.FRAMEBUFFER,null);g.viewport(0,0,W,H);g.useProgram(p);
  }
  // LAG's second target at this size (RAW's own format), and whether it can be drawn into.
  function lagTargets(){
    if(lagSize===W+'x'+H+rawLinear)return true;
    if(!rawFb2){rawFb2=g.createFramebuffer();rawTex2=g.createTexture()}
    g.activeTexture(g.TEXTURE0+lagUnit);g.bindTexture(g.TEXTURE_2D,rawTex2);
    for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.NEAREST);
    for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
    g.texImage2D(g.TEXTURE_2D,0,g.RGBA,W,H,0,g.RGBA,rawLinear?rawHalf.HALF_FLOAT_OES:g.UNSIGNED_BYTE,null);
    g.bindFramebuffer(g.FRAMEBUFFER,rawFb2);g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,rawTex2,0);
    const ok=g.checkFramebufferStatus(g.FRAMEBUFFER)===g.FRAMEBUFFER_COMPLETE;
    g.bindTexture(g.TEXTURE_2D,null);g.bindFramebuffer(g.FRAMEBUFFER,frameFb);
    lagSize=ok?W+'x'+H+rawLinear:'';lagNow=0;lagFresh=true;
    return ok;
  }
  // The iris's state for this frame, from the camera's last frame (src). eht: EHT's state is in use this frame (kept
  // bound); live: the iris ran last frame (if not, it starts where it stands at 0).
  function irisPass(src,v,eht,live){
    if(irisUnit===null||!ehtGrid(src))return false;
    if(eht){g.activeTexture(g.TEXTURE0+ehtUnit);g.bindTexture(g.TEXTURE_2D,ehtTexs[ehtNow])}
    if(!irisFbs){
      irisFbs=[g.createFramebuffer(),g.createFramebuffer()];irisTexs=[g.createTexture(),g.createTexture()];
      for(const i of [0,1]){
        g.activeTexture(g.TEXTURE0+7);g.bindTexture(g.TEXTURE_2D,irisTexs[i]);
        g.texImage2D(g.TEXTURE_2D,0,g.RGBA,1,1,0,g.RGBA,g.UNSIGNED_BYTE,new Uint8Array([128,0,128,0]));   // as before, still
        for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.NEAREST);
        for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
        g.bindFramebuffer(g.FRAMEBUFFER,irisFbs[i]);g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,irisTexs[i],0);
      }
    }
    const since=clock-irisAt,next=1-irisNow;irisAt=clock;
    g.useProgram(haloProg);
    g.activeTexture(g.TEXTURE0+irisUnit);g.bindTexture(g.TEXTURE_2D,irisTexs[irisNow]);
    g.activeTexture(g.TEXTURE0+7);g.bindTexture(g.TEXTURE_2D,ehtTexs[0]);
    g.bindFramebuffer(g.FRAMEBUFFER,irisFbs[next]);g.viewport(0,0,1,1);g.uniform2f(hu.size,1,1);g.uniform1f(hu.mode,3);
    // Camera frames since the last (a stall of the page's drawing is stepped frame by frame); half a second or more, it holds.
    g.uniform1f(hu.irisFrames,Math.min(32,Math.max(1,Math.round(since*v.fps))));
    g.uniform4f(hu.irisStep,!live?-1:since>0&&since<.5?since:0,...irisShape(v));
    g.drawArrays(g.TRIANGLE_STRIP,0,4);g.bindTexture(g.TEXTURE_2D,null);
    g.activeTexture(g.TEXTURE0+irisUnit);g.bindTexture(g.TEXTURE_2D,irisTexs[next]);irisNow=next;
    g.activeTexture(g.TEXTURE0);g.bindFramebuffer(g.FRAMEBUFFER,null);g.viewport(0,0,W,H);g.useProgram(p);
    return true;
  }
  function haloPass(src,face){
    const h=90,w=Math.max(1,Math.round(90*W/H));
    if(!haloFbs){haloFbs=[g.createFramebuffer(),g.createFramebuffer()];haloTex=[g.createTexture(),g.createTexture()]}
    if(haloSize!==w+'x'+h){
      haloSize=w+'x'+h;
      for(let i=0;i<2;i++){
        g.activeTexture(g.TEXTURE0+HALO_UNIT);g.bindTexture(g.TEXTURE_2D,haloTex[i]);
        g.texImage2D(g.TEXTURE_2D,0,g.RGBA,w,h,0,g.RGBA,g.UNSIGNED_BYTE,null);
        for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.LINEAR);
        for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
        g.bindFramebuffer(g.FRAMEBUFFER,haloFbs[i]);g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,haloTex[i],0);
      }
    }
    g.activeTexture(g.TEXTURE0+HALO_UNIT);g.bindTexture(g.TEXTURE_2D,null);
    g.useProgram(haloProg);g.viewport(0,0,w,h);g.uniform2f(hu.size,w,h);g.uniform1f(hu.aspect,W/H);g.uniform3f(hu.halation,...face.halation);
    g.activeTexture(g.TEXTURE0+7);
    // The average in light from the picture at RENDER, then the spread from the average.
    g.bindFramebuffer(g.FRAMEBUFFER,haloFbs[0]);g.bindTexture(g.TEXTURE_2D,src);g.uniform1f(hu.mode,0);g.uniform2f(hu.source,W,H);
    g.drawArrays(g.TRIANGLE_STRIP,0,4);
    g.bindFramebuffer(g.FRAMEBUFFER,haloFbs[1]);g.bindTexture(g.TEXTURE_2D,haloTex[0]);g.uniform1f(hu.mode,1);g.uniform2f(hu.source,w,h);
    g.drawArrays(g.TRIANGLE_STRIP,0,4);
    g.bindTexture(g.TEXTURE_2D,null);
    g.activeTexture(g.TEXTURE0+HALO_UNIT);g.bindTexture(g.TEXTURE_2D,haloTex[1]);g.activeTexture(g.TEXTURE0);
    g.bindFramebuffer(g.FRAMEBUFFER,null);g.viewport(0,0,W,H);g.useProgram(p);
  }
  // The camera's RAW picture (camera.frag): half float where the GPU draws into it, else 8 bits. It shares a unit
  // with the last of the set's pictures (or, with few units, the ring's copy unit): the demosaic reads only RAW.
  const rawFb=g.createFramebuffer(),rawTex=g.createTexture(),rawUnit=many?11:6;
  const rawHalf=g.getExtension('OES_texture_half_float'),rawDraws=g.getExtension('EXT_color_buffer_half_float')||g.getExtension('WEBGL_color_buffer_float');
  let rawLinear=false;
  g.activeTexture(g.TEXTURE0+rawUnit);g.bindTexture(g.TEXTURE_2D,rawTex);
  for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.NEAREST);
  for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
  g.useProgram(cam);g.uniform1i(cu.raw,rawUnit);
  g.activeTexture(g.TEXTURE0+4);g.bindTexture(g.TEXTURE_2D,filmTexture);
  for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.LINEAR);
  for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
  g.useProgram(p);
  const quad=g.createBuffer();g.bindBuffer(g.ARRAY_BUFFER,quad);
  g.bufferData(g.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),g.STATIC_DRAW);
  g.vertexAttribPointer(0,2,g.FLOAT,false,0,0);g.enableVertexAttribArray(0);
  const uniforms={};
  for(const k of [...controls,'size','look','frameStep','clock','shape','tex','history','decoded','composite','signal','frameNo'])uniforms[k]=g.getUniformLocation(p,k);
  const u=uniforms;
  for(let i=0;i<4;i++){
    g.activeTexture(g.TEXTURE0+i);g.bindTexture(g.TEXTURE_2D,g.createTexture());
    for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.LINEAR);
    for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
  }
  const bent=receiverThread(), field=document.createElement('canvas');let bentRun=false;
  field.width=512;field.height=288;
  const pixels=field.getContext('2d',{alpha:false,willReadFrequently:true});
  g.uniform1i(u.decoded,2);
  g.activeTexture(g.TEXTURE0+2);
  g.texImage2D(g.TEXTURE_2D,0,g.RGBA,512,288,0,g.RGBA,g.UNSIGNED_BYTE,null);
  // The composite signal chain: the source at 752 x 240 in, the decoded television picture out on texture 3.
  const chain=signalThread(),raster=document.createElement('canvas');
  // A field the thread was too busy to take at a draw waits here (its knobs, effect time and faults, as read at that
  // draw) and is sent the moment the thread is free, from the source as it is then, so a thread a little slower than a
  // draw returns about a field a draw, not one every other draw. Only the latest waits, and only while fields take
  // longer than a draw to come back: a quicker thread that is busy at a draw (rarely) skips it, as before.
  let waiting=null;
  chain.onfree=()=>{
    const q=waiting;waiting=null;if(!q||!run||$('fieldQueue').value!=='1'||model.bypass||!model.current().wet)return;
    rasterPixels.drawImage(base,0,0,752,240);
    let b=null;
    if(q.bus&&bus.on){frameInto(bPixels,bus.item,base.width,base.height,752,240);b=bPixels.getImageData(0,0,752,240).data}
    // The RF gap goes with the field read at the draw it was due at (as ON TIME pairs it with that draw's carrier); one
    // that came after waits for the next draw.
    chain.submit(rasterPixels.getImageData(0,0,752,240).data,q.sv,q.t,q.g,b);if(retune===q.g.gap)retune=0;
  };
  raster.width=752;raster.height=240;
  const rasterPixels=raster.getContext('2d',{alpha:false,willReadFrequently:true});
  g.uniform1i(u.composite,3);
  g.activeTexture(g.TEXTURE0+3);
  g.texImage2D(g.TEXTURE_2D,0,g.RGBA,chain.width,chain.height,0,g.RGBA,g.UNSIGNED_BYTE,null);
  g.uniform1i(u.tex,0);g.uniform1i(u.history,1);
  // SCAN's vector display, with its own phosphor on unit 5.
  const scan=scanDisplay(g,quad);g.useProgram(p);
  // SYNTH (synth.frag): drawn into the top left of the canvas at the source picture's size, and copied from there into
  // the source canvas (A) and B's raster, as a clip's frame is drawn into them. Where the screen's buffer is smaller
  // than the picture by more than a tenth it is drawn and copied a cell at a time (the whole picture's viewport placed
  // so the cell lands at the top left), so it is not softer than a clip; within a tenth it is drawn at the buffer's size
  // and scaled up, in one copy (WebKit takes a snapshot of the whole buffer for each copy: in a 759 x 427 buffer at 432p,
  // four cells cost it 14 ms a draw against 8). The screen pass then draws over the whole canvas, as it does at
  // every draw. One program, linked when SYNTH is first drawn, and no texture: no second canvas or context. A browser
  // that cannot build it says so, and the set goes back to CLUB66.
  let synthProg=null;const su={};
  function synthDraw(v,dt,clean){
    if(synthProg===false)return;
    if(!synthProg){
      try{synthProg=link(assets.synth)}catch(e){
        synthProg=false;$('synth').disabled=true;
        if(bus.item===synth){dropB();$('bSource').value='none'}
        if(media===synth)swap(card,'','CLUB66 / 14',false);
        $('bSource').querySelector?.('option[value="synth"]')?.remove();
        if(channels.includes('synth')){channels.splice(channels.indexOf('synth'),1);nextChannel=0;$('channel').disabled=!channels.length}
        return note('SYNTH is not available in this browser: '+String(e.message||e).slice(0,80));
      }
      for(const k of ['size','phase','drift','turn','zoom','osc','crossed','field','shape'])su[k]=g.getUniformLocation(synthProg,'s_'+k);
    }
    // B is drawn only when it can be seen: not on the clean picture.
    const toA=media===synth,toB=bus.on&&bus.item===synth&&!clean;
    if(!toA&&!toB)return;
    const bw=base.width,bh=base.height,[dw,dh]=bufferSize(),s=Math.min(1,dw/bw||1,dh/bh||1),one=s>=.9;
    const cw=one?bw:Math.min(bw,dw),ch=one?bh:Math.min(bh,dh),k=synthMove.step(v,heard,beatPosition(),dt);
    try{
      g.bindFramebuffer(g.FRAMEBUFFER,null);g.useProgram(synthProg);
      g.uniform2f(su.size,bw,bh);g.uniform1f(su.phase,k.phase);g.uniform2f(su.drift,...k.drift);g.uniform1f(su.turn,k.turn);
      g.uniform1f(su.zoom,k.zoom);g.uniform4f(su.osc,...k.osc);g.uniform1f(su.crossed,k.crossed);g.uniform3f(su.field,...k.field);
      g.uniform4f(su.shape,...k.shape);
      for(let y=0;y<bh;y+=ch)for(let x=0;x<bw;x+=cw){
        const w=Math.min(cw,bw-x),h=Math.min(ch,bh-y),f=one?s:1,sw=Math.floor(w*f),sh=Math.floor(h*f);
        g.viewport(-x||0,(dh||bh)-Math.floor(bh*f)+y,Math.floor(bw*f),Math.floor(bh*f));g.drawArrays(g.TRIANGLE_STRIP,0,4);
        if(toA)ctx.drawImage(canvas,0,0,sw,sh,x,y,w,h);
        if(toB)bPixels.drawImage(canvas,0,0,sw,sh,x*752/bw,y*240/bh,w*752/bw,h*240/bh);
      }
    }finally{g.viewport(0,0,W,H);g.useProgram(p)}
    if(toA)sourceFX();
  }
  g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL,true);
  function resize(){
    waiting=null;   // the source is redrawn at its new size at the next draw: a field waiting would be sent from a blank one
    // RENDER sets the short side (216p to 1080p); FORMAT the shape. Sides are kept even for the video encoders. The
    // source picture the set is fed is drawn at most 720 lines: what the signal carries is far less, and copying a
    // larger picture to the GPU each frame costs Safari most of a frame.
    const short=+$('resolution').value*9/16,[a,b]=($('format').value||'16:9').split(':').map(Number);
    const even=x=>2*Math.round(x/2),fed=Math.min(short,720);
    W=a>=b?even(short*a/b):short;H=a>=b?short:even(short*b/a);
    base.width=a>=b?even(fed*a/b):fed;base.height=a>=b?fed:even(fed*b/a);
    canvas.style.aspectRatio=W+'/'+H;canvas.style.setProperty('--ar',W/H);
    canvas.classList?.toggle('tall',a<b*1.5);
    g.viewport(0,0,W,H);g.uniform2f(u.size,W,H);
    g.activeTexture(g.TEXTURE1);
    // The history frame is copied from film (RGBA); kept as RGB, which the shader reads (.rgb only).
    g.texImage2D(g.TEXTURE_2D,0,g.RGB,W,H,0,g.RGB,g.UNSIGNED_BYTE,null);
    g.activeTexture(g.TEXTURE0+4);
    g.texImage2D(g.TEXTURE_2D,0,g.RGBA,W,H,0,g.RGBA,g.UNSIGNED_BYTE,null);
    g.activeTexture(g.TEXTURE0+7);
    g.bindTexture(g.TEXTURE_2D,frameTex);g.texImage2D(g.TEXTURE_2D,0,g.RGBA,W,H,0,g.RGBA,g.UNSIGNED_BYTE,null);
    g.bindFramebuffer(g.FRAMEBUFFER,frameFb);g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,frameTex,0);
    g.clearColor(0,0,0,1);g.clear(g.COLOR_BUFFER_BIT);
    g.bindTexture(g.TEXTURE_2D,null);g.bindFramebuffer(g.FRAMEBUFFER,null);
    // The camera's pictures are made again, at this size, when it next films; its RAW picture now.
    forget();
    g.activeTexture(g.TEXTURE0+rawUnit);g.bindTexture(g.TEXTURE_2D,rawTex);g.bindFramebuffer(g.FRAMEBUFFER,rawFb);
    rawLinear=!!(rawHalf&&rawDraws);
    for(const half of rawLinear?[true,false]:[false]){
      g.texImage2D(g.TEXTURE_2D,0,g.RGBA,W,H,0,g.RGBA,half?rawHalf.HALF_FLOAT_OES:g.UNSIGNED_BYTE,null);
      g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,rawTex,0);
      rawLinear=half;if(g.checkFramebufferStatus(g.FRAMEBUFFER)===g.FRAMEBUFFER_COMPLETE)break;
    }
    g.bindFramebuffer(g.FRAMEBUFFER,null);g.activeTexture(g.TEXTURE0);
    g.bindFramebuffer(g.FRAMEBUFFER,film);
    g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,filmTexture,0);
    filmReady=g.checkFramebufferStatus(g.FRAMEBUFFER)===g.FRAMEBUFFER_COMPLETE;
    g.bindFramebuffer(g.FRAMEBUFFER,frameFb);filmReady=filmReady&&g.checkFramebufferStatus(g.FRAMEBUFFER)===g.FRAMEBUFFER_COMPLETE;
    g.bindFramebuffer(g.FRAMEBUFFER,null);
    if(!filmReady)note('This browser cannot render the camera stage.');
    scan.resize(W,H);g.useProgram(p);g.viewport(0,0,W,H);
    fit();clearTrail();
  }
  // The screen's backing store is its size in device pixels, so the browser shows glass.frag's pixels one for one; at
  // most 3840 x 2160 (beyond that, scaled down to it). Without the frame stores, the canvas is RENDER's size.
  let device=null,screenGain=null,shownNow={tex:filmTexture,tube:0,warped:0,curvature:0},glassUp=false;
  // The canvas's buffer, as the browser gave it (it may give less than asked for).
  const bufferSize=()=>[+g.drawingBufferWidth||canvas.width,+g.drawingBufferHeight||canvas.height];
  function fit(){
    let w=W,h=H;
    if(filmReady){
      const r=canvas.getBoundingClientRect?.(),dpr=window.devicePixelRatio||1;
      // The browser's own count of device pixels where it gives one (exact); else the box by the pixel ratio. Where the two
      // disagree by more than rounding (an emulated pixel ratio), the ratio's.
      if(r&&r.width>0&&r.height>0){w=Math.round(r.width*dpr);h=Math.round(r.height*dpr)}
      if(device&&Math.abs(device[0]-w)<=2&&Math.abs(device[1]-h)<=2)[w,h]=device;
      // OUTPUT open: its window's picture, in its device pixels; the preview is the browser's scaled copy of that.
      if(output.size)[w,h]=output.size;
      const over=Math.sqrt(w*h/(3840*2160));if(over>1){w=Math.round(w/over);h=Math.round(h/over)}
    }
    screenGain=gains(w,h);
    // A new size clears the buffer: the glass draws the picture again at once (film and frame still hold it), or it
    // would show black until the next frame, and a paused set would lose its trails to a redraw.
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;if(glassUp)glassDraw(...bufferSize(),screenGain);else dirty=true}
  }
  if(window.ResizeObserver){
    const watch=new ResizeObserver(es=>{const d=es[es.length-1]?.devicePixelContentBoxSize?.[0];device=d?[d.inlineSize,d.blockSize]:null;fit()});
    try{watch.observe(canvas,{box:'device-pixel-content-box'})}catch{watch.observe(canvas)}
  }
  // A new pixel ratio (the window moved to another screen, or zoom) leaves the CSS size as it was: WebKit's observer has
  // no device pixels to see it by.
  (function ratio(){window.matchMedia?.('(resolution: '+(window.devicePixelRatio||1)+'dppx)')?.addEventListener?.('change',()=>{fit();ratio()},{once:true})})();
  // The tube's structure at the pitch of the pixels it is drawn at: w x h across the picture. DENSITY sets how much
  // of it shows (glass.frag).
  function gains(w,h){
    const tri=TRIADS*W/H*9/16,ft=tri/w,fl=LINES/h;
    const box=f=>(Math.abs(f)<1e-4?1:Math.sin(Math.PI*f)/(Math.PI*f))*Math.min(1,Math.max(0,(.42-f)/.08));
    const keep=(fx,fy)=>box(Math.abs(fx)/w)*box(Math.abs(fy)/h);
    return {triads:tri,grille:[1,2,3].map(k=>MASK_SHOWN*2*Math.exp(-2*Math.PI**2*k*k*STRIPE*STRIPE)*box(k*ft)),lines:[1,2].map(k=>LINES_SHOWN*box(k*fl)),
      masks:[null,maskShape(1,W/H,keep,MASK_SHOWN),maskShape(2,W/H,keep,MASK_SHOWN)]};
  }
  // What the glass shows: the picture (film, or frame), and the tube's structure over it.
  // x, y: where the picture's corner falls (a take is drawn a cell at a time; see take()). target: the screen, or the
  // take's own framebuffer drawn upside down (flip) to be read back top row first.
  function glassDraw(w,h,gain,x=0,y=0,target=null,flip=0){
    g.bindFramebuffer(g.FRAMEBUFFER,target);g.viewport(x,y,w,h);g.useProgram(glass);g.uniform1f(gu.flip,flip);
    g.activeTexture(g.TEXTURE0+7);g.bindTexture(g.TEXTURE_2D,shownNow.tex);
    g.uniform2f(gu.source,W,H);g.uniform2f(gu.size,w,h);
    g.uniform1f(gu.tube,shownNow.tube);g.uniform1f(gu.warped,shownNow.warped);g.uniform1f(gu.curvature,shownNow.curvature);
    g.uniform1f(gu.triads,gain.triads);g.uniform1f(gu.lines,LINES);g.uniform3f(gu.grilleGain,...gain.grille);g.uniform2f(gu.lineGain,...gain.lines);
    const f=shownNow.face;
    g.uniform1f(gu.face,f?1:0);g.uniform3f(gu.halation,...(f?f.halation:[0,0,0]));g.uniform2f(gu.converge,...(f?f.converge:[0,0]));g.uniform1f(gu.aspect,W/H);faceUniforms(gu,f);
    {const ms=gain.masks[f?.mask]||null;g.uniform4f(gu.maskA,...(ms?ms.a:[0,0,0,0]));g.uniform4f(gu.maskB,...(ms?ms.b:[0,0,0,0]))}
    if(f&&f.halation[0]>0){g.activeTexture(g.TEXTURE0+HALO_UNIT);g.bindTexture(g.TEXTURE_2D,haloTex[1]);g.activeTexture(g.TEXTURE0+7)}
    g.drawArrays(g.TRIANGLE_STRIP,0,4);
    g.bindTexture(g.TEXTURE_2D,null);g.activeTexture(g.TEXTURE0);
    g.viewport(0,0,W,H);g.useProgram(p);
  }
  // A take's frame or a still into takeCanvas, at RENDER with RENDER's grille and lines. It is drawn into the screen's
  // own drawing buffer and copied across on the GPU, then the screen's picture drawn over it: in WebKit a read back to
  // the CPU and up again cost 29 ms a frame at 1080p. A take larger than the buffer is cut into cells, as many to a
  // page as the buffer holds: WebKit copies from a snapshot of the whole buffer (7 ms at 1536 x 864), one per page.
  let pages=null;
  function layout(cw,ch){
    if(pages?.key===[W,H,cw,ch].join())return pages;
    let best=null;
    for(let kx=Math.ceil(W/cw);kx<Math.ceil(W/cw)+5;kx++)for(let ky=Math.ceil(H/ch);ky<Math.ceil(H/ch)+5;ky++){
      const a=Math.ceil(W/kx),b=Math.ceil(H/ky),per=Math.floor(cw/a)*Math.floor(ch/b),n=Math.ceil(kx*ky/per);
      if(per&&(!best||n<best.n||n===best.n&&kx*ky<best.kx*best.ky))best={n,kx,ky,a,b,across:Math.floor(cw/a),per};
    }
    if(!best)return pages={key:[W,H,cw,ch].join(),n:Infinity,list:[]};
    const list=[];
    for(let j=0;j<best.ky;j++)for(let i=0;i<best.kx;i++){
      const k=list.length%best.per,tx=i*best.a,ty=j*best.b;
      list.push({page:Math.floor(list.length/best.per),tx,ty,tw:Math.min(best.a,W-tx),th:Math.min(best.b,H-ty),bx:k%best.across*best.a,by:Math.floor(k/best.across)*best.b});
    }
    return pages={key:[W,H,cw,ch].join(),n:best.n,list};
  }
  // Past three pages (a large take in a small window) a read back costs less: the take is drawn into its own
  // framebuffer and read to the CPU (about 29 ms at 1080p in WebKit, 6 ms in Chrome).
  let takeFb=null,takeTex=null,takeData=null,takeSize='';
  function readTake(gain){
    if(!takeFb){takeFb=g.createFramebuffer();takeTex=g.createTexture()}
    if(takeSize!==W+'x'+H){
      g.activeTexture(g.TEXTURE0+7);g.bindTexture(g.TEXTURE_2D,takeTex);
      g.texImage2D(g.TEXTURE_2D,0,g.RGBA,W,H,0,g.RGBA,g.UNSIGNED_BYTE,null);
      for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.NEAREST);
      for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
      g.bindFramebuffer(g.FRAMEBUFFER,takeFb);g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,takeTex,0);
      g.bindTexture(g.TEXTURE_2D,null);g.activeTexture(g.TEXTURE0);takeSize=W+'x'+H;
    }
    if(takeData?.width!==W||takeData?.height!==H)takeData=takeCtx.createImageData(W,H);
    glassDraw(W,H,gain,0,0,takeFb,1);
    g.bindFramebuffer(g.FRAMEBUFFER,takeFb);g.readPixels(0,0,W,H,g.RGBA,g.UNSIGNED_BYTE,new Uint8Array(takeData.data.buffer));
    g.bindFramebuffer(g.FRAMEBUFFER,null);takeCtx.putImageData(takeData,0,0);
  }
  function take(){
    if(!takeCtx)return;
    if(takeCanvas.width!==W||takeCanvas.height!==H){takeCanvas.width=W;takeCanvas.height=H}
    if(!filmReady){takeCtx.drawImage(canvas,0,0,W,H);return}
    const [cw,ch]=bufferSize(),gain=gains(W,H),{n,list}=layout(cw,ch);
    if(!(n<=3))readTake(gain);
    else{
      g.enable(g.SCISSOR_TEST);
      for(let page=0;page<n;page++){
        const cells=list.filter(c=>c.page===page);
        // Each cell: the whole take's viewport, placed so this cell of it lands at its place in the buffer (GL counts rows up).
        for(const c of cells){g.scissor(c.bx,ch-c.by-c.th,c.tw,c.th);glassDraw(W,H,gain,c.bx-c.tx,ch-H+c.ty-c.by)}
        for(const c of cells)takeCtx.drawImage(canvas,c.bx,c.by,c.tw,c.th,c.tx,c.ty,c.tw,c.th);
      }
      g.disable(g.SCISSOR_TEST);
    }
    glassDraw(cw,ch,screenGain);glassUp=true;
  }
  function draw(dt){
    const scene=model.current(),current=animated(moved(scene),dt);
    const held=c=>hit?{...c,bend:Math.max(64,c.bend),syncAmt:100,chroma:100,noiseAmt:84,drive:85,amount:Math.max(64,c.amount),feedback:Math.max(78,c.feedback),timebase:Math.max(70,c.timebase)}:c;
    const v=faceOff?{...held(current),...faceAtRest}:held(current),clean=model.bypass||scene.wet===0;
    if(media===synth||bus.on&&bus.item===synth)synthDraw(current,dt,clean);
    g.activeTexture(g.TEXTURE0);
    g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,base);
    g.uniform1i(u.look,looks.indexOf(v.name));g.uniform1i(u.shape,v.shape);
    const valid=historyValid&&!clean&&dt>0&&dt<=.125;
    const step=clamp(dt*30,.5,3.75);
    fxTime+=dt*v.speed/50;
    // SIGNAL LOSS and CH +: the carrier is gone for 0.3 s and returns over 0.14 s. The receiver keeps running for
    // 1.5 s after any fault so the relock is seen; with no fault set it stands down and looks see the clean source.
    const rf=clamp((clock-lossAt-.3)/.14,0,1),momentary=fault.roll||fault.tear||fault.track||rf<1||retune>0||
      Object.keys(hitKeys).some(k=>current[k]>0);
    if(momentary)signalUntil=clock+1.5;
    // The chain's field comes back a tick later from its thread, so its knobs (the LFOs and motion lanes on them, TAKE's
    // fader, COLOUR's step) are read for the beat it is shown on, as the strobe is drawn for it. A field that waits for
    // the thread (busy, and slower than a draw) is shown a tick later again, so its knobs are read two ticks ahead.
    // FIELDS on +1 FRAME (off by default) lets a field wait: a thread slower than a draw then returns about a field a
    // draw instead of one every other draw, each shown a tick later than ON TIME shows its field.
    const waits=chain.threaded&&dt>0&&chain.busy&&chain.trip>1000*dt&&$('fieldQueue').value==='1';
    const ahead=chain.threaded&&dt>0?bpmNow()/60*dt*(waits?2:1):0;
    const sv=routed(ahead?held(audioMod(moved(scene,ahead))):v);
    // COLOUR's sequencer: steps a beat for each setting of STEP, from the beat grid, TAP, BPM or clock.
    const perBeat=[0,.25,.5,1,2,4][v.colourRate]||0;
    sv.colourStep=perBeat?(beatPosition()+ahead)*perBeat:0;sv.colourRate=perBeat*bpmNow()/60;
    if(bus.on)faderNow();
    sv.fader=bus.on?bus.take?bus.take.from+(bus.take.to-bus.take.from)*clamp((beatPosition()+ahead-bus.take.start)/4,0,1):bus.fader:0;
    sv.bMode=bus.mode;sv.aspect=W/H;
    // H AUDIO and V AUDIO: the track's waveform for the yoke, while a track plays.
    sv.audio=!clean&&(sv.hAudio>0||sv.vAudio>0)?yokeAudio():null;
    // An LFO swinging a signal fault keeps the chain running through its zero crossings, so the chain is not reset.
    // (SHARPNESS, the set's own peaking, needs the chain as a fault does.)
    const faults=['timebase','snow','weakSync','ghost','hum','tracking','crease','framesync','interference','bend','vbend','tapeNoise','tapeSpeed','deviation','colourMix','shuttle','sharpness','bentSignal','rfBeat'];
    // The set's own oscillators turned past where they hold (V HOLD below -15, where it runs faster than the fields, or
    // past 70; H HOLD past 70) break the picture by themselves, as a fault does, and the chain runs on 1.5 s after they
    // come back (a knob, LFO or motion lane swinging them in and out does not reset it).
    const unheld=sv.vhold<-15||sv.vhold>70||sv.hhold>70;
    if(unheld)signalUntil=clock+1.5;
    const live=!clean&&(momentary||clock<signalUntil||faults.some(k=>sv[k]>0)||sv.killer===3||unheld||bus.on||!!sv.audio||!!sv.shuttle||
      Object.values(lfos).some(l=>l.on&&l.depth>0&&faults.includes(l.target))||
      motion.state==='playing'&&motion.lanes.some(k=>faults.includes(k)||Object.hasOwn(hitKeys,k)||(k==='hAudio'||k==='vAudio')&&soundOn()));
    let screen=null,fresh=false;
    // A long draw (a stall) is not the next draw's distance: the lead is at most a draw at 20 a second.
    leadBeats=live?Math.min(ahead,bpmNow()/60*.05*(waits?2:1)):0;
    if(live){
      if(!chain.busy){
        rasterPixels.drawImage(base,0,0,752,240);
        let b=null;
        if(bus.on){frameInto(bPixels,bus.item,base.width,base.height,752,240);b=bPixels.getImageData(0,0,752,240).data}
        chain.submit(rasterPixels.getImageData(0,0,752,240).data,sv,fxTime,{...fault,rf,gap:retune},b);retune=0;waiting=null;
      }else if(waits)waiting={sv,t:fxTime,g:{...fault,rf,gap:retune},bus:bus.on};
      const decoded=chain.take();screen=decoded.screen;fresh=decoded.fresh;sweepNow=decoded.sweep;
      if(fresh)sweepField=Math.ceil(FIELD_RATE*clock-1e-6);
      if(fresh&&sweepTex&&sweepNow&&sweepNow[2]>0){
        for(let r=0;r<240;r++)sweepRows[r]=Math.max(0,Math.min(255,Math.round(128+sweepNow[3+r])));
        g.activeTexture(g.TEXTURE0+sweepUnit);
        g.texSubImage2D(g.TEXTURE_2D,0,0,0,240,1,g.LUMINANCE,g.UNSIGNED_BYTE,sweepRows);
      }
      if(fresh){
        g.activeTexture(g.TEXTURE0+3);
        g.texSubImage2D(g.TEXTURE_2D,0,0,0,chain.width,chain.height,g.RGBA,g.UNSIGNED_BYTE,new Uint8Array(screen.buffer));
      }
    }else{chain.reset();sweepNow=null;waiting=null}
    // Until the first field of a run is back, looks see the source.
    g.uniform1f(u.signal,screen?1:0);
    // BENT TV's circuit is fed the decoded picture while the chain runs, otherwise the source.
    if(v.name==='RECEIVER'&&!clean){
      const input=()=>{pixels.drawImage(base,0,0,512,288);return pixels.getImageData(0,0,512,288).data};
      if(!bentRun){bentRun=true;screen?bent.start(screen.slice(),chain.width,chain.height,v,fxTime):bent.start(input(),512,288,v,fxTime)}
      else if(!bent.busy){
        if(screen){if(fresh)bent.submit(screen.slice(),chain.width,chain.height,v,fxTime)}
        else bent.submit(input(),512,288,v,fxTime);
      }
      const out=bent.take();
      if(out.fresh){
        g.activeTexture(g.TEXTURE0+2);
        g.texSubImage2D(g.TEXTURE_2D,0,0,0,512,288,g.RGBA,g.UNSIGNED_BYTE,new Uint8Array(out.picture.buffer));
      }
    }else bentRun=false;
    const filmed=!clean&&v.camera>0&&filmReady,scanning=!clean&&v.scan>0&&scan.ready;
    // The final pass (camera.frag) films the set, or shows it with the strobe on its beam. On SCAN's display the strobe
    // acts on the display's own beam (scan.js), and its phosphor holds the light.
    const strobing=!clean&&strobe.on&&strobe.mode in strobeModes,final=filmReady&&(filmed||(strobing&&!scanning));
    const woven=filmed&&v.interlace>0;
    g.bindFramebuffer(g.FRAMEBUFFER,filmReady?film:null);
    g.uniform1f(u.clock,fxTime);
    // The loops' random rounding changes every frame, whatever SPEED (a still picture redraws the same).
    if(dt>0)frameNo=(frameNo+1)%4096;g.uniform1f(u.frameNo,frameNo);
    g.uniform1f(u.frameStep,step);
    for(const k of controls)if(k!=='speed'&&!Object.hasOwn(synthRanges,k))g.uniform1f(u[k],v[k]/(['hue','segments'].includes(k)?1:100));
    // FB GAIN acts once a pass: a still picture's redraws (and the first frame of a run) make none.
    if(!(dt>0))g.uniform1f(u.fbGain,0);
    g.uniform1f(u.wet,clean?0:v.wet/100);
    g.uniform1f(u.feedback,valid?Math.pow(.986*v.feedback/100,step):0);
    // The loop holds nothing until the set has drawn a frame; paused, it keeps what it holds. TRAIL 100 holds; below,
    // the loop's time constant runs from 0.1 s (0) to 10 s (99).
    g.uniform1f(u.paint,historyValid&&!clean&&v.paint>0?1:0);g.uniform1f(u.keyInvert,v.keyInvert);
    g.uniform1f(u.trail,v.trail>=100?1:Math.exp(-dt/(.1*Math.pow(100,v.trail/100))));
    g.uniform1f(u.decay,valid?Math.pow(.78*v.decay/100,step):0);
    g.drawArrays(g.TRIANGLE_STRIP,0,4);
    g.activeTexture(g.TEXTURE1);
    // Overwrite the previous texture even on bypass.
    // The trail is the set's own picture: copied from the screen pass, before the camera.
    g.copyTexSubImage2D(g.TEXTURE_2D,0,0,0,0,0,W,H);
    historyValid=!clean;
    // SCAN redraws the set's picture, just copied to unit 1, as a vector display where the screen pass drew it. Its
    // phosphor starts dark when SCAN comes on or the picture starts again.
    if(scanning){
      if(!scanned)scan.clear();
      // The strobe over this frame; paused, over the last 64 fields (about a second), and before them its long-run share.
      const now=beatPosition(),span=dt>0?dt:63.5/FIELD_RATE;
      // The field the beam is in at the end of the frame times each sweep's passes, strobing or not.
      scan.draw(filmReady?film:null,v,dt,{...strobing?{mode:strobeModes[strobe.mode],hits:strobe.hits,duty:strobe.duty}:{mode:-1,hits:1,duty:0},
        beat:now,rate:bpmNow()/60,field:(FIELD_RATE*clock)%1,fieldRate:FIELD_RATE,span});
      g.useProgram(p);
    }
    scanned=scanning;
    // This picture goes up at the next vertical sync. Running, the camera films the newest frame that has closed before
    // then, from the pictures the set showed, and holds it on the canvas until the next one closes; that is a frame or
    // two behind the set, as a camera's readout is. Paused, just turned on or resized, every pass sees the picture as
    // it is now. The ring starts again when the clock is not moving forward.
    const field=Math.ceil(FIELD_RATE*clock-1e-6),moving=filmed&&many&&run&&dt>0;
    if(!moving||(ring.length&&ring[ring.length-1].at>field)){spare.push(...ring);ring.length=0;filmedAt=-Infinity}
    if(!filmed&&ring.length+spare.length)forget();
    const n=moving&&ring.length?frameDone(v,field):null,due=n===null||n/v.fps>filmedAt+1e-9;
    if(!filmed||!(v.lag>0)||lagUnit===null)lagFresh=true;
    // The face: HALATION, CONVERGE, PURITY and MAGNET, the set's own (kept across looks), and what its mask keeps;
    // seen by the camera or shown by the glass.
    // The magnet is at the set's glass, so it acts where the set's face is shown (not in BYPASS, not on SCAN's display).
    const mg=magnetOf(v,clock);
    if(!clean&&!scanning&&MASK_KEEPS*mg.land>maskKept){maskKept=MASK_KEEPS*mg.land;keptHeight=mg.h}
    const left=faceOff?0:degaussLeft(),face=clean?null:faceOf(v,mg,faceOff?0:maskKept+degaussFrom*left,left,powerOf());
    // AUTO IRIS starts again (where it stands at 0) whenever it has not been filming with the camera.
    if(!filmed||!(v.iris>0))irisLive=false;
    if(final&&due){
      // The halo of the newest picture the camera films (as it is now, where it films only that), and EHT's measure.
      const newest=many&&n!==null&&ring.length?ring[ring.length-1].tex:filmTexture;
      if(filmed&&face&&face.halation[0]>0)haloPass(newest,face);
      if(filmed&&!scanning&&face&&v.eht>0)ehtPass(newest);
      // AUTO IRIS: driven by the camera's last frame, which frameTex holds until the camera draws this one.
      const iris=filmed&&v.iris>0&&irisPass(frameTex,v,!scanning&&!!face&&v.eht>0&&ehtUnit!==null,irisLive);irisLive=iris;
      g.bindFramebuffer(g.FRAMEBUFFER,frameFb);
      g.useProgram(cam);
      const m=cameraModel(v,n===null?clock:n/v.fps,W,H),bpm=bpmNow(),now=beatPosition();
      // The pictures, oldest first, and the field each went up in, counted from the field the frame starts in.
      const pictures=n===null?[{tex:filmTexture}]:ring,origin=Math.floor(FIELD_RATE*m.start);
      if(many)for(let i=0;i<4;i++){g.activeTexture(g.TEXTURE0+8+i);g.bindTexture(g.TEXTURE_2D,pictures[Math.min(i,pictures.length-1)].tex)}
      g.uniform3f(cu.upAt,...[1,2,3].map(i=>i<pictures.length?pictures[i].at-origin:1e4));
      if(n!==null)filmedAt=n/v.fps;
      g.uniform2f(cu.size,W,H);
      for(const k of ['phase','rate','exposure','readout','scale','triads','lines','density','frame'])g.uniform1f(cu[k],m[k]);
      // SCAN's display has no mask and no raster lines; its phosphor's time constants are PERSIST's, by colour.
      if(scanning)g.uniform1f(cu.density,0);
      g.uniform1f(cu.vector,scanning?1:0);
      const kind=scanPhosphors[v.scanPhosphor|0]||scanPhosphors[0];
      g.uniform3f(cu.vectorTau,...scanCameraTaus(kind,v.scanPersist));
      g.uniform2f(cu.rot,...m.rot);g.uniform2f(cu.offset,...m.offset);
      g.uniform3f(cu.grilleGain,...m.grilleGain);g.uniform2f(cu.lineGain,...m.lineGain);g.uniform4f(cu.maskA,...m.maskA);g.uniform4f(cu.maskB,...m.maskB);
      g.uniform1f(cu.filming,filmed?1:0);g.uniform1f(cu.irisOn,iris?1:0);g.uniform1f(cu.interlace,woven?1:0);g.uniform1f(cu.fieldGap,1/(2*v.fps));
      // The beat at the start of the camera frame, or now; kept under 64 beats so the shader keeps its precision.
      const at=filmed?now-(clock-m.start)*bpm/60:now;
      g.uniform1f(cu.beat,((at%64)+64)%64);g.uniform1f(cu.beatRate,bpm/60);g.uniform1f(cu.fieldNow,(FIELD_RATE*clock)%1);
      // On SCAN's display the strobe has acted on its own beam already.
      g.uniform1f(cu.strobeMode,strobing&&!scanning?strobeModes[strobe.mode]:-1);g.uniform1f(cu.hits,strobe.hits);g.uniform1f(cu.duty,strobe.duty);
      // With the camera off, every pass of the beam in the frame's time shows (paused, a 30th of a second's).
      g.uniform1f(cu.span,dt>0?dt:1/30);
      sweepUniforms(filmed?origin:Math.floor(FIELD_RATE*clock));
      g.uniform3f(cu.halation,...(filmed&&face?face.halation:[0,0,0]));g.uniform2f(cu.converge,...(filmed&&face&&!scanning?face.converge:[0,0]));
      faceUniforms(cu,filmed&&!scanning?face:null);
      g.uniform1f(cu.aspect,W/H);
      if(filmed&&face&&face.halation[0]>0){g.activeTexture(g.TEXTURE0+HALO_UNIT);g.bindTexture(g.TEXTURE_2D,haloTex[1])}
      if(filmed){
        // The sensor into RAW (RAW is unbound while it is drawn), then the demosaic onto the canvas.
        if(!many){g.activeTexture(g.TEXTURE0+rawUnit);g.bindTexture(g.TEXTURE_2D,null)}
        g.uniform1f(cu.rawLinear,rawLinear?1:0);g.uniform1f(cu.stage,1);
        // LAG: this frame's charge from the last frame's, once for each camera frame since; the same camera frame drawn
        // again keeps its charge; paused (or fresh) the target holds the steady charge of what it sees. The last frame's
        // is on lagUnit only while the next is drawn.
        let into=rawFb,made=rawTex,kept=false;
        if(v.lag>0&&lagUnit!==null&&lagTargets()){
          // The light collected, against the usual shutter's (SHUTTER at its default).
          const opened=e=>woven?Math.min(e,1/(2*v.fps)):e;
          g.uniform1f(cu.lagCollect,Math.min(4,Math.max(1e-3,opened(m.exposure)/opened(exposureFor({...v,shutter:cameraRanges.shutter[2]})))));
          if(!lagFresh&&n!==null&&n===lagN){g.uniform4f(cu.lag,...lagShape(v),1);kept=true;made=lagNow?rawTex2:rawTex}
          else{
            const steps=lagFresh||n===null?0:lagN===null||n<lagN?1:Math.min(4,n-lagN),next=1-lagNow;
            g.activeTexture(g.TEXTURE0+lagUnit);g.bindTexture(g.TEXTURE_2D,lagNow?rawTex2:rawTex);
            g.uniform4f(cu.lag,...lagShape(v),steps);
            into=next?rawFb2:rawFb;made=next?rawTex2:rawTex;lagNow=next;lagFresh=false;lagN=n;
          }
        }else g.uniform4f(cu.lag,0,1,1,0);
        if(!kept){g.bindFramebuffer(g.FRAMEBUFFER,into);g.drawArrays(g.TRIANGLE_STRIP,0,4);g.bindFramebuffer(g.FRAMEBUFFER,frameFb)}
        if(lagUnit!==null&&v.lag>0){g.activeTexture(g.TEXTURE0+lagUnit);g.bindTexture(g.TEXTURE_2D,null)}
        g.activeTexture(g.TEXTURE0+rawUnit);g.bindTexture(g.TEXTURE_2D,made);g.uniform1f(cu.stage,2);
      }
      g.drawArrays(g.TRIANGLE_STRIP,0,4);
      g.activeTexture(g.TEXTURE0);g.bindFramebuffer(g.FRAMEBUFFER,null);
      g.useProgram(p);
    }
    // The glass: the picture the set shows (or the camera's) at the screen's pixels, with the tube's grille and lines on
    // it where they are the set's own (not filmed, not on SCAN's vector display, not in BYPASS).
    if(filmReady){
      const tube=!clean&&!filmed&&!scanning?v.density/100*v.wet/100:0,warped=v.name==='MONITOR'||v.name==='RECEIVER';
      shownNow={tex:final?frameTex:filmTexture,tube,warped:warped?1:0,curvature:v.curvature/100,
        face:face&&!filmed?scanning?{...face,converge:[0,0],...NO_FACE}:face:null};
      if(shownNow.face&&shownNow.face.halation[0]>0)haloPass(shownNow.tex,shownNow.face);
      if(shownNow.face&&shownNow.face.ehtOn&&v.eht>0)ehtPass(shownNow.tex);
      if(capture)take();else{glassDraw(...bufferSize(),screenGain);glassUp=true}
    }else if(capture)take();
    if(moving)keep(field);
  }
  return {resize,draw,take,fit,scanReady:scan.ready,size:()=>[W,H]};
}
// A source as it fills a w x h frame, drawn onto c at ow x oh: a clip or still (item), or the DUSK scene (null).
// 16:9 shows the whole clip; the other formats fill the frame and crop, except the CLUB66 card, which is kept whole.
function frameInto(c,item,w,h,ow=w,oh=h){
  if(item===synth)return;   // SYNTH has drawn itself there in this draw (and holds its last picture there between draws)
  const sx=ow/w,sy=oh/h,fill=w*9!==h*16;
  if(item){
    const mw=item.videoWidth||item.naturalWidth,mh=item.videoHeight||item.naturalHeight;
    c.fillStyle='black';c.fillRect(0,0,ow,oh);
    if(!mw||!mh)return;
    const scale=(fill&&item!==card?Math.max:Math.min)(w/mw,h/mh);
    c.drawImage(item,(w-mw*scale)/2*sx,(h-mh*scale)/2*sy,mw*scale*sx,mh*scale*sy);
  }else{
    const motion=.5-.5*Math.cos(.29*clock+1.14),cw=Math.min(768,432*w/h),ch=Math.min(432,768*h/w);
    c.drawImage(back,150*motion+(768-cw)/2,(432-ch)/2,cw,ch,0,0,ow,oh);
    c.drawImage(front,949*motion+(768-cw)/2,(432-ch)/2,cw,ch,0,0,ow,oh);
  }
}
// (SYNTH is drawn, and its FX run, in the draw: it is moved by the knobs as they are drawn.)
function drawSource(){if(media===synth)return;frameInto(ctx,media,base.width,base.height);sourceFX()}
function setRun(next){
  if(!next)dropArmed();
  transport(next);keepAwake(next);
  run=next;stamp=sampleTime=frameCount=0;dirty=true;
  $('play').textContent=next?'PAUSE':'PLAY';
  if(media?.tagName==='VIDEO'){
    const m=media;
    if(run)m.play().catch(e=>{
      if(m!==media||!run)return;
      // PLAY from MIDI is not a tap: the browser may want one, and the next tap starts the clip.
      if(e?.name==='NotAllowedError'){owe(m);return note('The browser wants a tap to start the clip: tap any control.')}
      setRun(false);note('Playback unavailable.'+(mediaURL?' Try another local clip.':''));
    });
    else m.pause();
  }
  if(bus.item?.tagName==='VIDEO'){const b=bus.item;if(run)b.play().catch(e=>{if(e?.name==='NotAllowedError')owe(b)});else b.pause()}
}
// A new source is cut in, as on a vision mixer with a frame synchroniser: the transport, the track and a take run on,
// and the look, what the fingers hold, the beat counts, the effect clock, the frame store and the trails carry across
// the cut. MOSH, PAINT, SLIT SCAN, DELAY and ECHO run through it, and a loop or FREEZE holds the old picture until LIVE.
// A clip let go stops at once: its decoder is freed and its file is no longer asked for, so a link revoked after it is
// never fetched again.
function letGo(item){
  if(item?.tagName!=='VIDEO')return;
  item.pause();item.onerror=null;item.removeAttribute?.('src');item.load?.();
}
// A loop or FREEZE keeps playing the old picture: the note says so. say=false leaves a newer note in place.
function swap(next,url,name,say=true){
  const old=media;
  if(next===synth&&old!==synth&&!(bus.on&&bus.item===synth))synthMove.reset();
  if(old!==next)letGo(old);
  if(mediaURL&&mediaURL!==url)URL.revokeObjectURL(mediaURL);
  media=next;mediaURL=url;dirty=true;refresh();
  $('filename').textContent=name;
  if(!say)return;
  const held=['freeze','repeat','reverse','scratch'].includes(cache.mode)&&!model.bypass;
  note('Loaded '+name+'. '+(run?'Playing.':'Press Play.')+(held?' '+cache.mode.toUpperCase()+' plays the old picture until LIVE.':'')+' All processing stays in this browser.');
}
$('play').onclick=()=>{setRun(!run);note(run?'Playing.':'Paused.')};
// Armed, CLUB66, DUSK and SYNTH let go of a clip still opening at once, as they do acting at once.
for(const [id,item,name] of [['ident',()=>card,'CLUB66 / 14'],['demo',()=>null,'Dusk / 01'],['synth',()=>synth,'SYNTH']])$(id).onclick=()=>{
  const e=arm('source',id),go=()=>{generation++;swap(item(),'',name)};
  if(e===null)go();else if(e!=='cancelled'){generation++;e.act=go}
};
let chosen=0;
$('file').onchange=e=>{
  const file=e.target.files[0];e.target.value='';
  if(!file)return;
  if(!openable(file))return note('Select a video, PNG, JPG or WebP.');
  openMedia(file,'',false,arm('source','file','OPEN CLIP: '+file.name,++chosen));
};
for(const [id,src] of Object.entries(assets.clips)){
  const button=$(id);
  $('clipRack').hidden=button.hidden=false;
  button.onclick=()=>{
    const cue=arm('source',id);if(cue==='cancelled')return;
    const was=nextChannel;nextChannel=(channels.indexOf(id)+1)%channels.length;
    if(cue)cue.undo=()=>nextChannel=was;
    openMedia({name:button.textContent,type:'video/mp4'},src,false,cue);
  };
}
const openable=file=>file.type.startsWith('video/')||['image/png','image/jpeg','image/webp'].includes(file.type);
// cue: the source's entry armed ON THE BEAT (or null): it cues now and is cut in at the line.
function openMedia(file,embedded,tune=false,cue=null){
  const video=file.type.startsWith('video/');
  // A refused file leaves a clip still opening alone.
  if(!openable(file)){note('Select a video, PNG, JPG or WebP.');return}
  const token=++generation;
  note((embedded?'Opening '+file.name+'…':'Opening local file…')+(cue?' It lands on the next '+(armedStep===4?'bar':'beat')+'.'+again(cue.id):''));
  // Anything done while it opens says what it did; the cut then changes the name above the picture and no note. Only
  // the note that it was not ready for the line (land) is its own, and gives way.
  const opened=noted;
  const item=video?document.createElement('video'):new Image(),url=embedded?'':URL.createObjectURL(file);
  // Dropped or replaced before the line: let go, as a later choice lets go of one still opening. Cued, it is checked
  // as it is ready (a pixel read, which in WebKit decodes a frame, about 30 ms), not on the draw it lands on.
  const ready=act=>{
    if(armed.get('source')!==cue)return false;
    if(!readable(item)){disarm('source');note('Cannot read that file in this browser. Try H.264 MP4 or a still image.');return false}
    cue.act=act;cue.ready=true;return true;
  };
  if(cue){cue.ready=false;cue.drop=()=>{if(token===generation)generation++;letGo(item);if(url)URL.revokeObjectURL(url)}}
  if(video){
    // A clip that loops carries on: the frame store, SLIT SCAN's depth and the time effects keep what they hold.
    item.muted=true;item.playsInline=true;item.loop=true;item.preload='auto';
  }
  item[video?'onloadeddata':'onload']=()=>{
    item[video?'onloadeddata':'onload']=null;
    if(token!==generation){letGo(item);if(url)URL.revokeObjectURL(url);return}
    const cut=(checked=false)=>{
      if(!checked&&!readable(item)){
        letGo(item);if(url)URL.revokeObjectURL(url);
        note('Cannot read that file in this browser. Try H.264 MP4 or a still image.');return false;
      }
      const say=noted===opened||!!cue&&cue.late===noted;
      swap(item,url,file.name,say&&!(tune&&run));
      // true: it is cut in (a clip the browser will not start then waits for a tap).
      if(!tune||!run)return true;
      // A new station: dead air for a moment, then a signal at its own timing that the set has to find.
      if(!model.bypass&&model.current().wet){lossAt=clock;retune=1+Math.floor(Math.random()*signalField)}
      if(say)note(sound?'Channel changed. Audio continues.':'Channel changed.');
      return true;
    };
    // While the set plays, a clip is cued and cut in once it is moving, so the cut shows no stopped frame. Paused, it
    // waits on its first frame for PLAY (PLAY pressed while it was opening plays it).
    if(!video||!run){if(video)item.pause();if(cue)return ready(()=>cut(true));return cut()}
    item.play().then(()=>presentedFrame(item)).then(()=>{
      if(token!==generation){letGo(item);if(url)URL.revokeObjectURL(url);return}
      if(!run)item.pause();
      // Cued and moving: it plays on until the line.
      if(cue)return ready(()=>cut(true));
      cut();
    }).catch(e=>{
      if(token!==generation)return;
      // Refused for want of a tap (a cut from MIDI, or iPadOS in Low Power Mode): cut in on its first frame, and the
      // next tap starts it.
      if(e?.name==='NotAllowedError'){
        item.pause();
        // Paused meanwhile, PLAY starts it, as cut()'s note says.
        const go=checked=>{if(cut(checked)&&run){owe(item);note('Loaded '+file.name+'. The browser wants a tap to start it: tap any control.')}};
        if(cue)return ready(()=>go(true));
        return go();
      }
      if(armed.get('source')===cue)disarm('source');
      letGo(item);if(url)URL.revokeObjectURL(url);
      note(tune?'Channel unavailable. Current picture kept.':'Playback unavailable. Current picture kept.'+(embedded?'':' Try another local clip.'));
    });
  };
  item.onerror=()=>{
    const current=token===generation;
    if(cue&&armed.get('source')===cue)disarm('source');
    if(item===media)swap(null,'','Dusk / 01');
    if(url)URL.revokeObjectURL(url);
    if(current)note('Cannot decode that file. Try H.264 MP4 or a still image.');
  };
  item.src=embedded||url;
  // Started inside the tap that chose it: a browser that lets a muted clip play only after a gesture (iPadOS in Low
  // Power Mode) then lets it play when it is cut in.
  if(video&&run)item.play().catch(()=>{});
};
$('resolution').onchange=$('format').onchange=()=>{if(!capture){normal();gpu?.resize();outputFit();dirty=true}};
// Files are named for their format, so takes for different feeds stay apart.
const formatTag=()=>($('format').value||'16:9').replace(':','x');
$('still').onclick=()=>{
  if(!ready)return;
  if(dirty){drawSource();gpu.draw(0);dirty=false}
  gpu.take();toOutput();
  takeCanvas.toBlob(blob=>{
    if(!blob)return;
    const a=document.createElement('a');
    a.href=URL.createObjectURL(blob);a.download='CLUB66-ANALOG-'+formatTag()+'.png';a.click();note('Downloading '+a.download+'.');
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  });
};
function step(time){
  if(ccDue.size)applyCC();
  if(time<stamp)stamp=time;
  if((dirty&&!run)||(run&&time-stamp>=31)){
    const dt=run&&stamp?(time-stamp)/1000:0;
    stamp=time;clock+=dt;
    if(run)advance(dt);
    try{
      if(armed.size)land();
      drawSource();gpu.draw(dt);dirty=false;toOutput();
      const info=gpu.size().join(' × ');
      if(!run)$('meter').textContent=info+' / PAUSED';
      else if(!sampleTime){sampleTime=time;frameCount=0;$('meter').textContent=info}
      else if(++frameCount&&time-sampleTime>=1000){
        $('meter').textContent=info+' / '+Math.round(1000*frameCount/(time-sampleTime))+' FPS';
        sampleTime=time;frameCount=0;
      }
    }catch(err){setRun(false);clearTrail();dirty=false;note('Preview paused. '+err.message)}
  }
}
// The console's frames drive the set, except while OUTPUT's window is drawing: its own frames do then (outputOpen), so
// its picture is paced by the screen it is on, and the console's only stand in when the output's stop (the output
// hidden) for 60 ms, so the gap stays within a frame store's reach. A step that comes in the same frame as the last
// draw draws nothing.
function tick(time){
  if(!ready)return;
  if(output.win?.closed)outputClosed();
  if(!output.win||performance.now()-output.seen>60)step(time);
  requestAnimationFrame(tick);
}
// OUTPUT (the Mac): the picture by itself in a window of its own, CLUB66 OUTPUT, for a projector or a second screen
// while the set is played from the console. Black around the picture, nothing else: no text, no border, and the pointer hides
// after 2 s still. Open, the glass draws at the window's own device pixels (the screen's buffer takes its size, fit)
// and the window shows them one for one; the preview is the browser's scaled copy. It shows what the preview shows,
// copied on the GPU in the same frame (drawImage). No sound comes from it and the mouse there bends nothing; the
// console's keys work there, and F or a double-click puts it full screen (Esc leaves). Closing it, or the console, ends
// it. A browser stops drawing a page it hides (minimised, or covered on one screen by the output): while the output is
// on screen its frames drive the set. Hidden too, the set pauses, as the console alone does. Not where the device has a
// touch screen (iPadOS, phones): a second window there is only a tab.
const outputHere=typeof window.open==='function'&&!(/Mac/.test(window.navigator?.platform||'')&&window.navigator.maxTouchPoints>1)&&
  !window.matchMedia?.('(pointer:coarse)')?.matches;
$('output').hidden=!outputHere;
const outputShown=()=>!!output.win&&!output.win.closed&&!output.win.document?.hidden;
function toOutput(){
  if(!output.ctx)return;
  try{output.ctx.drawImage(canvas,0,0,output.canvas.width,output.canvas.height)}catch{}
}
// The picture as large as the window holds it at its shape, in whole device pixels, centred; past 3840 x 2160 it is
// drawn at that and the window scales it up, as the console's screen is.
function outputFit(){
  const w=output.win,c=output.canvas;if(!w||w.closed||!c||!gpu)return;
  const [W,H]=gpu.size(),dpr=w.devicePixelRatio||1,iw=Math.round((w.innerWidth||1)*dpr),ih=Math.round((w.innerHeight||1)*dpr);
  const dw=Math.max(2,Math.min(iw,Math.round(ih*W/H))),dh=Math.max(2,Math.min(ih,Math.round(dw*H/W)));
  Object.assign(c.style,{width:dw/dpr+'px',height:dh/dpr+'px',left:Math.floor((iw-dw)/2)/dpr+'px',top:Math.floor((ih-dh)/2)/dpr+'px'});
  const over=Math.max(1,Math.sqrt(dw*dh/(3840*2160))),bw=Math.round(dw/over),bh=Math.round(dh/over);
  output.size=[bw,bh];
  if(c.width!==bw||c.height!==bh){c.width=bw;c.height=bh}
  gpu.fit();toOutput();
}
function outputFull(){
  const d=output.win?.document;if(!d)return;
  if(d.fullscreenElement||d.webkitFullscreenElement)(d.exitFullscreen||d.webkitExitFullscreen)?.call(d);
  else{const el=d.documentElement,r=(el.requestFullscreen||el.webkitRequestFullscreen)?.call(el);r?.catch?.(()=>{})}
}
function outputOpen(){
  let w=null;try{w=window.open('','_blank','popup,width=960,height=540')}catch{}
  if(!w)return note('The browser blocked the OUTPUT window. Allow pop-ups for this page, then press OUTPUT again.');
  const d=w.document,style=d.createElement('style'),c=d.createElement('canvas');
  d.title='CLUB66 OUTPUT';
  style.textContent='html,body{margin:0;height:100%;background:#000;overflow:hidden}canvas{position:absolute;display:block}body.still{cursor:none}';
  d.head.append(style);d.body.replaceChildren(c);
  // Its frames' times on the console's clock (each window counts from its own start).
  Object.assign(output,{win:w,canvas:c,ctx:c.getContext('2d',{alpha:false}),seen:-Infinity,shift:performance.now()-(w.performance?.now?.()??performance.now())});
  // Its own frames, while it is the window open: a closing window's last ones, or its events, touch no other.
  const mine=()=>output.win===w&&!w.closed;
  const tick=time=>{if(!mine())return;if(ready){output.seen=performance.now();step(time+output.shift)}w.requestAnimationFrame(tick)};
  // The console's keys, but F (full screen here); the pointer shows while it moves.
  w.addEventListener('keydown',e=>{
    if(!mine())return;
    if(e.key.toLowerCase()==='f'&&!e.repeat&&!e.ctrlKey&&!e.altKey&&!e.metaKey){e.preventDefault();return outputFull()}
    keyDown(e);
  },true);
  w.addEventListener('keyup',e=>{if(mine())keyUp(e)},true);w.addEventListener('dblclick',()=>{if(mine())outputFull()});
  const moved=()=>{d.body.classList.remove('still');w.clearTimeout(output.idle);output.idle=w.setTimeout(()=>d.body.classList.add('still'),2000)};
  w.addEventListener('mousemove',moved);moved();
  w.addEventListener('resize',outputFit);
  (function ratio(){w.matchMedia?.('(resolution: '+(w.devicePixelRatio||1)+'dppx)')?.addEventListener?.('change',()=>{if(mine()){outputFit();ratio()}},{once:true})})();
  w.addEventListener('pagehide',()=>{if(output.win===w)outputClosed()});
  d.addEventListener('visibilitychange',()=>{if(mine()&&d.hidden&&document.hidden)setRun(false)});
  pressed('output',true);outputFit();w.requestAnimationFrame(tick);
  note('OUTPUT: the picture in its own window. Drag it to the projector; double-click it or press F there for full screen.');
}
function outputClosed(){
  const w=output.win;if(!w)return;
  Object.assign(output,{win:null,canvas:null,ctx:null,size:null});
  try{if(!w.closed)w.close()}catch{}
  pressed('output',false);gpu?.fit();
  if(document.hidden)setRun(false);else if(run){keepAwake(false);keepAwake(true)}
  note('OUTPUT closed.');
}
$('output').onclick=()=>output.win?outputClosed():outputOpen();
// The graphics lost, the output goes black with the preview, rather than holding the last picture.
function outputBlank(){if(output.ctx){output.ctx.fillStyle='#000';output.ctx.fillRect(0,0,output.canvas.width,output.canvas.height)}}
window.addEventListener('pagehide',()=>{try{output.win?.close()}catch{}});
canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();ready=false;setRun(false);release();clearTrail();outputBlank();note('Graphics context lost. Reload the file to restart.')});
// Each menu in the performance rows at least as wide as its longest choice and its arrow, so none is cut short: a row
// that cannot fit them wraps instead.
const measure=document.createElement('canvas').getContext?.('2d');
function fitMenu(s){
  if(!measure||typeof getComputedStyle!=='function')return;
  const cs=getComputedStyle(s),space=parseFloat(cs.letterSpacing)||0;measure.font=cs.fontWeight+' '+cs.fontSize+' '+cs.fontFamily;
  let w=0;for(const o of s.options)w=Math.max(w,measure.measureText(o.textContent).width+space*o.textContent.length);
  s.style.minWidth=Math.ceil(w+parseFloat(cs.paddingLeft)+parseFloat(cs.paddingRight)+4)+'px';
}
async function boot(){
  refresh();note($('note').textContent);
  document.querySelectorAll?.('aside select,#timebank select').forEach(fitMenu);
  try{
    gpu=initGL();gpu.resize();
    card.src=assets.ident;back.src=assets.back;front.src=assets.front;
    await Promise.all([card.decode(),back.decode(),front.decode()]);
    ready=true;requestAnimationFrame(tick);
  }catch(e){note(e.message);$('meter').textContent='PREVIEW UNAVAILABLE';$('output').hidden=true}
}

