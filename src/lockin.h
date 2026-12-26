#ifndef LOCKIN_H
#define LOCKIN_H
#include <stdint.h>
#ifndef L1_N
#define L1_N 1024
#endif
_Static_assert(L1_N==64 || L1_N==128 || L1_N==1024, "lock-in window");
typedef struct {int16_t x[L1_N]; uint8_t gap[L1_N],clip[L1_N];} Window;
typedef struct {int64_t i,q; unsigned gaps,clip;} Result;
Result scalar(const Window *);
int read_window(Window *);
#endif
