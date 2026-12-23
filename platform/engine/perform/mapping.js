// Opt-in input only. Learn maps absolute CC to sliders and note-on to buttons.
const actions=[...macroKeys,'strobe','paint','colour','lfoA','lfoB','motionRec','take','slit','scan','mosh','bloom','freeze','repeat','reverse','delay','echo','forward','loss','channel','bypass','recallA','recallB',...order.map(x=>x.toLowerCase())];
const bindings=new Map();
let access=null,learning=null,follow=false,clockTimer=0,clockAlive=false;
const midiTempo=midiClock();
const midiKey='club66.analog.midi.1';
function option(value,text){
  const el=document.createElement('option');el.value=value;el.textContent=text;return el;
}
$('binding').replaceChildren(...actions.map(key=>option(key,(labels[key]||$(key).textContent||key).toUpperCase())));
try{
  const entries=JSON.parse(localStorage.getItem(midiKey)||'[]');
  for(const [key,id] of entries)if(actions.includes(id)&&typeof key==='string')bindings.set(key,id);
}catch{}
function midiStatus(){
  const target=$('binding').value;
  const key=[...bindings].find(([,v])=>v===target)?.[0];
  $('mapping').textContent=learning?'MOVE '+(macroKeys.includes(learning)?'CC':'NOTE'):
    (access?access.inputs.size+' INPUTS':'MIDI OFF')+' / '+(key||'UNMAPPED')+
    (follow?' / '+(clockAlive?midiTempo.stopped?'CLOCK STOP':'CLOCK '+$('bpm').value:'NO CLOCK'):'');
  pressed('learn',!!learning);pressed('follow',follow);
}
// Saved on this device; where the browser refuses, the mapping lasts the session and the note says so.
function saveMap(quiet){
  let kept=true;
  try{localStorage.setItem(midiKey,JSON.stringify([...bindings]))}
  catch{kept=false;if(!quiet)note('Mapping retained for this session only.')}
  midiStatus();return kept;
}
function unbind(target){
  for(const [key,id] of bindings)if(target===id)bindings.delete(key);
}
let clockBeat=null,clockPort=null,clockPlaced=false,clockNew=false;
// TAP under the clock places its beat: the pulse nearest the tap begins a bar (as START does), at the clock's tempo.
// For a clock joined mid-track, whose first pulse heard is not the deck's beat.
function placeClock(at){
  if(!midiTempo.place(at))return note(midiTempo.stopped?'MIDI clock stopped: TAP places its beat once it plays.':'Following MIDI clock: TAP again once it has settled.');
  const lead=sound?clamp((at-performance.now())/1000,-.1,0):run&&stamp?clamp((at-stamp)/1000,0,.1):0;
  const b=beatPosition()+lead*originBpm/60;
  rebeat(true,lead,4*Math.ceil((b-.5)/4));clockBeat={at,count:beatBase};beatCap=beatBase+.999;clockPlaced=true;
  $('mode').value='pulse';barGroup=null;dirty=true;
  note('Beat placed on the MIDI clock: a bar starts here, at '+$('bpm').value+' BPM.');
}
// The clock gone (no pulse for two seconds, CLOCK released, MIDI disconnected): the count runs on from where it is, at
// the clock's last tempo.
function clockGone(){
  clearTimeout(clockTimer);clockPort=null;clockPlaced=false;
  if(!clockAlive)return;
  clockAlive=false;
  if(clockBpm){tempoSet=clamp(Math.round(clockBpm*100)/100,50,200);$('bpm').value=bpmText(tempoSet);clockBpm=null}
  rebeat(false);midiStatus();
}
// CLOCK follows an external MIDI clock: the BPM, the pulse's phase on every beat, and AUTO FX on the clock's bar.
// STOP holds the clock's song position until CONTINUE or START; the picture's count runs on at the BPM meanwhile.
function clockMessage(status,data,at){
  if(status===0xFA){midiTempo.start();clockPlaced=true;return midiStatus()}
  if(status===0xFB){midiTempo.resume();return midiStatus()}
  if(status===0xFC){midiTempo.stop();beatCap=Infinity;return midiStatus()}
  if(status===0xF2&&data.length===3){clockPlaced=true;return midiTempo.locate(data[1]|data[2]<<7)}
  if(status!==0xF8)return;
  const {beat,index,bpm,steady}=midiTempo.pulse(at);if(!clockAlive)clockNew=true;clockAlive=true;
  clearTimeout(clockTimer);clockTimer=setTimeout(clockGone,2000);
  // The count runs at the clock's tempo as measured over two beats. The field and the status line show the steady
  // reading over eight to the whole BPM, and change once it is 3/4 BPM away: a clock between two, with jitter, does
  // not flicker between them.
  if(bpm){
    dropGrid();clockBpm=bpm;
    if(!(Math.abs(steady-$('bpm').value)<.75)){$('bpm').value=clamp(Math.round(steady),50,200);midiStatus()}
  }
  if(!beat)return;
  // The beat landed between frames: place it where it fell on the effect clock. While the clock runs each beat counts
  // exactly one (more only if a new BPM has moved the count on); the first after a gap goes on to the next whole beat.
  // Never back. And on the clock's bar: the count's beat in the bar is the clock's, from START or a song position.
  const lead=run&&!sound&&stamp?clamp((at-stamp)/1000,0,.1):0;
  const reading=beatPosition()+lead*originBpm/60;
  let count=clockBeat&&at-clockBeat.at<2000?Math.max(clockBeat.count+1,Math.ceil(reading-.25)):Math.ceil(reading-1e-6);
  count+=((index-count)%4+4)%4;
  rebeat(true,lead,count);
  clockBeat={at,count:beatBase};beatCap=beatBase+.999;dirty=true;
  if(run&&index>0&&index%(4*(+$('period').value||8))===0)next();
  midiStatus();
  // Joined mid-track, with no START or song position, the first pulse heard is taken as a beat: say how to place it.
  if(clockNew&&!clockPlaced)note('Following MIDI clock. START or a song position from the deck places its beat and bar; or TAP on the one.');
  clockNew=false;
}
function message(e){
  const data=e.data;
  if(!access)return;
  if(data[0]>=0xF8||data[0]===0xF2){
    if(!follow)return;
    // One clock: the first input to send it is followed until it is lost; another (DJ software beside a mixer, a
    // MIDI thru loop) is not added to it.
    const from=e.currentTarget??null;
    if(from&&clockPort&&from!==clockPort)return;
    if(from&&data[0]===0xF8)clockPort=from;
    return clockMessage(data[0],data,e.timeStamp??performance.now());
  }
  if(data.length!==3)return;
  const [status,number,value]=data,kind=status&240;
  if(kind!==176&&(kind!==144||!value))return;
  const cc=kind===176,key=(cc?'CC':'NOTE')+' '+number+' CH '+(1+(status&15));
  // A CC button (127 pressed, 0 released) presses as its value rises through 64.
  const rose=cc&&value>=64&&!((ccLast.get(key)??0)>=64);
  if(cc)ccLast.set(key,value);
  if(learning){
    // A slider learns a CC; a button learns a note, or a CC button as it is pressed.
    if(macroKeys.includes(learning)?!cc:cc&&!rose)return;
    // Learned: the note names the key and its target, and the target it was taken from.
    const nameOf=id=>(labels[id]||$(id).textContent||id).toUpperCase(),was=bindings.get(key);
    const target=learning;unbind(target);bindings.set(key,target);learning=null;
    const kept=saveMap(true);
    note('MIDI: '+key+' now plays '+nameOf(target)+'.'+(was&&was!==target?' '+nameOf(was)+' is unmapped.':'')+(kept?'':' Mapping retained for this session only.'));
    return;
  }
  const id=bindings.get(key);
  if(!id||$(id).disabled)return;
  if(macroKeys.includes(id)){
    // A slider a finger is on is the finger's. A stream of CC is applied once a frame (tick): each slider's latest.
    if(!cc||[...sliding.values()].includes($(id)))return;
    ccDue.set(id,value);dirty=true;
  }else if(!cc||rose)$(id).click();
}
const ccDue=new Map(),ccLast=new Map();
function applyCC(){
  for(const [id,value] of ccDue){const el=$(id);if(!el.disabled){el.value=Math.round(value*100/127);el.oninput({target:el})}}
  ccDue.clear();
}
function inputs(){
  for(const port of access.inputs.values())port.onmidimessage=message;
  midiStatus();
}
$('binding').onchange=()=>{learning=null;midiStatus()};
$('follow').onclick=()=>{
  follow=!follow;
  // Released, the count runs on at the BPM from where it is, not held at the clock's next beat.
  if(!follow)clockGone();
  midiStatus();
  note(follow?'Following MIDI clock: BPM, pulse and AUTO FX lock to it.':'MIDI clock released. BPM stays at '+$('bpm').value+'.');
};
$('learn').onclick=()=>{learning=learning?null:$('binding').value;midiStatus();note(learning?'MIDI LEARN: move a control on the device.':'MIDI LEARN off.')};
$('unmap').onclick=()=>{
  const target=$('binding').value,had=[...bindings.values()].includes(target);
  learning=null;unbind(target);saveMap();midiStatus();
  note(had?'MIDI mapping removed.':'Nothing is mapped to '+$('binding').selectedOptions?.[0]?.textContent+'.');
};
$('midi').onclick=async()=>{
  if(access){
    for(const port of access.inputs.values())port.onmidimessage=null;
    access.onstatechange=null;access=null;learning=null;follow=false;
    // Released with the connection: the count runs on at the BPM from where it is.
    clockGone();
    $('midi').textContent='CONNECT MIDI';$('learn').disabled=$('follow').disabled=true;midiStatus();return note('MIDI disconnected.');
  }
  if(!window.navigator?.requestMIDIAccess)return note('MIDI unavailable here. Touch and keyboard controls remain active.');
  $('midi').disabled=true;
  try{
    access=await window.navigator.requestMIDIAccess({sysex:false});
    access.onstatechange=inputs;inputs();
    $('learn').disabled=$('follow').disabled=false;$('midi').textContent='DISCONNECT MIDI';note('MIDI connected: '+access.inputs.size+' input'+(access.inputs.size===1?'':'s')+'.');
  }catch{note('MIDI unavailable or permission declined.')}
  finally{$('midi').disabled=false}
};
midiStatus();

function library(selected){
  const names=model.names();
  $('library').replaceChildren(...names.map(k=>option(k,k.slice(2))));
  if(selected)$('library').value=selected;
  for(const id of ['loadLook','deleteLook','library'])$(id).disabled=!names.length;
}
$('saveLook').onclick=()=>{
  const name=$('patchName').value.trim(),key='P:'+name;
  if(!name)return note('Enter a name first.');
  if(model.names().includes(key)&&!ask('Replace '+name+'?'))return;
  try{model.store(key)}catch{return note('Use up to 32 characters and 32 named looks.')}
  library(key);persist(name);$('patchName').value='';
};
$('loadLook').onclick=()=>{
  rotate(false);keepHeld(()=>model.recall($('library').value));
  if(!model.current().wet)normal();
  clearTrail();refresh();note('Preset loaded. Playback and bypass unchanged.');
};
$('deleteLook').onclick=()=>{
  const key=$('library').value;
  if(!key||!ask('Delete '+key.slice(2)+'?'))return;
  model.forget(key);library();persist('Library');note('Preset '+key.slice(2)+' deleted.');
};
library();
