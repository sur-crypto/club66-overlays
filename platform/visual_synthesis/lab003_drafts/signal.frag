#version 330 core
// CLUB66 original Lab 003 shader draft. NOT compiled, accepted, or on air.
// Host must validate finite bounded uniforms, allocate distinct ping/pong textures,
// clear both on reset, and enforce the final output safety/latency gates.
uniform vec2 u_resolution;
uniform float u_time;
uniform vec4 u_bands; // low, mid, high, RMS envelope in [0,1]
uniform float u_onset; // restrained transient
uniform float u_phrase; // [0,1], operator tempo-grid phase
uniform int u_scene; // 0 FIELD, 1 OFFSET, 2 ECHO
uniform sampler2D u_previous;
out vec4 fragColor;

mat2 rot(float a) {float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}
float ridge(float v,float width) {
    float aa=max(fwidth(v),0.002);
    return 1.0-smoothstep(width,width+aa,abs(v));
}
void main() {
    vec2 uv=gl_FragCoord.xy/u_resolution;
    vec2 p=(2.0*gl_FragCoord.xy-u_resolution)/u_resolution.y;
    vec4 a=clamp(u_bands,0.0,1.0);
    float t=u_time;
    float phrase=sin(6.2831853*u_phrase);
    vec2 q=rot(0.13*sin(t*0.17)+0.08*phrase)*p;
    // Two coupled oscillators; bass influences spatial phase, midrange curvature,
    // high frequencies fine detail rather than brightness or flashes.
    float warp=sin(q.y*5.0+t*0.22)+0.3*cos(q.x*4.0-t*0.13);
    q.x+=warp*(0.12+0.14*a.x);
    q.y+=0.10*sin(q.x*6.0+t*0.19)*a.y;
    float z=sin(8.0*q.x+2.0*sin(5.0*q.y+t*0.23)+t*0.31);
    float w=cos(9.0*length(q)+1.4*z-t*0.16);
    float lines=ridge(z+0.35*w,0.055+0.035*a.y);
    float secondary=ridge(w,0.035+0.012*a.z);
    float mask=1.0-smoothstep(0.70,1.48,length(q*vec2(0.73,1.0)));
    float field=0.055+mask*(0.54*lines+0.13*secondary);
    vec3 rgb=vec3(field);
    if(u_scene==1) {
        float d=0.04+0.05*a.x;
        float s=ridge(sin(8.0*(q.x+d)+2.0*sin(5.0*q.y+t*0.23)+t*0.31)+0.35*w,0.07);
        float k=ridge(sin(8.0*(q.x-d)+2.0*sin(5.0*q.y+t*0.23)+t*0.31)+0.35*w,0.07);
        rgb=vec3(0.055+mask*(0.47*lines+0.07*s),
                 field,0.055+mask*(0.47*lines+0.07*k));
    } else if(u_scene==2) {
        vec2 back=rot(0.003+0.004*a.y)*(uv-0.5)*1.004+0.5;
        back.x+=0.0015*sin(q.y*8.0+t*0.2);
        vec3 prev=texture(u_previous,clamp(back,0.0,1.0)).rgb;
        float gain=0.55+0.10*a.w;
        rgb=mix(rgb,prev,gain);
    }
    // Modest accent only. No final flash certification claimed.
    rgb*=0.94+0.06*clamp(u_onset,0.0,1.0);
    vec3 prev=texture(u_previous,uv).rgb;
    fragColor=vec4(clamp(prev+clamp(rgb-prev,-0.035,0.035),0.04,0.78),1.0);
}
