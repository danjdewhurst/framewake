// The Linux window. It owns the device and the keys. The street is in Blood.
#include <string.h>
#include "../gantry/platform.h"
#include "../gantry/scene_gl.h"
#include "lamp.h"
#include "lamp_assets.h"

void SDL_SetWindowTitle(void *,const char *);
const uint8_t *SDL_GetKeyboardState(int *);
enum { WORDS = 32+10*23040, CATCH_UP = 12 };
static float frame[WORDS];
static void *window, *context;
static SceneGL view;
static uint64_t run;
static int take, tick, joints;
static double yaw, near = .5;

static int draw(void) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    if (w<=0 || h<=0) return 0;
    int n=lamp_frame(run,(double)w/h,yaw,near,joints,frame,WORDS);
    if (n<=0 || blood_last_trap_code()) return 0;
    glViewport(0,0,w,h);
    glClearColor(.1f,.14f,.21f,1);
    glClear(COLOR|DEPTH);
    return scene_draw(&view,frame,WORDS,n) && !glGetError();
}

static int present(const char *what) {
    int32_t s[64];
    if (!draw() || !lamp_read(run,s,64)) return 0;
    char title[200];
    snprintf(title,sizeof title,"Lamplighter  /  %s  %d / %d   |   A/D Walk   Shift Run   E Light   Space Hop   Arrows Step   P Play   Tab Take   J Joints",what,tick,s[2]);
    SDL_SetWindowTitle(window,title);
    SDL_GL_SwapWindow(window);
    return 1;
}

static int seek(int to) {
    if (to<0 || !lamp_seek(run,take,to)) return 0;
    tick=to;
    return 1;
}

static int play(void) {
    enum { STILL, ALONG, LIVE } mode=STILL;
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
                if (yaw>1.1) yaw=1.1;
                if (yaw<-1.1) yaw=-1.1;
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
            if (key==A || key==D || key==KEY_E || key==SPACE) {
                if (key==KEY_E) once|=8;
                if (key==SPACE) once|=16;
                mode=LIVE;
            } else if (key==P) {
                mode=mode==STILL ? ALONG : STILL;
                once=0;
                if (mode==ALONG && tick==lamp_end(run,take)) seek(0);
            } else if (key==J) joints=!joints;
            else if (key==TAB && (take || lamp_end(run,1))) {
                mode=STILL;
                once=0;
                take=!take;
                if (!seek(tick)) seek(lamp_end(run,take));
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
                    uint32_t input=(keys[A] ? 1 : 0)|(keys[D] ? 2 : 0);
                    if (input==3) input=0;
                    if (keys[LSHIFT] || keys[RSHIFT]) input|=4;
                    if (!lamp_drive(run,input|once)) { mode=STILL; break; }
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
// bottom up. Every second view shows the joints.
static int check(void) {
    static uint8_t pixels[640*360*4];
    const int ticks[]={0,128,452,668,760,940};
    fprintf(stderr,"Renderer %s\n",glGetString(RENDERER));
    for (size_t i=0;i<sizeof ticks/sizeof *ticks;i++) {
        joints=i%2;
        yaw=i==3 ? .5 : 0;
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
    window=SDL_CreateWindow("Lamplighter",CENTERED,CENTERED,test ? 640 : 1120,test ? 360 : 640,OPENGL|RESIZABLE|HIGHDPI);
    if (!window || !(context=SDL_GL_CreateContext(window))) goto done;
    SDL_GL_SetSwapInterval(1);
    run=lamp_open((const uint8_t *)walker_words,sizeof walker_words);
    if (run && supported() && scene_start(&view,lamp_vert,lamp_frag)) ok=test ? check() : play();
done:
    if (!ok) fprintf(stderr,"Lamplighter failed. SDL %s, Blood %d\n",SDL_GetError(),blood_last_trap_code());
    if (run) lamp_drop(run);
    if (context) { scene_end(&view); SDL_GL_DeleteContext(context); }
    if (window) SDL_DestroyWindow(window);
    SDL_Quit();
    return !ok;
}
