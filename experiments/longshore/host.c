// The Linux window. It owns the device, the keys, the clock and the files. One
// thread reads the packs, so a slow disk never holds up a frame.
#define _POSIX_C_SOURCE 200809L
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "platform.h"
#include "longshore.h"

void SDL_SetWindowTitle(void *,const char *);
enum { NUMBERS=40, PACKS=8, WIDE=640, HIGH=360, BYTES=WIDE*HIGH*4 };
static void *window, *context;
static uint8_t why[4096];
static uint64_t id;
static int32_t now[NUMBERS];
static int width, height;
static U route, options=7, pixels_off=1000;
static double yaw, pitch;
static const char *root;

static void fail(const char *step) {
    fprintf(stderr,"%s failed. %s (SDL %s, Blood %d)\n",step,why,SDL_GetError(),blood_last_trap_code());
    exit(1);
}
static void need(int ok,const char *step) { if (!ok || blood_last_trap_code()) fail(step); }
static uint64_t clock_ns(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return (uint64_t)t.tv_sec*1000000000u+(uint64_t)t.tv_nsec; }

typedef struct { uint8_t *data; size_t size; int tile; } Pack;
// An empty pack says that the file could not be read.
static Pack load(const char *name,int tile) {
    char path[1024];
    Pack p={NULL,0,tile};
    snprintf(path,sizeof path,"%s/%s.pack",root,name);
    FILE *f=fopen(path,"rb");
    if (!f) return p;
    long n;
    if (!fseek(f,0,SEEK_END) && (n=ftell(f))>0 && n<=33554432 && !fseek(f,0,SEEK_SET) && (p.data=malloc((size_t)n))) {
        p.size=fread(p.data,1,(size_t)n,f);
        if (p.size!=(size_t)n) p.size=0;
    }
    fclose(f);
    return p;
}

// --- The reading thread ------------------------------------------------------

static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t work=PTHREAD_COND_INITIALIZER;
static pthread_t thread;
static int wanted[PACKS], asked, done_count, running, delay_ms;
static Pack done[PACKS];
static void *reader(void *unused) {
    (void)unused;
    pthread_mutex_lock(&lock);
    for (;;) {
        while (running && !asked) pthread_cond_wait(&work,&lock);
        if (!running) break;
        int tile=wanted[0], wait=delay_ms;
        memmove(wanted,wanted+1,sizeof *wanted*(size_t)--asked);
        pthread_mutex_unlock(&lock);
        if (wait) { struct timespec t={wait/1000,wait%1000*1000000L}; nanosleep(&t,NULL); }
        char name[16];
        snprintf(name,sizeof name,"%d",tile);
        Pack p=load(name,tile);
        pthread_mutex_lock(&lock);
        done[done_count++]=p;
    }
    pthread_mutex_unlock(&lock);
    return NULL;
}
static void start_reader(void) { running=1; need(!pthread_create(&thread,NULL,reader,NULL),"Thread"); }
static void stop_reader(void) {
    pthread_mutex_lock(&lock);
    running=0;
    pthread_cond_signal(&work);
    pthread_mutex_unlock(&lock);
    need(!pthread_join(thread,NULL),"Thread");
    for (int i=0;i<done_count;i++) free(done[i].data);
    done_count=asked=0;
}
static void give(Pack p) {
    need(shore_give(id,(U)p.tile,p.data,p.size,why,sizeof why)>0,"Region");
    free(p.data);
}
// Ask for what this view needs, and take what has come. At most one region goes to
// the device in a frame. True if there is still something on its way.
static int stream(void) {
    need(shore_plan(id),"Plan");
    Pack p={NULL,0,-1};
    pthread_mutex_lock(&lock);
    if (done_count) { p=done[0]; memmove(done,done+1,sizeof *done*(size_t)--done_count); }
    for (int i; (i=shore_ask(id))>=0;) { wanted[asked++]=i; pthread_cond_signal(&work); }
    pthread_mutex_unlock(&lock);
    if (p.tile>=0) give(p);
    need(shore_read(id,now,NUMBERS),"State");
    return p.tile>=0 || now[8]>0;
}
// The same without a thread, for the check.
static void settle(void) {
    need(shore_plan(id),"Plan");
    for (int i; (i=shore_ask(id))>=0; need(shore_plan(id),"Plan")) { char name[16]; snprintf(name,sizeof name,"%d",i); give(load(name,i)); }
}

static void look(void) { need(shore_look(id,route,yaw,pitch,options,pixels_off),"Camera"); }
static uint64_t open_level(int w,int h) {
    Pack map=load("map",-1), take=load("take",-1);
    uint64_t fresh=shore_open(map.data,map.size,take.data,take.size,(U)w,(U)h,0);
    free(map.data);
    free(take.data);
    if (!fresh) snprintf((char *)why,sizeof why,"There is no level in %s.",root);
    return fresh;
}

// --- Play --------------------------------------------------------------------

static void present(void) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    if (w<=0 || h<=0) return;
    if (w!=width || h!=height) {
        if (!shore_resize(id,(U)w,(U)h,why,sizeof why)) { SDL_SetWindowTitle(window,"Longshore  /  This window size does not work"); return; }
        width=w; height=h;
    }
    look();
    uint64_t t=clock_ns();
    need(shore_draw(id,why,sizeof why)>0,"Picture");
    double ms=(double)(clock_ns()-t)/1e6;
    SDL_GL_SwapWindow(window);
    need(shore_read(id,now,NUMBERS),"State");
    static const char *const views[]={"Follow","High","Ahead","Drone"};
    char title[400], state[64]="";
    if (now[4]>=0) snprintf(state,sizeof state,"  /  NOT AS RECORDED at tick %d",now[4]);
    else if (now[37]) snprintf(state,sizeof state,"  /  %d regions cannot be read, R tries again",now[37]);
    else if (now[3]) snprintf(state,sizeof state,"  /  Waiting for a region");
    snprintf(title,sizeof title,"Longshore  /  %s  %d / %d%s  /  %d regions, %.2f MB  /  %d draws, %dk triangles, %.1f ms%s%s%s%s   |   1-4 Camera   Space Play   Arrows Step   B Batches   C Culling   L Levels   S Slow disk",
             views[route],now[0],now[2],state,now[6],now[7]/1048576.0,now[11],now[12]/1000,ms,
             options&1?"":"  no batches",options&2?"":"  no culling",options&4?"":"  no levels",delay_ms?"  slow disk":"");
    SDL_SetWindowTitle(window,title);
}
static void seek(int tick) {
    if (tick>now[2]) tick=now[2];
    if (tick<0) tick=0;
    need(shore_seek(id,(U)tick),"Tick");
}
enum { KEY_B=5, KEY_L=15, KEY_R=21, KEY_S=22 };
static void play(void) {
    int playing=0,redraw=1,moved=0;
    double due=0;
    uint64_t last=SDL_GetTicks64();
    start_reader();
    need(shore_read(id,now,NUMBERS),"State");
    for (;;) {
        Event e;
        while (SDL_PollEvent(&e)) {
            if (e.type==QUIT) return;
            if (e.type==WINDOW) { if (e.window.event==FOCUS_LOST) playing=0; redraw=1; }
            if (e.type==MOUSEDOWN) moved=0;
            if (e.type==MOTION && e.motion.buttons&1) {
                moved+=abs(e.motion.dx)+abs(e.motion.dy);
                yaw+=e.motion.dx*.006;
                pitch+=e.motion.dy*.004;
                pitch=pitch>1.4?1.4:pitch<-1.2?-1.2:pitch;
                redraw=1;
            }
            if (e.type==MOUSEUP && moved<5) {
                int w,h;
                SDL_GetWindowSize(window,&w,&h);
                shore_pick(id,(double)e.mouse.x*width/w,(double)e.mouse.y*height/h);
                redraw=1;
            }
            if (e.type!=KEYDOWN) continue;
            int key=e.key.scan;
            redraw=1;
            if (key==ESC) return;
            if (key==LEFT || key==RIGHT) { playing=0; seek(now[1]+(key==RIGHT?1:-1)); need(shore_read(id,now,NUMBERS),"State"); continue; }
            if (e.key.repeat) continue;
            if (key==SPACE) { playing=!playing; due=0; if (playing && now[0]==now[2]) seek(0); }
            else if (key==HOME || key==END) { playing=0; seek(key==HOME?0:now[2]); }
            else if (key>=KEY_1 && key<=KEY_4) { route=(U)(key-KEY_1); yaw=pitch=0; }
            else if (key==KEY_B) options^=1;
            else if (key==C) options^=2;
            else if (key==KEY_L) options^=4;
            else if (key==KEY_R) need(shore_retry(id),"Again");
            else if (key==KEY_S) { pthread_mutex_lock(&lock); delay_ms=delay_ms?0:400; pthread_mutex_unlock(&lock); }
        }
        uint64_t t=SDL_GetTicks64();
        look();
        int busy=stream();
        if (playing && !now[3] && now[4]<0) {
            due+=(double)(t-last)*60/1000;
            if (due>12) due=12;
            int to=now[0]+(int)due;
            due-=(int)due;
            if (to>=now[2]) { to=now[2]; playing=0; }
            if (to>now[1]) need(shore_play(id,(U)to),"Play");
        }
        last=t;
        int before=now[0];
        // A seek can need some hundred ticks. They are quick, but not free.
        shore_run(id,300);
        need(shore_read(id,now,NUMBERS),"State");
        if (now[0]!=before || busy) redraw=1;
        if (redraw && !(SDL_GetWindowFlags(window)&MINIMIZED)) { present(); redraw=0; }
        else SDL_Delay(8);
    }
}

// --- Check -------------------------------------------------------------------

static uint8_t pixels[BYTES], first[BYTES];
static void picture(void) {
    look();
    need(shore_draw(id,why,sizeof why)>0,"Picture");
    glReadPixels(0,0,WIDE,HIGH,RGBA,UNSIGNED_BYTE,pixels);
    need(!glGetError(),"Pixels");
}
static void save(const char *dir,const char *name) {
    char path[1024];
    snprintf(path,sizeof path,"%s/%s",dir,name);
    FILE *f=fopen(path,"wbx");
    need(f && fwrite(pixels,1,BYTES,f)==BYTES && !fclose(f),path);
}
static void go(int tick) { need(shore_seek(id,(U)tick) && shore_run(id,400),"Tick"); settle(); need(shore_run(id,400),"Tick"); settle(); need(shore_read(id,now,NUMBERS) && now[0]==tick,"Tick"); }
static long resident_kb(void) {
    FILE *f=fopen("/proc/self/statm","r");
    long all=0,here=0;
    need(f && fscanf(f,"%ld %ld",&all,&here)==2 && !fclose(f),"Memory");
    return here*4;
}
// The same steps as check.mjs: pictures with and without each saving, then the
// cost of a cold start and of frames while the courier runs.
static void check(const char *dir) {
    fprintf(stderr,"Renderer %s\n",glGetString(RENDERER));
    need(shore_read(id,now,NUMBERS),"State");
    int end=now[2];
    for (route=0;route<4;route++) for (int k=0;k<16;k++) {
        int tick=(int)((long)end*(2*k+1)/32);
        options=7;
        look();
        go(tick);
        picture();
        memcpy(first,pixels,BYTES);
        need(shore_read(id,now,NUMBERS) && now[15]==0,"No holes");
        int drawn[6]={now[11],now[12]};
        if (k%4==1) { char name[40]; snprintf(name,sizeof name,"view-%u-%d.rgba",route,k); save(dir,name); }
        static const U others[]={6,5,3,0};
        printf("{\"route\":%u,\"tick\":%d,\"draws\":%d,\"triangles\":%d",route,tick,drawn[0],drawn[1]);
        static const char *const names[]={"batch","cull","levels","none"};
        for (int o=0;o<4;o++) {
            options=others[o];
            picture();
            need(shore_read(id,now,NUMBERS),"State");
            long sum=0,far=0,differ=0;
            for (int i=0;i<BYTES;i+=4) {
                int most=0;
                for (int c=0;c<3;c++) { int d=abs(pixels[i+c]-first[i+c]); sum+=d; if (d>most) most=d; }
                differ+=most>0;
                far+=most>24;
            }
            printf(",\"%s\":[%d,%d,%ld,%ld,%ld]",names[o],now[11],now[12],differ,far,sum);
        }
        printf("}\n");
    }
    route=0;
    need(shore_close(id),"Close");
    // A cold start: files, checks, upload and the first whole picture.
    for (int i=0;i<12;i++) {
        options=7;
        uint64_t t0=clock_ns();
        id=open_level(WIDE,HIGH);
        need(id && shore_install(id,WIDE,HIGH,why,sizeof why),"Level");
        look();
        uint64_t t1=clock_ns();
        settle();
        uint64_t t2=clock_ns();
        picture();
        uint64_t t3=clock_ns();
        need(shore_read(id,now,NUMBERS),"State");
        printf("{\"cold\":[%.3f,%.3f,%.3f],\"regions\":%d}\n",(double)(t1-t0)/1e6,(double)(t2-t1)/1e6,(double)(t3-t2)/1e6,now[6]);
        if (i<11) need(shore_close(id),"Close");
    }
    // Frames in a row, half a second apart in the game, for all ways to draw.
    for (route=0;route<2;route++) for (int i=-4;i<60;i++) {
        options=7;
        look();
        go(3000+30*(i<0?0:i));
        for (int o=0;o<5;o++) {
            static const U all[]={7,6,5,3,0};
            options=all[(o+i+60)%5];
            look();
            uint64_t a[3],b[3];
            need(shore_counters(a,3),"Counters");
            uint64_t t=clock_ns();
            need(shore_write(id),"List");
            uint64_t t0=clock_ns();
            need(shore_draw(id,why,sizeof why)>0,"Picture");
            uint64_t t1=clock_ns();
            need(shore_counters(b,3),"Counters");
            glReadPixels(0,0,WIDE,HIGH,RGBA,UNSIGNED_BYTE,pixels);
            uint64_t t2=clock_ns();
            need(shore_read(id,now,NUMBERS),"State");
            if (i>=0) printf("[%u,%u,%.4f,%.4f,%d,%d,%d,%llu,%llu,%.4f]\n",route,options,(double)(t1-t0)/1e6,(double)(t2-t0)/1e6,now[11],now[12],now[17],
                (unsigned long long)(b[0]-a[0]),(unsigned long long)(b[2]-a[2]),(double)(t0-t)/1e6);
        }
    }
    // Load one region while the game runs: what it adds to a frame.
    for (int i=0;i<40;i++) {
        go(600+i*400);
        need(shore_seek(id,(U)(600+i*400+400)),"Tick");
        uint64_t t0=clock_ns(), read_time=0;
        int n=0;
        need(shore_run(id,400) && shore_plan(id),"Plan");
        uint64_t t1=clock_ns();
        for (int k; (k=shore_ask(id))>=0;n++) {
            char name[16];
            snprintf(name,sizeof name,"%d",k);
            uint64_t t=clock_ns();
            Pack p=load(name,k);
            read_time+=clock_ns()-t;
            give(p);
        }
        uint64_t t2=clock_ns();
        if (n) printf("{\"load\":%.4f,\"read\":%.4f,\"count\":%d}\n",(double)(t2-t1-read_time)/1e6/n,(double)read_time/1e6/n,n);
        (void)t0;
    }
    route=0; options=7;
    look();
    go(3000);
    printf("{\"device\":%llu,\"packs\":%d,\"resident_kb\":%ld}\n",(unsigned long long)shore_device_bytes(id),now[7],resident_kb());
    // The device goes, and comes back with the same picture.
    picture();
    memcpy(first,pixels,BYTES);
    need(shore_lost(id),"Lost");
    SDL_GL_DeleteContext(context);
    context=SDL_GL_CreateContext(window);
    need(context && supported() && shore_install(id,WIDE,HIGH,why,sizeof why),"Device again");
    picture();
    need(!memcmp(first,pixels,BYTES),"The same picture again");
}

int main(int argc,char **argv) {
    int test=argc==4 && !strcmp(argv[1],"--check");
    if (argc!=2 && !test) { fprintf(stderr,"usage: %s LEVEL_DIRECTORY\n",argv[0]); return 2; }
    root=argv[test?3:1];
    need(!SDL_Init(SDL_VIDEO),"SDL2");
    need(!SDL_GL_SetAttribute(GL_PROFILE,CORE) && !SDL_GL_SetAttribute(GL_MAJOR,3) && !SDL_GL_SetAttribute(GL_MINOR,3) &&
         !SDL_GL_SetAttribute(GL_DEPTH_SIZE,24) && !SDL_GL_SetAttribute(GL_RED_SIZE,8) &&
         !SDL_GL_SetAttribute(GL_GREEN_SIZE,8) && !SDL_GL_SetAttribute(GL_BLUE_SIZE,8),"OpenGL options");
    width=test?WIDE:1120; height=test?HIGH:630;
    window=SDL_CreateWindow("Longshore",CENTERED,CENTERED,width,height,OPENGL|(test?8:RESIZABLE|HIGHDPI));
    need(window!=NULL,"Window");
    context=SDL_GL_CreateContext(window);
    need(context && supported(),"OpenGL 3.3");
    if (!test) SDL_GL_GetDrawableSize(window,&width,&height);
    id=open_level(width,height);
    need(id && shore_install(id,(U)width,(U)height,why,sizeof why),"Level");
    if (test) check(argv[2]);
    else { SDL_GL_SetSwapInterval(1); play(); stop_reader(); }
    need(shore_close(id) && !shore_close(id),"Close");
    SDL_GL_DeleteContext(context);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}
