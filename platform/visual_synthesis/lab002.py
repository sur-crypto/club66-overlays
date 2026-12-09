"""Original alternate Stage A/B scenes. Never import any engine or booth.
Lab 001 is unchanged; compare at the same full output resolution.
"""
import ctypes
from pathlib import Path
import math
import numpy as np
from renderer import Renderer, Scene, Features, PRESETS, PILOT_FAMILIES, CHARACTER_ATLAS

# Original 5x7 directional strokes; no font files.
DIRECTION = np.array([[[int(c) for c in row] for row in g] for g in (
    ("00000","00000","00000","11111","00000","00000","00000"),
    ("00100","00100","00100","00100","00100","00100","00100"),
    ("00001","00010","00010","00100","01000","01000","10000"),
    ("10000","01000","01000","00100","00010","00010","00001"),
    ("00000","00100","00100","11111","00100","00100","00000"),
)],dtype=np.uint8)

def rotation(t):
    a=t*.21+.4;b=t*.16+.55
    ca,sa,cb,sb=math.cos(a),math.sin(a),math.cos(b),math.sin(b)
    return np.array([[ca,sa*sb,sa*cb],[0,cb,-sb],[-sa,ca*sb,ca*cb]],np.float32)

def lattice():
    # Open, rectilinear volume. Lines rather than dense point cloud.
    q=np.linspace(-1,1,49,dtype=np.float32)
    strips=[]
    for a in (-1.,-.5,0.,.5,1.):
        for b in (-1.,0.,1.):
            for axis in range(3):
                p=np.empty((len(q),3),np.float32)
                p[:,axis]=q
                p[:,(axis+1)%3]=a
                p[:,(axis+2)%3]=b
                strips.append(p)
    return strips

def torus():
    # Two orthogonal families of curves on a toroidal wire surface.
    q=np.linspace(0,2*np.pi,81,dtype=np.float32)
    strips=[]
    for v in np.linspace(0,2*np.pi,12,endpoint=False):
        r=.76+.28*np.cos(v)
        strips.append(np.stack((r*np.cos(q),r*np.sin(q),np.full_like(q,.28*np.sin(v))),axis=1))
    for u in np.linspace(0,2*np.pi,20,endpoint=False):
        r=.76+.28*np.cos(q)
        strips.append(np.stack((r*np.cos(u),r*np.sin(u),.28*np.sin(q)),axis=1))
    return strips

def curtain(t):
    # Curved architectural surface sampled as a set of intersecting traces.
    q=np.linspace(-1,1,65,dtype=np.float32)
    strips=[]
    for z in np.linspace(-1,1,17):
        y=.36*np.sin(4*q+2*z+t*.35)
        strips.append(np.stack((q,y,np.full_like(q,z)),axis=1))
    for x in np.linspace(-1,1,13):
        y=.36*np.sin(4*x+2*q+t*.35)
        strips.append(np.stack((np.full_like(q,x),y,q),axis=1))
    return strips

def project(strips, rows, cols, t, zoom):
    # Camera-space depth; project continuous curves into character cells.
    # Resolve overlaps by nearest sampled depth. No random glyph noise.
    transform=rotation(t)
    rr=[];cc=[];dd=[];gg=[]
    for line in strips:
        p=line@transform.T
        depth=3.5+p[:,2]
        px=cols*.5+p[:,0]/depth*rows*zoom
        py=rows*.5-p[:,1]/depth*rows*zoom
        dx=np.gradient(px);dy=np.gradient(py)
        a=np.abs(dx);b=np.abs(dy)
        direction=np.where(a>2*b,0,np.where(b>2*a,1,np.where(dx*dy<0,2,3)))
        x=np.floor(px).astype(np.int32);y=np.floor(py).astype(np.int32)
        valid=(x>=0)&(x<cols)&(y>=0)&(y<rows)
        rr.append(y[valid]);cc.append(x[valid]);dd.append(depth[valid]);gg.append(direction[valid])
    r,c,z,g=map(np.concatenate,(rr,cc,dd,gg))
    # Write far-to-near by unique flattened index; stable tie breaking.
    idx=r*cols+c
    order=np.lexsort((np.arange(len(z)),z,idx))
    idx=idx[order];z=z[order];g=g[order]
    first=np.r_[True,idx[1:]!=idx[:-1]] if len(idx) else np.array([],bool)
    idx,z,g=idx[first],z[first],g[first]
    depth=np.zeros(rows*cols,np.float32)
    glyph=np.zeros(rows*cols,np.uint8)
    depth[idx]=np.clip((4.8-z)/2.6,.18,1.)
    glyph[idx]=g+1
    return depth.reshape(rows,cols),glyph.reshape(rows,cols)

class Lab002(Renderer):
    def __init__(self,width=320,height=180):
        super().__init__(width,height)
        lib=Path(__file__).with_name("libsignal_lab002.so")
        self._native002=None
        if lib.is_file():
            self._native002=ctypes.CDLL(str(lib.resolve())).c66_signal002
            self._native002.argtypes=[ctypes.c_int]*3+[ctypes.c_float]*3+[ctypes.c_int]+[ctypes.c_void_p]*12
            self._native002.restype=None
        self._grid=lattice()
        self._torus=torus()
        self._tiles002=None

    def _signal_compiled(self,scene,p,low,source,limit):
        # Use the existing validated buffer contract; alternate kernel only in this lab.
        if self._native002 is None:
            raise RuntimeError("build libsignal_lab002.so; no silent baseline substitution")
        original=self._native
        try:
            self._native=self._native002
            return super()._signal_compiled(scene,p,low,source,limit)
        finally:
            self._native=original

    def render(self,scene,time_s,features=Features(),source=None):
        if scene.family=="SIGNAL" and (self._native is None or self._native002 is None):
            raise RuntimeError("both lab libraries required for SIGNAL")
        return super().render(scene,time_s,features,source)

    def _glyph(self,scene,p,mid,source):
        # Retain verified image conversion as a separate input path.
        if source is not None:
            return super()._glyph(scene,p,mid,source)
        cell,rows,cols,*_=self._cells(scene.density)
        if self._tiles002 is None or self._tiles002[0]!=cell:
            # 5x7 original glyph with one-cell gutter.
            atlas=np.pad(np.concatenate([np.zeros((1,7,5),np.uint8),DIRECTION]),((0,0),(0,1),(0,1)))
            gy=np.arange(cell)*8//cell;gx=np.arange(cell)*6//cell
            self._tiles002=(cell,atlas[:,gy[:,None],gx[None,:]])
        tiles=self._tiles002[1]
        strips=self._grid if scene.preset=="GRID" else self._torus if scene.preset=="VECTOR" else curtain(p)
        depth,ids=project(strips,rows,cols,p,1.75+.18*mid)
        # Ink follows the projected tangent; near lines are brighter than far lines.
        ink=tiles[ids]*np.rint(depth*(.48+.19*scene.intensity)*255).astype(np.uint8)[:,:,None,None]
        image=ink.transpose(0,2,1,3).reshape(rows*cell,cols*cell)[:self.height,:self.width]
        return image+np.uint8(14)
