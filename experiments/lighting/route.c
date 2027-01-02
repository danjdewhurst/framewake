// Linux replay host. Blood owns both recordings, all scene data and the
// pass graph. Stdout carries the recipe or bottom-up RGBA frames.
#include <stdlib.h>
#include <string.h>
#include "relight.h"
#include "platform.h"

enum { WIDTH=800, HEIGHT=450 };
static uint8_t file[4097], image[WIDTH*HEIGHT*4], log_text[4096], answer[32768];

static void check(int ok,const char *what) {
    if (ok) return;
    fprintf(stderr,"%s. %s %s\n",what,SDL_GetError(),log_text);
    exit(1);
}

static double since(uint64_t start) {
    return 1000.0*(double)(SDL_GetPerformanceCounter()-start)/(double)SDL_GetPerformanceFrequency();
}

// Draw four pictures, read each one back, then follow one pixel. glFinish ends
// the time of a draw, so the readback does not include it.
static void inspect(uint64_t id,long t,long x,long y) {
    double times[4]={0}; // pictures drawn and read, then the draws for the pixel
    int draws=0;
    uint32_t more;
    for (uint32_t slot=0;slot<4;slot++) {
        uint64_t start=SDL_GetPerformanceCounter();
        check(light_shoot(id,(uint32_t)t,slot,log_text,sizeof log_text)!=0,"Draw picture");
        glFinish();
        times[0]+=since(start);
        start=SDL_GetPerformanceCounter();
        glReadPixels(0,0,WIDTH,HEIGHT,RGBA,UNSIGNED_BYTE,image);
        times[1]+=since(start);
        check(!glGetError() && light_store(id,slot,image,sizeof image),"Store picture");
    }
    check(light_ask(id,(uint32_t)x,(uint32_t)y),"Choose a pixel in 800 x 450");
    for (;;) {
        uint8_t pixel[4];
        uint64_t start=SDL_GetPerformanceCounter();
        more=light_next(id,log_text,sizeof log_text);
        if (more!=1) break;
        glFinish();
        times[2]+=since(start);
        start=SDL_GetPerformanceCounter();
        glReadPixels((int)x,HEIGHT-1-(int)y,1,1,RGBA,UNSIGNED_BYTE,pixel);
        times[3]+=since(start);
        check(!glGetError() && light_answer(id,pixel,4),"Answer");
        draws++;
    }
    size_t n=light_evidence(id,answer,sizeof answer);
    check(more==2 && n>0 && fwrite(answer,1,n,stdout)==n,"Explain pixel");
    fprintf(stderr,"inspect %.3f %.3f %d %.3f %.3f\n",times[0],times[1],draws,times[2],times[3]);
}

int main(int argc,char **argv) {
    if (argc<3 || (strcmp(argv[1],"0") && strcmp(argv[1],"1"))) {
        fputs("usage: route GAME FILE_OR_DASH [TICK ...]\n"
              "       route GAME FILE_OR_DASH --pixel TICK X Y [ORIGINAL_FILE]\n",stderr);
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
    glFinish();
    if (!strcmp(argv[3],"--pixel")) {
        long at[3];
        check(argc==7 || argc==8,"Expected a tick and a pixel");
        for (int i=0;i<3;i++) {
            char *end;
            at[i]=strtol(argv[4+i],&end,10);
            if (!*argv[4+i] || *end || at[i]<0 || at[i]>800) return 2;
        }
        if (argc==8) {
            FILE *f=fopen(argv[7],"rb");
            if (!f) return 2;
            n=fread(file,1,sizeof file,f);
            if (!n || ferror(f) || fclose(f)) return 2;
            check(light_keep(id,file,n,log_text,sizeof log_text)!=0,"Original");
        }
        inspect(id,at[0],at[1],at[2]);
        argc=3;
    }
    for (int i=3;i<argc;i++) {
        char *end;
        long t=strtol(argv[i],&end,10);
        if (!*argv[i] || *end || t<0 || t>240) return 2;
        int32_t facts[5];
        uint64_t start=SDL_GetPerformanceCounter();
        uint32_t sent=light_draw(id,(uint32_t)t,facts,5,log_text,sizeof log_text);
        glReadPixels(0,0,w,h,RGBA,UNSIGNED_BYTE,image);
        double elapsed=since(start);
        check(sent && !glGetError() && fwrite(image,1,sizeof image,stdout)==sizeof image,"Draw frame");
        fprintf(stderr,"%ld %u %d %d %d %d %d %u %.3f\n",t,tier,facts[0],facts[1],
                facts[2],facts[3],facts[4],sent,elapsed);
    }
    check(light_close(id) && !glGetError(),"Close");
    SDL_GL_DeleteContext(context);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return fflush(stdout)!=0;
}
