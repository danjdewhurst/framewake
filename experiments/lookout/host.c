// The device owns the context and triangle stream. Recreate both without
// dropping the Blood replay or its camera selection.
#include <string.h>
#include "../gantry/platform.h"
#include "../gantry/scene_gl.h"
#include "look.h"
#include "look_assets.h"

void SDL_SetWindowTitle(void *,const char *);
uint8_t glIsProgram(U);
uint8_t glIsVertexArray(U);
uint8_t glIsBuffer(U);
enum { WORDS = 32+10*8192 };
static float frame[WORDS];
static void *window, *context;
static SceneGL view;
static uint64_t viewer;
static int game, tick, parallel;
static double yaw = .96;

static void dispose(void) {
    if (context) {
        scene_end(&view);
        SDL_GL_DeleteContext(context);
        context=NULL;
    }
}

static int device(void) {
    dispose();
    context=SDL_GL_CreateContext(window);
    if (!context || !supported() || !scene_start(&view,look_vert,look_frag)) return 0;
    SDL_GL_SetSwapInterval(1);
    glClearColor(.064f,.102f,.15f,1);
    return !glGetError();
}

static int load(int choice) {
    uint64_t next=look_open(choice);
    if (!next) return 0;
    if (viewer) look_drop(viewer);
    viewer=next;
    game=choice;
    tick=0;
    return 1;
}

static int draw(void) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    if (w<=0 || h<=0) return -1;
    int n=look_frame(viewer,(double)w/h,parallel,yaw,frame,WORDS);
    if (n<0 || blood_last_trap_code()) return -1;
    glViewport(0,0,w,h);
    glClear(COLOR|DEPTH);
    if (n && !scene_draw(&view,frame,WORDS,n)) return -1;
    return glGetError() ? -1 : n;
}

static int present(int at) {
    if (!look_seek(viewer,at) || draw()<0) return 0;
    tick=at;
    const char *names[]={"Empty","Gantry","Blood Rush"};
    char title[152];
    snprintf(title,sizeof title,"Lookout  /  %s   %d / %d   |   1-3 Scene    Space Play    Arrows Step    P Projection    A/D Orbit",
             names[game],at,look_end(game));
    SDL_SetWindowTitle(window,title);
    SDL_GL_SwapWindow(window);
    return 1;
}

static int play(int test) {
    if (test) { parallel=0; yaw=.96; }
    if (!load(1) || !present(0)) return 0;
    int playing=0, redraw=0, start=0;
    uint64_t began=0;
    const int keys[]={KEY_3,KEY_2,SPACE,SPACE,RIGHT,RIGHT,LEFT,P,A,D,KEY_1,RIGHT,ESC};
    size_t step_index=0;
    for (;;) {
        if (test) {
            if (step_index>=sizeof keys/sizeof keys[0]) return 0;
            Event event={.key={.type=KEYDOWN,.scan=keys[step_index++]}};
            if (SDL_PushEvent(&event)!=1) return 0;
        }
        Event e;
        int at=tick;
        while (SDL_PollEvent(&e)) {
            if (e.type==QUIT) return 1;
            if (e.type==WINDOW) {
                if (e.window.event==FOCUS_LOST) playing=0;
                redraw=1;
            }
            if (e.type==MOUSEDOWN) {
                int w,h,x,y;
                SDL_GL_GetDrawableSize(window,&w,&h);
                SDL_GetWindowSize(window,&x,&y);
                if (w>0 && h>0 && x>0 && y>0) {
                    look_pick(viewer,(double)w/h,parallel,yaw,2.0*(e.mouse.x+.5)/x-1,1-2.0*(e.mouse.y+.5)/y);
                    redraw=1;
                }
            }
            if (e.type!=KEYDOWN) continue;
            int key=e.key.scan;
            if (key==ESC) return !test || (game==1 && tick==1 && parallel);
            if (e.key.repeat && key!=LEFT && key!=RIGHT && key!=A && key!=D) continue;
            if (key>=KEY_1 && key<=KEY_3) {
                playing=0;
                if (!load((key-KEY_1+1)%3)) return 0;
                at=0;
            } else if (key==LEFT || key==RIGHT) {
                playing=0;
                if (key==LEFT && at>0) at--;
                if (key==RIGHT && at<look_end(game)) at++;
            } else if (key==P) parallel=!parallel;
            else if (key==A || key==D) yaw+=key==A ? -.12 : .12;
            else if (key==SPACE && game) {
                playing=!playing;
                if (playing && at==look_end(game)) at=0;
                start=at;
                began=SDL_GetTicks64();
            }
            redraw=1;
        }
        if (playing) {
            uint64_t step=(SDL_GetTicks64()-began)*60/1000;
            if (step>=(uint64_t)(look_end(game)-start)) { at=look_end(game); playing=0; }
            else at=start+(int)step;
        }
        if (!(SDL_GetWindowFlags(window)&MINIMIZED) && (at!=tick || redraw)) {
            if (!present(at)) return 0;
            redraw=0;
        }
        SDL_Delay(5);
    }
}

// Emit raw bottom-up RGBA for the independent browser comparison. Keep
// drawing and readback separate from simulation and observation checks.
static int check(void) {
    static uint8_t pixels[480*270*4], original[sizeof pixels];
    fprintf(stderr,"Renderer %s\n",glGetString(RENDERER));
    for (int i=0;i<=2;i++) {
        if (!load(i) || !look_seek(viewer,look_end(i)/2)) return 0;
        for (int mode=0;mode<2;mode++) {
            parallel=mode;
            int w=mode ? 270 : 480,h=mode ? 480 : 270;
            SDL_SetWindowSize(window,w,h);
            int width,height;
            SDL_GL_GetDrawableSize(window,&width,&height);
            if (w!=width || h!=height) return 0;
            int n=draw();
            if (n<0 || (n==0)!=(i==0)) return 0;
            glReadPixels(0,0,w,h,RGBA,UNSIGNED_BYTE,original);
            SceneGL previous=view;
            scene_end(&view);
            if (glIsProgram(previous.program) || glIsVertexArray(previous.vao) ||
                glIsBuffer(previous.buffer) || glGetError() || !device() || draw()!=n) return 0;
            glReadPixels(0,0,w,h,RGBA,UNSIGNED_BYTE,pixels);
            if (glGetError() || memcmp(original,pixels,sizeof pixels) ||
                fwrite(pixels,1,sizeof pixels,stdout)!=sizeof pixels) return 0;
            fprintf(stderr,"Scene %d   %d x %d   %d vertices\n",i,w,h,n);
        }
    }
    return !fflush(stdout) && play(1);
}

int main(int argc, char **argv) {
    int test=argc==2 && !strcmp(argv[1],"--check"),ok=0;
    if (argc!=1 && !test) return 2;
    if (SDL_Init(SDL_VIDEO)) goto done;
    SDL_GL_SetAttribute(GL_MAJOR,3);
    SDL_GL_SetAttribute(GL_MINOR,3);
    SDL_GL_SetAttribute(GL_PROFILE,CORE);
    SDL_GL_SetAttribute(GL_DEPTH_SIZE,24);
    window=SDL_CreateWindow("Lookout",CENTERED,CENTERED,960,540,OPENGL|RESIZABLE|HIGHDPI);
    if (window && device()) ok=test ? check() : play(0);
done:
    if (!ok) fprintf(stderr,"Lookout failed. SDL %s, Blood %d\n",SDL_GetError(),blood_last_trap_code());
    if (viewer) look_drop(viewer);
    dispose();
    if (window) SDL_DestroyWindow(window);
    SDL_Quit();
    return !ok;
}
