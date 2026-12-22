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
    (follow?' / '+(clockAlive?'CLOCK '+$('bpm').value:'NO CLOCK'):'');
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
let clockBeat=null;
// CLOCK follows an external MIDI clock: the BPM, the pulse's phase on every beat, and AUTO FX on the bar.
function clockMessage(status,data,at){
  if(status===0xFA)return midiTempo.start();
  if(status===0xF2&&data.length===3)return midiTempo.locate(data[1]|data[2]<<7);
  if(status!==0xF8)return;
  const {beat,index,bpm}=midiTempo.pulse(at);clockAlive=true;
  // The clock's tempo; the count takes it up on the next beat.
  // The status line shows the clock's BPM as the field does, not a beat late.
  if(bpm){dropGrid();const shown=$('bpm').value;$('bpm').value=clamp(Math.round(bpm),50,200);if(String($('bpm').value)!==String(shown))midiStatus()}
  if(!beat)return;
  // The beat landed between frames: place it where it fell on the effect clock. While the clock runs each beat counts
  // exactly one; the first after a gap lands on the nearest whole beat.
  // A count moved on meanwhile (a new BPM) is not taken back.
  const lead=run&&!sound&&stamp?clamp((at-stamp)/1000,0,.1):0;
  const reading=beatPosition()+lead*originBpm/60;
  rebeat(true,lead,clockBeat&&at-clockBeat.at<2000?Math.max(clockBeat.count+1,Math.ceil(reading-.25)):undefined);
  clockBeat={at,count:beatBase};beatCap=beatBase+.999;dirty=true;
  if(run&&index>0&&index%(4*(+$('period').value||8))===0)next();
  // No beat for two seconds (longer than a beat at 50 BPM): the clock is gone, and the BPM stays where it was.
  clearTimeout(clockTimer);clockTimer=setTimeout(()=>{clockAlive=false;rebeat(false);midiStatus()},2000);midiStatus();
}
function message(e){
  const data=e.data;
  if(!access)return;
  if(data[0]>=0xF8||data[0]===0xF2){if(follow)clockMessage(data[0],data,e.timeStamp??performance.now());return}
  if(data.length!==3)return;
  const [status,number,value]=data,kind=status&240;
  if(kind!==176&&(kind!==144||!value))return;
  const cc=kind===176,key=(cc?'CC':'NOTE')+' '+number+' CH '+(1+(status&15));
  if(learning){
    if(cc!==macroKeys.includes(learning))return;
    // Learned: the note names the key and its target, and the target it was taken from.
    const nameOf=id=>(labels[id]||$(id).textContent||id).toUpperCase(),was=bindings.get(key);
    const target=learning;unbind(target);bindings.set(key,target);learning=null;
    const kept=saveMap(true);
    note('MIDI: '+key+' now plays '+nameOf(target)+'.'+(was&&was!==target?' '+nameOf(was)+' is unmapped.':'')+(kept?'':' Mapping retained for this session only.'));
    return;
  }
  const id=bindings.get(key);
  if(!id||$(id).disabled||cc!==macroKeys.includes(id))return;
  if(cc){
    const el=$(id);el.value=Math.round(value*100/127);el.oninput({target:el});
  }else $(id).click();
}
function inputs(){
  for(const port of access.inputs.values())port.onmidimessage=message;
  midiStatus();
}
$('binding').onchange=()=>{learning=null;midiStatus()};
$('follow').onclick=()=>{
  follow=!follow;
  // Released, the count runs on at the BPM from where it is, not held at the clock's next beat.
  if(!follow&&clockAlive){clearTimeout(clockTimer);clockAlive=false;rebeat(false)}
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
    clearTimeout(clockTimer);if(clockAlive){clockAlive=false;rebeat(false)}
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
