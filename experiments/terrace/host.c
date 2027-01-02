// The Linux window. It owns the device, the keys and the mouse. The garden is in
// Blood.
#include <stdlib.h>
#include <string.h>
#include "../gantry/platform.h"
#include "../gantry/scene_gl.h"
#include "ter.h"
#include "ter_assets.h"

void SDL_SetWindowTitle(void *,const char *);
U SDL_GetModState(void);
enum { WORDS = 32+10*65535, CATCH_UP = 12, KEY_0 = 39, KEY_Z = 29, KEY_COMMA = 54, KEY_PERIOD = 55, CTRL = 0xc0, SHIFT = 3, NUMBERS = 48+12*5 };
static float frame[WORDS];
static void *window, *context;
static SceneGL view;
static uint64_t run;
static int take = 1, tick, tool, who = 1, mesh = 1, ways = 1, from = -1, to = -1;
static double yaw = .25, pitch = .82, near = .16;
static char said[400];
static const char *const names[] = { "Ash", "Birch", "Cedar", "Elm", "Fir" };
static const char *const tools[] = { "Send", "Raise", "Lower", "Level", "Slope", "Steps", "Planter", "Hedge", "Deck", "Clear" };

static int draw(void) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    if (w<=0 || h<=0) return 0;
    ter_mark(run,from,to);
    int n=ter_frame(run,(double)w/h,yaw,pitch,near,(uint32_t)(mesh|ways<<1),(uint32_t)who,frame,WORDS);
    if (n<=0 || blood_last_trap_code()) return 0;
    glViewport(0,0,w,h);
    glClearColor(.812f,.872f,.849f,1);
    glClear(COLOR|DEPTH);
    return scene_draw(&view,frame,WORDS,n) && !glGetError();
}

static int present(void) {
    int32_t s[NUMBERS];
    if (!draw() || !ter_read(run,s,NUMBERS)) return 0;
    char title[700], way[200]="";
    if (s[24]) snprintf(way,sizeof way,"%s: %.2f m in %.1f s, slope %d of %d %%, step %d of %d mm. S sends   |   ",
                        names[s[24]-1],s[26]/1000.0,s[25]/60.0,s[29],s[11],s[30],s[10]);
    snprintf(title,sizeof title,"Terrace  /  %s  %d / %d   |   %s%s%s%s (0 to 9)   %s (Q)   G Gate   Ctrl+Z Undo   |   P Play   Arrows Step   Tab Take   M Mesh   R Routes   Right drag Look",
             take ? "Your run" : "Recording",tick,s[2],said,*said ? "   |   " : "",way,tools[tool],names[who-1]);
    SDL_SetWindowTitle(window,title);
    SDL_GL_SwapWindow(window);
    return 1;
}

static void seek(int next, int at) {
    if (next<0 || !ter_seek(run,at,next)) return;
    take=at;
    tick=next;
}
// A call that can refuse says why.
static void answer(int n) {
    if (n<0) n=0;
    if (n>=(int)sizeof said) n=sizeof said-1;
    said[n]=0;
}
static void quiet(void) { ter_aim(run,0,0,0,0,(uint8_t *)said,0); said[0]=0; }

static int pick(int x, int y, int32_t *out) {
    int w,h;
    SDL_GetWindowSize(window,&w,&h);
    return w>0 && h>0 && ter_pick(run,(double)w/h,yaw,pitch,near,2.0*(x+.5)/w-1,1-2.0*(y+.5)/h,out,5);
}

static int play(void) {
    int playing=0,redraw=1,turned=0,down=0;
    uint64_t began=0,done=0;
    uint8_t *text=(uint8_t *)said;
    for (;;) {
        Event e;
        while (SDL_PollEvent(&e)) {
            int32_t at[5];
            if (e.type==QUIT) return 1;
            if (e.type==WINDOW) {
                if (e.window.event==FOCUS_LOST) { playing=0; from=to=-1; }
                redraw=1;
            }
            if (e.type==MOTION) {
                if (from>=0) { if (pick(e.motion.x,e.motion.y,at) && at[1]!=to) { to=at[1]; redraw=1; } }
                else if (e.motion.buttons&5 && down) {
                    turned+=abs(e.motion.dx)+abs(e.motion.dy);
                    if (turned>5) {
                        yaw+=e.motion.dx*.006;
                        pitch+=e.motion.dy*.005;
                        if (pitch<.25) pitch=.25;
                        if (pitch>1.45) pitch=1.45;
                        redraw=1;
                    }
                }
            }
            if (e.type==WHEEL) {
                near+=e.wheel.y*.08;
                if (near>1) near=1;
                if (near<0) near=0;
                redraw=1;
            }
            if (e.type==MOUSEDOWN) {
                playing=0;
                turned=0;
                down=1;
                if (e.mouse.button==1 && tool && pick(e.mouse.x,e.mouse.y,at)) from=to=at[1];
                redraw=1;
            }
            if (e.type==MOUSEUP) {
                down=0;
                if (from>=0) {
                    int a=from,b=to;
                    from=to=-1;
                    answer(ter_tool(run,(uint32_t)tool,(uint32_t)a,(uint32_t)b,text,sizeof said));
                } else if (e.mouse.button==1 && !tool && turned<=5 && pick(e.mouse.x,e.mouse.y,at)) {
                    if (at[0]) { who=at[0]; quiet(); }
                    else answer(ter_aim(run,(uint32_t)who,at[2],at[3],at[4],text,sizeof said));
                }
                redraw=1;
            }
            if (e.type!=KEYDOWN) continue;
            int key=e.key.scan;
            if (key==ESC) return 1;
            if (key==RIGHT || key==LEFT) { playing=0; seek(tick+(key==RIGHT ? 1 : -1),take); redraw=1; continue; }
            if (key==KEY_PERIOD || key==KEY_COMMA) { playing=0; seek(tick+(key==KEY_PERIOD ? 1 : -1),take); redraw=1; continue; }
            if (e.key.repeat) continue;
            if (key==P) {
                playing=!playing;
                if (playing && tick==1800) seek(0,take);
                began=SDL_GetTicks64();
                done=0;
            } else if (key==TAB) { playing=0; if (take) tool=0; seek(tick,!take); }
            else if (key==KEY_Z && SDL_GetModState()&CTRL) { playing=0; seek(tick,1); if (ter_undo(run,!(SDL_GetModState()&SHIFT))) said[0]=0; }
            else if (key==KEY_Q) { who=who%5+1; quiet(); }
            else if (key==M) mesh=!mesh;
            else if (key==R) ways=!ways;
            else if (key==G && take) { playing=0; answer(ter_tool(run,0,0,0,text,sizeof said)); }
            else if (key==S && take) { playing=0; answer(ter_send(run,text,sizeof said)); }
            else if (take && key>=KEY_1 && key<=KEY_0) { tool=key==KEY_0 ? 0 : key-KEY_1+1; quiet(); }
            redraw=1;
        }
        if (playing) {
            // A late frame owes its ticks to the next one.
            uint64_t due=(SDL_GetTicks64()-began)*60/1000-done;
            if (due>CATCH_UP) due=CATCH_UP;
            done+=due;
            if (due) {
                int next=tick+(int)due;
                if (next>=1800) { next=1800; playing=0; }
                seek(next,take);
                redraw=1;
            }
        }
        if (redraw && !(SDL_GetWindowFlags(window)&MINIMIZED)) {
            if (!present()) return 0;
            redraw=0;
        }
        SDL_Delay(4);
    }
}

// Pixels of a few ticks for a comparison with the page. They go from the bottom
// up. Every second view has no mesh, and the last ones come after an edit.
static int check(void) {
    static uint8_t pixels[640*360*4];
    const int ticks[]={0,360,700,1100,300,900};
    fprintf(stderr,"Renderer %s\n",glGetString(RENDERER));
    for (int i=0;i<6;i++) {
        mesh=i%2==0;
        if (i==4 && ter_tool(run,1,5*18+1,5*18+2,(uint8_t *)said,sizeof said)) return 0;
        seek(ticks[i],1);
        // The edit is at tick 0, so both hosts have to begin there.
        if (i==3) seek(0,1);
        if (!draw()) return 0;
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
    window=SDL_CreateWindow("Terrace",CENTERED,CENTERED,test ? 640 : 1120,test ? 360 : 640,OPENGL|RESIZABLE|HIGHDPI);
    if (!window || !(context=SDL_GL_CreateContext(window))) goto done;
    SDL_GL_SetSwapInterval(1);
    run=ter_open();
    if (run && supported() && scene_start(&view,ter_vert,ter_frag)) ok=test ? check() : play();
done:
    if (!ok) fprintf(stderr,"Terrace failed. SDL %s, Blood %d\n",SDL_GetError(),blood_last_trap_code());
    if (run) ter_drop(run);
    if (context) { scene_end(&view); SDL_GL_DeleteContext(context); }
    if (window) SDL_DestroyWindow(window);
    SDL_Quit();
    return !ok;
}
