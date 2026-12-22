// CLUB66 Analog 08. See README.md for provenance and limitations.
#ifdef GL_ES
precision highp float;
#endif
varying vec2 v_texcoord;
uniform sampler2D tex, history, decoded;
uniform float glass;
uniform vec2 size;
uniform float clock, drive, chroma, bend, decay, wet, frameNo;
uniform float hue, sat, bri, con, segments, curvature, density;
uniform float amount, freq, feedback, resonance, clipLevel, zoom, spin, tint, flow, frameStep;
uniform sampler2D composite;
uniform float signal;
// With the camera on (camera.frag) the tube's mask and lines are filmed by it; off, they are drawn here.
uniform float filmed;
// The tube's aperture grille (fixed on the glass) and its raster lines (where the deflection puts them), at the tube's
// own pitch (triads across, lines down), as the output pixels can show them: camera.frag's series, each harmonic
// weighted by the pixel's box aperture and faded out before the pixels' Nyquist limit, so nothing aliases; at low
// RENDER they are finer than the pixels and do not show. Mean 1; they act on light. The gains come from app.js.
uniform float triads, lines;
uniform vec3 grilleGain;
uniform vec2 lineGain;
vec3 tubeMask(float x){
    vec3 u=6.2831853*(x*triads-(vec3(0.,1.,2.)+.5)/3.);
    return max(vec3(0.),1.+grilleGain.x*cos(u)+grilleGain.y*cos(2.*u)+grilleGain.z*cos(3.*u));
}
float tubeLines(float y,float level){
    float sigma=.22+.2*level,u=6.2831853*(y*lines-.5),w=-19.7392088*sigma*sigma;
    return max(0.,1.+2.*exp(w)*lineGain.x*cos(u)+2.*exp(4.*w)*lineGain.y*cos(2.*u));
}
// PAINT: the keyer and the loop (see painted()). trail is the loop's gain for this frame.
uniform float paint, keyClip, keyGain, keyInvert, trail, paintZoom, paintSpin, paintDrift;
uniform int look, shape;
const vec3 Y = vec3(.299,.587,.114);

// Warp and aperture-grille adaptation from Timothy Lottes' PUBLIC DOMAIN
// CRT STYLED SCAN-LINE SHADER (libretro crt-lottes.glsl).
vec2 warp(vec2 p) {
    p = p*2.0-1.0;
    p *= 1.0 + p.yx*p.yx*vec2(.045,.065)*curvature;
    return .5*p+.5;
}
// Adapted from CLUB66 vj_gl.py UV and COLOUR expressions at 847c73e.
vec2 geometry(vec2 uv) {
    if (shape==1) uv.x=1.-abs(2.*uv.x-1.);
    if (shape==2) {
        vec2 aspect=vec2(size.x/size.y,1.);
        vec2 p=(uv-.5)*aspect;
        float w=6.28318530718/segments;
        float a=mod(atan(p.y,p.x+.000001),w);
        a=min(a,w-a);
        uv=length(p)*vec2(cos(a),sin(a))/aspect+.5;
        uv=1.-abs(1.-mod(uv,2.));
    }
    return uv;
}
vec3 grade(vec3 c) {
    float t=radians(hue);
    vec3 n=vec3(.57735026919);
    c=c*cos(t)+cross(n,c)*sin(t)+n*dot(n,c)*(1.-cos(t));
    float l=dot(c,vec3(.2126,.7152,.0722));
    c=mix(vec3(l),c,sat);
    return clamp((c+bri-.5)*con+.5,0.,1.);
}
// With the signal chain running (signal.js), every look starts from the picture the modeled television decoded.
vec3 signalAt(vec2 p) { p=clamp(p,0.,1.); return signal>.5?texture2D(composite,p).rgb:texture2D(tex,p).rgb; }
float grain(vec2 uv) {
    vec3 p=fract(vec3(uv.xyx)*.1031);
    p+=dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}
// Damped quadrature FIR over one scanline. Frequency is relative to the
// sampling grid. Resonance sets the pole radius of the truncated response.
vec3 circuit(vec2 p, vec3 base) {
    float angle=.28+2.52*freq;
    float damping=.46+.525*resonance;
    vec2 stepPhase=damping*vec2(cos(angle),sin(angle));
    vec2 z=vec2(1.,0.);
    vec2 ring=vec2(0.);
    float prev=dot(base,Y);
    for(int i=1;i<=12;i++){
        float x=dot(signalAt(p-vec2(float(i)/768.,0.)),Y);
        ring+=z*(prev-x);
        prev=x;
        z=mat2(stepPhase.x,stepPhase.y,-stepPhase.y,stepPhase.x)*z;
    }
    float lum=dot(base,Y);
    float limit=.12+.88*clipLevel;
    vec2 voltage=clamp(ring*(1.+drive*10.)/limit,-1.,1.);
    float sweep=p.x*(28.+freq*212.)+clock*1.7+lum*6.+
        voltage.x*2.4+.3*sin(p.y*58.+clock);
    float carrier=sin(sweep);
    float level=lum+.21*voltage.y+.14*carrier+.06*sin(clock+10.*p.y);
    vec3 violet=mix(vec3(.02,.04,.94),vec3(.99,.01,.53),.5+.5*carrier);
    vec3 lime=mix(vec3(.02,.75,.05),vec3(.63,1.,0.),.5+.5*cos(sweep));
    vec3 color=mix(violet,lime,smoothstep(.31,.43,level));
    color*=smoothstep(-.08,.28,lum+.25*length(voltage));
    color+=.24*smoothstep(.83,1.1,level);
    return mix(base,mix(vec3(level),color,chroma),amount);
}
// Where a camera pointed at the monitor sees this point of its last frame: framed with zoom, roll and drift.
vec2 loopCoord(vec2 uv,vec3 incoming,float z,float s,float f) {
    vec2 ratio=vec2(size.x/size.y,1.);
    vec2 p=(uv-.5)*ratio;
    float a=s*.137*frameStep;
    p=mat2(cos(a),sin(a),-sin(a),cos(a))*p*exp(-.145*z*frameStep);
    p+=f*frameStep*.023*sin(p.yx*13.+vec2(clock,-clock*.75)+incoming.gr*3.);
    return p/ratio+.5;
}
// PAINT. A keyer, after MIX, switches between the picture and the loop. Its comparator watches the input's luma along the line,
// through the line's bandwidth, and KEY GAIN sets how hard it switches; past the rails it is fully one or the other.
// Where the key is off, the loop shows the set's last frame through its own camera, losing a little bandwidth on
// every pass and fading by its gain: what the key lets through is painted into the loop and stays as long as TRAIL.
vec3 painted(vec2 uv,vec2 p,vec3 incoming) {
    vec2 dx=vec2(1./768.,0.);
    float l=dot(signalAt(p-dx)+2.*signalAt(p)+signalAt(p+dx),Y)*.25;
    float k=clamp((l-keyClip)*(1.5+58.*keyGain*keyGain)+.5,0.,1.);
    k=mix(k,1.-k,keyInvert);
    vec2 q=loopCoord(uv,incoming,paintZoom,paintSpin,paintDrift);
    vec3 loop=vec3(0.);
    if(min(q.x,q.y)>=0.&&max(q.x,q.y)<=1.)
        loop=(.0625*texture2D(history,q-dx).rgb+.875*texture2D(history,q).rgb+.0625*texture2D(history,q+dx).rgb)*trail
          // Rounded at random as it goes back to 8 bits, so faint paint fades to black instead of sticking.
          +step(trail,.99999)*(grain(gl_FragCoord.xy+fract(frameNo*.618034)*97.)-.5)/255.;
    return mix(loop,incoming,k);
}
vec3 returnPath(vec2 uv,vec3 incoming) {
    vec2 q=loopCoord(uv,incoming,zoom,spin,flow);
    if(min(q.x,q.y)<0.||max(q.x,q.y)>1.)return incoming;
    vec3 last=texture2D(history,q).rgb;
    vec3 n=vec3(.57735027);
    float t=tint*.79*frameStep;
    last=last*cos(t)+cross(n,last)*sin(t)+n*dot(n,last)*(1.-cos(t));
    // Luma key keeps bright moving details while dark areas accept trails.
    float keep=smoothstep(.18,.92,dot(incoming,Y));
    vec3 echo=clamp(last,0.,1.);
    return mix(incoming,echo,feedback*(1.-.64*keep));
}
// Camera-like optical integration of the decoded scan, in source-pixel units.
vec3 photographed(vec2 p){
    vec2 dx=vec2(1./512.,0.)*(.55+glass*1.8);
    vec2 dy=vec2(0.,1./288.)*(.48+glass);
    vec3 center=texture2D(decoded,p).rgb;
    vec3 lo=texture2D(decoded,p-dx).rgb,hi=texture2D(decoded,p+dx).rgb;
    vec3 spot=.28*center+.2*(lo+hi)+.16*(texture2D(decoded,p-dy).rgb+texture2D(decoded,p+dy).rgb);
    vec3 halo=.25*(texture2D(decoded,p+dx*3.).rgb+texture2D(decoded,p-dx*3.).rgb+
      texture2D(decoded,p+dy*3.).rgb+texture2D(decoded,p-dy*3.).rgb);
    vec3 misalign=vec3(hi.r-center.r,0.,lo.b-center.b);
    vec3 beam=spot+.19*glass*misalign+.17*glass*max(halo-.3,0.);
    beam*=pow(mix(vec3(1.),tubeMask(v_texcoord.x),density*.45*(1.-filmed)),vec3(1./2.2));
    return beam*(1.05-.38*dot(p-.5,p-.5))+.018;
}
void main() {
    vec2 raw=v_texcoord;
    vec3 src=texture2D(tex,raw).rgb;
    if (wet<=0.) { gl_FragColor=vec4(src,1.); return; }
    vec2 p=geometry(raw);
    if(look==0||look==12) p=warp(p);
    float y=1.-p.y;
    // Nothing here moves the picture: SYNC, BEND and NOISE act on the signal (signal.js, app.js). wave only
    // animates the colour patterns of SIGNAL and ACID.
    float wave=sin(16.7*y+clock*1.25);
    vec3 c=signalAt(p);
    float l=dot(c,Y);
    if(look==0) {
        vec2 dx=vec2(.004,0.);
        vec3 glow=(signalAt(p+dx)+signalAt(p-dx)+signalAt(p+dx.yx)+signalAt(p-dx.yx))*.25;
        c=mix(vec3(l),c,2.*chroma)+.29*max(vec3(0.),glow-.54);
        c*=pow(mix(vec3(1.),tubeMask(v_texcoord.x),density*(1.-filmed)),vec3(1./2.2));
        if (min(p.x,p.y)<0.||max(p.x,p.y)>1.) c=vec3(0.);
    } else if(look==1) {
        vec2 q=p-vec2(.004,0.);
        vec2 dx=vec2(.005,0.);
        vec3 soft=(signalAt(q-2.*dx)+2.*signalAt(q-dx)+3.*signalAt(q)+2.*signalAt(q+dx)+signalAt(q+2.*dx))/9.;
        float grey=dot(soft,Y);
        c=vec3(.8*l+.2*grey)+(soft-grey)*2.*chroma;
    } else if(look==12){
        c=photographed(warp(geometry(raw)));
    } else if(look>=8) {
        c=mix(vec3(l),c,2.*chroma);
    } else if(look==6 || look==7) {
        // Tears, snow, the interference band and the swing of the lines all come from the signal.
        vec2 q=p;
        vec2 dx=vec2(.005,0.);
        float mid=dot(signalAt(q),Y);
        float left=dot(signalAt(q-dx),Y),right=dot(signalAt(q+dx),Y);
        float edge=abs(left-right);
        if(look==6){
            float halo=dot(signalAt(q-4.*dx)+signalAt(q+4.*dx),Y)*.5;
            float beam=.78*mid+.33*edge+.18*halo;
            c=vec3(.07,1.13,.19)*beam+vec3(.76,.2,.46)*smoothstep(.73,1.12,beam);
            c+=chroma*vec3(.02,.29,.04)*max(0.,left-mid);
        }else{
            // Fold the luminance into the carrier. Vertical color bars lose
            // horizontal lock towards the foot of the picture.
            float foot=smoothstep(.49,.92,y);
            float carrier=mix(raw.x,q.x,.24+.74*foot)*128.+1.3*sin(9.*q.x+clock)+clock*2.;
            carrier+=9.*(.55*mid+.23*left+.22*right)+.49*wave;
            float stripe=sin(carrier);
            float key=.8*mid+.24*edge+.256*foot+.14*stripe+.075*wave;
            float lime=smoothstep(.35,.50,key);
            float pink=smoothstep(-.7,.68,stripe);
            vec3 dark=mix(vec3(.035,.035,.89),vec3(1.,.008,.48),pink);
            dark*=mix(.44,1.,smoothstep(.02,.26,mid));
            vec3 hot=mix(vec3(.12,.80,.015),vec3(.51,1.,.015),.5+.5*cos(carrier));
            vec3 ink=mix(dark,hot,lime);
            ink=mix(ink,vec3(.025,.022,.055),foot*(1.-lime)*.91);
            ink+=vec3(.23,.17,.41)*smoothstep(.87,1.2,mid+.36*edge);
            c=mix(signalAt(q),ink,chroma);
        }
    } else if(look==3) {
        // Head switching, the tape crease and colour delay come from the tape in the signal chain.
        c=vec3(l)+2.*chroma*(c-l);
    } else if(look==4) {
        // The slices come from the frame synchroniser in the signal chain. Here only the tube's misconvergence.
        vec2 dx=vec2(chroma*.006,0.);
        c=vec3(signalAt(p+dx).r,c.g,signalAt(p-dx).b);
    } else if(look==5) {
        vec2 dx=vec2(.003*chroma,0.);
        c=vec3(signalAt(p+dx).r,c.g,signalAt(p-dx).b);
        c=mix(vec3(dot(c,Y)),c,2.*chroma);
    } else {
        float phase=(p.x-.5)*(49.+17.*bend)+8.2*l+.45*wave+.65*clock;
        float u=sin(phase);
        float g=clamp((l-.58+.17*u)*6.,0.,1.);
        float pink=clamp(.42+.83*u,0.,1.);
        vec3 ink=vec3(mix(.07+.9*pink,.36,g),.06+.91*g+.13*(1.-pink),(1.-.23*pink)*(1.-.96*g));
        c=mix(c,ink*min(1.06,l*2.14)+max(l-.88,0.)*.44,chroma);
    }
    if(amount>0.&&look!=12)c=circuit(p,c);
    if(look==12)c=grade(c);else c=grade((c-.333)*(1.+drive*.52)+.333);
    {vec2 face=look==0||look==12?warp(raw):raw;float lv=dot(pow(clamp(c,0.,1.),vec3(2.2)),vec3(.2126,.7152,.0722));
     c*=pow(mix(1.,tubeLines(1.-face.y,lv),(1.-filmed)*density*(look==0?1.:.55)),1./2.2);}
    vec3 filtered=mix(clamp(c,0.,1.),texture2D(history,raw).rgb,decay);
    // PAINT takes the place of the look's own feedback while it is on. Its keyer is the last stage before the monitor,
    // after MIX, so the loop holds the picture the camera sees and nothing leaks into it.
    if(feedback>0.&&paint<=0.)filtered=returnPath(raw,filtered);
    // The looks' trails and feedback are rounded at random too as the frame store keeps them in 8 bits.
    if(decay>0.||feedback>0.)filtered+=(grain(gl_FragCoord.xy+fract(frameNo*.381966)*89.+17.)-.5)/255.;
    vec3 shown=mix(src,filtered,wet);
    if(paint>0.)shown=painted(raw,p,shown);
    gl_FragColor=vec4(shown,1.);
}
