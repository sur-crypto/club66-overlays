// CLUB66 camera: a video camera filming the set, and the set's beam on the beat (STROBE). See README.md, "Camera"
// and "Strobe". With the camera off (filming 0) this pass shows the set's picture with the strobe applied.
// Every output pixel is one photosite of a Bayer sensor. Each site integrates the light of the tube it looks at
// over its own exposure window, through its colour filter, and the picture is demosaiced from its neighbours.
// Nothing is drawn: the bars come from the rolling shutter sampling the beam's refresh, the moire from the sensor
// sampling the aperture grille and the scanlines, the colour fringes from the demosaic and the phosphors' decay.
#ifdef GL_ES
precision highp float;
#endif
uniform sampler2D screen;           // the set's picture, as the screen pass drew it (display-encoded)
uniform sampler2D earlier;          // the set's previous picture, before its newest arrived
uniform float newAt;                // when the set's newest picture arrived, in fields from the camera frame's start
uniform float interlace;            // 1: the frame is two fields, even rows then odd rows fieldGap seconds later
uniform float fieldGap;
uniform vec2 size;                  // sensor sites (= output pixels)
uniform float phase;                // fields of the set elapsed at the start of the camera frame, fractional
uniform float rate;                 // the set's field rate, Hz
uniform float exposure, readout;    // seconds: each row's exposure; the time to read the sensor top to bottom
uniform float scale;                // screen width over frame width
uniform vec2 rot;                   // cos and sin of the camera's roll
uniform vec2 offset;                // where the camera points, in screen widths and heights
uniform float triads, lines;        // aperture-grille triads across the screen; visible lines
// What the photosites keep of each harmonic of the grille and of the lines, from their square aperture and the
// lens blur, worked out once a frame in camera.js. grilleGain also carries the stripes' own shape.
uniform vec3 grilleGain;
uniform vec2 lineGain;
uniform float density;              // how much of the tube's structure there is to see
uniform float frame;                // camera frame number, seeds the sensor noise
uniform float filming;              // 1 with the camera on
uniform float vector;               // 1: the set is SCAN's vector display; its picture's alpha is each sweep's time in the field
uniform vec3 vectorTau;             // the vector display's phosphor time constants, seconds, by colour
// STROBE acts on the set's beam, field by field, locked to the beat. beat is the beat position at the start of the
// camera frame (filming) or now; beatRate is beats per second; fieldNow is how far through its field the set is now.
uniform float beat, beatRate, fieldNow;
uniform float strobeMode, hits, duty; // mode -1 off, 0 CUT, 1 FLASH, 2 DOUBLE; hits per beat; share of each hit
const float PI=3.14159265359;
const vec3 DECAY=vec3(.4e-3,.06e-3,.012e-3); // P22 phosphors, 1/e decay in seconds: red (10% at about 0.9 ms), green, blue

float hash(vec3 p){
    p=fract(p*vec3(.1031,.1030,.0973));
    p+=dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}
// Sensor site (column, row from the top) to screen coordinates (0..1, y from the top).
vec2 toScreen(vec2 s){
    vec2 aspect=vec2(size.x/size.y,1.);
    vec2 d=((s+.5)/size-.5)*aspect;
    d*=1.+.03*dot(d,d);                 // a little barrel distortion from a wide lens
    d=mat2(rot.x,rot.y,-rot.y,rot.x)*d/scale;
    return d/aspect+.5+offset;
}
// Light from the phosphor stripes of channel k at screen x, as the sites see it: a Fourier series of Gaussian
// stripes. Mean 1.
float grille(float x,float k){
    float u=2.*PI*(x*triads-(k+.5)/3.);
    return 1.+grilleGain.x*cos(u)+grilleGain.y*cos(2.*u)+grilleGain.z*cos(3.*u);
}
// The beam's spot across the lines: Gaussian, wider when it is bright. Mean 1.
float scan(float y,float level){
    float sigma=.22+.2*level,u=2.*PI*(y*lines-.5),w=-2.*PI*PI*sigma*sigma;
    return 1.+2.*exp(w)*lineGain.x*cos(u)+2.*exp(4.*w)*lineGain.y*cos(2.*u);
}
// What the beam does on one pass at a given beat: x draws the picture, y drives the tube to peak white. CUT blanks
// the beam for the first share of each hit, FLASH whites it, DOUBLE whites it twice with a dark gap between.
vec2 beam(float at){
    if(strobeMode<0.)return vec2(1.,0.);
    float u=fract(at*hits);
    if(strobeMode<.5)return vec2(u<duty?0.:1.,0.);
    if(strobeMode<1.5)return u<duty?vec2(0.,1.):vec2(1.,0.);
    float d=duty/3.;
    return u<d||(u>=2.*d&&u<duty)?vec2(0.,1.):u<duty?vec2(0.):vec2(1.,0.);
}
// Light a row collects while it is open, relative to the mean: from the set's earlier picture (x), flashes while it
// showed (y), its newest picture (z) and flashes since (w). The beam lights a point of the screen once per field, at
// (k + f) / rate (f: how far through the field the beam reaches it); the phosphor then decays with time constant tau.
// Passes from newAt on draw the newest picture. Row j opens at phase + rate*readout*j and stays open for rate*exposure
// fields. Each pass counts by how much of its glow falls inside the window, and by what the beam did on that pass;
// the passes before the window, which only a long phosphor leaves any light from, are summed as a train. Short
// exposures catch some passes and miss others. Interlaced, each field is read out and open within a field's time,
// and the odd rows' field opens fieldGap after the even rows'.
float openTime(){return interlace>.5?min(exposure,fieldGap):exposure;}
float readTime(){return interlace>.5?min(readout,fieldGap):readout;}
vec4 exposed(float j,float f,float tau,float late){
    float a=phase+rate*readTime()*j/size.y-f+late*rate*fieldGap;
    float b=a+rate*openTime(),t=max(rate*tau,1e-5),cut=newAt-f,m0=floor(a);
    vec4 e=vec4(0.);
    if(t>.05){
        float k=exp(-1./t);
        vec2 train=beam(beat+(m0-1.+f-phase)/rate*beatRate)*(exp(-(a-m0)/t)-exp(-(b-m0)/t))*k/(1.-k);
        e+=m0-1.<cut?vec4(train,0.,0.):vec4(0.,0.,train);
    }
    for(int i=0;i<5;i++){
        float m=m0+float(i);
        if(m>b)break;
        vec2 x=(m<=a?exp(-(a-m)/t)-exp(-(b-m)/t):1.-exp(-(b-m)/t))*beam(beat+(m+f-phase)/rate*beatRate);
        e+=m<cut?vec4(x,0.,0.):vec4(0.,0.,x);
    }
    return e/(rate*openTime());
}
// One photosite's reading of its own colour channel, given the exposure (exposed) of each channel. The nine sites one
// pixel is made from share the pixel's exposure: they are a row apart at most, a few hundredths of a millisecond, and
// all in the same field.
float site(vec2 s,vec4 e0,vec4 e1,vec4 e2){
    float k=mod(s.x,2.)+mod(s.y,2.);                 // 0 red (even, even), 1 green, 2 blue (odd, odd)
    vec2 q=toScreen(s);
    float light=.003;                                // the dark room and the bezel
    if(min(q.x,q.y)>=0.&&max(q.x,q.y)<=1.){
        vec2 at=vec2(q.x,1.-q.y);
        vec4 now=texture2D(screen,at);
        vec3 picture=pow(now.rgb,vec3(2.2));
        float level=dot(picture,vec3(.2126,.7152,.0722));
        float c=k<.5?picture.r:k<1.5?picture.g:picture.b;
        float structure=max(0.,grille(q.x,k))*max(0.,scan(q.y,level));
        vec4 e=k<.5?e0:k<1.5?e1:e2;
        float was=c;
        if(e.x>0.){vec3 p=pow(texture2D(earlier,at).rgb,vec3(2.2));was=k<.5?p.r:k<1.5?p.g:p.b;}
        light=(was*e.x+e.y+c*e.z+e.w)*mix(1.,structure,density)+.003;
    }
    // Shot noise grows with the gain a short exposure needs; read noise is the floor.
    float gain=1./min(1.,rate*openTime());
    float sigma=sqrt(1.2e-4*gain*light)+.0015*gain;
    return light+sigma*3.4641*(hash(vec3(s,frame))-.5);
}
void main(){
    if(filming<.5){
        // No camera: the set as it stands now. The beam is part way down the screen; rows above it were drawn this
        // field, rows below it in the last, so a strobe edge that falls mid-field cuts the picture at the beam.
        vec2 uv=gl_FragCoord.xy/size;
        float back=fract(fieldNow-(21.+lines*(1.-uv.y))/262.)/rate;
        vec2 e=beam(beat-back*beatRate);
        gl_FragColor=vec4(texture2D(screen,uv).rgb*e.x+e.y,1.);
        return;
    }
    vec2 s=vec2(floor(gl_FragCoord.x),size.y-1.-floor(gl_FragCoord.y));
    // The pixel's row is read out in its own field (odd rows a field later when interlaced). The raster reaches a line
    // at its place down the screen; SCAN's sweeps at their own source line's time (the phosphor's alpha).
    float late=interlace>.5?mod(s.y,2.):0.;
    vec2 q=toScreen(s);
    float f=vector>.5?texture2D(screen,vec2(q.x,1.-q.y)).a:(21.+lines*clamp(q.y,0.,1.))/262.;
    vec3 tau=vector>.5?vectorTau:DECAY;
    vec4 e0=exposed(s.y,f,tau.r,late),e1=exposed(s.y,f,tau.g,late),e2=exposed(s.y,f,tau.b,late);
    float c=site(s,e0,e1,e2);
    float l=site(s+vec2(-1.,0.),e0,e1,e2),r=site(s+vec2(1.,0.),e0,e1,e2),u=site(s+vec2(0.,-1.),e0,e1,e2),d=site(s+vec2(0.,1.),e0,e1,e2);
    float corners=.25*(site(s+vec2(-1.,-1.),e0,e1,e2)+site(s+vec2(1.,-1.),e0,e1,e2)+site(s+vec2(-1.,1.),e0,e1,e2)+site(s+vec2(1.,1.),e0,e1,e2));
    float edges=.25*(l+r+u+d);
    bool evenX=mod(s.x,2.)<.5,evenY=mod(s.y,2.)<.5;
    vec3 rgb;                                        // bilinear demosaic
    if(evenX&&evenY)rgb=vec3(c,edges,corners);
    else if(!evenX&&!evenY)rgb=vec3(corners,edges,c);
    else if(evenY)rgb=vec3(.5*(l+r),c,.5*(u+d));
    else rgb=vec3(.5*(u+d),c,.5*(l+r));
    vec2 p=(gl_FragCoord.xy/size-.5)*vec2(size.x/size.y,1.);
    rgb*=vec3(.94,1.,1.07)*(1.-.22*dot(p,p));       // daylight balance on a 9300 K tube; lens falloff
    rgb=max(rgb,0.);
    rgb=mix(rgb,.8+.2*(1.-exp(-(rgb-.8)/.2)),step(.8,rgb)); // highlight shoulder
    gl_FragColor=vec4(pow(rgb,vec3(1./2.2)),1.);
}
