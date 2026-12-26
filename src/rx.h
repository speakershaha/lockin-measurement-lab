#ifndef RX_H
#define RX_H
#include <stdint.h>
#include <stdatomic.h>
#include <stdbool.h>
#define CAP 208u
typedef struct { uint32_t w[3]; uint16_t tag; } Frame;
typedef struct {
    _Atomic unsigned head,tail;
    uint8_t bytes[CAP];
    /* producer-only counters; inspect after quiescence */
    unsigned dropped, invalid, sticky;
} Queue;
typedef struct {
    void *ctx;
    uint32_t (*read)(void *,unsigned);
    void (*write)(void *,unsigned,uint32_t);
} Port;
void service(Queue *,Port);
bool next(Queue *,Frame *);
#endif
