// Linux x86-64, SDL2 and OpenGL 3.3 core. Blood owns the entire scene.
#define _POSIX_C_SOURCE 200809L
#include <fcntl.h>
#include <math.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "../gantry/platform.h"
#include "../gantry/scene_gl.h"
#include "deck.h"
#include "deck_assets.h"

enum { CLOSE=14, DROPFILE=0x1000, DROPTEXT, DROPBEGIN, DROPCOMPLETE,
       KEY1=30, KEY2, MINUS=45, PLUS, DOWN=81, UP,
       KP_MINUS=86, KP_PLUS, HIDDEN=8, WIDTH=960, HEIGHT=720 };
int SDL_WaitEvent(Event *);
void SDL_SetWindowTitle(void *,const char *);
void SDL_free(void *);

enum { TEX=0xde1, MIN_FILTER=0x2801, MAG_FILTER=0x2800, NEAREST=0x2600,
       WRAP_S=0x2802, WRAP_T=0x2803, CLAMP_EDGE=0x812f, RGBA8=0x8058, RGB=0x1907 };
void glGenTextures(int,U *);
void glDeleteTextures(int,const U *);
void glBindTexture(U,U);
void glTexParameteri(U,U,int);
void glTexImage2D(U,int,int,int,int,int,U,U,const void *);

#define LEN(a) (sizeof(a)/sizeof((a)[0]))
static void *window;
static SceneGL scene;
static U texture;
static char model[128];
static int32_t pack[47037];
static size_t words;
static float frame[32+768*10];
static float camera[4];
static char *dropped;
static int rejected;

static void clear_drop(void) {
    SDL_free(dropped);
    dropped=NULL;
    rejected=0;
}

static void reset(void) {
    camera[0]=2.1f;
    camera[1]=.56f;
    camera[2]=1;
}

static void title(const char *error) {
    char line[384];
    snprintf(line,sizeof line,"%s%s | 1 Beacon  2 Parcel  Drop .pack | Drag/arrows orbit  +/- or wheel zoom  R reset  Esc quit",
             error,model);
    SDL_SetWindowTitle(window,line);
}

static int install(const int32_t *data, size_t n, const char *name) {
    uint32_t rgba[1024];
    if (!n || n>LEN(pack) || !deck_texture(data,n,rgba,LEN(rgba))) return 0;
    // Stage the GL resource too. Unit zero stays active for this context.
    U next=0;
    glGenTextures(1,&next);
    if (next) {
        glBindTexture(TEX,next);
        glTexParameteri(TEX,MIN_FILTER,NEAREST);
        glTexParameteri(TEX,MAG_FILTER,NEAREST);
        glTexParameteri(TEX,WRAP_S,CLAMP_EDGE);
        glTexParameteri(TEX,WRAP_T,CLAMP_EDGE);
        glTexImage2D(TEX,0,RGBA8,32,32,0,RGBA,UNSIGNED_BYTE,rgba);
    }
    if (glGetError() || !next) {
        glDeleteTextures(1,&next);
        glBindTexture(TEX,texture);
        return 0;
    }
    glDeleteTextures(1,&texture);
    texture=next;
    memcpy(pack,data,n*sizeof *data);
    words=n;
    snprintf(model,sizeof model,"%s",name);
    reset();
    title("");
    return 1;
}

static int load(const char *path) {
    static int32_t candidate[LEN(pack)];
    struct stat st;
    int fd=open(path,O_RDONLY|O_NONBLOCK|O_NOCTTY);
    if (fd<0) return 0;
    size_t n=0;
    if (!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size>0 &&
        st.st_size<=(off_t)sizeof candidate && st.st_size%4==0) {
        char extra;
        if (read(fd,candidate,(size_t)st.st_size)==st.st_size && read(fd,&extra,1)==0)
            n=(size_t)st.st_size;
    }
    const char *base=strrchr(path,'/');
    return !close(fd) && n && install(candidate,n/4,base?base+1:path);
}

static int embedded(int key) {
    return key==KEY1 ? install(beacon_words,LEN(beacon_words),"Breakwater light")
                     : install(parcel_words,LEN(parcel_words),"Parcel");
}

static void move(float dx, float dy, float steps) {
    camera[0]=remainderf(camera[0]+dx,6.283185307f);
    camera[1]=fminf(1.52f,fmaxf(-1.52f,camera[1]+dy));
    camera[2]=fminf(4,fmaxf(.25f,camera[2]*powf(1.125f,steps)));
}

static int handle(const Event *e) {
    int ok=1;
    switch (e->type) {
    case QUIT: return 0;
    case WINDOW: return e->window.event!=CLOSE;
    case MOTION:
        if (e->motion.buttons&1) move(.008f*e->motion.dx,.008f*e->motion.dy,0);
        break;
    case WHEEL: move(0,0,(e->wheel.flipped?-1.f:1.f)*e->wheel.y); break;
    // SDL sends one owned path per file. Only the completion event tells
    // us whether the user dropped exactly one file.
    case DROPBEGIN: clear_drop(); break;
    case DROPFILE: case DROPTEXT:
        if (e->type==DROPFILE && e->drop.file && !dropped && !rejected)
            dropped=e->drop.file;
        else {
            rejected=1;
            SDL_free(e->drop.file);
        }
        break;
    case DROPCOMPLETE:
        ok=!rejected && dropped && load(dropped);
        clear_drop();
        break;
    case KEYDOWN:
        switch (e->key.scan) {
        case ESC: return 0;
        case KEY1: case KEY2: if (!e->key.repeat) ok=embedded(e->key.scan); break;
        case R: reset(); title(""); break;
        case LEFT: move(-.1f,0,0); break;
        case RIGHT: move(.1f,0,0); break;
        case UP: move(0,.1f,0); break;
        case DOWN: move(0,-.1f,0); break;
        case PLUS: case KP_PLUS: move(0,0,1); break;
        case MINUS: case KP_MINUS: move(0,0,-1); break;
        }
    }
    if (!ok) title("Rejected pack | Still showing ");
    return 1;
}

static int prepare(int w, int h) {
    camera[3]=(float)w/h;
    return deck_frame(pack,words,camera,LEN(camera),frame,LEN(frame));
}

static int submit(int w, int h, int count) {
    glViewport(0,0,w,h);
    glClear(COLOR|DEPTH);
    return scene_draw(&scene,frame,LEN(frame),count) && !glGetError();
}

static int interactive(void) {
    SDL_SetWindowMinimumSize(window,320,240);
    for (;;) {
        int w,h;
        SDL_GL_GetDrawableSize(window,&w,&h);
        if (w>0 && h>0 && !(SDL_GetWindowFlags(window)&MINIMIZED)) {
            if (!submit(w,h,prepare(w,h))) return 0;
            SDL_GL_SwapWindow(window);
        }
        Event e;
        if (!SDL_WaitEvent(&e)) return 0;
        do {
            if (!handle(&e)) return 1;
        } while (SDL_PollEvent(&e));
    }
}

#include "probe.h"

int main(int argc, char **argv) {
    int test=argc==4 && !strcmp(argv[1],"--test");
    int bench=argc==3 && !strcmp(argv[1],"--bench");
    if (!test && !bench && (argc>2 || (argc==2 && !strncmp(argv[1],"--",2)))) {
        fprintf(stderr,"Usage: deckview [FILE.pack] | --test FILE.pack OUT.ppm | --bench FILE.pack\n");
        return 2;
    }
    int ok=0;
    void *context=NULL;
    if (SDL_Init(SDL_VIDEO) || SDL_GL_SetAttribute(GL_PROFILE,CORE) ||
        SDL_GL_SetAttribute(GL_MAJOR,3) || SDL_GL_SetAttribute(GL_MINOR,3) ||
        SDL_GL_SetAttribute(GL_RED_SIZE,8) || SDL_GL_SetAttribute(GL_GREEN_SIZE,8) ||
        SDL_GL_SetAttribute(GL_BLUE_SIZE,8) || SDL_GL_SetAttribute(GL_DEPTH_SIZE,24)) goto end;
    U flags=OPENGL | (test || bench ? HIDDEN : RESIZABLE|HIGHDPI);
    window=SDL_CreateWindow("Deckview",CENTERED,CENTERED,WIDTH,HEIGHT,flags);
    if (!window || !(context=SDL_GL_CreateContext(window)) || !supported() ||
        !scene_start(&scene,deck_vert,deck_frag)) goto end;
    int sampler=glGetUniformLocation(scene.program,"uDeck");
    if (sampler<0 || scene.backdrop<0) goto end;
    glUseProgram(scene.program);
    glUniform1i(sampler,0);
    if (glGetError()) goto end;
    const char *path=test || bench ? argv[2] : argv[1];
    if (!(path ? load(path) : embedded(KEY1))) {
        fprintf(stderr,"Cannot open or validate deck\n");
        goto end;
    }
    if (test && !controls(path)) goto end;
    ok=test || bench ? probe(test?argv[3]:NULL) : interactive();
end:
    clear_drop();
    if (context) {
        if (texture) glDeleteTextures(1,&texture);
        scene_end(&scene);
        if (glGetError()) ok=0;
        SDL_GL_DeleteContext(context);
    }
    if (!ok) fprintf(stderr,"Deckview failed. SDL: %s Blood: %d\n",SDL_GetError(),blood_last_trap_code());
    if (window) SDL_DestroyWindow(window);
    SDL_Quit();
    return !ok;
}
