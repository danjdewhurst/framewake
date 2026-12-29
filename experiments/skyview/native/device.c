// Linux x86-64 SDL2 / OpenGL 3.3 device for the Blood host.
#include "platform.h"
#include "scene_gl.h"
#include "hud_gl.h"
#include "sky_assets.h"

// Additional SDL2 runtime ABI fields omitted by Gantry.
enum { HIDDEN=8, WINDOW_MINIMIZED=7, WINDOW_MAXIMIZED=8, WINDOW_RESTORED=9,
       CLOSE_REQUEST=14, TEXTEDITING_EXT=0x305,
       DROPFILE=0x1000, DROPTEXT=0x1001 };
void SDL_free(void *);
typedef struct { U type, time, id; char *text; int start, length; } EditingExt;
typedef struct { U type, time, id; uint8_t state, repeat, pad[2]; int scan, sym; uint16_t mod; } Key;
_Static_assert(offsetof(EditingExt,text)==16 && offsetof(Key,mod)==24, "unexpected SDL2 ABI");

static void *window, *context;
static SceneGL scene;
static int initialized;
static int points_w, points_h, pixels_w, pixels_h;

void skydev_close(void) {
    if (!initialized) return;
    if (context) {
        scene_end(&scene);
        if (hud_vbo) glDeleteBuffers(1,&hud_vbo);
        if (hud_vao) glDeleteVertexArrays(1,&hud_vao);
        if (overlay) glDeleteProgram(overlay);
        hud_vbo=hud_vao=overlay=0;
        used=0;
        SDL_GL_DeleteContext(context);
        context=NULL;
    }
    if (window) SDL_DestroyWindow(window);
    window=NULL;
    SDL_Quit();
    initialized=0;
}

int skydev_open(int hidden) {
    if (initialized) return 0;
    initialized=1;
    if (SDL_Init(SDL_VIDEO) || SDL_GL_SetAttribute(GL_PROFILE,CORE) ||
        SDL_GL_SetAttribute(GL_MAJOR,3) || SDL_GL_SetAttribute(GL_MINOR,3) ||
        SDL_GL_SetAttribute(GL_RED_SIZE,8) || SDL_GL_SetAttribute(GL_GREEN_SIZE,8) ||
        SDL_GL_SetAttribute(GL_BLUE_SIZE,8) || SDL_GL_SetAttribute(GL_DEPTH_SIZE,24)) goto fail;
    window=SDL_CreateWindow("Framewake / Skyhook",CENTERED,CENTERED,1280,800,
                            OPENGL|RESIZABLE|HIGHDPI|(hidden?HIDDEN:0));
    if (!window) goto fail;
    SDL_SetWindowMinimumSize(window,800,520);
    context=SDL_GL_CreateContext(window);
    if (!context || !supported() || !scene_start(&scene,sky_vert,sky_frag) || !create_hud()) goto fail;
    SDL_GL_SetSwapInterval(1);
    SDL_GetWindowSize(window,&points_w,&points_h);
    SDL_GL_GetDrawableSize(window,&pixels_w,&pixels_h);
    return 1;
fail:
    fprintf(stderr,"Skyview device failed. SDL: %s\n",SDL_GetError());
    skydev_close();
    return 0;
}

uint64_t skydev_now(void) {
    return SDL_GetTicks64();
}

void skydev_sleep(int ms) {
    if (ms>0) SDL_Delay((U)ms);
}

int skydev_size(int *out) {
    out[0]=out[1]=0;
    if (!window || (SDL_GetWindowFlags(window)&MINIMIZED)) return 0;
    SDL_GL_GetDrawableSize(window,out,out+1);
    return out[0]>0 && out[1]>0;
}

static int pointer_event(int *out, int x, int y) {
    // Match the layout the user clicked even when a later event has
    // already changed the window size or minimized the drawable.
    if (points_w<=0 || points_h<=0 || pixels_w<=0 || pixels_h<=0) return 0;
    out[0]=(int64_t)x*pixels_w/points_w;
    out[1]=(int64_t)y*pixels_h/points_h;
    return 1;
}

int skydev_event(int *out, uint32_t *stamp) {
    union { Event e; Key key; EditingExt edit; } event;
    while (window && SDL_PollEvent(&event.e)) {
        const Event *e=&event.e;
        *stamp=e->key.time;
        switch (e->type) {
        case QUIT: return 1;
        case WINDOW:
            if (e->window.event==CLOSE_REQUEST) return 1;
            if (e->window.event==FOCUS_LOST) return 2;
            if (e->window.event==WINDOW_MINIMIZED) return 9;
            if (e->window.event==WINDOW_MAXIMIZED || e->window.event==WINDOW_RESTORED) return 10;
            return 8;
        case KEYDOWN: case KEYUP:
            out[0]=e->key.scan;
            out[1]=e->key.repeat;
            out[2]=event.key.mod;
            return e->type==KEYDOWN?3:4;
        case MOUSEDOWN: case MOUSEUP:
            if (e->mouse.button==1 && pointer_event(out,e->mouse.x,e->mouse.y))
                return e->type==MOUSEDOWN?5:6;
            break;
        case MOTION:
            if (pointer_event(out,e->motion.x,e->motion.y)) return 7;
            break;
        case DROPFILE: case DROPTEXT:
            SDL_free(e->drop.file);
            break;
        case TEXTEDITING_EXT:
            SDL_free(event.edit.text);
            break;
        }
    }
    return 0;
}

int skydev_scene(const float *data, uint64_t words, int count, int x, int y, int width, int height) {
    int size[2];
    used=0;
    if (!skydev_size(size) || x<0 || y<0 || width<=0 || height<=0 ||
        x>size[0]-width || y>size[1]-height || !data || !scene_fits(words,count)) return 0;
    glViewport(x,size[1]-y-height,width,height);
    glClearColor(0,0,0,1);
    glClear(COLOR|DEPTH);
    return scene_draw(&scene,data,words,count) && !glGetError();
}

void skydev_rect(int x, int y, int w, int h, uint32_t rgba) {
    rect(x,y,w,h,rgba);
}

void skydev_text(int x, int y, uint32_t rgba, const uint8_t *text, uint64_t len) {
    if (!text || !len || len>95) return;
    for (uint64_t i=0; i<len; i++) if (text[i]>=128) return;
    label(x,y,rgba,"%.*s",(int)len,(const char *)text);
}

int skydev_present(int scale) {
    int size[2];
    if (scale<=0 || !skydev_size(size)) return 0;
    glViewport(0,0,size[0],size[1]);
    if (!draw_hud(size[0],size[1],scale)) return 0;
    SDL_GetWindowSize(window,&points_w,&points_h);
    pixels_w=size[0];
    pixels_h=size[1];
    SDL_GL_SwapWindow(window);
    return 1;
}
