// The Linux player. It opens a project that the studio saved, and owns the
// window, the keys, the clock and the files. The rules and pictures are in Blood.
#define _POSIX_C_SOURCE 200809L
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "platform.h"
#include "setpiece.h"

void SDL_SetWindowTitle(void *,const char *);
enum { WIDE=640, HIGH=400, BYTES=WIDE*HIGH*4, FILE_MAX=1048576, TEXT_MAX=1<<20 };
static const char *const GAMES[]={"causeway","swift"};
static void *window, *context;
static uint8_t why[1024], file[FILE_MAX+1], text[TEXT_MAX];
static uint64_t id;
static int width, height;

static void fail(const char *step) {
    fprintf(stderr,"%s failed. %s (SDL %s, Blood %d)\n",step,why,SDL_GetError(),blood_last_trap_code());
    exit(1);
}
static void need(int ok,const char *step) { if (!ok || blood_last_trap_code()) fail(step); }

static size_t load(const char *path) {
    FILE *f=fopen(path,"rb");
    need(f!=NULL,path);
    size_t n=fread(file,1,sizeof file,f);
    need(!ferror(f) && !fclose(f),path);
    if (n>FILE_MAX) { fprintf(stderr,"%s is too large for a scene project.\n",path); exit(1); }
    return n;
}
// The file says which game it is for, and each game refuses the others.
static int open_project(const char *path,int w,int h) {
    size_t n=load(path);
    for (int g=0;g<2;g++) {
        char mark[40];
        snprintf(mark,sizeof mark,"\"%s\"",GAMES[g]);
        file[n<FILE_MAX?n:FILE_MAX]=0;
        if (!strstr((char *)file,mark)) continue;
        uint64_t fresh=piece_open((U)g,file,n,(U)w,(U)h,why,sizeof why);
        if (fresh) { id=fresh; return g; }
    }
    fprintf(stderr,"%s: %s\n",path,*why?(char *)why:"This is not a scene project.");
    exit(1);
}
static const char *ask(uint32_t (*call)(uint64_t,uint8_t *,size_t)) {
    uint32_t n=call(id,text,sizeof text-1);
    need(n>0 && n<sizeof text,"Text");
    text[n]=0;
    return (char *)text;
}
static void start(void) {
    const char *said=ask(piece_play);
    if (strcmp(said,"[]")) { fprintf(stderr,"The game cannot start: %s\n",said); exit(1); }
}

// --- Play --------------------------------------------------------------------

static long number(const char *name) {
    char key[24];
    snprintf(key,sizeof key,"\"%s\":",name);
    const char *at=strstr((char *)text,key);
    return at?strtol(at+strlen(key),NULL,10):0;
}
static void present(int game) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    if (w<=0 || h<=0) return;
    if (w!=width || h!=height) { need(piece_resize(id,(U)w,(U)h,why,sizeof why),"Size"); width=w; height=h; }
    need(piece_draw(id,why,sizeof why),"Picture");
    SDL_GL_SwapWindow(window);
    char title[200];
    ask(piece_score);
    if (strstr((char *)text,"\"won\":true")) snprintf(title,sizeof title,"%s  /  You made it in %.1f s   |   R Again   Esc Close",game?"Swift":"Causeway",number("tick")/60.0);
    else snprintf(title,sizeof title,"%s  /  %ld of %ld %s, try %ld   |   Arrows %s   Drag Camera   R Again",game?"Swift":"Causeway",number("done"),number("all"),game?"hoops":"beacons",number("tries"),game?"Fly":"Walk   Space Jump");
    SDL_SetWindowTitle(window,title);
}
static void play(int game) {
    enum { LEFT_BIT=1, RIGHT_BIT=2, UP_BIT=4, DOWN_BIT=8, JUMP_BIT=16 };
    int held=0,fresh=0;
    start();
    uint64_t began=SDL_GetTicks64(),done=0;
    for (;;) {
        Event e;
        while (SDL_PollEvent(&e)) {
            if (e.type==QUIT) return;
            if (e.type==WINDOW && e.window.event==FOCUS_LOST) held=fresh=0;
            if (e.type==MOTION && e.motion.buttons&1) piece_camera(id,e.motion.dx*.007,e.motion.dy*.006,0,0,1);
            if (e.type!=KEYDOWN && e.type!=KEYUP) continue;
            int k=e.key.scan;
            int bit=k==LEFT||k==A?LEFT_BIT:k==RIGHT||k==D?RIGHT_BIT:k==UP||k==W?UP_BIT:k==DOWN||k==S?DOWN_BIT:k==SPACE?JUMP_BIT:0;
            if (e.type==KEYUP) { held&=~bit; continue; }
            if (e.key.repeat) continue;
            held|=bit;
            fresh|=bit;
            if (k==ESC) return;
            if (k==R) { piece_stop(id); start(); began=SDL_GetTicks64(); done=0; }
        }
        // One picture makes up for six ticks at most, and the next ones do the
        // rest. So no time gets lost.
        uint64_t due=(SDL_GetTicks64()-began)*60/1000-done;
        if (due>6) due=6;
        done+=due;
        for (;due;due--) {
            int on=held|fresh;
            fresh=0;
            piece_tick(id,!!(on&RIGHT_BIT)-!!(on&LEFT_BIT),!!(on&UP_BIT)-!!(on&DOWN_BIT),(on&JUMP_BIT)!=0);
        }
        if (!(SDL_GetWindowFlags(window)&MINIMIZED)) present(game); else SDL_Delay(20);
    }
}

// --- Check -------------------------------------------------------------------

static uint8_t pixels[BYTES], first[BYTES];
static void picture(void) {
    need(piece_draw(id,why,sizeof why),"Picture");
    glReadPixels(0,0,WIDE,HIGH,RGBA,UNSIGNED_BYTE,pixels);
    need(!glGetError(),"Pixels");
}
// Eight views of the scene as it is edited, and the same views while it plays.
// check.mjs does the same.
static void check(const char *dir,const char *name) {
    for (int k=0;k<8;k++) {
        need(piece_stop(id) && piece_look(id,8+4*(k%3),1,2*(k%2),.4+.8*k,.25+.1*(k%4),16+3*k),"Camera");
        need(piece_show(id,1),"View");
        picture();
        memcpy(first,pixels,BYTES);
        start();
        picture();
        need(!memcmp(first,pixels,BYTES),"The game shows what the studio shows");
        char path[1024];
        snprintf(path,sizeof path,"%s/%s-%d.rgba",dir,name,k);
        FILE *f=fopen(path,"wbx");
        need(f && fwrite(pixels,1,BYTES,f)==BYTES && !fclose(f),path);
    }
    // The device goes, and comes back with the same picture.
    need(piece_lost(id),"Lost");
    SDL_GL_DeleteContext(context);
    context=SDL_GL_CreateContext(window);
    need(context && supported() && piece_install(id,WIDE,HIGH,why,sizeof why),"Device again");
    picture();
    need(!memcmp(first,pixels,BYTES),"The same picture again");
}
// A walk or a flight that needs no window. rules.mjs gives the same keys.
static void rules(void) {
    start();
    puts(ask(piece_state));
    for (int t=0;t<1800;t++) {
        piece_tick(id,(t/41+t/7)%3-1,t%200<150?1:-1,t%70<4);
        puts(ask(piece_state));
    }
}

int main(int argc,char **argv) {
    const char *mode=argc>2?argv[1]:"";
    if (argc==4 && !strcmp(mode,"--example")) {
        U g=!strcmp(argv[2],GAMES[1]);
        need(!strcmp(argv[2],GAMES[g]),"Game");
        id=piece_open(g,file,0,WIDE,HIGH,why,sizeof why);
        need(id!=0,"Example");
        ask(piece_text);
        FILE *f=fopen(argv[3],"wbx");
        need(f && fputs((char *)text,f)>=0 && !fclose(f),argv[3]);
        return piece_close(id)?0:1;
    }
    if (argc==3 && !strcmp(mode,"--play")) { open_project(argv[2],WIDE,HIGH); rules(); return piece_close(id)?0:1; }
    int test=argc==5 && !strcmp(mode,"--check");
    if (argc!=2 && !test) { fprintf(stderr,"usage: %s PROJECT.scene3d.json\n",argv[0]); return 2; }
    width=test?WIDE:1120; height=test?HIGH:700;
    int game=open_project(argv[test?4:1],width,height);
    need(!SDL_Init(SDL_VIDEO),"SDL2");
    need(!SDL_GL_SetAttribute(GL_PROFILE,CORE) && !SDL_GL_SetAttribute(GL_MAJOR,3) && !SDL_GL_SetAttribute(GL_MINOR,3) &&
         !SDL_GL_SetAttribute(GL_DEPTH_SIZE,24) && !SDL_GL_SetAttribute(GL_RED_SIZE,8) &&
         !SDL_GL_SetAttribute(GL_GREEN_SIZE,8) && !SDL_GL_SetAttribute(GL_BLUE_SIZE,8),"OpenGL options");
    window=SDL_CreateWindow("Setpiece",CENTERED,CENTERED,width,height,OPENGL|(test?8:RESIZABLE|HIGHDPI));
    need(window!=NULL,"Window");
    context=SDL_GL_CreateContext(window);
    need(context && supported(),"OpenGL 3.3");
    if (!test) SDL_GL_GetDrawableSize(window,&width,&height);
    need(piece_install(id,(U)width,(U)height,why,sizeof why),"Device");
    if (test) check(argv[2],argv[3]);
    else { SDL_GL_SetSwapInterval(1); need(piece_show(id,2),"View"); play(game); }
    need(piece_close(id) && !piece_close(id),"Close");
    SDL_GL_DeleteContext(context);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}
