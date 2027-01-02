// The effect without a device. This program has no graphics calls at all, so a
// checksum that equals one of host.c shows that drawing changes nothing.
#include <stdio.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stddef.h>
#include "cinders.h"

static int bad(int line) { fprintf(stderr,"numbers.c:%d failed (Blood %d)\n",line,blood_last_trap_code()); return 1; }
#define NEED(x) do { if (!(x)) return bad(__LINE__); } while (0)
int main(void) {
    for (uint32_t game=0;game<2;game++) {
        uint64_t id=cinders_open(game,640,360);
        NEED(id);
        for (uint32_t limit=0;limit<2;limit++) {
            uint32_t values[18];
            NEED(cinders_values(id,limit+1,values,18) && cinders_tune(id,values,18));
            for (uint32_t take=0;take<2;take++) {
                int32_t now[20];
                NEED(cinders_seek(id,take,0) && cinders_read(id,now,20));
                for (int32_t t=0;t<=now[2];t+=limit?7:1) {
                    NEED(cinders_seek(id,take,(uint32_t)t));
                    NEED(cinders_write(id,.2));
                    uint64_t sum=cinders_sum(id);
                    NEED(sum);
                    printf("%016" PRIx64 "\n",sum);
                }
            }
        }
        NEED(cinders_close(id) && !cinders_close(id));
    }
    return 0;
}
