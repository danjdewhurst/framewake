// The Linux window. It owns the device and the keys. The path is in Blood.
#include <string.h>
#include "../gantry/platform.h"
#include "../gantry/scene_gl.h"
#include "tow.h"
#include "tow_assets.h"

void SDL_SetWindowTitle(void *,const char *);
const uint8_t *SDL_GetKeyboardState(int *);
enum { WORDS = 32+10*(2*(12288+72*32)+9216), CATCH_UP = 12 };
static float frame[WORDS];
static void *window, *context;
static SceneGL view;
static uint64_t run;
static int take, tick, joints, correct = 1, who;
static double yaw = .32, near = .35;

static int draw(void) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    if (w<=0 || h<=0) return 0;
    int n=tow_frame(run,(double)w/h,yaw,near,(uint32_t)(who|(joints ? 8 : 0)),frame,WORDS);
    if (n<=0 || blood_last_trap_code()) return 0;
    glViewport(0,0,w,h);
    glClearColor(.775f,.837f,.86f,1);
    glClear(COLOR|DEPTH);
    return scene_draw(&view,frame,WORDS,n) && !glGetError();
}

static int present(const char *what) {
    int32_t s[80];
    if (!draw() || !tow_read(run,s,80)) return 0;
    char title[240];
    snprintf(title,sizeof title,"Towpath  /  %s  %d / %d   |   D Walk   Shift Run   H Take handle   E Greet   Arrows Step   P Play   Tab Take   C Correct: %s   F Follow   J Joints",what,tick,s[2],correct ? "on" : "off");
    SDL_SetWindowTitle(window,title);
    SDL_GL_SwapWindow(window);
    return 1;
}

static int seek(int to) {
    if (to<0 || !tow_seek(run,take,to)) return 0;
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
            if (key==D || key==H || key==KEY_E) {
                if (key==KEY_E) once|=8;
                mode=LIVE;
            } else if (key==P) {
                mode=mode==STILL ? ALONG : STILL;
                once=0;
                if (mode==ALONG && tick==tow_end(run,take)) seek(0);
            } else if (key==J) joints=!joints;
            else if (key==F) who=(who+1)%3;
            else if (key==C) { correct=!correct; if (!tow_correct(run,correct)) return 0; }
            else if (key==TAB && (take || tow_end(run,1))) {
                mode=STILL;
                once=0;
                take=!take;
                if (!seek(tick)) seek(tow_end(run,take));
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
                    uint32_t input=(keys[D] ? 1 : 0)|(keys[H] ? 4 : 0);
                    if (keys[LSHIFT] || keys[RSHIFT]) input|=2;
                    if (!tow_drive(run,input|once)) { mode=STILL; break; }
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
// bottom up. Every second view shows the joints, and the last one has no
// correction.
static int check(void) {
    static uint8_t pixels[640*360*4];
    const int ticks[]={0,200,380,700,1100,1101};
    fprintf(stderr,"Renderer %s\n",glGetString(RENDERER));
    for (size_t i=0;i<sizeof ticks/sizeof *ticks;i++) {
        joints=i%2;
        who=i%3;
        if (!tow_correct(run,i!=5) || !seek(ticks[i]) || !draw()) return 0;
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
    window=SDL_CreateWindow("Towpath",CENTERED,CENTERED,test ? 640 : 1120,test ? 360 : 640,OPENGL|RESIZABLE|HIGHDPI);
    if (!window || !(context=SDL_GL_CreateContext(window))) goto done;
    SDL_GL_SetSwapInterval(1);
    run=tow_open(source_bytes,sizeof source_bytes,target_bytes,sizeof target_bytes,map_bytes,sizeof map_bytes);
    if (run && supported() && scene_start(&view,tow_vert,tow_frag)) ok=test ? check() : play();
done:
    if (!ok) fprintf(stderr,"Towpath failed. SDL %s, Blood %d\n",SDL_GetError(),blood_last_trap_code());
    if (run) tow_drop(run);
    if (context) { scene_end(&view); SDL_GL_DeleteContext(context); }
    if (window) SDL_DestroyWindow(window);
    SDL_Quit();
    return !ok;
}
