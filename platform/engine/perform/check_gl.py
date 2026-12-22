"""Headless EGL/GLES2 shader smoke and draw benchmark on Linux Mesa.

Run in this folder with python3 check_gl.py. No display, portal, or audio.
"""
import ctypes as c
from pathlib import Path
from time import perf_counter
import sys
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.analog_demo import skyline, scene, Image
from looks import PRESETS, DEFAULTS, PATCHES
from ident import ident

I, P, F = c.c_int, c.c_void_p, c.c_float
def ints(*args):
    return (I * len(args))(*args)

egl=c.CDLL('libEGL.so.1')
gl=c.CDLL('libGLESv2.so.2')
for name in ('eglGetPlatformDisplay','eglCreatePbufferSurface','eglCreateContext'):
    getattr(egl,name).restype=P
d=P(egl.eglGetPlatformDisplay(0x31DD,None,None))
assert egl.eglInitialize(d,None,None)
cfg=P()
num=I()
assert egl.eglChooseConfig(d, ints(0x3033,1,0x3040,4,0x3024,8,0x3023,8,0x3022,8,0x3038),
                           c.byref(cfg),1,c.byref(num)) and num.value
surf=P(egl.eglCreatePbufferSurface(d,cfg,ints(0x3057,1920,0x3056,1080,0x3038)))
ctx=P(egl.eglCreateContext(d,cfg,None,ints(0x3098,2,0x3038)))
assert egl.eglMakeCurrent(d,surf,surf,ctx)
gl.glGetString.restype=c.c_char_p
print(gl.glGetString(0x1F01),gl.glGetString(0x1F02))
prog=gl.glCreateProgram()
for kind,path in [(0x8B31,'screen.vert'),(0x8B30,'analog.frag')]:
    shader=gl.glCreateShader(kind)
    src=c.c_char_p(Path(path).read_bytes())
    gl.glShaderSource(shader,1,c.byref(src),None)
    gl.glCompileShader(shader)
    log=c.create_string_buffer(4096)
    gl.glGetShaderInfoLog(shader,len(log),None,log)
    if log.value:
        print(log.value)
    gl.glAttachShader(prog,shader)
gl.glBindAttribLocation(prog,0,b'pos')
gl.glLinkProgram(prog)
ok=I()
gl.glGetProgramiv(prog,0x8B82,c.byref(ok))
assert ok.value
gl.glUseProgram(prog)
quad=(F*8)(-1,-1,1,-1,-1,1,1,1)
gl.glVertexAttribPointer(0,2,0x1406,0,0,quad)
gl.glEnableVertexAttribArray(0)
def at(name):
    k=gl.glGetUniformLocation(prog,name.encode())
    assert k>=0,name
    return k
for name,value in dict(sat=1,con=1,segments=6,curvature=.36,density=.85).items():
    gl.glUniform1f(at(name),F(value))
gl.glUniform1i(at('history'),1)
def patch(name, step, valid, edits=None):
    patch = {**DEFAULTS, **PATCHES.get(name,{}), **(edits or {})}
    gl.glUniform1f(at('density'), F(patch.get('density',85)/100))
    gl.glUniform1f(at('frameStep'), F(step))
    for key in DEFAULTS:
        if key=='speed':
            continue
        v=patch[key]/100
        if key=='feedback':
            v=(.986*v)**step if valid else 0
        gl.glUniform1f(at(key),F(v))

gl.glUniform1i(at('decoded'),2)
gl.glUniform1f(at('glass'),F(.64))
ids=ints(0,0,0)
gl.glGenTextures(3,ids)
for w,h in ([(768,432)] if '--receiver' in sys.argv else [(768,432),(1920,1080)]):
    frame=np.array(Image.fromarray(scene(skyline(),2)).resize((w,h)).convert('RGBA'))
    raw=np.ascontiguousarray(frame[::-1])
    for j in [0,2,1]:
        gl.glActiveTexture(0x84C0+j)
        gl.glBindTexture(3553,ids[j])
        for key,value in [(0x2801,9729),(0x2800,9729),(0x2802,33071),(0x2803,33071)]:
            gl.glTexParameteri(3553,key,value)
        gl.glTexImage2D(3553,0,6408,w,h,0,6408,5121,P(raw.ctypes.data))
    gl.glViewport(0,0,w,h)
    gl.glUniform2f(at('size'),F(w),F(h))
    distinct=set()
    for j,label in enumerate(['BYPASS',*PRESETS]):
        gl.glUniform1i(at("shape"),2 if label=="PRISM" else 0)
        gl.glUniform1i(at('look'),max(j-1,0))
        values = list(vars(PRESETS[label]).values()) if j else [0]*7
        for k,v in zip('drive chroma bend syncAmt decay noiseAmt wet'.split(),values):
            if k not in ('syncAmt','noiseAmt'): gl.glUniform1f(at(k),F(.01*v))   # signal-chain knobs, not shader uniforms
        timings=[]
        for i in range(6 if '--receiver' in sys.argv else 24):
            patch(label,1,i>0)
            start=perf_counter()
            gl.glUniform1f(at('clock'),F(i/30))
            gl.glDrawArrays(5,0,4)
            gl.glCopyTexSubImage2D(3553,0,0,0,0,0,w,h)
            gl.glFinish()
            timings.append((perf_counter()-start)*1000)
        out=np.empty_like(raw)
        gl.glReadPixels(0,0,w,h,6408,5121,P(out.ctypes.data))
        assert gl.glGetError()==0
        if j==0:
            np.testing.assert_array_equal(out[:,:,:3],raw[:,:,:3])
        distinct.add(out.tobytes())
        print(w,label,'median / p95 ms',np.percentile(timings[4:],[50,95]).round(2),flush=True)
        if len(sys.argv)>1 and w==768:
            Image.fromarray(out[::-1]).save(Path(sys.argv[1])/(label+'.png'))
    assert len(distinct)==1+len(PRESETS)

# Optional motion check. RGB output is private review material, never a network sink.
if len(sys.argv)==3 and sys.argv[2] in ('--motion','--groove','--signal','--perform','--receiver'):
    from tools.analog_demo import cue, Pad
    w,h=768,432
    gl.glViewport(0,0,w,h)
    gl.glUniform2f(at('size'),F(w),F(h))
    bg,pad=skyline(),Pad()
    raw=np.empty((h,w,4),dtype=np.uint8)
    raw[:,:,3]=255
    out=np.empty_like(raw)
    gl.glActiveTexture(0x84C1)
    gl.glTexImage2D(3553,0,6408,w,h,0,6408,5121,None)
    previous=None
    gl.glUniform1i(at('shape'),0)
    with (Path(sys.argv[1])/'motion.rgb').open('xb') as stream:
        signal = sys.argv[2]=='--signal'
        target=np.array(ident())
        receiver = sys.argv[2]=='--receiver'
        perform = receiver or sys.argv[2]=='--perform'
        if perform:
            import json
            srcframes=np.memmap(Path(sys.argv[1])/'source.rgb',dtype=np.uint8,mode='r',shape=(366,h,w,3))
            if receiver:
                fields=np.memmap(Path(sys.argv[1])/'decoded.rgba',dtype=np.uint8,mode='r',shape=(366,288,512,4))
            else: trace=json.loads((Path(sys.argv[1])/'sequence.json').read_text())
        groove = perform or signal or sys.argv[2]=='--groove'
        for i in range(366 if groove else 16*24):
            t=i/24
            name,values,clean,_,_=cue(t,pad)
            if groove:
                from dataclasses import replace
                import math
                beat=t*126/60
                name=['MONITOR','VHS','GLITCH','PRISM','ACID','TAPE'][min(5,int(beat/5))]
                if signal:
                    name='FOLD' if beat<12 or beat>=20 else 'GREEN'
                clean=beat>=30 or (signal and beat<2)
                if perform:
                    name=['FOLD','TUNNEL','GREEN','CIRCUIT'][min(3,int(beat/8))]
                    clean=beat<2 or beat>=30
                if receiver:
                    name='RECEIVER'
                    clean=i<12 or 137<=i<149 or 252<=i<264 or i>=354
                values=PRESETS[name]
                depth=(.12 if beat<24 else .40) if signal else .36
                if not perform: values=replace(values,bend=values.bend+(100-values.bend)*depth*math.exp(-5*(beat%1)))
                gl.glUniform1i(at('shape'),2 if name=='PRISM' else 0)
            raw[:,:,:3]=target[::-1] if signal and t<9.53 else scene(bg,t)[::-1]
            edits={}
            if receiver:
                raw[:,:,:3]=srcframes[i][::-1]
                decoded=np.ascontiguousarray(fields[i,::-1])
                gl.glActiveTexture(0x84C2)
                gl.glTexImage2D(3553,0,6408,512,288,0,6408,5121,P(decoded.ctypes.data))
                gl.glUniform1f(at('curvature'),F(.14))
            elif perform:
                step=trace[i]
                # SIGNAL LOSS now runs in the browser's signal chain (signal.js), not in this shader, so a cut is a cut here.
                pic=srcframes[step['frame']]
                if step['mode']=='echo':
                    pic=np.maximum(srcframes[i],(pic*.65).astype(np.uint8))
                if clean:
                    np.testing.assert_array_equal(pic,srcframes[i])
                raw[:,:,:3]=pic[::-1]
                if name=='CIRCUIT':
                    edits=dict(freq=15+beat*6,amount=min(100,55+6*beat))
                if name=='SPIRAL':
                    edits=dict(spin=35+45*math.exp(-4*(beat%1)))
            patch(name,30/24,previous==name and not clean,edits)
            gl.glActiveTexture(0x84C0)
            gl.glTexImage2D(3553,0,6408,w,h,0,6408,5121,P(raw.ctypes.data))
            gl.glUniform1i(at('look'),list(PRESETS).index(name))
            gl.glUniform1f(at('clock'),F(t))
            for k,v in zip('drive chroma bend syncAmt decay noiseAmt wet'.split(),vars(values).values()):
                if k not in ('syncAmt','noiseAmt'): gl.glUniform1f(at(k), F(v/100))
            if clean:
                gl.glUniform1f(at('wet'),F(0))
            trail=(.78*values.decay/100)**(30/24) if previous==name and not clean and not (signal and i==229) else 0
            gl.glUniform1f(at('decay'),F(trail))
            gl.glDrawArrays(5,0,4)
            gl.glActiveTexture(0x84C1)
            gl.glCopyTexSubImage2D(3553,0,0,0,0,0,w,h)
            gl.glReadPixels(0,0,w,h,6408,5121,P(out.ctypes.data))
            assert gl.glGetError()==0
            if clean:
                np.testing.assert_array_equal(out[:,:,:3],raw[:,:,:3])
            previous=None if clean else name
            stream.write(out[::-1,:,:3].tobytes())
