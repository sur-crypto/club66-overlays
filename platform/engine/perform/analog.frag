// CLUB66 Analog 08. See README.md for provenance and limitations.
#ifdef GL_ES
precision highp float;
#endif
varying vec2 v_texcoord;
uniform sampler2D tex, history, decoded;
uniform float glass;
uniform vec2 size;
uniform float clock, drive, chroma, bend, syncAmt, decay, noiseAmt, wet;
uniform float hue, sat, bri, con, segments, curvature, density;
uniform float amount, freq, feedback, resonance, clipLevel, zoom, spin, tint, flow, frameStep;
uniform float dropout;
uniform float timebase, wow, jitter;
uniform int look, shape;
const vec3 Y = vec3(.299,.587,.114);

// Warp and aperture-grille adaptation from Timothy Lottes' PUBLIC DOMAIN
// CRT STYLED SCAN-LINE SHADER (libretro crt-lottes.glsl).
vec2 warp(vec2 p) {
    p = p*2.0-1.0;
    p *= 1.0 + p.yx*p.yx*vec2(.045,.065)*curvature;
    return .5*p+.5;
}
vec3 mask(vec2 p) {
    vec3 m = vec3(.93);
    float x = fract(p.x/3.);
    if (x < .333) m.r = 1.14;
    else if (x < .666) m.g = 1.14;
    else m.b = 1.14;
    return m;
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
// The tape's timebase error for this pixel's line, set once in main(). Zero until then, so src stays clean.
vec2 tb=vec2(0.);
vec3 signalAt(vec2 p) { return texture2D(tex,clamp(p+tb,0.,1.)).rgb; }
float grain(vec2 uv) {
    vec3 p=fract(vec3(uv.xyx)*.1031);
    p+=dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}
// Smooth random wander in -1..1: never repeats on a cycle the eye can lock onto.
float wander(float t) {
    float i=floor(t),f=fract(t);
    f=f*f*(3.-2.*f);
    return 2.*mix(grain(vec2(i,17.)),grain(vec2(i+1.,17.)),f)-1.;
}
// Tape timebase error, the instability a time base corrector removes. WOW: the whole picture drifts and sways,
// with a faint ripple travelling down it at an uneven pace. JITTER: bands of a few lines slip sideways at
// irregular moments and ease back, every line trembles by a hair, and the last lines tear at the head switch.
vec2 timebaseError(vec2 p) {
    float y=1.-p.y, t=clock;
    float line=floor(y*288.);
    float drift=.65*wander(t*.37)+.35*wander(t*1.13+5.);
    float sway=wander(t*.23+11.)*(y-.5);
    float flutter=.6*sin(y*23.+t*2.1+3.*wander(t*.6))+.3*sin(y*61.-t*3.7);
    float moment=t*11.+.8*wander(t*1.7+31.);
    float slot=floor(moment);
    float size=2.+floor(9.*grain(vec2(slot,3.)));
    float band=floor((line+20.*grain(vec2(slot,7.)))/size);
    float ease=1.-fract(moment);
    float slip=step(.86,grain(vec2(band,slot)))*(grain(vec2(band,slot+.5))-.5)*ease*ease;
    float hair=grain(vec2(line,floor(t*30.)))-.5;
    float foot=smoothstep(.955,.995,y)*(grain(vec2(line,floor(t*24.)))-.3);
    // At full TIMEBASE with WOW and JITTER at 50: drift about 6 px, slips up to 8 px at 768 wide.
    float dx=wow*(.016*drift+.012*sway+.004*flutter)+jitter*(.04*slip+.0016*hair+.04*foot);
    float dy=wow*.004*wander(t*.29+23.);
    return timebase*vec2(dx,dy);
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
        voltage.x*2.4+sin(p.y*58.+clock)*(.3+syncAmt*1.8);
    float carrier=sin(sweep);
    float level=lum+.21*voltage.y+.14*carrier+.06*sin(clock+10.*p.y);
    vec3 violet=mix(vec3(.02,.04,.94),vec3(.99,.01,.53),.5+.5*carrier);
    vec3 lime=mix(vec3(.02,.75,.05),vec3(.63,1.,0.),.5+.5*cos(sweep));
    vec3 color=mix(violet,lime,smoothstep(.31,.43,level));
    color*=smoothstep(-.08,.28,lum+.25*length(voltage));
    color+=.24*smoothstep(.83,1.1,level);
    return mix(base,mix(vec3(level),color,chroma),amount);
}
vec3 returnPath(vec2 uv,vec3 incoming) {
    vec2 ratio=vec2(size.x/size.y,1.);
    vec2 p=(uv-.5)*ratio;
    float a=spin*.137*frameStep;
    p=mat2(cos(a),sin(a),-sin(a),cos(a))*p*exp(-.145*zoom*frameStep);
    p+=flow*frameStep*.023*sin(p.yx*13.+vec2(clock,-clock*.75)+incoming.gr*3.);
    vec2 q=p/ratio+.5;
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
    float band=.96+.04*sin(10.*p.y-clock*3.5);
    beam*=band*mix(vec3(1.),mask(gl_FragCoord.xy),density*.45);
    return beam*(1.05-.38*dot(p-.5,p-.5))+.018;
}
void main() {
    vec2 raw=v_texcoord;
    vec3 src=signalAt(raw);
    if (wet<=0.) { gl_FragColor=vec4(src,1.); return; }
    vec2 p=geometry(raw);
    if(look==0||look==12) p=warp(p);
    if(timebase>0.) tb=timebaseError(p);
    float y=1.-p.y;
    float wave=sin(16.7*y+clock*1.25+syncAmt*3.*sin(32.*y-clock));
    float ripple=sin(104.*y-2.3*clock+wave*2.);
    float d=(y-(.5+.38*sin(.9*clock)))/.043;
    p.x+=bend*(.061*wave+.022*ripple)+.058*syncAmt*exp(-d*d);
    vec3 c=signalAt(p);
    float l=dot(c,Y);
    if(look==0) {
        vec2 dx=vec2(.004,0.);
        vec3 glow=(signalAt(p+dx)+signalAt(p-dx)+signalAt(p+dx.yx)+signalAt(p-dx.yx))*.25;
        c=mix(vec3(l),c,2.*chroma)+.29*max(vec3(0.),glow-.54);
        c*=mix(vec3(1.),mask(gl_FragCoord.xy),density);
        if (min(p.x,p.y)<0.||max(p.x,p.y)>1.) c=vec3(0.);
    } else if(look==1) {
        vec2 q=p-vec2(.004+.012*syncAmt,0.);
        vec2 dx=vec2(.005,0.);
        vec3 soft=(signalAt(q-2.*dx)+2.*signalAt(q-dx)+3.*signalAt(q)+2.*signalAt(q+dx)+signalAt(q+2.*dx))/9.;
        float grey=dot(soft,Y);
        c=vec3(.8*l+.2*grey)+(soft-grey)*2.*chroma;
    } else if(look==12){
        c=photographed(warp(geometry(raw))+tb);
    } else if(look>=8) {
        c=mix(vec3(l),c,2.*chroma);
    } else if(look==6 || look==7) {
        float line=floor(y*310.);
        float field=floor(clock*16.);
        float jitter=grain(vec2(line,mod(field,128.)))-.5;
        float band=1.-smoothstep(.0,.066,abs(fract(y-.21*clock+.3)-.5));
        float snow=grain(floor(gl_FragCoord.xy*vec2(.53,1.))+mod(field,128.));
        float torn=syncAmt*(band+.19*step(.963,jitter+.5));
        float swing=sin(y*178.+4.*wave+clock*3.);
        float slip=(.004+.042*torn)*jitter+.068*torn;
        vec2 q=vec2(fract(p.x+slip+bend*.043*swing),p.y);
        vec2 dx=vec2(.005,0.);
        float mid=dot(signalAt(q),Y);
        float left=dot(signalAt(q-dx),Y),right=dot(signalAt(q+dx),Y);
        float edge=abs(left-right);
        if(look==6){
            float halo=dot(signalAt(q-4.*dx)+signalAt(q+4.*dx),Y)*.5;
            float beam=.78*mid+.33*edge+.18*halo+.23*band;
            beam+=noiseAmt*(snow-.46)*(.72+1.7*band)+.08*jitter;
            c=vec3(.07,1.13,.19)*beam+vec3(.76,.2,.46)*smoothstep(.73,1.12,beam);
            c+=chroma*vec3(.02,.29,.04)*max(0.,left-mid);
        }else{
            // Fold the luminance into the carrier. Vertical color bars lose
            // horizontal lock towards the foot of the picture.
            float foot=smoothstep(.49,.92,y);
            float carrier=mix(raw.x,q.x,.24+.74*foot)*128.+1.3*sin(9.*q.x+clock)+clock*2.;
            carrier+=9.*(.55*mid+.23*left+.22*right)+.49*wave;
            carrier+=syncAmt*(.38*jitter+foot*3.7*sin(145.*y+wave*2.+clock*4.));
            float stripe=sin(carrier);
            float key=.8*mid+.24*edge+.256*foot+.14*stripe+.075*wave+.06*jitter;
            float lime=smoothstep(.35,.50,key);
            float pink=smoothstep(-.7,.68,stripe);
            vec3 dark=mix(vec3(.035,.035,.89),vec3(1.,.008,.48),pink);
            dark*=mix(.44,1.,smoothstep(.02,.26,mid));
            vec3 hot=mix(vec3(.12,.80,.015),vec3(.51,1.,.015),.5+.5*cos(carrier));
            vec3 ink=mix(dark,hot,lime);
            ink=mix(ink,vec3(.025,.022,.055),foot*(1.-lime)*.91);
            ink+=vec3(.23,.17,.41)*smoothstep(.87,1.2,mid+.36*edge);
            c=mix(signalAt(q),ink,chroma)+noiseAmt*(.36+band)*(snow-.5);
        }
    } else if(look==3) {
        // Head switching near the lower edge, moving tape crease and color delay.
        float crease=1.-smoothstep(0.,.038,abs(y-fract(.78+.13*clock)));
        float bottom=smoothstep(.91,.99,y);
        float jitter=grain(vec2(floor(y*240.),floor(clock*18.)))-.5;
        vec2 q=p+vec2(syncAmt*(crease*(.024+.045*jitter)+bottom*.11*jitter),0.);
        q.y=floor(q.y*240.)/240.;
        vec3 yy=signalAt(q);
        vec3 cc=.5*signalAt(q-vec2(.009,0.))+.3*signalAt(q-vec2(.016,0.))+.2*signalAt(q-vec2(.028,0.));
        c=vec3(dot(yy,Y))+2.*chroma*(cc-dot(cc,Y));
        c+=noiseAmt*(bottom+crease)*(grain(gl_FragCoord.xy+floor(clock*18.))-.5);
    } else if(look==4) {
        // Held horizontal slices with independently displaced red and blue.
        float tick=floor(clock*7.);
        float seed=grain(vec2(floor(y*23.),tick));
        float cut=smoothstep(.58,.98,seed)*syncAmt;
        float shift=(grain(vec2(tick,seed))-.5)*cut*.48;
        vec2 q=vec2(fract(p.x+shift),p.y);
        vec2 dx=vec2(chroma*(.006+cut*.052),0.);
        c=vec3(signalAt(q+dx).r,signalAt(q).g,signalAt(q-dx).b);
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
    c*=1.-density*mod(floor(gl_FragCoord.y),2.)*(look==0?.20:.11);
    c+=noiseAmt*.28*(grain(gl_FragCoord.xy+mod(floor(clock*24.),128.))-.5);
    vec3 filtered=mix(clamp(c,0.,1.),texture2D(history,raw).rgb,decay);
    if(feedback>0.)filtered=returnPath(raw,filtered);
    if(dropout>0.){
        float field=floor(clock*22.);
        float line=grain(vec2(floor(raw.y*112.),field));
        float snow=grain(floor(gl_FragCoord.xy*vec2(.55,1.))+mod(field,128.));
        vec2 q=fract(raw+dropout*vec2((line-.5)*.23,.35));
        vec3 roll=signalAt(q);
        float green=.08+.8*snow*(.42+.58*line);
        vec3 failure=mix(roll,vec3(.22,1.,.34)*green,smoothstep(.12,.84,dropout));
        filtered=mix(filtered,failure,smoothstep(.0,.68,dropout));
    }
    gl_FragColor=vec4(mix(src,filtered,wet),1.);
}
