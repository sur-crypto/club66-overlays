/* Original alternate SIGNAL lab: cascaded field modulation and transformed echo.
 * ABI and bounds match Lab 001; no external code, transport, I/O or global state.
 */
#include <stdint.h>
static inline float clamp(float v,float lo,float hi) {return v<lo?lo:v>hi?hi:v;}
static inline uint8_t pixel(float v,const uint8_t *prev,int i,int limit) {
    int q=(int)(clamp(v,.04f,.82f)*255.f+.5f);
    if(prev) {int p=prev[i];if(q<p-limit)q=p-limit;if(q>p+limit)q=p+limit;}
    return (uint8_t)q;
}
void c66_signal002(int w,int h,int mode,float rc,float rs,float gain,int limit,
                const float *xsin,const float *xcos,const float *ysin,const float *ycos,
                const float *radcos,const float *radsin,const float *stripe,
                const int32_t *shift,const uint8_t *src,const uint8_t *prev,
                float *scratch,uint8_t *out) {
    for(int y=0;y<h;y++) {
        int row=y*w;
        int shear=shift[y]+(int)(ysin[y]*8.f);
        int sx=shear%w;if(sx<0)sx+=w;
        for(int x=0;x<w;x++) {
            int j=row+sx;
            float oscillator=xsin[sx]*ycos[y]+xcos[sx]*ysin[y];
            float ring=radcos[j]*rc+radsin[j]*rs;
            float a;
            if(src) {
                const uint8_t *s=src+3*j;
                a=(.2126f*s[0]+.7152f*s[1]+.0722f*s[2])/255.f;
                a=a*(.85f+.15f*oscillator);
            } else {
                float field=oscillator*(1.f+ring*1.7f);
                /* Interlocking contour envelopes and spatially varying interference. */
                float contour=clamp(1.f-3.7f*(field<0?-field:field),0.f,1.f);
                float ridge=clamp((ring+.14f)*3.5f,0.f,1.f);
                if(mode==0) a=.055f+.65f*contour+.12f*ridge;
                else if(mode==1) a=.08f+.48f*ridge+.23f*contour;
                else a=.06f+.56f*contour+.16f*ridge;
            }
            scratch[row+x]=clamp(a,0.f,1.f)*stripe[y];
            if(++sx==w)sx=0;
        }
    }
    for(int y=0;y<h;y++) {
        int row=y*w;
        int dy=(int)(ycos[y]*3.f);
        int yy=y+dy;if(yy<0)yy=0;if(yy>=h)yy=h-1;
        int echo_shift=(int)(ysin[y]*9.f)+2;
        int color_shift=3+(int)(4.f*(ysin[y]+1.f));
        for(int x=0;x<w;x++) {
            int j=row+x;float a=scratch[j];
            if(mode==1) {
                int r=x-color_shift,b=x+color_shift;
                if(r<0)r+=w;
                if(b>=w)b-=w;
                out[3*j]=pixel(.89f*a+.11f*scratch[row+r],prev,3*j,limit);
                out[3*j+1]=pixel(a,prev,3*j+1,limit);
                out[3*j+2]=pixel(.89f*a+.11f*scratch[row+b],prev,3*j+2,limit);
            } else {
                if(mode==2 && prev) {
                    int ex=x-echo_shift;if(ex<0)ex+=w;if(ex>=w)ex-=w;
                    a=(1.f-gain)*a+gain*prev[yy*w+ex]/255.f;
                }
                out[j]=pixel(a,prev,j,limit);
            }
        }
    }
}
