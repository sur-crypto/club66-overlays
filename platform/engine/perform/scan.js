// CLUB66 SCAN: a scan processor in the manner of the Rutt/Etra, on a vector display. See README.md, "Scan".
// The set's picture drives the display's deflection: each of LINES horizontal sweeps is pushed up the screen by the
// brightness under it (HEIGHT; below 0, down) and lit by the picture's own colour, then lands on a phosphor that
// fades with PERSIST. The camera, when on, films this display instead of the raster tube.
const scanShaders={
  // at: x along the sweep (0 to 1), the sweep's place up the picture (0 to 1), and the side of the beam (-1 to 1).
  line:[`attribute vec3 at;
uniform sampler2D picture;uniform float height,beam;uniform vec2 size;
varying vec3 colour;varying float side;
void main(){
  vec3 c=texture2D(picture,at.xy).rgb;
  float y=at.y+height*dot(c,vec3(.299,.587,.114));
  // The beam is beam pixels across, whatever the size of the picture.
  gl_Position=vec4(at.x*2.-1.,y*2.-1.+at.z*beam/size.y,0.,1.);
  colour=c;side=at.z;
}`,`precision mediump float;
varying vec3 colour;varying float side;uniform float gain;
void main(){float f=1.-side*side;gl_FragColor=vec4((colour*.92+.04)*gain*f*f,1.);}`],
  // The phosphor fades: blended as phosphor*decay-floor, so 8 bits still reach black.
  fade:[`attribute vec2 pos;void main(){gl_Position=vec4(pos,0.,1.);}`,`precision mediump float;
uniform float decay;void main(){gl_FragColor=vec4(vec3(1./255.),decay);}`],
  show:[`attribute vec2 pos;varying vec2 uv;void main(){uv=pos*.5+.5;gl_Position=vec4(pos,0.,1.);}`,`precision mediump float;
uniform sampler2D phosphor;varying vec2 uv;void main(){gl_FragColor=vec4(texture2D(phosphor,uv).rgb,1.);}`],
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
const scanDecay=(persist,dt)=>Math.exp(-Math.max(0,dt)/(.02*Math.pow(100,persist/100)));
function scanDisplay(g,quad){
  const ready=g.getParameter(g.MAX_VERTEX_TEXTURE_IMAGE_UNITS)>0;
  if(!ready)return {ready,resize(){},draw(){}};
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
  const lu={};for(const k of ['picture','height','beam','size','gain'])lu[k]=g.getUniformLocation(line,k);
  const decayAt=g.getUniformLocation(fade,'decay');
  g.useProgram(line);g.uniform1i(lu.picture,1);
  g.useProgram(show);g.uniform1i(g.getUniformLocation(show,'phosphor'),5);
  const sweeps=g.createBuffer();let built=0,count=0;
  const phosphor=g.createFramebuffer(),texture=g.createTexture();let w=0,h=0,ok=false;
  g.activeTexture(g.TEXTURE0+5);g.bindTexture(g.TEXTURE_2D,texture);
  for(const key of [g.TEXTURE_MAG_FILTER,g.TEXTURE_MIN_FILTER])g.texParameteri(g.TEXTURE_2D,key,g.NEAREST);
  for(const key of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,key,g.CLAMP_TO_EDGE);
  function resize(width,height){
    w=width;h=height;
    g.activeTexture(g.TEXTURE0+5);
    g.texImage2D(g.TEXTURE_2D,0,g.RGBA,w,h,0,g.RGBA,g.UNSIGNED_BYTE,null);
    g.bindFramebuffer(g.FRAMEBUFFER,phosphor);
    g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,texture,0);
    ok=g.checkFramebufferStatus(g.FRAMEBUFFER)===g.FRAMEBUFFER_COMPLETE;
    if(ok){g.clearColor(0,0,0,1);g.clear(g.COLOR_BUFFER_BIT)}
    g.bindFramebuffer(g.FRAMEBUFFER,null);
  }
  // Draws the display into target (a framebuffer, or null for the canvas), reading the set's picture on unit 1.
  function draw(target,v,dt){
    if(!ok)return false;
    const lines=Math.round(Math.min(160,Math.max(16,v.scanLines)));
    if(lines!==built){
      g.bindBuffer(g.ARRAY_BUFFER,sweeps);const geometry=scanGeometry(lines);
      g.bufferData(g.ARRAY_BUFFER,geometry,g.STATIC_DRAW);built=lines;count=geometry.length/3;
    }
    g.bindFramebuffer(g.FRAMEBUFFER,phosphor);
    // Running, the phosphor fades as phosphor*decay-floor and each frame adds its share, so PERSIST sets how long the
    // light stays, not how bright it is. Paused, the still picture is drawn once at its settled brightness.
    const still=!(dt>0),decay=still?0:scanDecay(v.scanPersist,dt);
    if(still){g.clearColor(0,0,0,1);g.clear(g.COLOR_BUFFER_BIT)}
    g.enable(g.BLEND);
    if(!still){
      g.useProgram(fade);g.uniform1f(decayAt,decay);
      g.blendEquation(g.FUNC_REVERSE_SUBTRACT);g.blendFunc(g.ONE,g.SRC_ALPHA);
      g.bindBuffer(g.ARRAY_BUFFER,quad);g.vertexAttribPointer(0,2,g.FLOAT,false,0,0);
      g.drawArrays(g.TRIANGLE_STRIP,0,4);
    }
    // The sweeps add light. Fewer sweeps leave more of the phosphor dark, so each is a little brighter.
    g.useProgram(line);
    g.uniform1f(lu.height,v.scanHeight/100*.6);g.uniform1f(lu.beam,Math.max(2.2,h/300));g.uniform2f(lu.size,w,h);
    g.uniform1f(lu.gain,(.4+1.6*v.scanBeam/100)*Math.sqrt(64/lines)*(1-decay));
    g.blendEquation(g.FUNC_ADD);g.blendFunc(g.ONE,g.ONE);
    g.bindBuffer(g.ARRAY_BUFFER,sweeps);g.vertexAttribPointer(0,3,g.FLOAT,false,0,0);
    g.drawArrays(g.TRIANGLES,0,count);
    g.disable(g.BLEND);
    g.bindFramebuffer(g.FRAMEBUFFER,target);
    g.useProgram(show);
    g.bindBuffer(g.ARRAY_BUFFER,quad);g.vertexAttribPointer(0,2,g.FLOAT,false,0,0);
    g.drawArrays(g.TRIANGLE_STRIP,0,4);
    return true;
  }
  function clear(){
    if(!ok)return;
    g.bindFramebuffer(g.FRAMEBUFFER,phosphor);g.clearColor(0,0,0,1);g.clear(g.COLOR_BUFFER_BIT);g.bindFramebuffer(g.FRAMEBUFFER,null);
  }
  return {ready,resize,draw,clear};
}
if(typeof module==='object')module.exports={scanGeometry,scanDecay,scanShaders};
