// CLUB66 glass: the set's picture as its tube shows it, drawn at the screen's own pixels. See README.md, "Glass".
// The picture (the set's, SCAN's display or the camera's) is made at RENDER; the tube's aperture grille and raster
// lines are not part of it. They are on the tube's face, at its own pitch (triads across, lines down), and are drawn
// here at the pitch of the pixels they land on: the screen's device pixels, or RENDER's for a take or a still. Each
// harmonic is weighted by the pixel's box aperture and faded out before the pixels' Nyquist limit, so nothing aliases
// and nothing is resampled after: the browser shows these pixels one for one.
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying vec2 v_texcoord;
uniform sampler2D frame;   // the picture, at RENDER
uniform vec2 source;       // its size in pixels
uniform vec2 size;         // the size of what this draws, in pixels
uniform float flip;        // 1: drawn upside down, to be read back top row first (a take read to the CPU)
uniform float tube;        // how much of the tube's structure shows: DENSITY by MIX; 0 filmed, on SCAN or BYPASS
uniform float warped, curvature; // the face's curvature bends the raster lines (MONITOR, BENT TV); the grille is fixed
uniform float triads, lines;
uniform vec3 grilleGain;
uniform vec2 lineGain;
uniform float face;        // 1: the glass shows the set's face itself (not filmed: the camera sees the face in camera.frag)
uniform sampler2D halo;
uniform vec3 halation;
uniform vec2 converge;
uniform float aspect;      // the picture's width over its height
// The grille's three stripes and the lines' beam profile as series about 1 (mean 1); they act on light.
vec3 tubeMask(float x){
    vec3 u=6.2831853*(x*triads-(vec3(0.,1.,2.)+.5)/3.);
    return max(vec3(0.),1.+grilleGain.x*cos(u)+grilleGain.y*cos(2.*u)+grilleGain.z*cos(3.*u));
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
vec3 maskLight(vec2 uv){
    if(maskKind<.5)return tubeMask(uv.x);
    if(maskKind<1.5)return tubeMask(uv.x)*slotBars(uv);
    if(maskKind<2.5)return dotMask(uv);
    return vec3(1.);
}
float tubeLines(float y,float level){
    float sigma=.22+.2*level,u=6.2831853*(y*lines-.5),w=-19.7392088*sigma*sigma;
    return max(0.,1.+2.*exp(w)*lineGain.x*cos(u)+2.*exp(4.*w)*lineGain.y*cos(2.*u));
}
// Timothy Lottes' PUBLIC DOMAIN CRT warp (libretro crt-lottes.glsl), as analog.frag.
vec2 warp(vec2 p){
    p=p*2.-1.;
    p*=1.+p.yx*p.yx*vec2(.045,.065)*curvature;
    return .5*p+.5;
}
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
vec3 at(vec2 t){return texture2D(frame,t/source).rgb;}
// Up from RENDER: Catmull-Rom, from nine bilinear reads (exact where a pixel falls on a source pixel, as in a take).
vec3 bicubic(vec2 uv){
    vec2 p=uv*source-.5,i=floor(p),f=p-i;
    vec2 w0=f*(-.5+f*(1.-.5*f)),w1=1.+f*f*(-2.5+1.5*f),w2=f*(.5+f*(2.-1.5*f)),w3=f*f*(-.5+.5*f);
    vec2 w12=w1+w2,t0=i-.5,t3=i+2.5,t12=i+.5+w2/w12;
    return (at(vec2(t0.x,t0.y))*w0.x+at(vec2(t12.x,t0.y))*w12.x+at(vec2(t3.x,t0.y))*w3.x)*w0.y
          +(at(vec2(t0.x,t12.y))*w0.x+at(vec2(t12.x,t12.y))*w12.x+at(vec2(t3.x,t12.y))*w3.x)*w12.y
          +(at(vec2(t0.x,t3.y))*w0.x+at(vec2(t12.x,t3.y))*w12.x+at(vec2(t3.x,t3.y))*w3.x)*w3.y;
}
// Down from RENDER (a small window at a high RENDER): the pixel's whole footprint, up to four by four reads.
vec3 footprint(vec2 uv,vec2 s){
    vec2 n=min(ceil(s),4.);vec3 c=vec3(0.);
    for(int i=0;i<4;i++)for(int j=0;j<4;j++){
        if(float(i)>=n.x||float(j)>=n.y)continue;
        c+=texture2D(frame,uv+((vec2(i,j)+.5)/n-.5)*s/source).rgb;
    }
    return c/(n.x*n.y);
}
void main(){
    vec2 uv=flip>.5?vec2(v_texcoord.x,1.-v_texcoord.y):v_texcoord,s=source/size;
    // Where the beams land: the picture drawn here is the one aimed where the field sends it here. The grille stays.
    bool mag=face>.5&&purity.x+purity.y+magnetLand.x+magnetLand.y+degauss.x>0.;
    // EHT and POWER: the raster as the high voltage and the deflection draw it.
    bool sag=face>.5&&ehtOn>.5;
    vec2 q=sag?ehtAim(uv):uv,p=q;float err=0.;
    if(mag){vec3 m=magnetic(q);err=m.x;p=q-m.yz;}
    vec3 c=max(s.x,s.y)>1.01?footprint(p,s):clamp(bicubic(p),0.,1.);
    if(face>.5){
        if(converge.x+converge.y>0.){
            // Each outer gun's picture through the same filter as the green one's.
            vec2 d=landing(p);bool down=max(s.x,s.y)>1.01;
            c.r=(down?footprint(p-d,s):clamp(bicubic(p-d),0.,1.)).r;c.b=(down?footprint(p+d,s):clamp(bicubic(p+d),0.,1.)).b;
        }
        if(halation.x+halation.y>0.)c=pow(pow(c,vec3(2.2))+haloLight(p),vec3(1./2.2));
        if(mag){
            c=pow(clamp(land(pow(c,vec3(2.2)),maskKind>2.5?0.:err),0.,1.),vec3(1./2.2));   // (no mask: no wrong stripe)
            if(p.x<0.||p.x>1.||p.y<0.||p.y>1.)c=vec3(0.);      // past the raster's edge
        }
        if(sag)c=pow(ehtLight(pow(c,vec3(2.2)),1.)*ehtCover(q.x,.5/size.x,ehtK.x)*ehtCover(q.y,.5/size.y,ehtK.y),vec3(1./2.2));
        if(maskKind>2.5)c=pow(P31*dot(pow(c,vec3(2.2)),vec3(.2126,.7152,.0722)),vec3(1./2.2));
    }
    if(tube>0.){
        vec2 onFace=warped>.5?warp(p):p;
        float lv=dot(pow(c,vec3(2.2)),vec3(.2126,.7152,.0722));
        c*=pow(mix(vec3(1.),maskLight(uv),tube),vec3(1./2.2))*pow(mix(1.,tubeLines(1.-onFace.y,lv),tube),1./2.2);
    }
    gl_FragColor=vec4(c,1.);
}
