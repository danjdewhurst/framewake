// The Linux window. It owns the device, the keys, the mouse and the solver. The
// yard and the track are in Blood.
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "../gantry/platform.h"
#include "../gantry/scene_gl.h"
#include "hst.h"
#include "hst_assets.h"
#include "solver.h"

void SDL_SetWindowTitle(void *,const char *);
enum { WORDS = 32+10*65535, CATCH_UP = 6, KEY_T = 23, KEY_X = 27, KEY_COMMA = 54, KEY_PERIOD = 55, NUMBERS = 40+4*20, ROOM = 1<<20 };
static float frame[WORDS];
static uint32_t words[ROOM], given[ROOM];
static uint8_t bytes[ROOM];
static void *window, *context, *world;
static SceneGL view;
static uint64_t yard;
static int take, tick, solid = 1, workers, track;
static double yaw = -.32, pitch = .34, near = .1;

// --- The solver -----------------------------------------------------------------------
// What a measurement wants to know of each job.
typedef struct { double *took; int *awake, *asked, count, saved; } Watch;
static double now(void) { return (double)SDL_GetPerformanceCounter()*1000/(double)SDL_GetPerformanceFrequency(); }

static void work(Watch *w) {
    uint32_t job;
    while ((job=hst_job(yard))) {
        int well=0,n=0,size=0,count;
        switch (job) {
        case 1:
            sol_close(world);
            well=(world=sol_open(workers))!=0;
            break;
        case 3:
            size=hst_bytes(yard,bytes,ROOM);
            well=size>=0 && size<=ROOM && sol_load(world,bytes,size)>=0;
            size=0;
            break;
        case 5:
            size=sol_save(world,bytes,ROOM);
            well=size>=0 && size<=ROOM;
            if (!well) size=0;
            if (w && size>w->saved) w->saved=size;
            break;
        default:
            count=hst_words(yard,given,ROOM);
            if (count<0 || count>ROOM) break;
            if (w) sol_asked();
            double from=now();
            n=sol_tick(world,given,count,job==2,words,ROOM);
            if (w && job==4) { w->took[w->count]=now()-from; w->asked[w->count]=sol_asked(); w->awake[w->count++]=n>3 ? (int)words[3] : 0; }
            well=n>=0;
            if (!well) n=0;
        }
        hst_done(yard,job,well,words,(size_t)n,bytes,(size_t)size);
    }
}

// --- The window -----------------------------------------------------------------------
static int draw(void) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    if (w<=0 || h<=0) return 0;
    int n=hst_frame(yard,(double)w/h,yaw,pitch,near,solid,frame,WORDS);
    if (n<=0 || blood_last_trap_code()) return 0;
    glViewport(0,0,w,h);
    glClearColor(.855f,.883f,.894f,1);
    glClear(COLOR|DEPTH);
    return scene_draw(&view,frame,WORDS,n) && !glGetError();
}

static uint64_t start(const char *solver) {
    const uint8_t *name=(const uint8_t *)solver;
    return track ? hst_track(name,strlen(solver),(const uint8_t *)walker_words,sizeof walker_words) : hst_open(name,strlen(solver));
}

static void name(int body, char *out, size_t room) {
    if (!body) snprintf(out,room,"nothing");
    else if (track && body==5) snprintf(out,room,"the cart");
    else if (track && body>=30 && body<40) snprintf(out,room,"a board");
    else if (track && body>=60 && body<70) snprintf(out,room,"can %d",body-59);
    else if (body==3) snprintf(out,room,"the load");
    else if (body==4) snprintf(out,room,"the door");
    else if (body==20) snprintf(out,room,"the ground");
    else if (body<40) snprintf(out,room,"a wall");
    else if (body<60) snprintf(out,room,"crate %d",body-39);
    else if (body<70) snprintf(out,room,"barrel %d",body-59);
    else snprintf(out,room,body==70 ? "the ball" : body==72 ? "the wedge" : "a bolt");
}

static int present(void) {
    int32_t s[NUMBERS];
    if (!draw() || !hst_read(yard,s,NUMBERS)) return 0;
    take=s[0];
    tick=s[1];
    char title[700],on[60],sees[40],solver[60],check[100]="";
    name(s[8],on,sizeof on);
    name(s[14],sees,sizeof sees);
    if (s[27]) snprintf(solver,sizeof solver,"%d awake",s[16]);
    else snprintf(solver,sizeof solver,"no solver at this tick");
    // What the last check of this run compared, and no more than that.
    if (s[21]>=0) snprintf(check,sizeof check,", THE CHECK IS NOT THE SAME FROM TICK %d",s[21]);
    else if (s[29]) snprintf(check,sizeof check,", THE SOLVER FAILED IN THE CHECK");
    else if (s[28] && s[20]+s[19]==s[28]) snprintf(check,sizeof check,", checked from %d to %d%s",s[20],s[28],s[2]>s[28] ? ", no solver made the rest" : "");
    if (track) {
        char course[40], wheels[32] = "";
        if (s[27]) snprintf(wheels,sizeof wheels,", %d wheels down",s[37]);
        if (s[35]) snprintf(on,sizeof on,s[35]==1 ? "has been down for %d ticks" : "gets up",s[36]);
        else { char what[40]; name(s[8],what,sizeof what); snprintf(on,sizeof on,"stands on %s",what); }
        if (s[31]==6) snprintf(course,sizeof course,"parked");
        else snprintf(course,sizeof course,s[31]==5 ? "now park" : "%d of 5 gates",s[31]);
        snprintf(title,sizeof title,"Hoist  /  Track  /  %s  %d / %d   |   The person %s   |   Cart %.1f m/s%s, %s   |   %s%s   |   W A S D Drive   X Brake   Arrows Walk   Space Jump   F Shove   T Trip   |   P Play   , . Step   Tab Take   V Solver   B Solid   C Check   Drag Look",
                 take ? "Your run" : "Recording",tick,s[2],on,s[34]/1000.,wheels,course,solver,check);
    } else snprintf(title,sizeof title,"Hoist  /  %s  %d / %d   |   on %s, looks at %s   |   %d solid, %s%s   |   Arrows Walk   Space Jump   Q E Crane   F Shove   R Bolt   X Drop   |   P Play   , . Step   Tab Take   V Solver   B Solid   C Check   Drag Look",
             take ? "Your run" : "Recording",tick,s[2],on,sees,s[15],solver,check);
    SDL_SetWindowTitle(window,title);
    SDL_GL_SwapWindow(window);
    return 1;
}

static int end(void) { int32_t s[NUMBERS]; return hst_read(yard,s,NUMBERS) ? s[2] : 0; }
static void seek(int next) { if (next>=0 && next<=end() && hst_seek(yard,(uint32_t)take,(uint32_t)next)) tick=next; }

// The bit of each key, and where "up" leads from this side.
static uint32_t bit(int key) {
    static const uint32_t around[]={8,2,4,1};
    int quarter=((int)lround(yaw/1.5707963)%4+4)%4,same=cos(yaw)>=0;
    if (track) switch (key) {
    case W: return 1024;
    case S: return 2048;
    case KEY_X: return 4096;
    case A: return 8192;
    case D: return 16384;
    case KEY_T: return 32768;
    case KEY_Q: case KEY_E: case R: return 0;
    }
    switch (key) {
    case UP: case W: return around[quarter];
    case LEFT: case A: return around[(quarter+1)%4];
    case DOWN: case S: return around[(quarter+2)%4];
    case RIGHT: case D: return around[(quarter+3)%4];
    case KEY_Q: return same ? 64 : 32;
    case KEY_E: return same ? 32 : 64;
    case SPACE: return 16;
    case F: return 128;
    case R: return 256;
    case KEY_X: return 512;
    }
    return 0;
}

static int play(void) {
    enum { STILL, PLAY, LIVE } mode=STILL;
    int redraw=1,down=0;
    uint8_t held[256]={0},tapped[256]={0};
    uint64_t began=0,done=0;
    for (;;) {
        Event e;
        while (SDL_PollEvent(&e)) {
            if (e.type==QUIT) return 1;
            if (e.type==WINDOW) {
                if (e.window.event==FOCUS_LOST) { mode=STILL; down=0; memset(held,0,sizeof held); }
                redraw=1;
            }
            if (e.type==MOUSEDOWN) down=1;
            if (e.type==MOUSEUP) down=0;
            if (e.type==MOTION && down) {
                yaw+=e.motion.dx*.006;
                pitch=fmin(1.45,fmax(.12,pitch+e.motion.dy*.005));
                redraw=1;
            }
            if (e.type==WHEEL) { near=fmin(1,fmax(0,near+e.wheel.y*.08)); redraw=1; }
            if (e.type==KEYUP && e.key.scan>=0 && e.key.scan<256) held[e.key.scan]=0;
            if (e.type!=KEYDOWN) continue;
            int key=e.key.scan;
            if (key==ESC) return 1;
            if (key==KEY_PERIOD || key==KEY_COMMA) { mode=STILL; seek(tick+(key==KEY_PERIOD ? 1 : -1)); redraw=1; continue; }
            if (e.key.repeat) continue;
            if (key<256 && bit(key)) {
                held[key]=tapped[key]=1;
                if (mode!=LIVE) { mode=LIVE; began=SDL_GetTicks64(); done=0; }
                continue;
            }
            if (key==P) {
                mode=mode!=STILL ? STILL : tick<end() ? PLAY : take ? LIVE : PLAY;
                if (mode==PLAY && tick==end()) seek(0);
                began=SDL_GetTicks64();
                done=0;
            } else if (key==TAB) {
                int at=tick;
                mode=STILL;
                take=!take;
                hst_seek(yard,(uint32_t)take,0);
                seek(at<end() ? at : end());
            } else if (key==25) { int32_t s[NUMBERS]; if (hst_read(yard,s,NUMBERS)) hst_live(yard,!s[4]); }
            else if (key==5) solid=!solid;
            else if (key==C) { mode=STILL; if (hst_again(yard,1)) work(0); }
            redraw=1;
        }
        if (mode!=STILL) {
            // A late frame owes its ticks to the next one.
            uint64_t due=(SDL_GetTicks64()-began)*60/1000-done;
            if (due>CATCH_UP) due=CATCH_UP;
            done+=due;
            if (due) redraw=1;
            if (due && mode==PLAY) {
                int next=tick+(int)due;
                if (next>=end()) { next=end(); mode=STILL; }
                seek(next);
            } else for (;due && mode==LIVE;due--) {
                uint32_t keys=0;
                for (int k=0;k<256;k++) if (held[k] || tapped[k]) { keys|=bit(k); tapped[k]=0; }
                if (!hst_press(yard,keys)) mode=STILL;
                work(0);
            }
        }
        if (redraw && !(SDL_GetWindowFlags(window)&MINIMIZED)) {
            if (!present()) return 0;
            redraw=0;
        }
        SDL_Delay(4);
    }
}

// --- Tests ----------------------------------------------------------------------------
// Pixels of a few ticks for a comparison with the page. They go from the bottom up.
// Every second view has no frames around what is solid.
static int check(void) {
    static uint8_t pixels[640*360*4];
    const int yards[]={0,200,420,656,960},tracks[]={110,170,230,720,1020},*ticks=track ? tracks : yards;
    fprintf(stderr,"Renderer %s\n",glGetString(RENDERER));
    for (int i=0;i<5;i++) {
        solid=i%2==0;
        seek(ticks[i]);
        if (!draw()) return 0;
        glReadPixels(0,0,640,360,RGBA,UNSIGNED_BYTE,pixels);
        if (glGetError() || fwrite(pixels,1,sizeof pixels,stdout)!=sizeof pixels) return 0;
    }
    return !fflush(stdout);
}

static int order(const void *a, const void *b) { double x=*(const double *)a,y=*(const double *)b; return (x>y)-(x<y); }
static void figures(const char *title, double *v, int n) {
    qsort(v,(size_t)n,sizeof *v,order);
    printf("\"%s\":{\"ticks\":%d,\"median\":%.5f,\"p99\":%.5f,\"most\":%.5f},",title,n,v[n/2],v[n*99/100],v[n-1]);
}
// What a tick costs with this solver and without it, in milliseconds.
static int cost(void) {
    enum { ROUNDS = 6, TICKS = 960 };
    static double took[ROUNDS*TICKS],busy[ROUNDS*TICKS],asked[ROUNDS*TICKS];
    static int awake[ROUNDS*TICKS],memory[ROUNDS*TICKS];
    static uint8_t file[ROOM],why[200];
    const char *title=sol_name();
    Watch w={took,awake,memory,0,0};
    enum { ALONE = 12 };
    double session[ROUNDS],alone[ALONE];
    int size=0,most=0,many=0;
    for (int i=0;i<ROUNDS;i++) {
        if (i==1) w.count=0;
        yard=hst_open((const uint8_t *)title,strlen(title));
        double from=now();
        work(&w);
        session[i]=(now()-from)/TICKS;
        size=hst_write(yard,file,ROOM);
        hst_drop(yard);
    }
    if (size<=0 || size>ROOM || w.count!=(ROUNDS-1)*TICKS) return 0;
    for (int i=0;i<ALONE;i++) {
        yard=hst_open((const uint8_t *)"",0);
        double from=now();
        if (hst_load(yard,file,(size_t)size,why,sizeof why)) return 0;
        alone[i]=(now()-from)/TICKS;
        hst_drop(yard);
    }
    yard=0;
    // Both without the first round, and the median of the rest.
    qsort(session+1,ROUNDS-1,sizeof *session,order);
    qsort(alone+1,ALONE-1,sizeof *alone,order);
    for (int i=0;i<w.count;i++) {
        if (awake[i]>most) most=awake[i];
        if (awake[i]>=15) busy[many++]=took[i];
        asked[i]=memory[i];
    }
    printf("{\"workers\":%d,",workers);
    figures("solver",took,w.count);
    figures("busy",busy,many);
    figures("asked",asked,w.count);
    printf("\"awake\":%d,\"session\":%.5f,\"alone\":%.5f,\"state\":%d,\"file\":%d}\n",most,session[1+(ROUNDS-1)/2],alone[1+(ALONE-1)/2],w.saved,size);
    return 1;
}

// What the track costs, in milliseconds: nothing that happens, a cart that drives in a
// circle, a person who falls and gets up, and both. `tick` has the whole game in it.
static int fixtures(void) {
    enum { ROUNDS = 6, TICKS = 240 };
    static const struct { const char *title; uint32_t first,keys; } all[]={{"still",0,0},{"cart",0,1024|16384},{"person",32768,0},{"both",32768,1024|16384}};
    static double took[ROUNDS*TICKS];
    static int awake[ROUNDS*TICKS],memory[ROUNDS*TICKS];
    const char *title=sol_name();
    printf("{\"workers\":%d,",workers);
    for (int f=0;f<4;f++) {
        Watch w={took,awake,memory,0,0};
        double mean[ROUNDS];
        for (int i=0;i<ROUNDS;i++) {
            yard=start(title);
            work(0);
            if (i==1) w.count=0;
            if (!yard || !hst_seek(yard,0,0)) return 0;
            double from=now();
            for (int t=0;t<TICKS;t++) {
                if (!hst_press(yard,all[f].keys|(t ? 0 : all[f].first))) return 0;
                work(&w);
            }
            mean[i]=(now()-from)/TICKS;
            hst_drop(yard);
            yard=0;
        }
        qsort(mean+1,ROUNDS-1,sizeof *mean,order);
        printf("\"%s tick\":%.5f,",all[f].title,mean[1+(ROUNDS-1)/2]);
        figures(all[f].title,took,w.count);
    }
    printf("\"ticks\":%d}\n",TICKS);
    return 1;
}

int main(int argc, char **argv) {
    if (argc>1 && !strcmp(argv[1],"--track")) { track=1; argv[1]=argv[0]; argv++; argc--; yaw=0; pitch=.66; near=.3; }
    int test=argc==2 && !strcmp(argv[1],"--check"),measure=argc==3 && !strcmp(argv[1],"--cost"),ok=0;
    if (argc!=1 && !test && !measure) { fprintf(stderr,"usage: %s [--track]\n",argv[0]); return 2; }
    if (measure) { workers=atoi(argv[2]); return !(track ? fixtures() : cost()); }
    if (SDL_Init(SDL_VIDEO)) goto done;
    SDL_GL_SetAttribute(GL_MAJOR,3);
    SDL_GL_SetAttribute(GL_MINOR,3);
    SDL_GL_SetAttribute(GL_PROFILE,CORE);
    SDL_GL_SetAttribute(GL_DEPTH_SIZE,24);
    window=SDL_CreateWindow("Hoist",CENTERED,CENTERED,test ? 640 : 1120,test ? 360 : 640,OPENGL|RESIZABLE|HIGHDPI);
    if (!window || !(context=SDL_GL_CreateContext(window))) goto done;
    SDL_GL_SetSwapInterval(1);
    yard=start(sol_name());
    if (yard) work(0);
    if (yard && supported() && scene_start(&view,hst_vert,hst_frag)) ok=test ? check() : play();
done:
    if (!ok) fprintf(stderr,"Hoist failed. SDL %s, Blood %d\n",SDL_GetError(),blood_last_trap_code());
    if (yard) hst_drop(yard);
    sol_close(world);
    if (context) { scene_end(&view); SDL_GL_DeleteContext(context); }
    if (window) SDL_DestroyWindow(window);
    SDL_Quit();
    return !ok;
}
