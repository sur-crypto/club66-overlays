// CLUB66 Analog 02. See README.md for provenance and limitations.
#ifdef GL_ES
precision highp float;
#endif
varying vec2 v_texcoord;
uniform sampler2D tex, history;
uniform vec2 size;
uniform float clock, drive, chroma, bend, syncAmt, decay, noiseAmt, wet;
uniform float hue, sat, bri, con, segments, curvature, density;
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
vec3 signalAt(vec2 p) { return texture2D(tex,clamp(p,0.,1.)).rgb; }
float grain(vec2 uv) {
    vec3 p=fract(vec3(uv.xyx)*.1031);
    p+=dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}
void main() {
    vec2 raw=v_texcoord;
    vec3 src=signalAt(raw);
    if (wet<=0.) { gl_FragColor=vec4(src,1.); return; }
    vec2 p=geometry(raw);
    if(look==0) p=warp(p);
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
    } else {
        float phase=(p.x-.5)*(49.+17.*bend)+8.2*l+.45*wave+.65*clock;
        float u=sin(phase);
        float g=clamp((l-.58+.17*u)*6.,0.,1.);
        float pink=clamp(.42+.83*u,0.,1.);
        vec3 ink=vec3(mix(.07+.9*pink,.36,g),.06+.91*g+.13*(1.-pink),(1.-.23*pink)*(1.-.96*g));
        c=mix(c,ink*min(1.06,l*2.14)+max(l-.88,0.)*.44,chroma);
    }
    c=grade((c-.333)*(1.+drive*.52)+.333);
    c*=1.-density*mod(floor(gl_FragCoord.y),2.)*(look==0?.20:.11);
    c+=noiseAmt*.28*(grain(gl_FragCoord.xy+mod(floor(clock*24.),128.))-.5);
    vec3 filtered=mix(clamp(c,0.,1.),texture2D(history,raw).rgb,decay);
    gl_FragColor=vec4(mix(src,filtered,wet),1.);
}
