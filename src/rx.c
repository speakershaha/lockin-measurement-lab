/* Single ISR producer, single foreground consumer; compile with -DMODE=13,14,24.
   Only for one CPU with lock-free unsigned atomics. Use a zero-initialized queue.
   The MMIO adapter must guarantee ordered, aligned 32-bit device accesses. */
#include "rx.h"
#include <string.h>
_Static_assert(ATOMIC_INT_LOCK_FREE==2 && sizeof(unsigned)==4,"requires lock-free uint32");
_Static_assert(MODE==13 || MODE==14 || MODE==24,"encoding");
/* Necessary only. 1024 signed16 slots and a 64-phase Q15 table.
   No one path gets credit for rejecting input accepted by its comparator. */
static uint64_t abs42(uint64_t v){
    return v>>41 ? (UINT64_C(1)<<42)-v : v;
}
static bool admissible(const Frame *f){
    unsigned gap=(f->w[2]>>20)&2047u;
    if(gap>1024 || (gap==1024 && f->w[2]>>31))return false;
    uint64_t n=1024u-gap;
    uint64_t i=abs42(f->w[0]|((uint64_t)(f->w[1]&1023u)<<32));
    uint64_t q=abs42((f->w[1]>>10)|((uint64_t)(f->w[2]&0xfffffu)<<22));
    uint64_t axis=n*32768u*32767u;
    if(i>axis || q>axis)return false;
    /* ceil((i^2+q^2)/2^30) without overflowing uint64_t.
       After the axis test high limbs <2^25, low limbs <2^15. */
    uint64_t a=i>>15,b=q>>15,x=i&32767u,y=q&32767u;
    uint64_t rest=((a*x+b*y)<<16)+x*x+y*y;
    uint64_t norm=a*a+b*b+((rest+((UINT64_C(1)<<30)-1))>>30);
    return norm<=n*n*1073697800u; /* max(cos_code^2 + sin_code^2) */
}
static unsigned encode(uint8_t *out,const Frame *f){
    if(!admissible(f))return 0;
#if MODE!=14
    unsigned flags=f->w[2]>>20;
#endif
    out[0]=(uint8_t)f->tag;out[1]=(uint8_t)(f->tag>>8);
#if MODE==13
    /* Upper 2 sign bits agree for this window size. 1024 * 32768 * 32767 < 2^40.
       Store each sign once in the header. The two optional nibbles share byte 13. */
    unsigned ai=(f->w[1]>>8)&3u, bi=(f->w[2]>>18)&3u;
    uint64_t a=f->w[0]|((uint64_t)(f->w[1]&255)<<32);
    uint64_t b=(f->w[1]>>10)|((uint64_t)(f->w[2]&0x3ffff)<<22);
    unsigned low=(a&15u)|((b&15u)<<4);
    out[2]=(uint8_t)flags;
    out[3]=(flags>>8)|((low!=0)<<4)|((ai!=0)<<5)|((bi!=0)<<6);
    for(unsigned j=0;j<4;j++){
        out[4+j]=(uint8_t)(a>>(8+8*j));
        out[8+j]=(uint8_t)(b>>(8+8*j));
    }
    out[12]=(uint8_t)((a>>4&15u)|(b&240u));
    out[13]=(uint8_t)low;
    return 13+(low!=0);
#else
    memcpy(out+2,f->w,12); /* native local format, no wire export */
#if MODE==24
    memset(out+14,0,10);
    out[16]=(uint8_t)flags;out[17]=(uint8_t)(flags>>8);out[20]=(flags==0);
#endif
    return MODE;
#endif
}
static void decode(Frame *f,const uint8_t *p){
    f->tag=(uint16_t)(p[0]+256u*p[1]);
#if MODE==13
    unsigned low=(p[3]&16)?p[13]:0;
    uint64_t a=((p[12]&15)<<4)|(low&15);
    uint64_t b=(p[12]&240)|(low>>4);
    for(unsigned j=0;j<4;j++){
        a|=(uint64_t)p[4+j]<<(8+8*j);
        b|=(uint64_t)p[8+j]<<(8+8*j);
    }
    if(p[3]&32)a|=UINT64_C(3)<<40;
    if(p[3]&64)b|=UINT64_C(3)<<40;
    f->w[0]=(uint32_t)a;
    f->w[1]=(uint32_t)((a>>32)|(b<<10));
    f->w[2]=(uint32_t)(b>>22)|((uint32_t)(p[2]+256u*(p[3]&15u))<<20);
#else
    memcpy(f->w,p+2,12);
#endif
}
static unsigned used(unsigned head,unsigned tail){return (head+2*CAP-tail)%(2*CAP);}
static void push(Queue *q,const Frame *v){
    uint8_t rec[24];
    unsigned n=encode(rec,v);
    if(!n){q->invalid++;return;}
    unsigned h=atomic_load_explicit(&q->head,memory_order_relaxed);
    unsigned t=atomic_load_explicit(&q->tail,memory_order_acquire);
    if(n>CAP-used(h,t)){q->dropped++;return;}
    for(unsigned k=0;k<n;k++)q->bytes[(h+k)%CAP]=rec[k];
    atomic_store_explicit(&q->head,(h+n)%(2*CAP),memory_order_release);
}
bool next(Queue *q,Frame *v){
    unsigned t=atomic_load_explicit(&q->tail,memory_order_relaxed);
    unsigned h=atomic_load_explicit(&q->head,memory_order_acquire);
    if(h==t)return false;
    unsigned n=MODE;
#if MODE==13
    n=(q->bytes[(t+3)%CAP]&16)?14:13;
#endif
    uint8_t rec[24];
    for(unsigned k=0;k<n;k++)rec[k]=q->bytes[(t+k)%CAP];
    decode(v,rec);
    atomic_store_explicit(&q->tail,(t+n)%(2*CAP),memory_order_release);
    return true;
}
void service(Queue *q,Port p){
    uint32_t status=p.read(p.ctx,0);
    unsigned count=status&3;
    if(status&0xff00){
        q->sticky|=(status>>8)&255;
        p.write(p.ctx,24,status&0xff00);
    }
    if(count>2){q->invalid++;return;}
    for(unsigned k=0;k<count;k++){
        Frame f;
        f.tag=(uint16_t)p.read(p.ctx,20);
        for(unsigned j=0;j<3;j++)f.w[j]=p.read(p.ctx,8+4*j);
        push(q,&f);
        p.write(p.ctx,4,2);
    }
}
