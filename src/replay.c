/* AI file adapter. No sample data, reference values or injected records here.
   Only service and next from rx.c touch the queue. */
#include "rx.h"
#include <stdio.h>
#include <inttypes.h>
#include <stdlib.h>

static uint32_t transfer(void *p,char op,unsigned offset,uint32_t value){
    unsigned *index=p,addr;
    char kind;
    uint32_t data;
    if(scanf(" %c %u %"SCNx32,&kind,&addr,&data)!=3 ||
       kind!=op || addr!=offset || (op=='W' && data!=value)){
        fprintf(stderr,"bridge mismatch at transaction %u expected %c %u\n",*index,op,offset);
        exit(9);
    }
    ++*index;
    return data;
}
static uint32_t rd(void *p,unsigned off){return transfer(p,'R',off,0);}
static void wr(void *p,unsigned off,uint32_t v){(void)transfer(p,'W',off,v);}
static int take(Queue *q){
    Frame f;
    if(!next(q,&f))return 0;
    printf("F %u %08"PRIx32" %08"PRIx32" %08"PRIx32"\n",
           (unsigned)f.tag,f.w[0],f.w[1],f.w[2]);
    return 1;
}
int main(void){
    unsigned index=0;
    Queue q={0};
    for(int k=0;k<8;k++){
        service(&q,(Port){&index,rd,wr});
        if(k==6 && (!take(&q)||!take(&q)))return 3;
    }
    char extra;
    if(index!=88 || scanf(" %c",&extra)!=EOF || ferror(stdin))return 4;
    while(take(&q)){}
    printf("Q %u %u %u %u %u\n",q.dropped,q.invalid,q.sticky,
           atomic_load(&q.head),atomic_load(&q.tail));
    return 0;
}
