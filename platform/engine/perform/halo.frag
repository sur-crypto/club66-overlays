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
uniform sampler2D prior;   // mode 2: its own last output
uniform vec2 ehtStep;      // mode 2: the supply's recovery this frame, and its recovery from one twentieth to the next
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
    if(mode>1.5){
        // EHT's state (1 x 20): frame is mode 0's grid of the picture, 64 x 40. The picture's light as the supply holds it
        // (g, recovering from its last by ehtStep.x), and this twentieth's sag (r): the charge the beam drew from the top
        // of the field down to here, beyond that light, recovering by ehtStep.y a twentieth.
        // One read of the grid: the recursion is linear, so the light (dl) and the held light's share (dw) go through it
        // apart, and the held light comes off at the end.
        float row=floor(v_texcoord.y*20.),all=0.,dl=0.,dw=0.;
        for(int k=0;k<20;k++){
            float i=19.-float(k),l=0.;
            for(int x=0;x<64;x++)l+=dot(light(vec2((float(x)+.5)/64.,(2.*i+.5)/40.))+light(vec2((float(x)+.5)/64.,(2.*i+1.5)/40.)),vec3(1./384.));
            all+=l/20.;
            if(i>=row){dl=ehtStep.y*dl+(1.-ehtStep.y)*l;dw=ehtStep.y*dw+(1.-ehtStep.y);}
        }
        float held=mix(texture2D(prior,vec2(.5)).g,all,ehtStep.x);
        gl_FragColor=vec4(clamp(.5+.5*(dl-held*dw),0.,1.),held,0.,1.);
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
