// Offscreen reference and timings. All effect and scene calls use the
// release player. Extra exports supply bad candidates and a known chart.
#define _POSIX_C_SOURCE 200809L
#include <inttypes.h>
#include <time.h>
#include "linux.h"
#include "objects.h"

enum { WIDTH=640,HEIGHT=360,N=WIDTH*HEIGHT*4,WORDS=280 };
static uint8_t image[2][N], previous[N];
static U query;
static int bits;

static void save(const char *file,const void *data,size_t n) {
    FILE *out=fopen(file,"wbx");
    require(out && fwrite(data,1,n,out)==n && !fclose(out),"capture");
}

static void pixels(uint8_t *out) {
    glReadPixels(0,0,WIDTH,HEIGHT,RGBA,UNSIGNED_BYTE,out);
    require(!glGetError(),"readback");
}

static uint64_t now(void) {
    struct timespec stamp;
    require(!clock_gettime(CLOCK_MONOTONIC,&stamp),"clock");
    return (uint64_t)stamp.tv_sec*1000000000+stamp.tv_nsec;
}

static void stats(bool control,uint64_t *out) {
    require(signal_counters(control,out,3),"counters");
}

static void draw(uint64_t id,int game) {
    require(signal_draw(id,game?5:6,0,game,message,sizeof message)>0,"draw");
    pixels(image[1]);
}

static void same(uint64_t id,int game,const char *why) {
    draw(id,game);
    require(!memcmp(previous,image[1],N),why);
}

static void trace(const uint64_t sessions[2],int game) {
    FILE *out=fopen(game?"sky.bin":"yard.bin","wbx");
    require(out!=NULL,"trace");
    int32_t current[2][WORDS];
    for (U t=0;t<=(game?351u:1286u);t++) {
        for (int m=0;m<2;m++) {
            require(signal_seek(sessions[m],t) && signal_state(sessions[m],current[m],WORDS),"select");
            require(current[m][0]==(int)t,"boundary");
        }
        require(!memcmp(current[0],current[1],sizeof current[0]),"state difference");
        require(fwrite(current[0],sizeof current[0],1,out)==1,"trace write");
    }
    require(!fclose(out),"trace close");
}

static void measure(uint64_t id,int game,int tick,int mode) {
    int32_t state[WORDS],after[WORDS];
    require(signal_seek(id,tick) && signal_state(id,state,WORDS) && state[0]==tick,"seek");
    uint64_t a[3],b[3],elapsed=0;
    stats(false,a);
    uploaded=0;
    uint64_t start=now();
    if (query) glBeginQuery(TIME_ELAPSED,query);
    U bytes=signal_draw(id,game?5:6,0,game,message,sizeof message);
    if (query) glEndQuery(TIME_ELAPSED);
    uint64_t submit=now();
    require(bytes>0 && bytes==uploaded,"measured upload");
    pixels(image[mode]);
    uint64_t end=now();
    stats(false,b);
    require(signal_state(id,after,WORDS) && !memcmp(state,after,sizeof state),"unchanged gameplay");
    if (query) glGetQueryObjectui64v(query,QUERY_RESULT,&elapsed);
    require(!glGetError(),"timer");
    printf("[%d,%d,%d,%u,%"PRIu64",%"PRIu64",%"PRIu64",%"PRIu64",%"PRIu64",%"PRIu64",",
           game,tick,mode,bytes,signal_bytes(id),b[0]-a[0],b[1]-a[1],b[2]-a[2],submit-start,end-start);
    if (elapsed && elapsed<=end-start+1000000) printf("%"PRIu64"]\n",elapsed);
    else puts("null]");
}

static void recovery(uint64_t id,int game) {
    static const char *errors[]={"vertex","texCoord","placement","feedback","distanceMap",
                                 "palette","link","unused","mesh","focus","vec4[3]","location 0","fragment","fragment"};
    const int count=live;
    same(id,game,"repeat last enabled frame");
    for (U i=0;i<sizeof errors/sizeof errors[0];i++) {
        message[0]=0;
        require(!signal_bad(id,i,message,sizeof message) && strstr((char *)message,errors[i]),"bad binding");
        pixels(image[1]);
        require(!memcmp(previous,image[1],N),"refusal cleared previous frame");
        same(id,game,"changed after bad binding");
        require(live==count,"failed shader cleanup");
    }
    const uint8_t bad[]="vec3 shade( broken";
    require(!signal_install(id,true,bad,sizeof bad-1,message,sizeof message) &&
            strstr((char *)message,"fragment"),"bad fragment");
    same(id,game,"changed after bad fragment");
    require(!signal_resize(id,0,1,false,message,sizeof message),"zero size");
    refuse=1;
    require(!signal_resize(id,320,180,false,message,sizeof message) && !refuse &&
            strstr((char *)message,"framebuffer") && live==count,"refuse resized target");
    same(id,game,"failed resize");
    refuse=1;
    require(!signal_install(id,true,NULL,0,message,sizeof message) && !refuse &&
            live==count,"refuse replacement target");
    same(id,game,"failed replacement");
    require(signal_resize(id,320,180,false,message,sizeof message) && live==count &&
            signal_bytes(id)==160*90*7+32,"resize");
    draw(id,game);
    require(signal_resize(id,WIDTH,HEIGHT,false,message,sizeof message) && live==count,"resize back");
    same(id,game,"return to original dimensions");

    const uint8_t edit[]="vec3 shade(vec3 c,float d,vec2 uv){return 1.0-c;}";
    require(signal_install(id,true,edit,sizeof edit-1,message,sizeof message),"custom shader");
    draw(id,game);
    require(memcmp(previous,image[1],N)!=0 && live==count,"accepted shader changed pixels");
    memcpy(previous,image[1],N);
    require(!signal_install(id,true,bad,sizeof bad-1,message,sizeof message),"bad second edit");
    require(signal_lost(id) && !signal_bytes(id) && !signal_draw(id,6,0,false,message,sizeof message),"lost");
    drop_context();
    live=0;
    require(create_context(),"replace context");
    refuse=1;
    int w=2*WIDTH,h=2*HEIGHT;
    require(!restore(id,&w,&h) && !refuse && !live && w==2*WIDTH && h==2*HEIGHT,"failed restore");
    require(restore(id,&w,&h) && live==count && w==WIDTH && h==HEIGHT,"retry at drawable size");
    same(id,game,"restored edited shader");
}

static void play(int game) {
    uint64_t viewers[2];
    allocated=0;
    for (int i=0;i<2;i++) {
        viewers[i]=signal_open(game,WIDTH,HEIGHT);
        require(viewers[i] && signal_install(viewers[i],i,NULL,0,message,sizeof message),"install");
        require(allocated==signal_bytes(viewers[i]),"measured texture payload");
    }
    trace(viewers,game);
    glGetQueryiv(TIME_ELAPSED,QUERY_COUNTER_BITS,&bits);
    fprintf(stderr,"GL_TIME_ELAPSED counter bits %d\n",bits);
    if (bits>=30) glGenQueries(1,&query);
    require(!glGetError(),"query support");
    for (int i=0;i<30;i++) {
        int tick=(game?263:30)+i;
        for (int j=0;j<2;j++) {
            int mode=(i+j)%2;
            measure(viewers[mode],game,tick,mode);
        }
        int changed=0;
        for (int y=0;y<HEIGHT;y++) for (int x=0;x<WIDTH;x++) {
            int index=(y*WIDTH+x)*4;
            if (!memcmp(image[0]+index,image[1]+index,4)) continue;
            double dx=(x+.5)-(game?.035*WIDTH+.295*HEIGHT:.965*WIDTH-.295*HEIGHT),dy=y+.5-.51*HEIGHT;
            require(dx*dx+dy*dy<.296*.296*HEIGHT*HEIGHT,"changed primary pixel outside monitor");
            changed++;
        }
        require(changed>30000,"missing second view");
        if (i==12) {
            save(game?"sky-off.rgba":"yard-off.rgba",image[0],N);
            save(game?"sky-on.rgba":"yard-on.rgba",image[1],N);
        }
    }
    if (query) glDeleteQueries(1,&query);
    query=0;
    memcpy(previous,image[1],N);
    require(signal_close(viewers[0]) && !signal_close(viewers[0]),"close direct");
    recovery(viewers[1],game);
    require(signal_close(viewers[1]) && !live && !glGetError(),"close restored");
    uint64_t fresh=signal_open(game,WIDTH,HEIGHT);
    require(fresh && fresh!=viewers[1] && !signal_seek(viewers[1],0) && signal_close(fresh),"expired viewer");
}

int main(void) {
    start(WIDTH,HEIGHT,true);
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    require(w==WIDTH && h==HEIGHT,"drawable size");
    uint64_t a[3],b[3];
    stats(false,a); stats(true,b);
    require(b[0]>a[0] && b[1]>a[1] && b[2]>a[2],"counter control");
    for (int game=0;game<2;game++) {
        play(game);
        const int widths[]={160,256};
        for (int i=0;i<2;i++) for (int mode=0;mode<3;mode++) {
            int width=widths[i];
            require(signal_chart(game,width,mode,message,sizeof message) && !live,"chart");
            glReadPixels(0,0,width,256,RGBA,UNSIGNED_BYTE,image[0]);
            char path[32];
            snprintf(path,sizeof path,"chart-%d-%d-%d.rgba",game,width,mode);
            save(path,image[0],width*256*4);
        }
    }
    require(!glGetError(),"end");
    teardown();
    return 0;
}
