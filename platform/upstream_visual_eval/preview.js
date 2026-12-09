/* Off-host, synthetic fixture only. No new rendering algorithm.
 * Uses textmode.js public media texture conversion and font controls.
 * No streaming, media upload, engine connection or third-party fetching.
 */
"use strict";
const byId=id=>document.getElementById(id);
const source=byId("source"),canvas=byId("processed"),status=byId("status");
let running=false,texture=null,t=null,faulted=false;
const ramps={fine:" .:-=+*#%@",block:" .:oO#@"};
function fault(message) {
  faulted=true;running=false;source.pause();canvas.style.visibility="hidden";
  byId("start").disabled=true;status.textContent=message+" Reload required.";
}
function stop(){
  running=false;source.pause();canvas.style.visibility="hidden";
  status.textContent="Stopped — no processed output.";
}
function configure(){
  if(!texture)return;
  texture.characters(ramps[byId("ramp").value]);
  texture.cellColorMode("fixed");texture.cellColor(0,0,0);
  texture.charColorMode(byId("style").value==="mono"?"fixed":"sampled");
  if(byId("style").value==="mono")texture.charColor(230,230,230);
}
try {
  if(!globalThis.textmode?.create)throw new Error("Audited textmode bundle missing.");
  t=textmode.create({canvas,width:1920,height:1080,fontSize:12,pixelDensity:1,frameRate:30});
  canvas.addEventListener("webglcontextlost",e=>{e.preventDefault();fault("GPU context lost.");});
  source.addEventListener("error",()=>fault("Local fixture failed."));
  t.setup(()=>{
    byId("start").disabled=false;
    status.textContent="Ready for local synthetic fixture only. GPU/latency acceptance pending.";
  }).catch(()=>fault("Textmode initialization failed."));
  t.draw(()=>{
    t.background(0);
    if(running&&!faulted&&texture&&source.readyState>=2)t.image(texture);
  });
  byId("start").addEventListener("click",async()=>{
    if(faulted)return;
    try{await source.play();if(faulted||document.hidden){source.pause();return;}if(!texture){texture=t.createTexture(source);configure();}running=true;canvas.style.visibility="visible";status.textContent="Local picture conversion preview only.";}
    catch(e){fault("Playback failed.");}
  });
  byId("stop").addEventListener("click",stop);
  for(const id of ["style","ramp"])byId(id).addEventListener("change",configure);
  byId("size").addEventListener("change",()=>{if(!faulted)t.fontSize(Number(byId("size").value));});
  document.addEventListener("visibilitychange",()=>{if(document.hidden)stop();});
} catch(e){fault(e.message);}
