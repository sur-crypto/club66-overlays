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
    vec3 c=max(s.x,s.y)>1.01?footprint(uv,s):clamp(bicubic(uv),0.,1.);
    if(face>.5){
        if(converge.x+converge.y>0.){
            // Each outer gun's picture through the same filter as the green one's.
            vec2 d=landing(uv);bool down=max(s.x,s.y)>1.01;
            c.r=(down?footprint(uv-d,s):clamp(bicubic(uv-d),0.,1.)).r;c.b=(down?footprint(uv+d,s):clamp(bicubic(uv+d),0.,1.)).b;
        }
        if(halation.x+halation.y>0.)c=pow(pow(c,vec3(2.2))+haloLight(uv),vec3(1./2.2));
    }
    if(tube>0.){
        vec2 onFace=warped>.5?warp(uv):uv;
        float lv=dot(pow(c,vec3(2.2)),vec3(.2126,.7152,.0722));
        c*=pow(mix(vec3(1.),tubeMask(uv.x),tube),vec3(1./2.2))*pow(mix(1.,tubeLines(1.-onFace.y,lv),tube),1./2.2);
    }
    gl_FragColor=vec4(c,1.);
}
