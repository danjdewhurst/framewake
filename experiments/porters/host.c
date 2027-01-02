// The Linux window. It owns the device and the keys. The quay is in Blood.
#include <string.h>
#include "../gantry/platform.h"
#include "../gantry/scene_gl.h"
#include "por.h"
#include "por_assets.h"

void SDL_SetWindowTitle(void *,const char *);
const uint8_t *SDL_GetKeyboardState(int *);
enum { WORDS = 32+10*(2*12288+18432), CATCH_UP = 12, KEY_B = 5, ACT = 8 };
static float frame[WORDS];
static void *window, *context;
static SceneGL view;
static uint64_t run;
static int take, tick, lines, who, me;
static double yaw = .32, near = .35;

static int draw(void) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    if (w<=0 || h<=0) return 0;
    int n=por_frame(run,(double)w/h,yaw,near,(uint32_t)(who|(lines ? 8 : 0)),frame,WORDS);
    if (n<=0 || blood_last_trap_code()) return 0;
    glViewport(0,0,w,h);
    glClearColor(.775f,.837f,.86f,1);
    glClear(COLOR|DEPTH);
    return scene_draw(&view,frame,WORDS,n) && !glGetError();
}

static int present(const char *what) {
    int32_t s[112];
    if (!draw() || !por_read(run,s,112)) return 0;
    char title[300];
    snprintf(title,sizeof title,"Porters  /  %s  %d / %d   |   You are the %s (Q)   A D Walk   Shift Run   E Peg   B Belt   G Pass   L Load   H Hook   |   Arrows Step   P Play   Tab Take   F5 Save   F9 Load   F Follow   J Axes",what,tick,s[2],me ? "ferryman" : "lamplighter");
    SDL_SetWindowTitle(window,title);
    SDL_GL_SwapWindow(window);
    return 1;
}

static int seek(int to) {
    if (to<0 || !por_seek(run,take,to)) return 0;
    tick=to;
    return 1;
}

static int act_of(int key) {
    switch (key) {
    case KEY_E: return 1;
    case KEY_B: return 2;
    case G: return 3;
    case L: return 4;
    case H: return 5;
    default: return 0;
    }
}

static int play(void) {
    enum { STILL, ALONG, LIVE } mode=STILL;
    static uint8_t saved[65536];
    int kept=0;
    uint64_t began=0,done=0;
    uint32_t once=0;
    int redraw=1;
    for (;;) {
        Event e;
        while (SDL_PollEvent(&e)) {
            if (e.type==QUIT) return 1;
            if (e.type==WINDOW) {
                // A window that nobody looks at has no keys and no time.
                if (e.window.event==FOCUS_LOST) { mode=STILL; once=0; }
                redraw=1;
            }
            if (e.type==MOTION && e.motion.buttons&1) {
                yaw+=e.motion.dx*.006;
                redraw=1;
            }
            if (e.type==WHEEL) {
                near+=e.wheel.y*.08;
                if (near>1) near=1;
                if (near<0) near=0;
                redraw=1;
            }
            if (e.type!=KEYDOWN) continue;
            int key=e.key.scan,was=mode;
            if (key==ESC) return 1;
            if (key==RIGHT || key==LEFT) { mode=STILL; once=0; seek(tick+(key==RIGHT ? 1 : -1)); redraw=1; continue; }
            if (e.key.repeat) continue;
            int act=act_of(key);
            if (key==A || key==D) mode=LIVE;
            else if (act) {
                // One act at a time. A porter that is busy does not hear it.
                if (!once && por_can(run,(uint32_t)me)>>act&1) { once=(uint32_t)(ACT*act); mode=LIVE; }
            } else if (key==P) {
                mode=mode==STILL ? ALONG : STILL;
                once=0;
                if (mode==ALONG && tick==por_end(run,take)) seek(0);
            } else if (key==KEY_Q) { me=!me; once=0; }
            else if (key==J) lines=!lines;
            else if (key==F) who=(who+1)%3;
            else if (key==F5) { int n=por_save(run,saved,sizeof saved); if (n>0) kept=n; }
            else if (key==F9 && kept) {
                mode=STILL;
                once=0;
                if (por_load(run,saved,(uint64_t)kept)) { take=1; tick=0; }
            } else if (key==TAB && (take || por_end(run,1)>=0)) {
                mode=STILL;
                once=0;
                take=!take;
                if (!seek(tick)) seek(por_end(run,take));
            }
            if (mode!=STILL && was!=(int)mode) { began=SDL_GetTicks64(); done=0; }
            redraw=1;
        }
        if (mode!=STILL) {
            // A late frame owes its ticks to the next one.
            uint64_t due=(SDL_GetTicks64()-began)*60/1000-done;
            if (due>CATCH_UP) due=CATCH_UP;
            done+=due;
            for (uint64_t i=0;i<due && mode!=STILL;i++) {
                if (mode==LIVE) {
                    const uint8_t *keys=SDL_GetKeyboardState(NULL);
                    // Both ways at once is no way.
                    uint32_t input=keys[A]==keys[D] ? 0 : keys[A] ? 1 : 2;
                    if (keys[LSHIFT] || keys[RSHIFT]) input|=4;
                    if (me) input|=64;
                    if (!por_drive(run,input|once)) { mode=STILL; break; }
                    once=0;
                    take=1;
                    tick++;
                } else if (!seek(tick+1)) mode=STILL;
                redraw=1;
            }
        }
        if (redraw && !(SDL_GetWindowFlags(window)&MINIMIZED)) {
            if (!present(mode==LIVE ? "You play" : take ? "Your run" : "Recording")) return 0;
            redraw=0;
        }
        SDL_Delay(4);
    }
}

// Pixels of a few ticks for a comparison with the page. They go from the
// bottom up. Every second view shows the axes of the sockets.
static int check(void) {
    static uint8_t pixels[640*360*4];
    const int ticks[]={0,115,240,300,470,560};
    fprintf(stderr,"Renderer %s\n",glGetString(RENDERER));
    for (size_t i=0;i<sizeof ticks/sizeof *ticks;i++) {
        lines=i%2;
        who=i%3;
        if (!seek(ticks[i]) || !draw()) return 0;
        glReadPixels(0,0,640,360,RGBA,UNSIGNED_BYTE,pixels);
        if (glGetError() || fwrite(pixels,1,sizeof pixels,stdout)!=sizeof pixels) return 0;
    }
    return !fflush(stdout);
}

int main(int argc, char **argv) {
    int test=argc==2 && !strcmp(argv[1],"--check"),ok=0;
    if (argc!=1 && !test) { fprintf(stderr,"usage: %s\n",argv[0]); return 2; }
    if (SDL_Init(SDL_VIDEO)) goto done;
    SDL_GL_SetAttribute(GL_MAJOR,3);
    SDL_GL_SetAttribute(GL_MINOR,3);
    SDL_GL_SetAttribute(GL_PROFILE,CORE);
    SDL_GL_SetAttribute(GL_DEPTH_SIZE,24);
    window=SDL_CreateWindow("Porters",CENTERED,CENTERED,test ? 640 : 1120,test ? 360 : 640,OPENGL|RESIZABLE|HIGHDPI);
    if (!window || !(context=SDL_GL_CreateContext(window))) goto done;
    SDL_GL_SetSwapInterval(1);
    run=por_open(first_bytes,sizeof first_bytes,second_bytes,sizeof second_bytes,
                 sockets1_bytes,sizeof sockets1_bytes,sockets2_bytes,sizeof sockets2_bytes,items_bytes,sizeof items_bytes);
    if (run && supported() && scene_start(&view,por_vert,por_frag)) ok=test ? check() : play();
done:
    if (!ok) fprintf(stderr,"Porters failed. SDL %s, Blood %d\n",SDL_GetError(),blood_last_trap_code());
    if (run) por_drop(run);
    if (context) { scene_end(&view); SDL_GL_DeleteContext(context); }
    if (window) SDL_DestroyWindow(window);
    SDL_Quit();
    return !ok;
}
