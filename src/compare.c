/* Separate executable with no link to the receiver or bus. */
#include <stdio.h>
#include <inttypes.h>
#include "lockin.h"
int main(void){
    Window w;
    for(int k=0;k<16;k++){
        for(int n=0;n<L1_N;n++){
            int x,g,c;
            if(scanf("%d%d%d",&x,&g,&c)!=3 || x<INT16_MIN || x>INT16_MAX ||
               (unsigned)g>1 || (unsigned)c>1)return 2;
            w.x[n]=(int16_t)x;
            w.gap[n]=(uint8_t)g;
            w.clip[n]=(uint8_t)c;
        }
        Result r=scalar(&w);
        printf("%"PRId64" %"PRId64" %u %u\n",r.i,r.q,r.gaps,r.clip);
    }
    char extra;
    return scanf(" %c",&extra)!=EOF || ferror(stdin);
}
