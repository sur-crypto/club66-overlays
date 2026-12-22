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
uniform sampler2D picture;uniform float height,beam,step;uniform vec2 size;uniform vec3 tint;uniform float own;uniform vec2 lit;
varying vec3 colour;varying float side,when;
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
  // lit: the strobe on the beam this frame, the share of the picture drawn and the share driven to white.
  colour=(light*lit.x+lit.y*pow(.96,2.2)*(own>.5?vec3(1.):tint))*abs(d.x)/max(length(d),1e-4);
  side=at.z;
  // When in the field the sweep is drawn: its source line's time, top first, after the blanking, as the raster's.
  when=(21.+240.*(1.-at.y))/262.;
}`,`precision mediump float;
varying vec3 colour;varying float side,when;uniform float gain,dither;
float hash(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
// The sweeps' light at half scale. In 8 bits (no half-float target), rounded at random so faint light adds up right.
void main(){float f=1.-side*side;gl_FragColor=vec4(colour*gain*f*f*.5+dither*(hash(mod(gl_FragCoord.xy,64.))-.5)/255.,when);}`],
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
uniform sampler2D held,drawn;uniform vec3 decay;uniform float seed;varying vec2 uv;
float hash(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
void main(){
  vec4 h=texture2D(held,uv),d=texture2D(drawn,uv);
  vec3 v=4.*pow(h.rgb,vec3(2.2))*decay+(1.-decay)*2.*max(d.rgb,0.);
  // Paused (no decay) the screen is this frame's drawing alone, its times too, so a still frame redraws the same.
  bool fresh=dot(d.rgb,vec3(1.))>.002||decay.r+decay.g+decay.b<1e-6;
  gl_FragColor=vec4(pow(v/4.,vec3(1./2.2))+(hash(mod(gl_FragCoord.xy,64.)+seed)-.5)/255.,fresh?d.a:h.a);
}`],
  // The display: the phosphor's light, which saturates gently when driven hard, display-encoded as the set's picture is.
  show:[`attribute vec2 pos;varying vec2 uv;void main(){uv=pos*.5+.5;gl_Position=vec4(pos,0.,1.);}`,`precision mediump float;
uniform sampler2D phosphor;varying vec2 uv;
void main(){vec4 p=texture2D(phosphor,uv);vec3 x=4.*pow(p.rgb,vec3(2.2));x=mix(x,.5+.5*(1.-exp(-(x-.5)/.5)),step(.5,x));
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
// PHOSPHOR: the colour each emits and how long each colour of its light lasts, relative to PERSIST. P7 is two layers:
// a short blue flash over a long yellow-green afterglow.
const scanPhosphors=[
  {tint:[1,1,1],lasts:[1,1,1]},
  {tint:[.28,1,.38],lasts:[1,1,1]},
  {tint:[.92,.94,1],lasts:[1,1,1]},
  {tint:[.62,.78,1],lasts:[2.5,2.5,.12]},
];
// The strobe on the beam over one frame, as camera.frag's beam(): the share of the frame the picture is drawn and the
// share it is driven to white.
function scanStrobe(mode,hits,duty,from,to){
  if(mode<0)return [1,0];
  let x=0,y=0;const n=8;
  for(let i=0;i<n;i++){
    const u=(((from+(to-from)*(i+.5)/n)*hits)%1+1)%1;
    if(mode===0){x+=u<duty?0:1}
    else if(mode===1){if(u<duty)y++;else x++}
    else{const d=duty/3;if(u<d||(u>=2*d&&u<duty))y++;else if(u>=duty)x++}
  }
  return [x/n,y/n];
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
  const lu={};for(const k of ['picture','height','beam','step','size','gain','tint','own','lit','dither'])lu[k]=g.getUniformLocation(line,k);
  // The sweeps add up in a half-float target where the GPU can draw into one; otherwise in 8 bits, dithered.
  const half=g.getExtension('OES_texture_half_float'),drawHalf=!!(half&&g.getExtension('EXT_color_buffer_half_float'));
  const fu={};for(const k of ['held','drawn','decay','seed'])fu[k]=g.getUniformLocation(fade,k);
  g.useProgram(line);g.uniform1i(lu.picture,1);
  g.useProgram(fade);g.uniform1i(fu.held,5);g.uniform1i(fu.drawn,7);
  g.useProgram(show);g.uniform1i(g.getUniformLocation(show,'phosphor'),5);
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
  // lit: the strobe on the beam this frame (scanStrobe).
  function draw(target,v,dt,lit=[1,0]){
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
    g.uniform1f(lu.dither,halfMade?0:1);
    g.uniform2f(lu.lit,lit[0],lit[1]);g.uniform1f(lu.gain,(.4+1.6*v.scanBeam/100)*64/lines*(h/300)/width);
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
    g.uniform3f(fu.decay,...kind.lasts.map(k=>dt>0?Math.pow(scanDecay(persist,dt),1/k):0));
    // Paused, the same rounding every time, so a still frame redraws exactly.
    g.uniform1f(fu.seed,dt>0?(seed=(seed+17.31)%64):0);
    g.bindBuffer(g.ARRAY_BUFFER,quad);g.vertexAttribPointer(0,2,g.FLOAT,false,0,0);
    g.drawArrays(g.TRIANGLE_STRIP,0,4);
    cur=next;
    g.bindFramebuffer(g.FRAMEBUFFER,target);
    g.useProgram(show);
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
if(typeof module==='object')module.exports={scanGeometry,scanDecay,scanTau,scanShaders,scanStrobe,scanPhosphors};
