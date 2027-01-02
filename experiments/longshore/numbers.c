// The level without a device: the whole run under four cameras, with every pack
// at once. It prints a checksum of the game and of the frame every 20 ticks, and
// what each camera loads.
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stddef.h>
#include "longshore.h"

static int bad(int line) { fprintf(stderr,"numbers.c:%d failed (Blood %d)\n",line,blood_last_trap_code()); return 1; }
#define NEED(x) do { if (!(x)) return bad(__LINE__); } while (0)
static uint8_t *load(const char *root,const char *name,size_t *n) {
    char path[1024];
    snprintf(path,sizeof path,"%s/%s.pack",root,name);
    FILE *f=fopen(path,"rb");
    if (!f) return NULL;
    uint8_t *data=malloc(1u<<20);
    *n=data?fread(data,1,1u<<20,f):0;
    fclose(f);
    return data;
}
int main(int argc,char **argv) {
    NEED(argc==2);
    size_t size[96],nm,nt;
    uint8_t *packs[96], why[256], *map=load(argv[1],"map",&nm), *take=load(argv[1],"take",&nt);
    NEED(map && take);
    for (int i=0;i<96;i++) { char name[8]; snprintf(name,sizeof name,"%d",i); NEED((packs[i]=load(argv[1],name,&size[i]))!=NULL); }
    for (uint32_t route=0;route<4;route++) {
        uint64_t id=shore_open(map,nm,take,nt,960,540,0);
        int32_t now[40];
        NEED(id && shore_look(id,route,.1,0,7,1000) && shore_read(id,now,40));
        int end=now[2];
        for (int tick=0;tick<=end;tick+=20) {
            NEED(shore_play(id,(uint32_t)tick) && shore_run(id,20));
            NEED(shore_plan(id));
            for (int i;(i=shore_ask(id))>=0;) { NEED(shore_give(id,(uint32_t)i,packs[i],size[i],why,sizeof why)==1 && shore_plan(id)); }
            uint64_t sum[2];
            NEED(shore_run(id,20) && shore_write(id) && shore_sums(id,sum,2));
            printf("%016" PRIx64 " %016" PRIx64 "\n",sum[0],sum[1]);
        }
        NEED(shore_play(id,(uint32_t)end) && shore_run(id,20) && shore_read(id,now,40) && now[0]==end && now[4]<0);
        fprintf(stderr,"route %u: %d regions came and %d went\n",route,now[9],now[10]);
        NEED(shore_close(id));
    }
    for (int i=0;i<96;i++) free(packs[i]);
    free(map);
    free(take);
    return 0;
}
