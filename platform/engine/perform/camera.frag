// CLUB66 camera: a video camera filming the set. See README.md, "Camera".
// Every output pixel is one photosite of a Bayer sensor. Each site integrates the light of the tube it looks at
// over its own exposure window, through its colour filter, and the picture is demosaiced from its neighbours.
// Nothing is drawn: the bars come from the rolling shutter sampling the beam's refresh, the moire from the sensor
// sampling the aperture grille and the scanlines, the colour fringes from the demosaic and the phosphors' decay.
#ifdef GL_ES
precision highp float;
#endif
uniform sampler2D screen;           // the set's picture, as the screen pass drew it (display-encoded)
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
// Light a row collects while it is open, relative to the mean. The beam lights screen row y once per field, at
// (k + f(y)) / rate; the phosphor then decays with time constant tau. Row j opens at phase + rate*readout*j and
// stays open for rate*exposure fields. Short exposures catch the beam on some rows and miss it on others.
float exposed(float j,float y,float tau){
    float f=(21.+lines*clamp(y,0.,1.))/262.;
    float a=phase+rate*readout*j/size.y-f;
    float b=a+rate*exposure,t=rate*tau;
    float n=floor(b)-floor(a);
    float e=exp(-fract(a)/t)-exp(-(b-floor(a))/t);    // the tail of the pass before the window opened
    if(n>0.)e+=n-exp(-fract(b)/t);                   // passes inside it, the last one still glowing at the close
    return e/(rate*exposure);
}
// One photosite's reading of its own colour channel.
float site(vec2 s){
    float k=mod(s.x,2.)+mod(s.y,2.);                 // 0 red (even, even), 1 green, 2 blue (odd, odd)
    vec2 q=toScreen(s);
    float light=.003;                                // the dark room and the bezel
    if(min(q.x,q.y)>=0.&&max(q.x,q.y)<=1.){
        vec3 picture=pow(texture2D(screen,vec2(q.x,1.-q.y)).rgb,vec3(2.2));
        float level=dot(picture,vec3(.2126,.7152,.0722));
        float c=k<.5?picture.r:k<1.5?picture.g:picture.b;
        float tau=k<.5?DECAY.r:k<1.5?DECAY.g:DECAY.b;
        float structure=max(0.,grille(q.x,k))*max(0.,scan(q.y,level));
        light=c*mix(1.,structure,density)*exposed(s.y,q.y,tau)+.003;
    }
    // Shot noise grows with the gain a short exposure needs; read noise is the floor.
    float gain=1./min(1.,rate*exposure);
    float sigma=sqrt(1.2e-4*gain*light)+.0015*gain;
    return light+sigma*3.4641*(hash(vec3(s,frame))-.5);
}
void main(){
    vec2 s=vec2(floor(gl_FragCoord.x),size.y-1.-floor(gl_FragCoord.y));
    float c=site(s);
    float l=site(s+vec2(-1.,0.)),r=site(s+vec2(1.,0.)),u=site(s+vec2(0.,-1.)),d=site(s+vec2(0.,1.));
    float corners=.25*(site(s+vec2(-1.,-1.))+site(s+vec2(1.,-1.))+site(s+vec2(-1.,1.))+site(s+vec2(1.,1.)));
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
