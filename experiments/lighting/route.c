// Linux replay host. Blood owns both recordings, all scene data and the
// pass graph. Stdout carries the recipe or bottom-up RGBA frames.
#include <stdlib.h>
#include <string.h>
#include "relight.h"
#include "platform.h"

enum { WIDTH=800, HEIGHT=450 };
static uint8_t file[4097], image[WIDTH*HEIGHT*4], log_text[4096];

static void check(int ok,const char *what) {
    if (ok) return;
    fprintf(stderr,"%s. %s %s\n",what,SDL_GetError(),log_text);
    exit(1);
}

int main(int argc,char **argv) {
    if (argc<3 || (strcmp(argv[1],"0") && strcmp(argv[1],"1"))) {
        fputs("usage: route GAME FILE_OR_DASH [TICK ...]\n",stderr);
        return 2;
    }
    uint64_t id=light_open((uint32_t)atoi(argv[1]));
    check(id!=0,"Open recording");
    size_t n=light_read(id,file,sizeof file);
    check(n>0,"Default recipe");
    if (strcmp(argv[2],"-")) {
        FILE *f=fopen(argv[2],"rb");
        if (!f) return 2;
        n=fread(file,1,sizeof file,f);
        if (!n || !feof(f) || ferror(f) || fclose(f)) return 2;
    } else if (argc==3) {
        check(light_close(id) && fwrite(file,1,n,stdout)==n,"Write recipe");
        return fflush(stdout)!=0;
    }
    check(argc>3 && !SDL_Init(SDL_VIDEO),"SDL video and at least one tick required");
    check(!SDL_GL_SetAttribute(GL_MAJOR,3) && !SDL_GL_SetAttribute(GL_MINOR,3) &&
          !SDL_GL_SetAttribute(GL_PROFILE,CORE) && !SDL_GL_SetAttribute(GL_DEPTH_SIZE,24) &&
          !SDL_GL_SetAttribute(GL_RED_SIZE,8) && !SDL_GL_SetAttribute(GL_GREEN_SIZE,8) &&
          !SDL_GL_SetAttribute(GL_BLUE_SIZE,8),"GL attributes");
    void *window=SDL_CreateWindow("Lighting",0,0,WIDTH,HEIGHT,OPENGL);
    check(window!=NULL,"Window");
    void *context=SDL_GL_CreateContext(window);
    int w=0,h=0;
    SDL_GL_GetDrawableSize(window,&w,&h);
    check(context && w==WIDTH && h==HEIGHT && supported(),"GL context");
    fprintf(stderr,"%s\n",glGetString(RENDERER));
    uint32_t tier=light_edit(id,file,n,log_text,sizeof log_text);
    check(tier>0,"Install");
    uint64_t frequency=SDL_GetPerformanceFrequency();
    glFinish();
    for (int i=3;i<argc;i++) {
        char *end;
        long t=strtol(argv[i],&end,10);
        if (!*argv[i] || *end || t<0 || t>240) return 2;
        int32_t facts[5];
        uint64_t start=SDL_GetPerformanceCounter();
        uint32_t sent=light_draw(id,(uint32_t)t,facts,5,log_text,sizeof log_text);
        glReadPixels(0,0,w,h,RGBA,UNSIGNED_BYTE,image);
        uint64_t elapsed=SDL_GetPerformanceCounter()-start;
        check(sent && !glGetError() && fwrite(image,1,sizeof image,stdout)==sizeof image,"Draw frame");
        fprintf(stderr,"%ld %u %d %d %d %d %d %u %.3f\n",t,tier,facts[0],facts[1],
                facts[2],facts[3],facts[4],sent,1000.0*(double)elapsed/frequency);
    }
    check(light_close(id) && !glGetError(),"Close");
    SDL_GL_DeleteContext(context);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return fflush(stdout)!=0;
}
