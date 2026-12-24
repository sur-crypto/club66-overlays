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
uniform sampler2D irisPrior;// mode 3: its own last output
uniform float irisFrames;  // mode 3: camera frames since the last state (at least 1)
uniform vec4 irisStep;     // mode 3: seconds since the last state (0: hold it; below 0: start where it stands at 0), the servo's
                           // natural frequency (radians a second), its damping, and the fastest the iris moves (stops a second)
const float IRIS_REF=.26;  // the light AUTO IRIS brings the camera's frame to (its centre-weighted mean, in light): set so typical looks film at about their level without it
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
    if(mode>2.5){
        // AUTO IRIS's state (1 x 1; README.md, "Camera"). frame is mode 0's grid of the camera's own last frame, 64 x 40:
        // the video the iris is driven by, so whatever reaches it (the picture, the mask and lines, HALATION, EHT, the
        // strobe, POWER, the camera's noise) counts. It is metered at 16 x 12 points, weighted to the centre. The error
        // is the stops that bring that light to IRIS_REF; the iris turns by a servo of natural frequency irisStep.y and
        // damping irisStep.z, no faster than irisStep.w stops a second, within -6 to +4 stops of where it stands as
        // before. It meters once a camera frame and holds that error through the frame, so a quick servo with little
        // damping overshoots and, past that, hunts. Over irisFrames frames with no new video (a stall), the error each
        // frame is what it would have metered: the light's target stays where the last frame put it.
        // Stored: the opening (r, g) and its speed (b, a), sixteen bits each; 0 stops and 0 speed are exact.
        float sum=0.,wsum=0.;
        for(int j=0;j<12;j++)for(int i=0;i<16;i++){
            vec2 d=vec2((float(i)+.5)/8.-1.,(float(j)+.5)/6.-1.);
            float w=exp(-2.*dot(d,d));
            sum+=w*dot(light(.5+.5*d),vec3(.2126,.7152,.0722));wsum+=w;
        }
        vec4 p=floor(texture2D(irisPrior,vec2(.5))*255.+.5);
        float at=(p.r*256.+p.g)/65536.*16.-8.,v=(p.b*256.+p.a)/65536.*128.-64.;
        if(irisStep.x<0.){at=0.;v=0.;}
        else if(irisStep.x>0.){
            float want=at+log2(IRIS_REF/max(sum/wsum,1e-5)),h=irisStep.x/irisFrames/4.,w=irisStep.y;
            for(int f=0;f<32;f++){
                if(float(f)>=irisFrames)break;
                float e=want-at;
                for(int k=0;k<4;k++){v=clamp(v+h*(w*w*e-2.*irisStep.z*w*v),-irisStep.w,irisStep.w);at+=h*v;}
                if(at<-6.||at>4.){at=clamp(at,-6.,4.);v=0.;}
            }
        }
        float a=min(floor((at+8.)/16.*65536.+.5),65535.),b=min(floor(clamp((v+64.)/128.,0.,1.)*65536.+.5),65535.);
        gl_FragColor=vec4(floor(a/256.),mod(a,256.),floor(b/256.),mod(b,256.))/255.;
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
