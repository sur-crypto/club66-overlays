// CLUB66 halo: the face's light for HALATION (README.md, "The face"), on a small grid 90 texels high whatever RENDER.
// Mode 0 averages the picture's light over each texel's whole footprint (up to 8 x 8 reads). Mode 1 spreads it as the
// faceplate does: light past the critical angle comes back to the phosphor in a ring a few glass thicknesses out
// (halation.z screen heights; the ring spreads from 0.8 to 1.7 of it, strongest at 1), and the phosphor layer and
// the glass spread some close in (the texel's own light). halation.x and .y are the ring's and the near glow's shares
// of the light. Both modes store the square root of light, so a byte keeps the shadows' steps.
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying vec2 v_texcoord;
uniform sampler2D frame;   // mode 0: the picture the face shows, at RENDER; mode 1: mode 0's average
uniform vec2 source;       // frame's size in pixels
uniform vec2 size;         // the grid's size in texels
uniform float mode;
uniform vec3 halation;
uniform float aspect;      // the picture's width over its height
vec3 light(vec2 uv){vec3 t=texture2D(frame,uv).rgb;return t*t;}
void main(){
    vec2 uv=v_texcoord;
    if(mode<.5){
        vec2 s=source/size,n=clamp(ceil(s),1.,8.);vec3 c=vec3(0.);
        for(int i=0;i<8;i++)for(int j=0;j<8;j++){
            if(float(i)>=n.x||float(j)>=n.y)continue;
            c+=pow(texture2D(frame,uv+((vec2(i,j)+.5)/n-.5)*s/source).rgb,vec3(2.2));
        }
        gl_FragColor=vec4(sqrt(c/(n.x*n.y)),1.);
        return;
    }
    vec3 ring=vec3(0.);
    vec2 d=vec2(1.,0.);                               // 32 directions round the ring, 11.25 degrees apart
    for(int i=0;i<32;i++){
        vec2 o=vec2(d.x/aspect,d.y)*halation.z;
        ring+=.6*light(uv+.8*o)+light(uv+o)+.7*light(uv+1.3*o)+.4*light(uv+1.7*o);
        d=mat2(.98078528,.19509032,-.19509032,.98078528)*d;
    }
    gl_FragColor=vec4(sqrt(halation.x*ring/(32.*2.7)+halation.y*light(uv)),1.);
}
