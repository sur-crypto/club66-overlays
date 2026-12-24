// CLUB66 camera: a video camera filming the set, and the set's beam on the beat (STROBE). See README.md, "Camera"
// and "Strobe". With the camera off (filming 0) this pass shows the set's picture with the strobe applied.
// Every output pixel is one photosite of a Bayer sensor. Each site integrates the light of the tube it looks at
// over its own exposure window, through its colour filter, and the picture is demosaiced from its neighbours.
// Nothing is drawn: the bars come from the rolling shutter sampling the beam's refresh, the moire from the sensor
// sampling the aperture grille and the scanlines, the colour fringes from the demosaic and the phosphors' decay.
#ifdef GL_ES
precision highp float;
#endif
// The set's last four pictures, as the screen pass drew them (display-encoded), oldest first; all four the same one
// when the set is still. A picture goes up at the start of a field (vertical sync): shown1 to shown3 from field upAt,
// counted as phase is; a slot not in use is far ahead.
uniform sampler2D shown0, shown1, shown2, shown3;
uniform vec3 upAt;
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
uniform float span;                 // the frame's length in seconds (the time since the last frame shown)
// The camera works as a camera does: the sensor (stage 1) writes each photosite's reading of its own colour, from its
// own row's exposure, to a RAW picture (raw); the demosaic (stage 2) makes the colour from nine of those readings.
// Interlaced, each site also records what it reads in the other field, so a pixel's colour comes from its own field.
// RAW is in light where the GPU draws into half float (rawLinear 1), otherwise encoded into 8 bits.
uniform float stage, rawLinear;
uniform sampler2D raw;
// AUTO IRIS (README.md, "Camera"): the iris's opening, in stops from where it stands as before (halo.frag's mode 3).
uniform float irisOn;
uniform sampler2D irisState;
float irisAt(){vec4 p=floor(texture2D(irisState,vec2(.5))*255.+.5);return (p.r*256.+p.g)/65536.*16.-8.;}
// LAG (README.md, "Camera"): a tube camera. Its photoconductive target holds each site's charge, and the beam that
// reads it takes only part of the charge a frame; what it leaves is read in the frames after. lag.x is the share it
// leaves of a small charge (the share falls as the charge grows: lag.y is the charge that halves it), and lag.z the
// most the beam can take a frame, so a highlight brighter than that stays on the target and is read off over the
// frames that follow. lag.w: frames since the last (1 to 4), or 0 to start from a steady picture of this light.
// Off (lag.x 0), RAW holds the sensor's readings as before; on, RAW holds the target's charge, and lagPrior the last
// frame's.
uniform vec4 lag;
uniform sampler2D lagPrior;
// The light the target collects while the shutter is open, against what it collects at the camera's usual shutter:
// the beam works on the charge in that light, and the camera's gain lifts what it reads by the inverse. RAW keeps the
// charge in the reading's own units (the charge over lagCollect), so it keeps RAW's precision at any shutter.
uniform float lagCollect;
// The set's beam, from its receiver: it sweeps every sweepPeriod fields (1 when locked to sync), sweepShift fields from
// a locked set's timing; with V BEND on (sweepBent), sweepTable holds each row's own delay in lines (128 is none).
uniform float sweepPeriod, sweepShift, sweepBent;
uniform sampler2D sweepTable;
uniform sampler2D halo;
uniform vec3 halation;
uniform vec2 converge;
uniform float aspect;
const float PI=3.14159265359;
const vec3 DECAY=vec3(.4e-3,.06e-3,.012e-3); // P22 phosphors, 1/e decay in seconds: red (10% at about 0.9 ms), green, blue

// The face (README.md, "Glass"). CONVERGE: the in-line guns' outer beams land apart from the green one, by a static
// error and one the yoke's field adds toward the edges (in screen widths: converge.x, and converge.y at the corners).
// HALATION: light from the phosphor that the faceplate's outer surface reflects back by total internal reflection
// (past about 41 degrees) lands again on the phosphor in a ring around where it was made, a few glass thicknesses out;
// the phosphor layer and the glass spread some of it close in. halo.frag spreads the face's light so on a small grid
// (the square root of the light it adds); halation.x + halation.y above 0 means it is on.
vec2 landing(vec2 uv){
    vec2 d=uv*2.-1.;
    return vec2(converge.x+converge.y*d.x*(d.x*d.x+.5*d.y*d.y),.5*converge.y*d.x*d.x*d.y*aspect);
}
// PURITY, MAGNET and DEGAUSS (README.md, "Glass"): where each beam lands against its own phosphor stripe. A field in
// the tube's bell (the yoke and purity rings set wrong, a magnet at the glass, a magnetised mask, the degaussing coil)
// turns the beams on their way to the mask, so they pass its slits at another angle and land on their neighbours'
// stripes. The grille's stripes run up the face, so only the error across counts, in stripes (a third of a triad).
// The magnet's and the coil's fields also move the picture, by much more (their lever is the throw to the screen).
uniform vec2 purity;      // landing error in stripes: at the centre, and its growth out to the sides
uniform vec4 magnet;      // the magnet: where (as uv), how far from the glass (screen heights), how far it bends the picture
uniform vec2 magnetLand;  // the landing error at its peak, in stripes: the magnet's own field, and what the mask keeps
uniform vec3 keptAt;      // where the mask keeps it (as uv), and the height of the field it kept
uniform vec3 degauss;     // the coil's field now: landing error (stripes), bend (screen heights), the mains phase (cycles)
// A magnet's field across the beams, a distance r out from it at a height h: 1 at its peak, r = h/2.
uniform vec4 eht;          // EHT and POWER: the sag's size (EHT), POWER's light, and the deflection's width and height
                           // (POWER's collapse; 1 while on)
uniform float ehtOn;
uniform sampler2D ehtState;// halo.frag's mode 2: each twentieth of the raster's sag line by line (r, about .5), and the
                           // picture's light as the supply holds it (g)
// Where the beam that lands at uv was aimed in the picture: the raster grown with the picture's light (or collapsed)
// about its centre, each line by its own width.
vec2 ehtK;                 // ehtAim's raster size here, against the face's (width, height)
vec2 ehtAim(vec2 uv){
    float grow=eht.x*texture2D(ehtState,vec2(.5)).g,h=(1.+grow)*eht.w,y=.5+(uv.y-.5)/h;
    float w=.7*eht.x*(2.*texture2D(ehtState,vec2(.5,clamp(y,0.,1.))).r-1.);
    ehtK=vec2((1.+grow+w)*eht.z,h);
    return vec2(.5+(uv.x-.5)/ehtK.x,y);
}
// How much of a pixel (half of it ph, in the face's units) the raster covers along one axis, for the beam aimed at a
// with the raster k times the face: a raster collapsed thinner than a pixel still lights it, in proportion.
float ehtCover(float a,float ph,float k){float hw=ph/max(k,1e-4);return clamp((min(a+hw,1.)-max(a-hw,0.))/(2.*hw),0.,1.);}
// The light the face gives for light c (in light, from a share of the exposure): the supply's sag dims it, POWER's
// light, and the beam's own glow as the bias collapses with the set (a black picture still leaves a line, then a spot).
vec3 ehtLight(vec3 c,float share){
    return min(vec3(share),(c+.35*share*(1.-eht.w))*eht.y*(1.-2.7*eht.x*texture2D(ehtState,vec2(.5)).g));
}
float dipole(float r,float h){float u=r/h,q=inversesqrt(1.+u*u);return 3.4939*u*q*q*q*q*q;}
// x: the landing error across, in stripes; yz: how far the beam aimed at uv lands from it, in uv.
vec3 magnetic(vec2 uv){
    vec2 d=uv*2.-1.,k=vec2(aspect,1.);
    float err=purity.x+purity.y*(d.x*(1.+.3*d.y*d.y)+.12*d.y);
    vec2 bend=vec2(0.);
    if(magnetLand.x>0.){
        // The force on a beam crossing the magnet's field is around the magnet: the picture swirls about it.
        vec2 m=(uv-magnet.xy)*k;float r=length(m)+1e-6;vec2 around=vec2(-m.y,m.x)/r;
        err+=magnetLand.x*dipole(r,magnet.z)*around.x;
        bend+=magnet.w*dipole(r,1.6*magnet.z)*around;
    }
    if(magnetLand.y>0.){
        // The magnetised mask: the field it kept, where it was, with no bend (its lever is only the mask's gap).
        vec2 m=(uv-keptAt.xy)*k;float r=length(m)+1e-6;
        err+=magnetLand.y*dipole(r,keptAt.z)*(-m.y/r);
    }
    if(degauss.x>0.){
        // The coil round the face: its field is strongest at the rim and swings once a field (the mains), so it
        // changes down the screen as the beam scans it.
        vec2 m=(uv-.5)*k;float r=length(m)/(.5*length(k))+1e-6;vec2 around=vec2(-m.y,m.x)/(length(m)+1e-6);
        float s=cos(6.2831853*(degauss.z-uv.y));            // its phase is the app's
        err+=degauss.x*s*(.5*d.x+.8*r*around.x);
        bend+=degauss.y*s*r*around;
    }
    return vec3(err,bend/k);
}
// The light a stripe gives is its phosphor's efficiency times the current of the beams that land on it. Each gun's
// current is what its own stripe needs for the colour asked (red's phosphor is the weakest, so its gun runs the
// hardest). A beam's spot is 0.9 of a stripe's pitch and the phosphor 0.65, the black matrix between: the spot covers
// its stripe until it is 0.125 out, then loses light to the black, then lights the next stripe from 0.225 on.
vec3 land(vec3 c,float err){
    const vec3 eff=vec3(.62,1.,.78);const float S=.45,P=.325;
    vec3 i=c/eff;float n=floor(err),u=err-n;n=mod(n+.5,3.);       // .5, 1.5 or 2.5: safe at half precision
    float a0=max(0.,min(u+S,P)-max(u-S,-P))/(2.*P),a1=max(0.,min(u+S,1.+P)-max(u-S,1.-P))/(2.*P);
    vec3 a=n<1.?i:n<2.?i.brg:i.gbr,b=n<1.?i.brg:n<2.?i.gbr:i;
    return eff*(a0*a+a1*b);
}
vec3 haloLight(vec2 uv){vec3 t=texture2D(halo,uv).rgb;return t*t;}
float hash(vec3 p){
    p=fract(p*vec3(.1031,.1030,.0973));
    p+=dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}
// Sensor site (column, row from the top) to screen coordinates (0..1, y from the top).
vec2 encodeRaw(vec2 v){return rawLinear>.5?v:pow(clamp((v+.0625)/4.0625,0.,1.),vec2(1./2.2));}
float decodeRaw(float x){return rawLinear>.5?x:4.0625*pow(x,2.2)-.0625;}
// What the beam reads of a site holding charge q.
float beamRead(float q){return min((1.-lag.x/(1.+max(q,0.)/lag.y))*q,lag.z);}
// The target's charge after this frame's light (the reading L, as collected): the last frame's, less what the beam
// read, and the light, once for each frame since; starting, the charge a steady picture of this light holds, where the
// beam reads it each frame: q(1-s/(1+q/q0))=L, a quadratic in q (below 0, a small charge's share).
vec2 target(vec2 L){
    L*=lagCollect;
    vec2 q;
    if(lag.w<.5){
        vec2 b=1.-lag.x-L/lag.y;
        q=mix(L/(1.-lag.x),.5*lag.y*(-b+sqrt(max(b*b+4.*L/lag.y,0.))),step(0.,L));
    }else{
        vec4 t=texture2D(lagPrior,gl_FragCoord.xy/size);q=vec2(decodeRaw(t.r),decodeRaw(t.g))*lagCollect;
        for(int i=0;i<4;i++){if(float(i)>=lag.w)break;q+=L-vec2(beamRead(q.x),beamRead(q.y));}
    }
    return clamp(q,-.0625,4.)/lagCollect;            // the target saturates at its own charge, not the reading's
}
float rawAt(vec2 o){
    // Past the sensor's edge, the site on the other side of this one: it sits under the same colour filter.
    vec2 p=gl_FragCoord.xy+vec2(o.x,-o.y);
    p=mix(p,2.*gl_FragCoord.xy-p,vec2(lessThan(p,vec2(0.)))+vec2(greaterThan(p,size)));
    vec4 t=texture2D(raw,p/size);
    float x=decodeRaw(interlace>.5&&abs(o.y)>.5?t.g:t.r);
    return lag.x>0.?beamRead(x*lagCollect)/lagCollect:x;
}
vec2 toScreen(vec2 s){
    vec2 shape=vec2(size.x/size.y,1.);
    vec2 d=((s+.5)/size-.5)*shape;
    d*=1.+.03*dot(d,d);                 // a little barrel distortion from a wide lens
    d=mat2(rot.x,rot.y,-rot.y,rot.x)*d/scale;
    return d/shape+.5+offset;
}
// Light from the phosphor stripes of channel k at screen x, as the sites see it: a Fourier series of Gaussian
// stripes. Mean 1.
float grille(float x,float k){
    float u=2.*PI*(x*triads-(k+.5)/3.);
    return 1.+grilleGain.x*cos(u)+grilleGain.y*cos(2.*u)+grilleGain.z*cos(3.*u);
}
// MASK (README.md, "Glass"): 0 the aperture grille (tubeMask alone); 1 a slot mask, the grille's stripes cut by
// bridges that step half a pitch from one triad to the next; 2 a delta mask, round dots of each colour on its own
// triangular lattice; 3 no mask: a monochrome tube, its P31 phosphor lit by the picture's light. Each 2-D pattern is
// the few components the pixels (or the sites) keep, weighted as the grille's are (maskA, maskB from the app).
uniform float maskKind;
uniform vec4 maskA, maskB; // slot: (bridges a picture height, the two diagonal and the second vertical component's
                           // gains); delta: (the lattice's cycles across and down), (its three components' gains)
const vec3 P31=vec3(.28,1.,.38);
float slotBars(vec2 uv){
    float v=6.2831853*uv.y*maskA.x,hx=3.1415927*(uv.x*triads-.5);
    return max(0.,1.+maskA.y*cos(v+hx)+maskA.z*cos(v-hx)+maskA.w*cos(2.*v));
}
vec3 dotMask(vec2 uv){
    vec3 ph=6.2831853*vec3(0.,1.,2.)/3.;   // the three vectors sum to nothing, so a colour's three phases must too
    float a1=6.2831853*uv.y*maskA.y,a2=6.2831853*(-uv.x*maskA.x-.5*uv.y*maskA.y),a3=6.2831853*(uv.x*maskA.x-.5*uv.y*maskA.y);
    return max(vec3(0.),1.+maskB.x*cos(a1-ph)+maskB.y*cos(a2-ph)+maskB.z*cos(a3-ph));
}
// Light from channel k's phosphor at screen q, as the sites see it, for the tube's mask. Mean 1.
float maskAt(vec2 q,float k){
    if(maskKind<.5)return grille(q.x,k);
    if(maskKind<1.5)return max(0.,grille(q.x,k))*slotBars(q);
    if(maskKind<2.5){vec3 d=dotMask(q);return k<.5?d.r:k<1.5?d.g:d.b;}
    return 1.;
}
// The beam's spot across the lines: Gaussian, wider when it is bright. Mean 1.
float scan(float y,float level){
    float sigma=.22+.2*level,u=2.*PI*(y*lines-.5),w=-2.*PI*PI*sigma*sigma;
    return 1.+2.*exp(w)*lineGain.x*cos(u)+2.*exp(4.*w)*lineGain.y*cos(2.*u);
}
// What the beam does on one pass at a given beat: x draws the picture, y drives the tube to peak white. CUT blanks
// the beam for the first share of each hit, FLASH whites it, DOUBLE whites it twice with a dark gap between. The
// strobe's gate is retriggered by each hit and needs a field to recover, so at full duty the picture still comes
// through for the last field of each hit (never more than half a hit).
vec2 beam(float at){
    if(strobeMode<0.)return vec2(1.,0.);
    float u=fract(at*hits),on=min(duty,1.-min(.5,beatRate*hits/rate));
    if(strobeMode<.5)return vec2(u<on?0.:1.,0.);
    if(strobeMode<1.5)return u<on?vec2(0.,1.):vec2(1.,0.);
    float d=on/3.;
    return u<d||(u>=2.*d&&u<on)?vec2(0.,1.):u<on?vec2(0.):vec2(1.,0.);
}
// Which of the pictures the beam draws in field m, and that picture's place as a mask.
float slotOf(float m){return dot(step(upAt,vec3(m)),vec3(1.));}
vec4 one(float s){return vec4(equal(vec4(s),vec4(0.,1.,2.,3.)));}
// Light a row collects while it is open, relative to the mean, from each of the set's pictures (oldest x to newest w),
// and in flash the light of passes the strobe drove to white. The beam lights a point of the screen once per field, at
// m + f fields (f: how far through the field the beam reaches it; on SCAN's display, each picture's own), and the
// phosphor then decays with time constant tau. Row j opens at phase + rate*readout*j and stays open for rate*exposure
// fields. Each pass counts by how much of its glow falls inside the window, and by what the beam did on that pass;
// the passes before the window, which only a long phosphor leaves any light from, are summed as a train. Short
// exposures catch some passes and miss others. Interlaced, each field is read out and open within a field's time,
// and the odd rows' field opens fieldGap after the even rows'.
float openTime(){return interlace>.5?min(exposure,fieldGap):exposure;}
// When in its sweep the beam crosses screen height y (0 at the top), in fields from the sweep's start as a locked set's.
float crossing(float y){
    float c=(21.+lines*clamp(y,0.,1.))/262.+sweepShift;
    if(sweepBent>.5)c+=(floor(texture2D(sweepTable,vec2(clamp(y,0.,1.),.5)).r*255.+.5)-128.)/262.;
    return c;
}
float readTime(){return interlace>.5?min(readout,fieldGap):readout;}
// On the raster the passes come a sweep apart (P fields, at least 0.2), each drawing the picture up in the field it
// falls in; on SCAN's display, one a field, each picture at its own time. A sweep under a field draws a share P of the
// field's picture (which holds the light of every sweep that crossed the row); the strobe's white is each pass's own.
vec4 exposed(float j,vec4 f,float tau,float late,out float flash){
    float a=phase+rate*readTime()*j/size.y+late*rate*fieldGap;
    float P=vector>.5?1.:sweepPeriod,f0=vector>.5?0.:mod(f.x,P),share=min(P,1.);
    float b=a+rate*openTime(),t=max(rate*tau,1e-5),m0=floor(a/P)-1.;
    vec4 e=vec4(0.);flash=0.;
    if(t>.05){
        // The passes before m0, one a sweep, each exp(-P/t) of the light of the one after: the picture shown then.
        float at=vector>.5?0.:(m0-1.)*P+f0,s=slotOf(vector>.5?m0-1.:floor(at));
        if(vector>.5)at=m0-1.+dot(f,one(s));
        vec2 x=beam(beat+(at-phase)/rate*beatRate)*(exp(-(a-at)/t)-exp(-(b-at)/t))/(1.-exp(-P/t));
        e+=share*x.x*one(s);flash+=x.y;
    }
    // Passes come later sweep by sweep (f is under a sweep), so the first one past the window ends the count.
    for(int i=0;i<14;i++){
        float m=m0+float(i),at=vector>.5?0.:m*P+f0,s=slotOf(vector>.5?m:floor(at));
        if(vector>.5)at=m+dot(f,one(s));
        if(at>b)break;
        vec2 x=(at<=a?exp(-(a-at)/t)-exp(-(b-at)/t):1.-exp(-(b-at)/t))*beam(beat+(at-phase)/rate*beatRate);
        e+=share*x.x*one(s);flash+=x.y;
    }
    float n=rate*openTime();flash/=n;
    return e/n;
}
// One photosite's reading of its own colour channel, given its row's exposure to each picture in each colour (r, g,
// b) and the strobe's flashes (flash).
float site(vec2 s,vec4 r,vec4 g,vec4 b,vec3 flash){
    float k=mod(s.x,2.)+mod(s.y,2.);                 // 0 red (even, even), 1 green, 2 blue (odd, odd)
    vec2 q=toScreen(s);
    float light=.003;                                // the dark room and the bezel
    if(min(q.x,q.y)>=0.&&max(q.x,q.y)<=1.){
        vec2 at=vec2(q.x,1.-q.y);float qy=q.y,err=0.;
        // PURITY, MAGNET and DEGAUSS: the picture lands where the field sends it, on the stripes it sends it to.
        bool mag=purity.x+purity.y+magnetLand.x+magnetLand.y+degauss.x>0.;
        // EHT and POWER: the raster as the high voltage and the deflection draw it (its lines with it).
        bool sag=ehtOn>.5;
        vec2 ea=at;
        if(sag){at=ehtAim(at);qy=1.-at.y;ea=at;}
        if(mag){vec3 m=magnetic(at);err=m.x;at-=m.yz;qy+=m.z;}
        vec2 aim=at;                                 // where the green gun's beam is aimed, before CONVERGE
        // Each gun's beam lands where CONVERGE puts it: this site's colour is the picture's from there.
        if(converge.x+converge.y>0.)at+=(k<.5?-1.:k>1.5?1.:0.)*landing(at);
        vec4 e=k<.5?r:k<1.5?g:b;
        // The pictures this site caught, each by the share of its light the window held. A share under 1e-4 (the last
        // of a short phosphor's glow) is below the sensor's noise and is not read.
        vec3 seen=vec3(0.);
        if(e.x>1e-4)seen+=e.x*pow(texture2D(shown0,at).rgb,vec3(2.2));
        if(e.y>1e-4)seen+=e.y*pow(texture2D(shown1,at).rgb,vec3(2.2));
        if(e.z>1e-4)seen+=e.z*pow(texture2D(shown2,at).rgb,vec3(2.2));
        if(e.w>1e-4)seen+=e.w*pow(texture2D(shown3,at).rgb,vec3(2.2));
        if(halation.x+halation.y>0.)seen+=dot(e,vec4(1.))*haloLight(at);
        if(mag){seen=land(seen,maskKind>2.5?0.:err);if(aim.x<0.||aim.x>1.||aim.y<0.||aim.y>1.)seen=vec3(0.);}   // past the raster's edge
        if(sag)seen=ehtLight(seen,dot(e,vec4(1.)))*ehtCover(ea.x,.5/size.x,ehtK.x)*ehtCover(ea.y,.5/size.y,ehtK.y);
        if(maskKind>2.5){seen=P31*dot(seen,vec3(.2126,.7152,.0722));flash=P31*dot(flash,vec3(.2126,.7152,.0722));}   // a monochrome tube: its phosphor's colour
        float c=k<.5?seen.r:k<1.5?seen.g:seen.b,fl=k<.5?flash.r:k<1.5?flash.g:flash.b;
        float level=dot(seen,vec3(.2126,.7152,.0722))/max(dot(e,vec4(1.)),1e-3);
        float structure=max(0.,maskAt(q,k))*max(0.,scan(qy,level));
        light=(c+fl)*mix(1.,structure,density)+.003;
    }
    light*=mix(1.,exp2(irisAt()),irisOn);
    // Shot noise grows with the gain a short exposure needs; read noise is the floor.
    float gain=1./min(1.,rate*openTime());
    float sigma=sqrt(1.2e-4*gain*light)+.0015*gain;
    return light+sigma*3.4641*(hash(vec3(s,frame))-.5);
}
void main(){
    if(filming<.5){
        // No camera: the light the set gave out over the frame. Every pass of the beam over a row in that time counts
        // (both fields at 30 frames a second), each as the strobe left the beam then; the phosphor (P22) gives out a
        // pass's light within the field, so each counts whole, and they add in light. The beam is part way down the
        // screen, so a strobe edge that falls mid-field cuts the picture at the beam.
        vec2 uv=gl_FragCoord.xy/size;
        float first=mod(fieldNow-crossing(1.-uv.y),sweepPeriod)/rate,n=0.;
        vec2 e=vec2(0.);
        for(int k=0;k<40;k++){float age=first+float(k)*sweepPeriod/rate;if(k>0&&(age>span||float(k)>=8./sweepPeriod))break;e+=beam(beat-age*beatRate);n+=1.;}
        e/=n;
        gl_FragColor=vec4(pow(pow(texture2D(shown0,uv).rgb,vec3(2.2))*e.x+e.y,vec3(1./2.2)),1.);
        return;
    }
    vec2 s=vec2(floor(gl_FragCoord.x),size.y-1.-floor(gl_FragCoord.y));
    // The pixel's row is read out in its own field (odd rows a field later when interlaced). The raster reaches a line
    // at its place down the screen; SCAN's sweeps at their own source line's time (each picture's alpha).
    float late=interlace>.5?mod(s.y,2.):0.;
    vec2 q=toScreen(s),uv=vec2(q.x,1.-q.y);
    vec4 f=vector>.5?vec4(texture2D(shown0,uv).a,texture2D(shown1,uv).a,texture2D(shown2,uv).a,texture2D(shown3,uv).a):
      vec4(crossing(q.y));
    vec3 tau=vector>.5?vectorTau:DECAY;
    if(stage<1.5){
        // The sensor: this site's own reading, in its own colour, through its own row's window.
        float k=mod(s.x,2.)+mod(s.y,2.),t=k<.5?tau.r:k<1.5?tau.g:tau.b,f0,f1;
        vec4 e=exposed(s.y,f,t,late,f0);
        float v0=site(s,e,e,e,vec3(f0)),v1=v0;
        if(interlace>.5){vec4 e1=exposed(s.y,f,t,1.-late,f1);v1=site(s,e1,e1,e1,vec3(f1));}
        gl_FragColor=vec4(encodeRaw(lag.x>0.?target(vec2(v0,v1)):vec2(v0,v1)),0.,1.);
        return;
    }
    float c=rawAt(vec2(0.));
    float l=rawAt(vec2(-1.,0.)),rt=rawAt(vec2(1.,0.));
    float u=rawAt(vec2(0.,-1.)),d=rawAt(vec2(0.,1.));
    float corners=.25*(rawAt(vec2(-1.,-1.))+rawAt(vec2(1.,-1.))+rawAt(vec2(-1.,1.))+rawAt(vec2(1.,1.)));
    float edges=.25*(l+rt+u+d);
    bool evenX=mod(s.x,2.)<.5,evenY=mod(s.y,2.)<.5;
    vec3 rgb;                                        // bilinear demosaic
    if(evenX&&evenY)rgb=vec3(c,edges,corners);
    else if(!evenX&&!evenY)rgb=vec3(corners,edges,c);
    else if(evenY)rgb=vec3(.5*(l+rt),c,.5*(u+d));
    else rgb=vec3(.5*(u+d),c,.5*(l+rt));
    vec2 p=(gl_FragCoord.xy/size-.5)*vec2(size.x/size.y,1.);
    rgb*=vec3(.94,1.,1.07)*(1.-.22*dot(p,p));       // daylight balance on a 9300 K tube; lens falloff
    rgb=max(rgb,0.);
    rgb=mix(rgb,.8+.2*(1.-exp(-(rgb-.8)/.2)),step(.8,rgb)); // highlight shoulder
    gl_FragColor=vec4(pow(rgb,vec3(1./2.2)),1.);
}
