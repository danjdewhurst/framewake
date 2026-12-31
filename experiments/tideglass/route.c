// The renderer, scene, cameras and game live in Blood. This reference host
// owns the context, times calls and emits bottom-up RGBA8 frames on stdout.
#include <stdlib.h>
#include <string.h>
#include "platform.h"
#include "tideglass.h"

enum { WIDTH=800, HEIGHT=450 };
static uint8_t image[WIDTH*HEIGHT*4], message[4096];
static uint64_t frequency;

static void check(int ok, const char *step) {
    if (!ok || blood_last_trap_code()) {
        fprintf(stderr,"%s failed. %s %s (Blood trap %d)\n",step,message,SDL_GetError(),blood_last_trap_code());
        exit(1);
    }
}

static int number(const char *s, int low, int high) {
    char *end;
    long n=strtol(s,&end,10);
    if (!*s || *end || n<low || n>high) { fprintf(stderr,"Expected %d..%d\n",low,high); exit(2); }
    return (int)n;
}

static void *create(void *window) {
    void *context=SDL_GL_CreateContext(window);
    int w=0,h=0;
    SDL_GL_GetDrawableSize(window,&w,&h);
    check(context && w==WIDTH && h==HEIGHT && supported(),"GL context");
    fprintf(stderr,"%s\n",glGetString(RENDERER));
    return context;
}

static double elapsed(uint64_t start) {
    return 1000.0*(double)(SDL_GetPerformanceCounter()-start)/frequency;
}

static void install(uint64_t id, U tier, U mask, U tick, U flags, int yaw) {
    int32_t facts[10];
    uint64_t start=SDL_GetPerformanceCounter();
    check(tide_install(id,tier,mask,tick,flags,yaw,facts,10,message,sizeof message),"Install");
    glFinish();
    check(!glGetError(),"Finish install");
    fprintf(stderr,"install %u %u %.3f\n",tier,mask,elapsed(start));
}

int main(int argc, char **argv) {
    if (argc<6) {
        fputs("usage: route TIER MASK FLAGS YAW (TICK|capture|restore|q1|q2|q3)...\n",stderr);
        return 2;
    }
    U tier=number(argv[1],1,3), mask=number(argv[2],0,7), flags=number(argv[3],0,3);
    int yaw=number(argv[4],-180,180);
    check(!SDL_Init(SDL_VIDEO),"SDL video");
    check(!SDL_GL_SetAttribute(GL_MAJOR,3) && !SDL_GL_SetAttribute(GL_MINOR,3) &&
          !SDL_GL_SetAttribute(GL_PROFILE,CORE) && !SDL_GL_SetAttribute(GL_DEPTH_SIZE,24) &&
          !SDL_GL_SetAttribute(GL_RED_SIZE,8) && !SDL_GL_SetAttribute(GL_GREEN_SIZE,8) &&
          !SDL_GL_SetAttribute(GL_BLUE_SIZE,8),"GL attributes");
    void *window=SDL_CreateWindow("Tideglass",0,0,WIDTH,HEIGHT,OPENGL|8);
    check(window!=NULL,"Window");
    void *context=create(window);
    frequency=SDL_GetPerformanceFrequency();
    uint64_t id=tide_open();
    check(id!=0,"Open recording");
    U tick=0;
    int32_t facts[10];
    install(id,tier,mask,tick,flags,yaw);
    for (int i=5;i<argc;i++) {
        const char *step=argv[i];
        if (!strcmp(step,"restore")) {
            SDL_GL_DeleteContext(context);
            check(tide_lost(id),"Forget context");
            context=create(window);
            check(tide_recover(id,1,tick,flags,yaw,facts,10,message,sizeof message),"Restore lighting");
        } else if (*step=='q') {
            tier=number(step+1,1,3);
            install(id,tier,mask,tick,flags,yaw);
        } else if (!strcmp(step,"capture")) {
            uint64_t start=SDL_GetPerformanceCounter();
            U size=tide_capture(id,message,sizeof message);
            glFinish();
            double ms=elapsed(start);
            check(size && !glGetError(),"Capture");
            fprintf(stderr,"capture %u %.3f\n",size-1,ms);
        } else {
            tick=number(step,0,351);
            uint64_t start=SDL_GetPerformanceCounter();
            U bytes=tide_draw(id,tick,flags,yaw,facts,10,message,sizeof message);
            glReadPixels(0,0,WIDTH,HEIGHT,RGBA,UNSIGNED_BYTE,image);
            double ms=elapsed(start);
            check(bytes && !glGetError() && fwrite(image,1,sizeof image,stdout)==sizeof image,"Present");
            fprintf(stderr,"frame %u %u",tick,tier);
            for (int j=0;j<10;j++) fprintf(stderr," %d",facts[j]);
            fprintf(stderr," %u %.3f\n",bytes,ms);
        }
    }
    check(tide_close(id) && !glGetError(),"Close");
    SDL_GL_DeleteContext(context);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return fflush(stdout)!=0;
}
