// CLUB66 MOSH: a block codec whose decoder loses its key frames. See README.md, "Mosh".
// The source is coded as a P-frame codec codes it: YCbCr 4:2:0 in 16-pixel macroblocks; a motion vector for each to
// a quarter pixel, found by block matching on luma against the encoder's own last reconstruction; the residual between
// the frame and its motion-compensated prediction through a 4 x 4 DCT, quantised with a dead zone, so small changes
// are skipped and large ones come back as block texture. A block that costs less coded on its own is coded intra,
// through the same transform and quantiser; a frame that costs nearly as much predicted as coded on its own is a scene
// cut, and the encoder sends a key frame. Every reconstruction is clipped to the 8-bit range, as decoders do. The decoder predicts from its own last
// picture. MOSH loses the key frames, so after a cut every frame is built on the wrong picture: the old picture is
// moved by the new motion and the new residual is painted onto it. BLOOM repeats the last P-frame, motion and
// residual, so the picture keeps flowing and the residual piles up.
// The codec's frame size: about 480 x 270 worth of pixels in the frame's shape, in whole macroblocks.
function moshSize(w,h){
  const cw=Math.max(1,Math.round(Math.sqrt(129600*w/h)/16))*16;
  return [cw,Math.max(1,Math.round(129600/cw/16))*16];
}
function moshCodec(W,H){
  const BLOCK=16,RANGE=8,QSTEP=9,DEADZONE=1/6,CUT=.6,CW=W/2,CH=H/2,BX=W/BLOCK,BY=H/BLOCK,N=BX*BY;
  const plane=(w,h)=>new Float32Array(w*h),picture=()=>({y:plane(W,H),cb:plane(CW,CH),cr:plane(CW,CH)});
  let src=picture(),enc=picture(),dec=picture(),encNext=picture(),decNext=picture(),started=false;
  const rq=picture(),srcHalf=plane(CW,CH),refHalf=plane(CW,CH),out=new Uint8ClampedArray(W*H*4);
  const mv=new Float32Array(N*2),last=new Float32Array(N*2),intraBlock=new Uint8Array(N),lastIntra=new Uint8Array(N);
  const clip=v=>v<0?0:v>255?255:v;
  let cuts=0,intra=0,skipped=0,pcost=0,icost=0,coded=false;
  // The 4 x 4 orthonormal DCT, row k = basis k.
  const C=new Float32Array(16);
  for(let k=0;k<4;k++)for(let n=0;n<4;n++)C[4*k+n]=(k?Math.SQRT1_2:.5)*Math.cos(Math.PI*(2*n+1)*k/8);
  const X=new Float32Array(16),T=new Float32Array(16),Y=new Float32Array(16);
  function toPlanes(rgba){
    for(let i=0,o=0;i<W*H;i++,o+=4)src.y[i]=.299*rgba[o]+.587*rgba[o+1]+.114*rgba[o+2];
    for(let y=0;y<CH;y++)for(let x=0;x<CW;x++){
      const a=4*(2*y*W+2*x),b=a+4*W,d=y*CW+x;
      const r=(rgba[a]+rgba[a+4]+rgba[b]+rgba[b+4])/4,g=(rgba[a+1]+rgba[a+5]+rgba[b+1]+rgba[b+5])/4,bl=(rgba[a+2]+rgba[a+6]+rgba[b+2]+rgba[b+6])/4;
      const l=.299*r+.587*g+.114*bl;
      src.cb[d]=.564*(bl-l)+128;src.cr[d]=.713*(r-l)+128;
      const i=2*y*W+2*x;srcHalf[d]=(src.y[i]+src.y[i+1]+src.y[i+W]+src.y[i+W+1])/4;
    }
  }
  function halve(from,to){for(let y=0;y<CH;y++)for(let x=0;x<CW;x++){const i=2*y*W+2*x;to[y*CW+x]=(from[i]+from[i+1]+from[i+W]+from[i+W+1])/4}}
  function toRGBA(p){
    for(let y=0;y<H;y++)for(let x=0,i=y*W,c=(y>>1)*CW,o=4*i;x<W;x++,i++,o+=4){
      const l=p.y[i],u=p.cb[c+(x>>1)]-128,v=p.cr[c+(x>>1)]-128;
      out[o]=l+1.402*v;out[o+1]=l-.344*u-.714*v;out[o+2]=l+1.772*u;out[o+3]=255;
    }
    return out;
  }
  // A sample at (x, y) in a w x h plane, bilinear, clamped at the edges.
  function at(p,w,h,x,y){
    x=Math.min(w-1,Math.max(0,x));y=Math.min(h-1,Math.max(0,y));
    const x0=x|0,y0=y|0,x1=Math.min(w-1,x0+1),y1=Math.min(h-1,y0+1),fx=x-x0,fy=y-y0,r0=y0*w,r1=y1*w;
    return (p[r0+x0]*(1-fx)+p[r0+x1]*fx)*(1-fy)+(p[r1+x0]*(1-fx)+p[r1+x1]*fx)*fy;
  }
  // The match of macroblock (bx, by), as its 8 x 8 half-size block, against the reference moved by (dx, dy) half-size
  // pixels, stopping once past limit. Longer vectors cost a little more, as their bits do.
  function cost(bx,by,dx,dy,limit){
    const x0=bx*8,y0=by*8;
    if(dx<-RANGE||dx>RANGE||dy<-RANGE||dy>RANGE)return Infinity;
    let s=(Math.abs(dx)+Math.abs(dy))*4;
    const whole=dx===Math.floor(dx)&&dy===Math.floor(dy)&&x0+dx>=0&&x0+dx+8<=CW&&y0+dy>=0&&y0+dy+8<=CH;
    for(let y=0;y<8&&s<limit;y++){
      const a=(y0+y)*CW+x0;
      if(whole){let c=(y0+y+dy)*CW+x0+dx;for(let x=0;x<8;x++)s+=Math.abs(srcHalf[a+x]-refHalf[c++])}
      else for(let x=0;x<8;x++)s+=Math.abs(srcHalf[a+x]-at(refHalf,CW,CH,x0+x+dx,y0+y+dy));
    }
    return s;
  }
  // As an encoder searches: the zero vector, the neighbours' vectors and this block's last one, a small diamond around
  // the best, a full search when that is still poor, then half, quarter and eighth steps (a pixel, half a pixel and a
  // quarter of a pixel at full size). Then intra or inter, whichever costs less.
  function estimate(){
    intra=0;pcost=0;icost=0;
    for(let b=0,j=0;j<BY;j++)for(let i=0;i<BX;i++,b++){
      let best=cost(i,j,0,0,Infinity),vx=0,vy=0;
      const tryAt=(dx,dy)=>{const s=cost(i,j,dx,dy,best);if(s<best){best=s;vx=dx;vy=dy}};
      if(i>0)tryAt(Math.round(mv[2*b-2]/2),Math.round(mv[2*b-1]/2));
      if(j>0)tryAt(Math.round(mv[2*(b-BX)]/2),Math.round(mv[2*(b-BX)+1]/2));
      tryAt(Math.round(last[2*b]/2),Math.round(last[2*b+1]/2));
      for(let step=0;step<2*RANGE;step++){
        const cx=vx,cy=vy;tryAt(cx+1,cy);tryAt(cx-1,cy);tryAt(cx,cy+1);tryAt(cx,cy-1);
        if(vx===cx&&vy===cy)break;
      }
      if(best>10*64)for(let dy=-RANGE;dy<=RANGE;dy++)for(let dx=-RANGE;dx<=RANGE;dx++)tryAt(dx,dy);
      for(const d of [.5,.25,.125]){const cx=vx,cy=vy;for(const [ex,ey] of [[d,0],[-d,0],[0,d],[0,-d],[d,d],[d,-d],[-d,d],[-d,-d]])tryAt(cx+ex,cy+ey)}
      mv[2*b]=2*vx;mv[2*b+1]=2*vy;
      // Intra: the block against its own mean, plus what a block's header and DC cost.
      let mean=0;for(let y=0;y<8;y++)for(let x=0;x<8;x++)mean+=srcHalf[(j*8+y)*CW+i*8+x];mean/=64;
      let own=256;for(let y=0;y<8;y++)for(let x=0;x<8;x++)own+=Math.abs(srcHalf[(j*8+y)*CW+i*8+x]-mean);
      intraBlock[b]=own<best?1:0;intra+=intraBlock[b];pcost+=Math.min(own,best);icost+=own;
    }
  }
  // One 4 x 4 block of residual at index o of a plane w wide: transformed, quantised with a dead zone, and back.
  // Writes the reconstructed residual to r; returns whether any level survived.
  function code4(res,w,o,r){
    let e=0;for(let y=0;y<4;y++)for(let x=0;x<4;x++){const v=res[o+y*w+x];X[4*y+x]=v;e+=Math.abs(v)}
    // No coefficient can reach a level: the block is skipped.
    if(e*.5<QSTEP*(1-DEADZONE)){for(let y=0;y<4;y++)for(let x=0;x<4;x++)r[o+y*w+x]=0;return false}
    for(let k=0;k<4;k++)for(let n=0;n<4;n++){let s=0;for(let m=0;m<4;m++)s+=C[4*k+m]*X[4*m+n];T[4*k+n]=s}
    let any=false;
    for(let k=0;k<4;k++)for(let l=0;l<4;l++){
      let s=0;for(let n=0;n<4;n++)s+=T[4*k+n]*C[4*l+n];
      const level=Math.floor(Math.abs(s)/QSTEP+DEADZONE);
      if(level){any=true;Y[4*k+l]=Math.sign(s)*level*QSTEP}else Y[4*k+l]=0;
    }
    if(!any){for(let y=0;y<4;y++)for(let x=0;x<4;x++)r[o+y*w+x]=0;return false}
    for(let m=0;m<4;m++)for(let l=0;l<4;l++){let s=0;for(let k=0;k<4;k++)s+=C[4*k+m]*Y[4*k+l];T[4*m+l]=s}
    for(let m=0;m<4;m++)for(let n=0;n<4;n++){let s=0;for(let l=0;l<4;l++)s+=T[4*m+l]*C[4*l+n];r[o+m*w+n]=s}
    return true;
  }
  // One macroblock's region of one plane: s x s at (x0, y0) of a plane w x h, motion (vx, vy) in its own pixels.
  const residual=plane(W,H);
  function inter(key,w,h,x0,y0,s,vx,vy){
    const fx=vx-Math.floor(vx),fy=vy-Math.floor(vy),whole=!fx&&!fy&&x0+vx>=0&&x0+vx+s<=w&&y0+vy>=0&&y0+vy+s<=h;
    const e=enc[key],d=dec[key],en=encNext[key],dn=decNext[key],r=rq[key],sr=src[key];
    for(let y=y0;y<y0+s;y++)for(let x=x0;x<x0+s;x++){
      const i=y*w+x;residual[i]=sr[i]-(whole?e[i+vy*w+vx]:at(e,w,h,x+vx,y+vy));
    }
    for(let y=y0;y<y0+s;y+=4)for(let x=x0;x<x0+s;x+=4)if(code4(residual,w,y*w+x,r))skipped--;
    for(let y=y0;y<y0+s;y++)for(let x=x0;x<x0+s;x++){
      const i=y*w+x;
      en[i]=clip((whole?e[i+vy*w+vx]:at(e,w,h,x+vx,y+vy))+r[i]);
      dn[i]=clip((whole?d[i+vy*w+vx]:at(d,w,h,x+vx,y+vy))+r[i]);
    }
  }
  // An intra block: the picture itself, about mid-grey, through the transform and quantiser. Both pictures get it; it
  // leaves no residual for BLOOM.
  function intraCode(k,w,x0,y0,s){
    const sr=src[k],en=encNext[k],dn=decNext[k],r=rq[k];
    for(let y=y0;y<y0+s;y++)for(let x=x0;x<x0+s;x++)residual[y*w+x]=sr[y*w+x]-128;
    for(let y=y0;y<y0+s;y+=4)for(let x=x0;x<x0+s;x+=4)if(code4(residual,w,y*w+x,r))skipped--;
    for(let y=y0;y<y0+s;y++)for(let x=x0;x<x0+s;x++){const i=y*w+x;en[i]=dn[i]=clip(128+r[i]);r[i]=0}
  }
  function key(){for(const k of ['y','cb','cr']){enc[k].set(src[k]);dec[k].set(src[k])}started=true}
  // rgba: this frame, W x H. keyNow: a key frame is sent and arrives. mosh: key frames at cuts are lost.
  function frame(rgba,{mosh=true,keyNow=false,bloom=false}={}){
    // A key frame arrives whatever else is going on.
    if(!started||keyNow){toPlanes(rgba);key();return toRGBA(dec)}
    if(bloom&&coded){
      // The last coded frame again: its motion and its residual, onto the decoder's picture; its intra blocks hold.
      for(let b=0,j=0;j<BY;j++)for(let i=0;i<BX;i++,b++){
        const vx=last[2*b],vy=last[2*b+1];
        for(const [k,w,h,s,f] of [['y',W,H,16,1],['cb',CW,CH,8,.5],['cr',CW,CH,8,.5]]){
          const x0=i*s,y0=j*s,d=dec[k],dn=decNext[k],r=rq[k];
          for(let y=y0;y<y0+s;y++)for(let x=x0;x<x0+s;x++){const p=y*w+x;dn[p]=lastIntra[b]?d[p]:clip(at(d,w,h,x+vx*f,y+vy*f)+r[p])}
        }
      }
      [dec,decNext]=[decNext,dec];
      return toRGBA(dec);
    }
    toPlanes(rgba);
    halve(enc.y,refHalf);
    estimate();
    // A scene cut, as encoders find one: coded as a P-frame the frame would cost nearly what it costs as a key frame, so
    // the encoder sends a key frame. Lost, the decoder keeps what it has; the encoder starts again from the new picture.
    if(pcost>CUT*icost){
      cuts++;for(const k of ['y','cb','cr']){enc[k].set(src[k]);if(!mosh)dec[k].set(src[k])}
      mv.fill(0);return toRGBA(dec);
    }
    skipped=N*24;
    for(let b=0,j=0;j<BY;j++)for(let i=0;i<BX;i++,b++){
      if(intraBlock[b]){intraCode('y',W,i*16,j*16,16);intraCode('cb',CW,i*8,j*8,8);intraCode('cr',CW,i*8,j*8,8);continue}
      const vx=mv[2*b],vy=mv[2*b+1];
      inter('y',W,H,i*16,j*16,16,vx,vy);
      inter('cb',CW,CH,i*8,j*8,8,vx/2,vy/2);inter('cr',CW,CH,i*8,j*8,8,vx/2,vy/2);
    }
    [enc,encNext]=[encNext,enc];[dec,decNext]=[decNext,dec];
    last.set(mv);lastIntra.set(intraBlock);coded=true;
    return toRGBA(dec);
  }
  return {frame,mv,intraBlock,width:W,height:H,
    get cuts(){return cuts},get intra(){return intra},get skipped(){return skipped},get started(){return started}};
}
// The codec in a worker, a frame behind; in the page if workers are unavailable.
function moshThread(){
  let worker=null,codec=null,busy=false,gen=0,last=null,fresh=false,started=false,width=0,height=0;
  const local=()=>{worker=null;busy=false};
  try{
    const source=`const moshCodec=${moshCodec};let codec=null;
onmessage=e=>{const m=e.data;if(m.reset){codec=null;return}
  if(!codec||codec.width!==m.w||codec.height!==m.h)codec=moshCodec(m.w,m.h);
  const out=codec.frame(new Uint8ClampedArray(m.rgba),m.o).slice();postMessage({gen:m.gen,out},[out.buffer])}`;
    worker=new Worker(URL.createObjectURL(new Blob([source],{type:'text/javascript'})));
    worker.onmessage=e=>{busy=false;if(e.data.gen===gen){last=e.data.out;fresh=true;started=true}};
    worker.onerror=e=>{e.preventDefault?.();local()};
  }catch{local()}
  return {
    get busy(){return busy},get started(){return started},get width(){return width},get height(){return height},
    get threaded(){return !!worker},
    submit(rgba,w,h,o){
      width=w;height=h;
      if(worker){busy=true;worker.postMessage({gen,rgba:rgba.buffer,w,h,o},[rgba.buffer]);return}
      if(!codec||codec.width!==w||codec.height!==h)codec=moshCodec(w,h);
      last=codec.frame(rgba,o).slice();fresh=true;started=true;
    },
    take(){const n=fresh;fresh=false;return {out:last,fresh:n}},
    reset(){gen++;last=null;fresh=false;started=false;busy=false;codec=null;if(worker)worker.postMessage({reset:true})},
  };
}
if(typeof module==='object')module.exports={moshCodec,moshSize,moshThread};
