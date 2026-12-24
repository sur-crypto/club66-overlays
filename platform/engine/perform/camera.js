// The camera filming the set (camera.frag): its settings turned into the physical quantities the shader integrates.
// The set's field rate is the signal chain's: 4 x 315/88 MHz sampling, 910 x 262 + 2 samples a field.
const FIELD_RATE=4*315e6/88/(910*262+2),TRIADS=420,LINES=240,STRIPE=.11;
// MASK: a slot mask's bridges (180 a picture height, so a slot is 1.3 times as tall as a triad is wide, and a fifth of
// their pitch wide) and a delta mask's dot rows (180 a height, so a colour's dots are 1.52 triads apart). Both are well
// clear of the 240 lines (they beat at 60 a height, a fine ripple, not bands), and coarse enough to show at a Retina
// screen's pixels.
const SLOT_ROWS=180,SLOT_BRIDGE=.2,DOT_ROWS=180;
// The slot and delta masks' components (glass.frag and camera.frag's maskA, maskB): keep(fx, fy) is what a sampling
// keeps of fx cycles across the picture and fy down it, and shown how strongly the mask shows.
function maskShape(kind,aspect,keep,shown){
  if(kind===1){
    const tri=TRIADS*aspect*9/16,b=k=>-2*Math.sin(Math.PI*k*SLOT_BRIDGE)/(Math.PI*k*(1-SLOT_BRIDGE));
    return {a:[SLOT_ROWS,shown*b(1)*2/Math.PI*keep(tri/2,SLOT_ROWS),shown*b(1)*2/Math.PI*keep(-tri/2,SLOT_ROWS),shown*b(2)*keep(0,2*SLOT_ROWS)],b:[0,0,0,0]};
  }
  if(kind===2){
    // (The first ring of the lattice alone dips below nothing past a gain of 2/3, which the sites' reading would clip and
    // brighten: held there, the pattern keeps its mean. The true dots are sharper.)
    const gx=DOT_ROWS*Math.sqrt(3)/2*aspect,g=Math.min(2/3,shown*2*Math.exp(-2*Math.PI**2*4/3*STRIPE*STRIPE));
    return {a:[gx,DOT_ROWS,0,0],b:[g*keep(0,DOT_ROWS),g*keep(-gx,-DOT_ROWS/2),g*keep(gx,-DOT_ROWS/2),0]};
  }
  return {a:[0,0,0,0],b:[0,0,0,0]};
}
// SHUTTER 0..100 runs from 1/30 s to 1/2000 s on a log scale; no exposure is longer than a frame.
const exposureFor=v=>Math.min(1/v.fps,Math.pow(30/2000,v.shutter/100)/30);
// How long after a camera frame starts its last row closes, in seconds (camera.frag's readTime + openTime, and the
// second field's delay when interlaced).
function closesAfter(v){
  const gap=1/(2*v.fps),read=v.readout/100/v.fps,open=exposureFor(v);
  return v.interlace>0?Math.min(read,gap)+Math.min(open,gap)+gap:read+open;
}
// The newest camera frame all of whose rows have closed before a picture that goes up in field `field` (counted from
// time 0, at FIELD_RATE): it can be filmed now, from the pictures that went up before. A frame number, or -Infinity.
function frameDone(v,field){return Math.ceil((field/FIELD_RATE-closesAfter(v))*v.fps-1e-9)-1}
function cameraModel(v,time,width,height){
  const fps=v.fps,n=Math.floor(time*fps+1e-9),t=n/fps;
  const field=FIELD_RATE*t;
  // A hand holding the camera: slow drift in three sines that never line up, and a little physiological tremor.
  const h=v.handheld/100,w=(f,p)=>Math.sin(2*Math.PI*f*t+p);
  const drift=(a,b,c)=>.5*w(.23,a)+.3*w(.61,b)+.2*w(1.7,c),tremor=.12*w(9.3,.7);
  const scale=.85*Math.pow(2.6/.85,v.framing/100)*(1+.015*h*drift(2.1,5.3,.4));
  const tilt=(v.tilt/10+.6*h*drift(4.4,1.9,3.1))*Math.PI/180;
  const offset=[h*.010*(drift(1.3,4.1,2.2)+tremor),h*.008*(drift(3.7,.9,5.5)+.8*tremor)];
  // What a square photosite behind the lens blur keeps of a pattern of f cycles per site at angle (a, b).
  const blur=.25+1.2*(1-v.focus/100);
  const sinc=x=>Math.abs(x)<1e-4?1:Math.sin(x)/x;
  const mtf=(f,a,b)=>sinc(Math.PI*f*a)*sinc(Math.PI*f*b)*Math.exp(-2*Math.PI**2*f*f*blur*blur);
  const c=Math.abs(Math.cos(tilt)),s=Math.abs(Math.sin(tilt));
  // The tube takes the frame's shape with the same 240 lines, so its triads keep their pitch: 420 across a 16:9 face.
  const triads=TRIADS*width/height*9/16,triad=triads/(width*scale),line=LINES/(height*scale);
  // A pattern fx cycles across the picture and fy down it, as the rotated sites behind the lens keep it.
  const keep=(fx,fy)=>{const u=fx/(width*scale),w=fy/(height*scale),a=u*Math.cos(tilt)+w*Math.sin(tilt),b=-u*Math.sin(tilt)+w*Math.cos(tilt);
    return sinc(Math.PI*a)*sinc(Math.PI*b)*Math.exp(-2*Math.PI**2*(u*u+w*w)*blur*blur)};
  const mask=maskShape(v.mask|0,width/height,keep,1);
  return {
    start:t,phase:field-Math.floor(field),rate:FIELD_RATE,exposure:exposureFor(v),readout:v.readout/100/fps,
    scale,rot:[Math.cos(tilt),Math.sin(tilt)],offset,triads,lines:LINES,density:v.density/100,frame:n%4096,
    grilleGain:[1,2,3].map(k=>2*Math.exp(-2*Math.PI**2*k*k*STRIPE*STRIPE)*mtf(k*triad,c,s)),
    lineGain:[1,2].map(k=>mtf(k*line,s,c)),maskA:mask.a,maskB:mask.b,
  };
}
// LAG (camera.frag's lag.xyz): the share of a small charge the beam leaves, the charge that halves it, and the most it
// reads a frame. At 70 it leaves 60% of a small charge and about 30% at mid-grey, and reads up to one and a half times
// peak white; past 70 it leaves up to 95% and reads only 0.42 of peak white by 100, so highlights stick and smear.
function lagShape(v){
  const x=(v.lag||0)/100,o=Math.max(0,(x-.7)/.3)**2;
  return x>0?[Math.min(.95,.6*x/.7+.35*o),.25,1.05/x*(1-.6*o)]:[0,1,1];
}
// AUTO IRIS (halo.frag's irisStep.yzw): the servo's natural frequency (radians a second), its damping and the fastest
// it moves (stops a second). Up to 70 it is quicker as it rises (a change of a stop and a half settles in about a second
// at 10, 0.3 s at 70) and overshoots by 3 to 5%. Past 70 by 100 it is twice as quick and its damping falls to a tenth:
// metering once a frame, it is then unstable and hunts without settling, about three-quarters of a stop either way
// about four times a second, and the picture pumps round its level.
function irisShape(v){
  const x=(v.iris||0)/100,o=Math.max(0,(x-.7)/.3)**2;
  return [2*Math.PI*(.3+1.7*Math.min(x,.7)/.7)*(1+o),.7-.6*o,8*(1+o)];
}
if(typeof module==='object')module.exports={cameraModel,exposureFor,closesAfter,frameDone,FIELD_RATE,maskShape,lagShape,irisShape};
