attribute vec2 pos;
varying vec2 v_texcoord;
void main(){ v_texcoord=pos*.5+.5; gl_Position=vec4(pos,0.,1.); }
