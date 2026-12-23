// CLUB66 SCAN: a scan processor in the manner of the Rutt/Etra, on a vector display. See README.md, "Scan".
// The set's picture drives the display's deflection: each of LINES horizontal sweeps is pushed up the screen by the
// brightness under it (HEIGHT; below 0, down) and lit by the picture's colour or the phosphor's own, then lands on a
// phosphor that fades with PERSIST. The camera, when on, films this display instead of the raster tube.
const scanShaders={
  // at: x along the sweep (0 to 1), the sweep's place up the picture (0 to 1), and the side of the beam (-1 to 1).
  // The deflection amplifier has a limited bandwidth, so the brightness that pushes the beam is smoothed along the
  // sweep. The deflection and the beam's drive follow the video voltage (the picture's display-encoded values); the
  // light the beam makes goes as that drive to the power 2.2, as in any picture tube, and everything after (the beam's
  // spread, the slope, overlapping sweeps, the phosphor) acts on light. The beam is beam pixels across, measured square
  // to its path; where the path is steep the beam crosses more screen in the same time, so each point of it gets less
  // light.
  line:[`attribute vec3 at;
uniform sampler2D picture;uniform float height,beam,step;uniform vec2 size;uniform vec3 tint;uniform float own;
// The strobe, as camera.frag's: mode -1 off, 0 CUT, 1 FLASH, 2 DOUBLE; hits per beat; the share of each hit. beatEnd is
// the beat at the end of this frame (under 64), beatRate beats a second, fieldEnd how far through its field the display
// is then (fields at fieldRate a second), span the frame's length in seconds, tau the phosphor's time constants.
uniform float strobeMode,hits,duty,beatEnd,beatRate,fieldEnd,fieldRate,span;uniform vec3 tau;
// The share of the light a two-layer phosphor (P31, P4) gives out within the field it is drawn in.
uniform float fast;
varying vec3 colour,white,sx,sy;varying float side,when;uniform float settle;
// The gate needs a field to recover after each hit, so at full duty the picture still comes through for a field.
float onShare(){return min(duty,1.-min(.5,beatRate*hits/fieldRate));}
vec2 beamAt(float at){
  if(strobeMode<0.)return vec2(1.,0.);
  float u=fract(at*hits),on=onShare();
  if(strobeMode<.5)return vec2(u<on?0.:1.,0.);
  if(strobeMode<1.5)return u<on?vec2(0.,1.):vec2(1.,0.);
  float d=on/3.;
  return u<d||(u>=2.*d&&u<on)?vec2(0.,1.):u<on?vec2(0.):vec2(1.,0.);
}
vec3 look(float x){
  vec3 s=vec3(0.);
  for(int i=-2;i<=2;i++)s+=texture2D(picture,vec2(clamp(x+float(i)*step*.5,0.,1.),at.y)).rgb*(i==0?.4:abs(float(i))<1.5?.2:.1);
  return s;
}
float luma(vec3 c){return dot(c,vec3(.299,.587,.114));}
vec2 path(float x){return vec2(x,at.y+height*luma(look(x)))*size;}
void main(){
  vec3 c=look(at.x);
  vec2 here=vec2(at.x,at.y+height*luma(c))*size,d=path(at.x+step)-path(at.x-step);
  vec2 n=normalize(vec2(-d.y,d.x));if(n.y<0.)n=-n;
  vec2 p=(here+n*at.z*beam*.5)/size;
  gl_Position=vec4(p*2.-1.,0.,1.);
  // The drive never quite cuts the beam off (4% of full), so the sweeps show faintly over black.
  vec3 light=own>.5?pow(.04+.92*c,vec3(2.2)):tint*pow(.04+.92*luma(c),2.2);
  // When in the field the sweep is drawn: its source line's time, top first, after the blanking, as the raster's.
  // Kept to the 8 bits the phosphor stores it in, so this shader and the fade count the same passes.
  when=floor((21.+240.*(1.-at.y))/262.*255.+.5)/255.;
  // The strobe acts at the beam: this sweep was drawn once a field, at its own place in the field, in each pass lit as
  // the beam was then. What shows at the end of the frame is each pass's light by what is left of it, colour by colour
  // (the last pass, the one before it by the decay since, and so on), as a share of the light all passes would leave.
  // A colour, or a layer, whose light is all given out within the field it is drawn in (under a field's time
  // constant) shows every pass of the frame alike, both fields at 30 frames a second.
  vec3 px=vec3(0.),py=vec3(0.),sum=vec3(0.);
  float first=fract(fieldEnd-when)/fieldRate,passes=0.,fx=0.,fy=0.;
  for(int k=0;k<64;k++){
    float age=first+float(k)/fieldRate;
    if(k>0&&age>span)break;
    vec2 b=beamAt(beatEnd-age*beatRate);vec3 w=mix(exp(-(age-first)/tau),vec3(1.),vec3(lessThanEqual(tau*fieldRate,vec3(1.))));
    px+=w*b.x;py+=w*b.y;sum+=w;fx+=b.x;fy+=b.y;passes+=1.;
  }
  px/=sum;py/=sum;fx/=passes;fy/=passes;
  // Paused, the still picture settled: the passes before these hold the strobe's long-run share of the light (CUT
  // blanks duty of them, FLASH whitens duty, DOUBLE two thirds of duty), in the share the phosphor still holds of them.
  if(settle>.5){
    vec3 r=exp(-passes/(fieldRate*tau));
    float on=onShare();vec2 t=strobeMode<-.5?vec2(1.,0.):vec2(1.-on,strobeMode<.5?0.:strobeMode<1.5?on:2.*on/3.);
    px=px*(1.-r)+r*t.x;py=py*(1.-r)+r*t.y;
  }
  px=mix(px,vec3(fx),fast);py=mix(py,vec3(fy),fast);
  // The phosphor saturates pass by pass: the picture's passes and the white ones each through the knee (line shader).
  float slope=abs(d.x)/max(length(d),1e-4);
  colour=light*slope;white=pow(.96,2.2)*(own>.5?vec3(1.):tint)*slope;sx=px;sy=py;
  side=at.z;
}`,`precision mediump float;
varying vec3 colour,white,sx,sy;varying float side,when;uniform float gain,dither,spread;
// The phosphor saturates where the beam drives it hard, on the beam's own current density, sweep by sweep. At low
// RENDER the beam is drawn wider and dimmer than it is (spread times), so the knee acts at the true density.
vec3 K(vec3 x){return mix(x,.5+.5*(1.-exp(-(x-.5)/.5)),step(.5,x));}
float hash(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
// The sweeps' light at half scale. In 8 bits (no half-float target), rounded at random so faint light adds up right.
void main(){float f=1.-side*side;gl_FragColor=vec4((K(colour*gain*f*f*spread)*sx+K(white*gain*f*f*spread)*sy)/spread*.5+dither*(hash(mod(gl_FragCoord.xy,64.))-.5)/255.,when);}`],
  // The phosphor: the light it held, faded by decay for each colour, plus this frame's beam, which it charges toward.
  // Stored in 8 bits as (light / 4) to the power 1/2.2, so its faint glow keeps its precision, and rounded at random,
  // so faint light fades away as it should instead of sticking. The random numbers need full precision (a 16-bit float,
  // as on many phone and tablet GPUs, would bias them); where only that is offered, the hash is fed small numbers.
  // Alpha keeps the time in the field of the sweep last drawn there.
  fade:[`attribute vec2 pos;varying vec2 uv;void main(){uv=pos*.5+.5;gl_Position=vec4(pos,0.,1.);}`,`#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
uniform sampler2D held,drawn;uniform vec3 rate;uniform float seed,fieldEnd,fields,running;varying vec2 uv;
float hash(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
void main(){
  vec4 h=texture2D(held,uv),d=texture2D(drawn,uv);
  // The phosphor charges toward the sweep once for each pass of the beam over it in this frame: the field
  // boundaries its place in the field (when) crossed, so a frame of 40 ms charges some sweeps twice and some three
  // times, and one shorter than a field charges some not at all. rate is the fields per time constant, colour by colour.
  bool drew=dot(d.rgb,vec3(1.))>.002;
  // Its time as the line shader drew it, 8 bits (so a sweep drawn and then held counts its passes alike).
  float when=floor((drew?d.a:h.a)*255.+.5)/255.,n=floor(fieldEnd-when)-floor(fieldEnd-fields-when);
  vec3 decay=running>.5?exp(-n*rate):vec3(0.);
  vec3 v=4.*pow(h.rgb,vec3(2.2))*decay+(1.-decay)*2.*max(d.rgb,0.);
  // Paused (no decay) the screen is this frame's drawing alone, its times too, so a still frame redraws the same.
  bool fresh=drew||running<.5;
  gl_FragColor=vec4(pow(v/4.,vec3(1./2.2))+(hash(mod(gl_FragCoord.xy,64.)+seed)-.5)/255.,fresh?d.a:h.a);
}`],
  // The display: the phosphor's light (saturated sweep by sweep as it was drawn), display-encoded as the set's picture is.
  // A two-layer phosphor (P31, P4) shows this frame's sweeps by the share its fast layer gives out at once, and its
  // afterglow (the stored light) by the rest.
  show:[`attribute vec2 pos;varying vec2 uv;void main(){uv=pos*.5+.5;gl_Position=vec4(pos,0.,1.);}`,`precision mediump float;
uniform sampler2D phosphor,drawn;uniform float fast;varying vec2 uv;
void main(){vec4 p=texture2D(phosphor,uv);vec3 x=mix(4.*pow(p.rgb,vec3(2.2)),2.*max(texture2D(drawn,uv).rgb,0.),fast);
gl_FragColor=vec4(pow(x,vec3(1./2.2)),p.a);}`],
};
// The vertices of the sweeps: two triangles a segment, SEGMENTS segments a sweep.
function scanGeometry(lines,segments=192){
  const out=new Float32Array(lines*segments*18);let o=0;
  for(let k=0;k<lines;k++){
    const y=(k+.5)/lines;
    for(let s=0;s<segments;s++){
      const a=s/segments,b=(s+1)/segments;
      for(const [x,side] of [[a,-1],[b,-1],[a,1],[a,1],[b,-1],[b,1]]){out[o++]=x;out[o++]=y;out[o++]=side}
    }
  }
  return out;
}
// The phosphor's time constant: 0.02 s at PERSIST 0 to 2 s at 100.
const scanTau=persist=>.02*Math.pow(100,persist/100);
const scanDecay=(persist,dt)=>Math.exp(-Math.max(0,dt)/scanTau(persist));
// PHOSPHOR: the colour each emits and how long each colour of its light lasts, relative to PERSIST, or, where fixed
// gives one, in seconds whatever PERSIST. P7 is two layers: a blue fluorescence that is gone in about 50 microseconds
// (so it shows only where the beam is drawing) over a long yellow-green afterglow. P31 (ZnS:Cu) and P4 (a
// television's white, ZnS:Ag with (Zn,Cd)S:Ag) give out nearly all their light within tens of microseconds (fast, the
// share), as those phosphors do: only their faint afterglow, 3% of P31's light and 1% of P4's, lasts as PERSIST says,
// so at a long PERSIST they leave dim trails, not the bright ones of P7.
const scanPhosphors=[
  {tint:[1,1,1],lasts:[1,1,1]},
  {tint:[.28,1,.38],lasts:[1,1,1],fast:.97},
  {tint:[.92,.94,1],lasts:[1,1,1],fast:.99},
  {tint:[.62,.78,1],lasts:[2.5,2.5,0],fixed:[0,0,5e-5]},
];
// Each colour's time constant, seconds (a two-layer phosphor's afterglow).
const scanTaus=(kind,persist)=>kind.lasts.map((k,i)=>kind.fixed?.[i]||k*scanTau(persist));
// The time constants the camera films: a two-layer phosphor's light is nearly all its fast layer's (about 30 us).
const scanCameraTaus=(kind,persist)=>kind.fast>.5?[3e-5,3e-5,3e-5]:scanTaus(kind,persist);
// The line shader's strobe for one sweep and one colour, for the tests: [share of the picture, share of white] left at
// the end of the frame, for a sweep drawn at when (share of the field) and a phosphor of time constant tau.
function scanLit(s,when,tau,fast=0){
  const on=Math.min(s.duty,1-Math.min(.5,s.rate*s.hits/s.fieldRate));
  const beam=at=>{
    if(s.mode<0)return [1,0];
    const u=((at*s.hits)%1+1)%1;
    if(s.mode===0)return [u<on?0:1,0];
    if(s.mode===1)return u<on?[0,1]:[1,0];
    const d=on/3;return u<d||(u>=2*d&&u<on)?[0,1]:u<on?[0,0]:[1,0];
  };
  when=Math.floor(when*255+.5)/255;
  const first=((s.field-when)%1+1)%1/s.fieldRate;let x=0,y=0,sum=0,passes=0,fx=0,fy=0;
  for(let k=0;k<64;k++){
    const age=first+k/s.fieldRate;if(k>0&&age>s.span)break;
    const b=beam(s.beat-age*s.rate),w=tau*s.fieldRate<=1?1:Math.exp(-(age-first)/tau);
    x+=w*b[0];y+=w*b[1];sum+=w;fx+=b[0];fy+=b[1];passes++;
  }
  x/=sum;y/=sum;fx/=passes;fy/=passes;
  if(s.settle){
    const r=Math.exp(-passes/(s.fieldRate*tau)),t=s.mode<0?[1,0]:[1-on,s.mode===0?0:s.mode===1?on:2*on/3];
    x=x*(1-r)+r*t[0];y=y*(1-r)+r*t[1];
  }
  return [x+fast*(fx-x),y+fast*(fy-y)];
}
function scanDisplay(g,quad){
  const ready=g.getParameter(g.MAX_VERTEX_TEXTURE_IMAGE_UNITS)>0;
  if(!ready)return {ready,resize(){},draw(){},clear(){}};
  const link=([vs,fs],attr)=>{
    const p=g.createProgram();
    for(const [type,src] of [[g.VERTEX_SHADER,vs],[g.FRAGMENT_SHADER,fs]]){
      const s=g.createShader(type);g.shaderSource(s,src);g.compileShader(s);
      if(!g.getShaderParameter(s,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(s));
      g.attachShader(p,s);
    }
    g.bindAttribLocation(p,0,attr);g.linkProgram(p);
    if(!g.getProgramParameter(p,g.LINK_STATUS))throw Error(g.getProgramInfoLog(p));
    return p;
  };
  const line=link(scanShaders.line,'at'),fade=link(scanShaders.fade,'pos'),show=link(scanShaders.show,'pos');
  const lu={};for(const k of ['picture','height','beam','step','size','gain','tint','own','dither','strobeMode','hits','duty','beatEnd','beatRate','fieldEnd','fieldRate','span','tau','settle','fast'])lu[k]=g.getUniformLocation(line,k);
  // The sweeps add up in a half-float target where the GPU can draw into one; otherwise in 8 bits, dithered.
  const half=g.getExtension('OES_texture_half_float'),drawHalf=!!(half&&g.getExtension('EXT_color_buffer_half_float'));
  lu.spread=g.getUniformLocation(line,'spread');const fu={};for(const k of ['held','drawn','rate','seed','fieldEnd','fields','running'])fu[k]=g.getUniformLocation(fade,k);
  g.useProgram(line);g.uniform1i(lu.picture,1);
  g.useProgram(fade);g.uniform1i(fu.held,5);g.uniform1i(fu.drawn,7);
  g.useProgram(show);g.uniform1i(g.getUniformLocation(show,'phosphor'),5);g.uniform1i(g.getUniformLocation(show,'drawn'),7);
  const showFast=g.getUniformLocation(show,'fast');
  const sweeps=g.createBuffer();let built=0,count=0;
  // Two phosphor textures, read one and write the other each frame, and the frame's sweeps. Made on first use.
  let w=0,h=0,made=0,ok=false,cur=0,seed=0,halfMade=false;
  const targets=[0,1,2].map(()=>({fb:g.createFramebuffer(),tex:g.createTexture()}));
  function resize(width,height){w=width;h=height;ok=false}
  function make(){
    ok=true;
    for(const [i,t] of targets.entries()){
      g.activeTexture(g.TEXTURE0+(i===2?7:5));g.bindTexture(g.TEXTURE_2D,t.tex);
      for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.NEAREST);
      for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
      const float=i===2&&drawHalf;
      g.texImage2D(g.TEXTURE_2D,0,g.RGBA,w,h,0,g.RGBA,float?half.HALF_FLOAT_OES:g.UNSIGNED_BYTE,null);
      g.bindFramebuffer(g.FRAMEBUFFER,t.fb);
      g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,t.tex,0);
      let complete=g.checkFramebufferStatus(g.FRAMEBUFFER)===g.FRAMEBUFFER_COMPLETE;
      if(float&&!complete){
        g.texImage2D(g.TEXTURE_2D,0,g.RGBA,w,h,0,g.RGBA,g.UNSIGNED_BYTE,null);
        complete=g.checkFramebufferStatus(g.FRAMEBUFFER)===g.FRAMEBUFFER_COMPLETE;
      }
      if(i===2)halfMade=float&&complete;
      ok=ok&&complete;
      g.clearColor(0,0,0,1);g.clear(g.COLOR_BUFFER_BIT);
    }
    g.bindFramebuffer(g.FRAMEBUFFER,null);g.activeTexture(g.TEXTURE0);
    made=w*h;
  }
  // Draws the display into target (a framebuffer, or null for the canvas), reading the set's picture on unit 1.
  // strobe: {mode, hits, duty, beat (at the end of the frame), rate (beats a second), field (how far through its field
  // the display is then), fieldRate, span (the frame's length, seconds)}, or none.
  function draw(target,v,dt,strobe=null){
    if(made!==w*h||!ok)make();
    if(!ok)return false;
    const lines=Math.round(Math.min(160,Math.max(16,v.scanLines))),kind=scanPhosphors[v.scanPhosphor|0]||scanPhosphors[0];
    if(lines!==built){
      g.bindBuffer(g.ARRAY_BUFFER,sweeps);const geometry=scanGeometry(lines);
      g.bufferData(g.ARRAY_BUFFER,geometry,g.STATIC_DRAW);built=lines;count=geometry.length/3;
    }
    // This frame's sweeps. The beam's current is fixed, so with fewer sweeps each is drawn longer and brighter.
    g.bindFramebuffer(g.FRAMEBUFFER,targets[2].fb);g.clearColor(0,0,0,0);g.clear(g.COLOR_BUFFER_BIT);
    g.useProgram(line);
    g.uniform1f(lu.height,v.scanHeight/100*.6);g.uniform1f(lu.beam,Math.max(2.2,h/300));g.uniform1f(lu.step,1/192);
    g.uniform2f(lu.size,w,h);g.uniform3f(lu.tint,...kind.tint);g.uniform1f(lu.own,(v.scanPhosphor|0)===0?1:0);
    // Light per area of screen does not change with RENDER: where the beam is held at its narrowest, it is dimmer.
    const width=Math.max(2.2,h/300);
    g.uniform1f(lu.dither,halfMade?0:1);g.uniform1f(lu.spread,width/(h/300));
    const s=strobe||{mode:-1,hits:1,duty:0,beat:0,rate:0,field:0,fieldRate:60,span:0};
    g.uniform1f(lu.strobeMode,s.mode);g.uniform1f(lu.hits,s.hits);g.uniform1f(lu.duty,s.duty);
    g.uniform1f(lu.beatEnd,((s.beat%64)+64)%64);g.uniform1f(lu.beatRate,s.rate);g.uniform1f(lu.fieldEnd,s.field);
    g.uniform1f(lu.fieldRate,s.fieldRate);g.uniform1f(lu.span,s.span);g.uniform3f(lu.tau,...scanTaus(kind,v.scanPersist));
    g.uniform1f(lu.settle,dt>0?0:1);g.uniform1f(lu.fast,kind.fast||0);
    g.uniform1f(lu.gain,(.4+1.6*v.scanBeam/100)*64/lines*(h/300)/width);
    g.enable(g.BLEND);g.blendEquation(g.FUNC_ADD);g.blendFuncSeparate(g.ONE,g.ONE,g.ONE,g.ZERO);
    g.bindBuffer(g.ARRAY_BUFFER,sweeps);g.vertexAttribPointer(0,3,g.FLOAT,false,0,0);
    g.drawArrays(g.TRIANGLES,0,count);
    g.disable(g.BLEND);
    // The phosphor charges toward the sweeps and fades by PERSIST; paused, it shows the still picture settled.
    const next=1-cur;
    g.bindFramebuffer(g.FRAMEBUFFER,targets[next].fb);
    g.useProgram(fade);
    g.activeTexture(g.TEXTURE0+5);g.bindTexture(g.TEXTURE_2D,targets[cur].tex);
    g.activeTexture(g.TEXTURE0+7);g.bindTexture(g.TEXTURE_2D,targets[2].tex);
    const persist=v.scanPersist;
    g.uniform3f(fu.rate,...scanTaus(kind,persist).map(t=>1/(s.fieldRate*t)));
    g.uniform1f(fu.fieldEnd,s.field);g.uniform1f(fu.fields,Math.max(0,dt)*s.fieldRate);g.uniform1f(fu.running,dt>0?1:0);
    // Paused, the same rounding every time, so a still frame redraws exactly.
    g.uniform1f(fu.seed,dt>0?(seed=(seed+17.31)%64):0);
    g.bindBuffer(g.ARRAY_BUFFER,quad);g.vertexAttribPointer(0,2,g.FLOAT,false,0,0);
    g.drawArrays(g.TRIANGLE_STRIP,0,4);
    cur=next;
    g.bindFramebuffer(g.FRAMEBUFFER,target);
    g.useProgram(show);g.uniform1f(showFast,kind.fast||0);
    g.activeTexture(g.TEXTURE0+5);g.bindTexture(g.TEXTURE_2D,targets[cur].tex);
    g.drawArrays(g.TRIANGLE_STRIP,0,4);
    g.activeTexture(g.TEXTURE0);
    return true;
  }
  // A dark phosphor: when SCAN comes on, or the picture starts again.
  function clear(){
    if(!ok)return;
    for(const t of targets.slice(0,2)){g.bindFramebuffer(g.FRAMEBUFFER,t.fb);g.clearColor(0,0,0,1);g.clear(g.COLOR_BUFFER_BIT)}
    g.bindFramebuffer(g.FRAMEBUFFER,null);
  }
  return {ready,resize,draw,clear};
}
if(typeof module==='object')module.exports={scanGeometry,scanDecay,scanTau,scanTaus,scanCameraTaus,scanShaders,scanLit,scanPhosphors};
