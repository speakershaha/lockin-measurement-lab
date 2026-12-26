#include "lockin.h"
#include "coeff.h"
/* Contract: each flag is a bit, each gap consumes one phase slot. */
Result scalar(const Window *w){
    Result r={0};
    for(int j=0;j<L1_N;j++){
        int32_t x=w->x[j]*(1-w->gap[j]);
        r.i+=x*l1_c[j&63];
        r.q+=x*l1_s[j&63];
        r.gaps+=w->gap[j];
        r.clip|=w->clip[j] & (1-w->gap[j]);
    }
    return r;
}
