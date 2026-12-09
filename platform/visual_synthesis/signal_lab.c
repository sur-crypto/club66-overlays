/* Original standalone SIGNAL pixel kernel. No I/O or engine interfaces.
 * caller owns validated, contiguous buffers; no allocation or global state.
 * Build explicitly in lab only. Compare against Python reference in tests.
 */
#include <stdint.h>

static inline float clamp(float v,float lo,float hi) {
    return v<lo?lo:v>hi?hi:v;
}
static inline uint8_t pixel(float v,const uint8_t *prev,int i,int limit) {
    int q=(int)(clamp(v,.04f,.82f)*255.f+.5f);
    if(prev) {
        int p=prev[i];
        if(q<p-limit) q=p-limit;
        if(q>p+limit) q=p+limit;
    }
    return (uint8_t)q;
}
void c66_signal(int w,int h,int mode,float rc,float rs,float gain,int limit,
                const float *xsin,const float *xcos,const float *ysin,const float *ycos,
                const float *radcos,const float *radsin,const float *stripe,
                const int32_t *shift,const uint8_t *src,const uint8_t *prev,
                float *scratch,uint8_t *out) {
    for(int y=0;y<h;y++) {
        int row=y*w;
        int sx=shift[y]%w;
        if(sx<0) sx+=w;
        for(int x=0;x<w;x++) {
            int j=row+sx;
            float a;
            if(src) {
                const uint8_t *s=src+3*j;
                a=(.2126f*s[0]+.7152f*s[1]+.0722f*s[2])/255.f;
            } else {
                a=.5f+.25f*(xsin[sx]*ycos[y]+xcos[sx]*ysin[y]);
                a=clamp(a+radcos[j]*rc+radsin[j]*rs,0.f,1.f);
            }
            scratch[row+x]=a*stripe[y];
            if(++sx==w) sx=0;
        }
    }
    for(int y=0;y<h;y++) {
        int row=y*w;
        for(int x=0;x<w;x++) {
            int j=row+x;
            float a=scratch[j];
            if(mode==1) {
                int r=x>=3?x-3:x+w-3,b=x+3<w?x+3:x+3-w;
                out[3*j]=pixel(.88f*a+.12f*scratch[row+r],prev,3*j,limit);
                out[3*j+1]=pixel(a,prev,3*j+1,limit);
                out[3*j+2]=pixel(.88f*a+.12f*scratch[row+b],prev,3*j+2,limit);
            } else {
                if(mode==2 && prev) {
                    int echo=x>=2?x-2:x+w-2;
                    a=(1.f-gain)*a+gain*prev[row+echo]/255.f;
                }
                out[j]=pixel(a,prev,j,limit);
            }
        }
    }
}
