// The Linux window. It owns the device, the keys and the clock.
#define _POSIX_C_SOURCE 200809L
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "platform.h"
#include "cinders.h"

void SDL_SetWindowTitle(void *,const char *);
static void *window, *context;
static uint8_t why[4096];
static uint64_t id;
static int32_t now[20];
static int width, height, lost;
static U game, what;
static double yaw;

static void fail(const char *step) {
    fprintf(stderr,"%s failed. %s (SDL %s, Blood %d)\n",step,why,SDL_GetError(),blood_last_trap_code());
    if (context) SDL_GL_DeleteContext(context);
    if (window) SDL_DestroyWindow(window);
    SDL_Quit();
    exit(1);
}
static void need(int ok,const char *step) { if (!ok || blood_last_trap_code()) fail(step); }

static void choose(U next) {
    uint32_t values[18];
    int keep=id && cinders_values(id,0,values,18);
    uint64_t fresh=cinders_open(next,width,height);
    need(fresh!=0,"Recording");
    if (keep) need(cinders_tune(fresh,values,18),"Values");
    need(cinders_install(fresh,1,why,sizeof why),"Effect");
    need(cinders_seek(fresh,0,cinders_first(next)),"Tick");
    if (id) need(cinders_close(id),"Close");
    id=fresh;
    game=next;
}
static void seek(int tick) {
    if (tick>now[2]) tick=now[2];
    if (tick<0) tick=0;
    need(cinders_seek(id,now[0],tick) && cinders_read(id,now,20),"Tick");
}
static void other(int take) { need(cinders_take(id,take) && cinders_read(id,now,20),"Take"); }
static void load(U which) {
    uint32_t values[18];
    need(cinders_values(id,which,values,18) && cinders_tune(id,values,18),"Values");
}

static void present(void) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    if (w<=0 || h<=0) return;
    if (lost || w!=width || h!=height) {
        if (!cinders_resize(id,w,h,lost,why,sizeof why)) { SDL_SetWindowTitle(window,"Cinders  /  This window size does not work"); return; }
        width=w; height=h; lost=0;
    }
    need(cinders_draw(id,yaw,what,why,sizeof why)>0 && cinders_read(id,now,20),"Picture");
    SDL_GL_SwapWindow(window);
    char title[240];
    static const char *const pictures[]={"Particles","Without","Layers"};
    snprintf(title,sizeof title,"Cinders  /  %s, %s  %d / %d  /  %s  /  %d alive, %d without room   |   1 2 Game   T Take   Space Play   Arrows Step   V Picture   L Limit   O Own",
             game?"Skyhook":"Gantry",now[0]?"it falls":"it lands",now[1],now[2],pictures[what],now[4],now[5]);
    SDL_SetWindowTitle(window,title);
}

enum { KEY_L=15, KEY_O=18, KEY_T=23, KEY_V=25 };
static void play(void) {
    int playing=0,redraw=1,from=0;
    uint64_t began=0;
    for (;;) {
        Event e;
        while (SDL_PollEvent(&e)) {
            if (e.type==QUIT) return;
            if (e.type==WINDOW) { if (e.window.event==FOCUS_LOST) playing=0; redraw=1; }
            if (e.type==MOTION && e.motion.buttons&1) {
                yaw+=e.motion.dx*.006;
                yaw=yaw>1.2?1.2:yaw<-1.2?-1.2:yaw;
                redraw=1;
            }
            if (e.type!=KEYDOWN) continue;
            int key=e.key.scan;
            redraw=1;
            if (key==ESC) return;
            if (key==LEFT || key==RIGHT) { playing=0; seek(now[1]+(key==RIGHT?1:-1)); continue; }
            if (e.key.repeat) continue;
            if (key==SPACE) {
                playing=!playing;
                if (playing && now[1]==now[2]) seek(0);
                from=now[1];
                began=SDL_GetTicks64();
            } else if (key==KEY_1 || key==KEY_2) { playing=0; choose((U)(key-KEY_1)); need(cinders_read(id,now,20),"State"); }
            else if (key==KEY_T) { playing=0; other(!now[0]); }
            else if (key==KEY_V) what=(what+1)%3;
            else if (key==KEY_L || key==KEY_O) load(key==KEY_L?2:1);
        }
        if (playing) {
            int to=from+(int)((SDL_GetTicks64()-began)*60/1000);
            if (to>=now[2]) { playing=0; to=now[2]; }
            if (to!=now[1]) { seek(to); redraw=1; }
        }
        if (redraw && !(SDL_GetWindowFlags(window)&MINIMIZED)) { present(); redraw=0; }
        SDL_Delay(playing?2:8);
    }
}

// --- Check -------------------------------------------------------------------

enum { WIDE=640, HIGH=360, BYTES=WIDE*HIGH*4 };
static uint8_t pixels[BYTES];
static uint64_t clock_ns(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return (uint64_t)t.tv_sec*1000000000u+(uint64_t)t.tv_nsec; }
static uint64_t sums[8192];
static void picture(U kind) {
    need(cinders_draw(id,yaw,kind,why,sizeof why)>0,"Picture");
    glReadPixels(0,0,WIDE,HIGH,RGBA,UNSIGNED_BYTE,pixels);
    need(!glGetError(),"Pixels");
}
static void save(const char *root,const char *name,const void *data,size_t n) {
    char path[1024];
    snprintf(path,sizeof path,"%s/%s",root,name);
    FILE *f=fopen(path,"wbx");
    need(f && fwrite(data,1,n,f)==n && !fclose(f),path);
}

// How often particles drew each pixel. A byte counts to 255, so add up slices
// of 128 particles.
static void layers(U g,U limit) {
    static uint32_t count[WIDE*HIGH];
    memset(count,0,sizeof count);
    for (int k=0;k*128<now[4];k++) {
        picture((U)(3+k));
        for (int i=0;i<WIDE*HIGH;i++) count[i]+=pixels[4*i];
    }
    uint64_t sum=0;
    uint32_t most=0,drawn=0;
    for (int i=0;i<WIDE*HIGH;i++) { sum+=count[i]; drawn+=count[i]>0; if (count[i]>most) most=count[i]; }
    printf("{\"game\":%u,\"limit\":%u,\"layers\":%llu,\"most\":%u,\"pixels\":%u}\n",g,limit,(unsigned long long)sum,most,drawn);
}

// One particle before or behind a wall, or so near that it fades a little.
static void walls(void) {
    static const int ahead[]={1000,-1000,90,60,30};
    for (int parallel=0;parallel<2;parallel++) for (size_t i=0;i<sizeof ahead/sizeof *ahead;i++) {
        need(cinders_probe(parallel,ahead[i],why,sizeof why),"Wall");
        glReadPixels(0,0,WIDE,HIGH,RGBA,UNSIGNED_BYTE,pixels);
        uint8_t *p=pixels+4*(32*WIDE+32);
        printf("{\"parallel\":%d,\"ahead\":%d,\"red\":%d,\"blue\":%d}\n",parallel,ahead[i],p[0],p[2]);
    }
}

// The same steps as check.mjs: a checksum of each tick after it was drawn,
// pictures of a few, and the cost with and without particles in turns.
static void check(const char *root) {
    size_t n=0;
    char name[40];
    fprintf(stderr,"Renderer %s\n",glGetString(RENDERER));
    for (U g=0;g<2;g++) {
        choose(g);
        for (U limit=0;limit<2;limit++) {
            load(limit?2:1);
            need(cinders_seek(id,0,0) && cinders_read(id,now,20),"Start");
            int full=-1;
            for (int take=0;take<2;take++) {
                other(take);
                for (int t=0;t<=now[2];t+=limit?7:1) {
                    seek(t);
                    if (full<0 && now[4]==16384) full=t;
                    need(cinders_draw(id,.2,0,why,sizeof why)>0,"Picture");
                    need(n<sizeof sums/sizeof *sums && (sums[n++]=cinders_sum(id))!=0,"Checksum");
                }
            }
            int at=limit && full>=0 ? full : (int)cinders_first(g);
            other(0);
            seek(at);
            for (U kind=0;kind<3;kind++) {
                picture(kind);
                snprintf(name,sizeof name,"picture-%u-%u-%u.rgba",g,limit,kind);
                save(root,name,pixels,sizeof pixels);
            }
            layers(g,limit);
            for (int pair=-6;pair<24;pair++) for (int half=0;half<2;half++) {
                U kind=(U)((pair+half)&1);
                uint64_t a[3],b[3];
                need(cinders_counters(a,3),"Counters");
                uint64_t t0=clock_ns();
                need(kind || cinders_fill(id),"Fill");
                uint64_t t1=clock_ns();
                U sent=cinders_draw(id,yaw,kind,why,sizeof why);
                uint64_t t2=clock_ns();
                need(sent>0 && cinders_counters(b,3),"Picture");
                glReadPixels(0,0,WIDE,HIGH,RGBA,UNSIGNED_BYTE,pixels);
                uint64_t t3=clock_ns();
                if (pair>=0) printf("[%u,%u,%u,%d,%d,%u,%llu,%llu,%llu,%llu,%llu,%llu]\n",g,limit,kind,at,now[4],sent,
                    (unsigned long long)(t1-t0),(unsigned long long)(t2-t1),(unsigned long long)(t3-t0),
                    (unsigned long long)(b[0]-a[0]),(unsigned long long)(b[1]-a[1]),(unsigned long long)(b[2]-a[2]));
            }
        }
        load(1);
    }
    save(root,"sums.bin",sums,8*n);
    walls();
    // A game without its pictures, a lost device, and the end of it all.
    seek((int)cinders_first(1));
    picture(0);
    static uint8_t before[BYTES];
    memcpy(before,pixels,sizeof before);
    need(cinders_install(id,0,why,sizeof why) && cinders_read(id,now,20) && now[7]==2,"Soft discs");
    picture(0);
    need(memcmp(before,pixels,sizeof before)!=0,"Soft discs look different");
    save(root,"picture-missing.rgba",pixels,sizeof pixels);
    need(cinders_install(id,1,why,sizeof why),"Pictures again");
    printf("{\"device\":%llu,\"own\":%llu}\n",(unsigned long long)cinders_bytes(id,0),(unsigned long long)cinders_bytes(id,1));
    need(cinders_lost(id) && !cinders_bytes(id,0),"Lost device");
    SDL_GL_DeleteContext(context);
    context=SDL_GL_CreateContext(window);
    need(context && supported() && cinders_resize(id,WIDE,HIGH,1,why,sizeof why),"Device again");
    picture(0);
    need(!memcmp(before,pixels,sizeof before),"The same picture again");
    uint64_t none[3],some[3];
    need(cinders_counters(none,3),"Counters");
    uint64_t other=cinders_open(0,WIDE,HIGH);
    need(other && cinders_counters(some,3) && some[0]>none[0] && cinders_close(other),"Counters count");
}

int main(int argc,char **argv) {
    int test=argc==3 && !strcmp(argv[1],"--check");
    if (argc!=1 && !test) { fprintf(stderr,"usage: %s\n",argv[0]); return 2; }
    need(!SDL_Init(SDL_VIDEO),"SDL2");
    need(!SDL_GL_SetAttribute(GL_PROFILE,CORE) && !SDL_GL_SetAttribute(GL_MAJOR,3) && !SDL_GL_SetAttribute(GL_MINOR,3) &&
         !SDL_GL_SetAttribute(GL_DEPTH_SIZE,24) && !SDL_GL_SetAttribute(GL_RED_SIZE,8) &&
         !SDL_GL_SetAttribute(GL_GREEN_SIZE,8) && !SDL_GL_SetAttribute(GL_BLUE_SIZE,8),"OpenGL options");
    width=test?WIDE:1120; height=test?HIGH:630;
    window=SDL_CreateWindow("Cinders",CENTERED,CENTERED,width,height,OPENGL|(test?8:RESIZABLE|HIGHDPI));
    need(window!=NULL,"Window");
    context=SDL_GL_CreateContext(window);
    need(context && supported(),"OpenGL 3.3");
    if (test) check(argv[2]);
    else {
        SDL_GL_SetSwapInterval(1);
        choose(0);
        need(cinders_read(id,now,20),"State");
        play();
    }
    need(!id || cinders_close(id),"Close");
    need(!cinders_close(id),"Closed once");
    SDL_GL_DeleteContext(context);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}
