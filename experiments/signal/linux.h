// The player and the comparison use the same SDL surface and core profile.
#include "platform.h"
#include "signal.h"
#include <stdlib.h>
#include <string.h>

static void *window, *context;
static uint8_t message[4096];

static void drop_context(void) {
    if (context) SDL_GL_DeleteContext(context);
    context=NULL;
}

static void teardown(void) {
    drop_context();
    if (window) SDL_DestroyWindow(window);
    SDL_Quit();
}

static void require(int ok,const char *step) {
    if (!ok || blood_last_trap_code()) {
        fprintf(stderr,"%s failed. %s (SDL %s, Blood trap %d)\n",
                step,message,SDL_GetError(),blood_last_trap_code());
        teardown();
        exit(1);
    }
}

static bool create_context(void) {
    context=SDL_GL_CreateContext(window);
    return context && supported();
}

// The drawable can shrink between a refused restore and the next retry.
// Keep the last good dimensions until every attachment has been rebuilt.
static bool restore(uint64_t id,int *width,int *height) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    if (!signal_resize(id,w,h,true,message,sizeof message)) return false;
    *width=w;
    *height=h;
    return true;
}

static void start(int w,int h,bool hidden) {
    require(!SDL_Init(SDL_VIDEO),"SDL2 video");
    require(!SDL_GL_SetAttribute(GL_PROFILE,CORE) && !SDL_GL_SetAttribute(GL_MAJOR,3) &&
            !SDL_GL_SetAttribute(GL_MINOR,3) && !SDL_GL_SetAttribute(GL_DEPTH_SIZE,24) &&
            !SDL_GL_SetAttribute(GL_RED_SIZE,8) && !SDL_GL_SetAttribute(GL_GREEN_SIZE,8) &&
            !SDL_GL_SetAttribute(GL_BLUE_SIZE,8),"GL options");
    window=SDL_CreateWindow("Signal",CENTERED,CENTERED,w,h,OPENGL|(hidden?8:RESIZABLE|HIGHDPI));
    require(window!=NULL,"window");
    require(create_context(),"GL 3.3 core");
    fprintf(stderr,"Renderer %s, version %s\n",glGetString(RENDERER),glGetString(0x1f02));
}
