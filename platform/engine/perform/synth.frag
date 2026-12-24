// CLUB66 SYNTH: a picture made from nothing, which the set is fed as it is fed a clip. See README.md, "SYNTH".
// Three generators, each moving the others. An oscillator: bars at an angle, sine to square (WAVE), its three colours a
// part of a cycle apart (SPREAD), crossed with its own perpendicular (CROSS). A noise field: its SCALE; WARP bends where
// the oscillator and the shape are read; NOISE lays the field over the picture. A shape: a circle or a polygon of SIDES
// at SIZE; KEY inverts the picture inside it; FM rings the oscillator out from the shape's centre. The motion (phase,
// drift, turn) and the sound's reach (zoom, and WARP and NOISE as they arrive) are worked out in synth.js.
#ifdef GL_ES
precision highp float;
#endif
varying vec2 v_texcoord;
uniform vec2 s_size;      // the picture's pixels
uniform float s_phase;    // the oscillator's motion, in cycles
uniform vec2 s_drift;     // the noise field's motion, in its cells (each wrapped at the field's period)
uniform float s_turn;     // the shape's rotation, in radians
uniform float s_zoom;     // the whole picture's scale (above 1, nearer)
uniform vec4 s_osc;       // frequency (cycles a picture height), angle (radians), wave (0 sine to 1 square), spread (0 to 1)
uniform float s_crossed;  // CROSS, 0 to 1
uniform vec3 s_field;     // noise scale (cells a picture height), warp (picture heights), noise over the picture (0 to 1)
uniform vec4 s_shape;     // sides (below 3, a circle), size (picture heights from the centre), key (0 to 1), fm (rings a height)

const float TAU=6.2831853;
// A value for each lattice point, 0 to 1, from arithmetic alone (no sine, so the same on every GPU's precision). The
// field repeats every 256 cells, so the drift wraps there without a jump (and the octaves, at 2 and 4 times, with it).
float lattice(vec2 i){
  vec3 q=fract(mod(i,256.).xyx*vec3(.1361,.1597,.1213));
  q+=dot(q,q.yzx+27.31);
  return fract((q.x+q.y)*q.z);
}
float noise(vec2 p){
  vec2 i=floor(p),f=fract(p),u=f*f*(3.-2.*f);
  return mix(mix(lattice(i),lattice(i+vec2(1.,0.)),u.x),mix(lattice(i+vec2(0.,1.)),lattice(i+vec2(1.,1.)),u.x),u.y);
}
// Three octaves, 0 to 1 (about .5 on average).
float cloud(vec2 p){return .5*noise(p)+.3*noise(p*2.+vec2(7.1,2.9))+.2*noise(p*4.+vec2(3.7,8.3));}
// One cycle a unit of t: a sine at WAVE 0, squarer as it rises, a square wave at 1.
vec3 wave(vec3 t,float w){
  vec3 s=sin(TAU*t);
  return .5+.5*sign(s)*pow(abs(s),vec3(mix(1.,.04,w)));
}
void main(){
  vec2 p=(v_texcoord-.5)*vec2(s_size.x/s_size.y,1.)/s_zoom;
  vec2 q=p*s_field.x+s_drift;
  // (The field is drawn only where it is used: WARP or NOISE above 0.)
  vec2 w=p;
  if(s_field.y>0.)w+=s_field.y*(vec2(cloud(q+vec2(5.2,1.3)),cloud(q+vec2(1.7,9.2)))-.5);
  // The shape's distance from its centre: round, or to the nearest of its sides' lines.
  float c=cos(s_turn),s=sin(s_turn);
  vec2 r=vec2(c*w.x+s*w.y,c*w.y-s*w.x);
  float d=length(r);
  if(s_shape.x>=3.){float k=TAU/s_shape.x,a=atan(r.y,r.x);d*=cos(floor(.5+a/k)*k-a);}
  vec2 dir=vec2(cos(s_osc.y),sin(s_osc.y));
  vec3 apart=vec3(0.,1.,2.)*s_osc.w/3.;
  float t=dot(w,dir)*s_osc.x+s_phase+s_shape.w*d;
  vec3 col=wave(t+apart,s_osc.z);
  if(s_crossed>0.)col=mix(col,abs(col-wave(dot(w,vec2(-dir.y,dir.x))*s_osc.x+.5*s_phase+s_shape.w*d+apart,s_osc.z)),s_crossed);
  if(s_shape.y>0.&&s_shape.z>0.)col=mix(col,1.-col,s_shape.z*(1.-smoothstep(s_shape.y-1.5/s_size.y,s_shape.y+1.5/s_size.y,d)));
  if(s_field.z>0.)col=mix(col,vec3(smoothstep(.25,.75,cloud(q*2.))),s_field.z);
  gl_FragColor=vec4(col,1.);
}
