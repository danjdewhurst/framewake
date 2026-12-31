// Read back the same fixed sequence as the offline browser. Raw RGBA
// goes to stdout. The verifier owns all paths and frame comparisons.
#include <stdlib.h>
#include <string.h>
#include "garden.h"
#include "platform.h"

enum { WIDTH=800, HEIGHT=450 };
static uint8_t pack[400*1024], image[WIDTH*HEIGHT*4], log_text[4096];

static void check(int ok,const char *why) {
    if (ok) return;
    fprintf(stderr,"%s. %s %s\n",why,SDL_GetError(),log_text);
    exit(1);
}

int main(int argc,char **argv) {
    if (argc!=3 || (strcmp(argv[2],"0") && strcmp(argv[2],"3"))) return 2;
    FILE *f=fopen(argv[1],"rb");
    if (!f) return 2;
    size_t n=fread(pack,1,sizeof pack,f);
    if (!n || !feof(f) || ferror(f) || fclose(f)) return 2;
    check(!SDL_Init(SDL_VIDEO),"SDL");
    check(!SDL_GL_SetAttribute(GL_MAJOR,3) && !SDL_GL_SetAttribute(GL_MINOR,3) &&
          !SDL_GL_SetAttribute(GL_PROFILE,CORE) && !SDL_GL_SetAttribute(GL_DEPTH_SIZE,24) &&
          !SDL_GL_SetAttribute(GL_RED_SIZE,8) && !SDL_GL_SetAttribute(GL_GREEN_SIZE,8) &&
          !SDL_GL_SetAttribute(GL_BLUE_SIZE,8),"GL attributes");
    void *window=SDL_CreateWindow("Glasshouse",0,0,WIDTH,HEIGHT,OPENGL);
    check(window!=NULL,"window");
    void *context=SDL_GL_CreateContext(window);
    int w=0,h=0;
    SDL_GL_GetDrawableSize(window,&w,&h);
    check(context && w==WIDTH && h==HEIGHT && supported(),"GL context");
    fprintf(stderr,"%s\n",glGetString(RENDERER));
    uint64_t id=garden_open(pack,n,atoi(argv[2]),log_text,sizeof log_text-1);
    check(id!=0,"open Glasshouse");
    for (U i=0;i<25;i++) {
        check(garden_draw(id,i)==4790040,"submit every corner");
        glReadPixels(0,0,w,h,RGBA,UNSIGNED_BYTE,image);
        check(!glGetError() && fwrite(image,1,sizeof image,stdout)==sizeof image,"frame");
    }
    check(!garden_draw(id,25) && garden_close(id) && !garden_draw(id,0) &&
          !garden_close(id) && !glGetError(),"close");
    SDL_GL_DeleteContext(context);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return fflush(stdout)!=0;
}
