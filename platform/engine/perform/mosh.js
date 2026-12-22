// CLUB66 MOSH: a block codec whose decoder loses its key frames. See README.md, "Mosh".
// Each frame is coded as a P-frame would be: 16-pixel macroblocks, a motion vector for each found by block matching
// on luma, and the residual between the frame and its motion-compensated prediction. The decoder predicts from its
// own previous output, not the source, so once a key frame is lost every later frame is built on the wrong picture.
// MOSH drops the key frame the encoder sends at a scene cut; blocks the encoder cannot match it codes intra, and
// those break through. BLOOM repeats the last frame's motion with no residual, so the picture keeps flowing.
const MOSH_BLOCK=16,MOSH_RANGE=4,MOSH_CUT=26,MOSH_INTRA=44;
// The codec's frame size: about 480 x 270 worth of pixels in the frame's shape, in whole macroblocks.
function moshSize(w,h){
  const cw=Math.max(1,Math.round(Math.sqrt(129600*w/h)/MOSH_BLOCK))*MOSH_BLOCK;
  return [cw,Math.max(1,Math.round(129600/cw/MOSH_BLOCK))*MOSH_BLOCK];
}
function moshCodec(W,H){
  const N=W*H,bx=W/MOSH_BLOCK,by=H/MOSH_BLOCK,LW=W/2,LH=H/2,LB=MOSH_BLOCK/2;
  let out=new Uint8ClampedArray(N*4),next=new Uint8ClampedArray(N*4),prev=new Uint8ClampedArray(N*4),started=false;
  let luma=new Uint8Array(LW*LH),prevLuma=new Uint8Array(LW*LH);
  const mv=new Int8Array(bx*by*2),sad=new Float32Array(bx*by);
  let cuts=0,intra=0;
  // Luma at half size, for matching.
  function lumaOf(src,dst){
    for(let y=0;y<LH;y++)for(let x=0,i=8*y*W,d=y*LW;x<LW;x++,i+=8){
      const j=i+4*W;
      dst[d+x]=((src[i]+src[i+4]+src[j]+src[j+4])*77+(src[i+1]+src[i+5]+src[j+1]+src[j+5])*150+(src[i+2]+src[i+6]+src[j+2]+src[j+6])*29)>>10;
    }
  }
  // The block's match at (dx,dy) half-size pixels, stopping once it is past limit; longer vectors cost a little more.
  function cost(x0,y0,dx,dy,limit){
    if(dx<-MOSH_RANGE||dx>MOSH_RANGE||dy<-MOSH_RANGE||dy>MOSH_RANGE||x0+dx<0||x0+dx+LB>LW||y0+dy<0||y0+dy+LB>LH)return Infinity;
    let s=(Math.abs(dx)+Math.abs(dy))*2;
    for(let y=0;y<LB&&s<limit;y++){
      let a=(y0+y)*LW+x0,c=(y0+y+dy)*LW+x0+dx;
      for(let x=0;x<LB;x++)s+=Math.abs(luma[a++]-prevLuma[c++]);
    }
    return s;
  }
  // As an encoder searches: the zero vector, the neighbours' vectors and this block's last one, then a small diamond
  // around the best; a full search within MOSH_RANGE (twice that at full size) only when that match is poor.
  const last=new Int8Array(bx*by*2);
  function estimate(){
    for(let b=0,j=0;j<by;j++)for(let i=0;i<bx;i++,b++){
      const x0=i*LB,y0=j*LB;let best=cost(x0,y0,0,0,Infinity),vx=0,vy=0;
      const tryAt=(dx,dy)=>{const s=cost(x0,y0,dx,dy,best);if(s<best){best=s;vx=dx;vy=dy;return true}return false};
      if(i>0)tryAt(mv[2*b-2]>>1,mv[2*b-1]>>1);
      if(j>0)tryAt(mv[2*(b-bx)]>>1,mv[2*(b-bx)+1]>>1);
      tryAt(last[2*b],last[2*b+1]);
      for(let step=0;step<MOSH_RANGE*2;step++){
        const cx=vx,cy=vy;
        tryAt(cx+1,cy);tryAt(cx-1,cy);tryAt(cx,cy+1);tryAt(cx,cy-1);
        if(vx===cx&&vy===cy)break;
      }
      if(best>10*LB*LB)for(let dy=-MOSH_RANGE;dy<=MOSH_RANGE;dy++)for(let dx=-MOSH_RANGE;dx<=MOSH_RANGE;dx++)tryAt(dx,dy);
      mv[2*b]=2*vx;mv[2*b+1]=2*vy;last[2*b]=vx;last[2*b+1]=vy;sad[b]=best/(LB*LB);
    }
  }
  function key(src){out.set(src);prev.set(src);[luma,prevLuma]=[prevLuma,luma];started=true;return out}
  // src: this frame, RGBA W x H. mosh: key frames at cuts are lost. keyNow: a key frame is sent and arrives.
  function frame(src,{mosh=true,keyNow=false,bloom=false}={}){
    lumaOf(src,luma);
    if(!started||keyNow)return key(src);
    if(!bloom){
      estimate();
      let mean=0;for(let b=0;b<sad.length;b++)mean+=sad[b];mean/=sad.length;
      // A scene cut: the encoder sends a key frame. Lost, the decoder shows what it had.
      if(mean>MOSH_CUT){cuts++;if(!mosh)return key(src);prev.set(src);[luma,prevLuma]=[prevLuma,luma];return out}
    }
    for(let b=0,j=0;j<by;j++)for(let i=0;i<bx;i++,b++){
      const intraBlock=!bloom&&sad[b]>MOSH_INTRA,ux=mv[2*b],uy=mv[2*b+1];
      if(intraBlock)intra++;
      const x0=i*MOSH_BLOCK,inside=x0+ux>=0&&x0+MOSH_BLOCK-1+ux<W;
      for(let y=j*MOSH_BLOCK;y<(j+1)*MOSH_BLOCK;y++){
        const ry=Math.min(H-1,Math.max(0,y+uy));
        if(intraBlock){const o=4*(y*W+x0);next.set(src.subarray(o,o+4*MOSH_BLOCK),o);continue}
        for(let x=x0,o=4*(y*W+x0),r=4*(ry*W+x0+ux);x<x0+MOSH_BLOCK;x++,o+=4,r+=4){
          if(!inside)r=4*(ry*W+Math.min(W-1,Math.max(0,x+ux)));
          if(bloom){next[o]=out[r];next[o+1]=out[r+1];next[o+2]=out[r+2];next[o+3]=255;continue}
          // Prediction from the decoder's own last picture, plus the residual the encoder found against the source.
          next[o]=out[r]+src[o]-prev[r];next[o+1]=out[r+1]+src[o+1]-prev[r+1];next[o+2]=out[r+2]+src[o+2]-prev[r+2];next[o+3]=255;
        }
      }
    }
    [out,next]=[next,out];
    if(!bloom){prev.set(src);[luma,prevLuma]=[prevLuma,luma]}
    return out;
  }
  return {frame,mv,sad,get cuts(){return cuts},get intra(){return intra},get started(){return started},width:W,height:H};
}
if(typeof module==='object')module.exports={moshCodec,moshSize,MOSH_BLOCK};
