// Linux x86-64. Blood owns recordings, comparison, camera framing and geometry.
#define _XOPEN_SOURCE 700
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "../gantry/platform.h"
#include "../gantry/scene_gl.h"
#include "../gantry/hud_gl.h"
#include "jump.h"
#include "jump_assets.h"

enum { CLOSE=14, DROPFILE=0x1000, DROPTEXT, DROPBEGIN, DROPCOMPLETE,
       B=5, Q=20, T=23, KEY1=30, KEY2, KEY3, KEY4, KEY5, KEY6, KEY7, KEY8,
       HIDDEN=8, WIDTH=1280, HEIGHT=760,
       SMALL_W=560, SMALL_H=360 };
int SDL_WaitEvent(Event *);
int SDL_WaitEventTimeout(Event *,int);
void SDL_free(void *);

enum { TEX=0xde1, MIN_FILTER=0x2801, MAG_FILTER=0x2800, NEAREST=0x2600,
       WRAP_S=0x2802, WRAP_T=0x2803, CLAMP_EDGE=0x812f, RGBA8=0x8058, RGB=0x1907 };
void glGenTextures(int,U *);
void glDeleteTextures(int,const U *);
void glBindTexture(U,U);
void glTexParameteri(U,U,int);
void glTexImage2D(U,int,int,int,int,int,U,U,const void *);

#define LEN(a) (sizeof(a)/sizeof((a)[0]))
typedef struct {
    uint64_t id;
    U texture;
    const char *name;
    int32_t row[40];
} Pane;

static void *window;
static SceneGL scene;
static Pane source, trial, parked;
static int parked_at;
static uint8_t study[2097152];
static float frame[32+65536*10];
static const float home[4]={1.92f,.18f,1.12f,1};
static float camera[4];
static const U modes[]={0,1,4,5};
static int at, mode, wide, playing, fraction, tracing, scrubbing;
static const char *notice;
static char *dropped;
static int rejected;

static int last(void) {
    return source.row[1]>trial.row[1]?source.row[1]:trial.row[1];
}

static void seek(int boundary) {
    playing=fraction=0;
    at=boundary<0?0:boundary>last()?last():boundary;
}

// Milliseconds times 60. Keep the fractional boundary across presentation
// frames and pauses. A long stall can consume the whole remaining clip.
static void advance(uint64_t ms) {
    if (!playing) return;
    if (ms>=3000) { seek(last()); return; }
    fraction+=(int)ms*60;
    at+=fraction/1000;
    fraction%=1000;
    if (at>=last()) seek(last());
}

static void release(Pane *p) {
    if (p->texture) glDeleteTextures(1,&p->texture);
    if (p->id) jump_drop(p->id);
    *p=(Pane){0};
}

static int prepare(const Pane *p, uint64_t other, int boundary) {
    return jump_frame(p->id,other,boundary,modes[mode]|wide,camera,LEN(camera),frame,LEN(frame));
}

static int stage(Pane *p, uint64_t partner) {
    uint32_t rgba[1024];
    if (!p->id || !jump_view(p->id,0,p->row,LEN(p->row)) ||
        !jump_texture(p->id,rgba,LEN(rgba))) return 0;
    // Validate an actual imported mesh, even at spawn or past the end.
    int preview=at>0 && at<=p->row[1]?at:1;
    if (!scene_fits(LEN(frame),jump_frame(p->id,partner,preview,1,camera,
                                         LEN(camera),frame,LEN(frame)))) return 0;
    glGenTextures(1,&p->texture);
    if (p->texture) glBindTexture(TEX,p->texture);
    // A failed bind must never direct the upload to a live texture.
    if (glGetError() || !p->texture) return 0;
    glTexParameteri(TEX,MIN_FILTER,NEAREST);
    glTexParameteri(TEX,MAG_FILTER,NEAREST);
    glTexParameteri(TEX,WRAP_S,CLAMP_EDGE);
    glTexParameteri(TEX,WRAP_T,CLAMP_EDGE);
    glTexImage2D(TEX,0,RGBA8,32,32,0,RGBA,UNSIGNED_BYTE,rgba);
    return !glGetError();
}

// Only the first install can create A. Every later load revises A, even
// when B is already present. No live handle changes before upload succeeds.
static int install(const int32_t *words, size_t n, const char *name) {
    if (parked.id) { notice="UNDO WITH J FIRST"; return 0; }
    Pane next={.id=jump_load(source.id,words,n),.name=name};
    if (!stage(&next,source.id)) {
        release(&next);
        notice="PACK REJECTED";
        return 0;
    }
    Pane *dest=source.id?&trial:&source;
    release(dest);
    *dest=next;
    seek(at);
    notice=NULL;
    return 1;
}

// The old B moves into A with its own name, marks and texture intact.
// Park the original A until undo so restoring the pair cannot fail.
static void timing(void) {
    if (parked.id) {
        release(&trial);
        trial=source;
        source=parked;
        parked=(Pane){0};
        seek(parked_at);
    } else {
        if (!trial.id) { notice="NO REVISION"; return; }
        Pane next={.id=jump_later(trial.id),.name="LATER / JUMP INPUT 1"};
        if (!stage(&next,trial.id)) {
            release(&next);
            notice="TIMING REJECTED";
            return;
        }
        parked=source;
        parked_at=at;
        source=trial;
        trial=next;
        seek(at);
    }
    scrubbing=0;
    if (dropped) rejected=1;
}

static int restore(size_t n, int (*upload)(Pane *,uint64_t)) {
    uint64_t ids[3]={0};
    uint32_t info[3];
    float pose[3];
    int count=jump_study_open(study,n,ids,3,info,3,pose,3);
    if (!count) return 0;

    // Own all returned handles before the first fallible upload, including
    // the hidden original needed for undo.
    Pane a={.id=ids[0],.name="ORIGINAL"}, b={.id=ids[1],.name="REVISION"};
    Pane later={.id=ids[2],.name="LATER / JUMP INPUT 1"};
    if (!upload(&a,0) || (count>=2 && !upload(&b,a.id)) || (count==3 && !upload(&later,b.id))) {
        release(&later);
        release(&b);
        release(&a);
        notice="STUDY UPLOAD FAILED";
        return 0;
    }
    release(&parked);
    release(&source);
    release(&trial);
    if (count==3) parked=a;
    source=count==3?b:a;
    trial=count==3?later:b;
    parked_at=info[1];
    wide=info[2]&2;
    mode=(info[2]&1) | ((info[2]&4)>>1);
    memcpy(camera,pose,sizeof pose);
    tracing=scrubbing=0;
    seek(info[0]);
    notice="STUDY OPENED";
    return 1;
}

static int is_study(const char *path) {
    const char *ext=strrchr(path,'.');
    return ext && !strcmp(ext,".fjmp");
}

static int load(const char *path) {
    static int32_t words[47037];
    int opening=is_study(path);
    void *bytes=opening?(void *)study:(void *)words;
    size_t limit=opening?sizeof study:sizeof words;
    notice=opening?"STUDY REJECTED":"PACK REJECTED";
    if (!opening) {
        playing=0;
        if (parked.id) { notice="UNDO WITH J FIRST"; return 0; }
    }
    struct stat st;
    int fd=open(path,O_RDONLY|O_NONBLOCK|O_NOCTTY|O_NOFOLLOW);
    if (fd<0) return 0;
    size_t n=0;
    if (!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size>0 &&
        st.st_size<=(off_t)limit && (opening || st.st_size%4==0)) {
        char extra;
        if (read(fd,bytes,(size_t)st.st_size)==st.st_size && read(fd,&extra,1)==0)
            n=(size_t)st.st_size;
    }
    if (close(fd) || !n) return 0;
    if (opening) return restore(n,stage);
    return install(words,n/4,source.id?"LOCAL REVISION":"LOCAL ORIGINAL");
}

// A same-directory hard link publishes complete bytes without replacing
// an existing destination, including a link to another recording.
static int publish(const char *path, const uint8_t *bytes, int n, size_t cap) {
    notice="SAVE FAILED";
    if (n<=0 || (size_t)n>cap) return 0;
    char temp[]=".jump-XXXXXX";
    int fd=mkstemp(temp);
    if (fd<0) return 0;
    int ready=write(fd,bytes,n)==n && !fsync(fd);
    int ok=!close(fd) && ready;
    if (ok && link(temp,path)) {
        if (errno==EEXIST) notice="FILE EXISTS";
        ok=0;
    }
    if (unlink(temp)) perror("Cannot remove temporary recording");
    return ok;
}

static int save(const Pane *pane, const char *path) {
    if (!pane->id) { notice="NO REVISION"; return 0; }
    uint8_t bytes[68800];
    int n=jump_save(pane->id,bytes,sizeof bytes);
    if (!publish(path,bytes,n,sizeof bytes)) return 0;
    if (parked.id) notice=pane==&source?"SAVED BEFORE.GSCN":"SAVED LATER.GSCN";
    else notice=pane==&source?"SAVED ORIGINAL.GSCN":"SAVED REVISION.GSCN";
    return 1;
}

static void save_study(void) {
    uint64_t ids[]={source.id,trial.id,0};
    if (parked.id) {
        ids[0]=parked.id;
        ids[1]=source.id;
        ids[2]=trial.id;
    }
    uint32_t info[]={at,parked.id?parked_at:0,modes[mode]|wide};
    int n=jump_study_save(ids,3,info,3,camera,3,study,sizeof study);
    if (publish("jump.fjmp",study,n,sizeof study)) notice="SAVED JUMP.FJMP";
}

static void clear_drop(void) {
    SDL_free(dropped);
    dropped=NULL;
    rejected=0;
}

static int first(void) {
    if (!trial.id) return -1;
    const int32_t *v=trial.row;
    if (v[8]>=0) return v[8];
    for (int i=4;i<8;i++) if (v[i]>=0) return v[i];
    return -1;
}

#include "native/display.h"

static int handle(const Event *e) {
    switch (e->type) {
    case QUIT: return 0;
    case WINDOW:
        if (e->window.event==FOCUS_LOST) { scrubbing=0; playing=0; }
        return e->window.event!=CLOSE;
    case MOUSEDOWN:
        if (e->mouse.button==1) scrubbing=scrub(e->mouse.x,e->mouse.y,0);
        break;
    case MOUSEUP:
        if (e->mouse.button==1) scrubbing=0;
        break;
    case MOTION:
        if (!(e->motion.buttons&1)) scrubbing=0;
        else if (scrubbing) scrub(e->motion.x,e->motion.y,1);
        else if (!tracing && modes[mode]!=5) {
            camera[0]=remainderf(camera[0]+.008f*e->motion.dx,6.283185307f);
            camera[1]=fminf(1.52f,fmaxf(-1.52f,camera[1]+.008f*e->motion.dy));
        }
        break;
    case WHEEL:
        camera[2]=fminf(4,fmaxf(.25f,camera[2]*powf(1.125f,(e->wheel.flipped?-1.f:1.f)*e->wheel.y)));
        break;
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
        if (rejected || !dropped) notice="DROP ONE FILE";
        else load(dropped);
        clear_drop();
        break;
    case KEYDOWN:
        if (e->key.repeat && e->key.scan!=LEFT && e->key.scan!=RIGHT) break;
        notice=NULL;
        switch (e->key.scan) {
        case Q: return 0;
        case J: timing(); break;
        case ESC:
            if (tracing) { tracing=0; break; }
            if (parked.id) { timing(); break; }
            if (!trial.id) return 0;
            release(&trial);
            seek(at);
            break;
        case KEY1: install(original_words,LEN(original_words),"BASE SAMPLE"); break;
        case KEY2: install(visual_words,LEN(visual_words),"ART ONLY"); break;
        case KEY3: install(trial_words,LEN(trial_words),"RAISED"); break;
        case KEY4: case KEY5: case KEY6: case KEY7: case KEY8: {
            int marker=trial.row[4+e->key.scan-KEY4];
            if (!trial.id) notice="NO REVISION";
            else if (marker<0) notice="NO CHANGE";
            else seek(marker);
            break;
        }
        case S: playing=0; save_study(); break;
        case A: playing=0; save(&source,parked.id?"before.gscn":"original.gscn"); break;
        case B: playing=0; save(&trial,parked.id?"later.gscn":"revision.gscn"); break;
        case RIGHT: seek(at+1); break;
        case LEFT: seek(at-1); break;
        case HOME: seek(0); break;
        case END: seek(last()); break;
        case SPACE:
            if (at==last()) seek(0);
            playing=!playing;
            break;
        case F:
            if (first()>=0) seek(first());
            else notice=trial.id?"NO MARKERS":"NO REVISION";
            break;
        case T: playing=0; tracing=!tracing; break;
        case C: tracing=0; mode=(mode+1)%LEN(modes); break;
        case W: wide^=2; break;
        case R: memcpy(camera,home,sizeof camera); wide=0; break;
        }
    }
    return 1;
}

static int interactive(void) {
    SDL_SetWindowMinimumSize(window,SMALL_W,SMALL_H);
    uint64_t then=SDL_GetTicks64();
    for (;;) {
        int w,h;
        SDL_GL_GetDrawableSize(window,&w,&h);
        if (w>0 && h>0 && !(SDL_GetWindowFlags(window)&MINIMIZED)) {
            if (!render(w,h)) return 0;
            SDL_GL_SwapWindow(window);
        }
        Event e;
        // Include draw and swap time when waiting for the next boundary.
        uint64_t elapsed=SDL_GetTicks64()-then;
        U wait=(1000-fraction+59)/60;
        int event=playing?SDL_WaitEventTimeout(&e,elapsed<wait?wait-elapsed:0):SDL_WaitEvent(&e);
        if (!event && !playing) return 0;
        uint64_t now=SDL_GetTicks64();
        advance(now-then);
        then=now;
        if (event) {
            do {
                if (!handle(&e)) return 1;
            } while (SDL_PollEvent(&e));
        }
    }
}

#include "native/probe.h"

int main(int argc, char **argv) {
    int test=argc==4 && !strcmp(argv[1],"--test");
    if (!test && (argc>3 || (argc>=2 && !strncmp(argv[1],"--",2)))) {
        fprintf(stderr,"Usage: jumpview [ORIGINAL.pack [REVISION.pack]] | FILE.fjmp | --test (trial.pack | FILE.fjmp) NEW_DIR\n");
        return 2;
    }
    int ok=0;
    void *context=NULL;
    if (SDL_Init(SDL_VIDEO) || SDL_GL_SetAttribute(GL_PROFILE,CORE) ||
        SDL_GL_SetAttribute(GL_MAJOR,3) || SDL_GL_SetAttribute(GL_MINOR,3) ||
        SDL_GL_SetAttribute(GL_RED_SIZE,8) || SDL_GL_SetAttribute(GL_GREEN_SIZE,8) ||
        SDL_GL_SetAttribute(GL_BLUE_SIZE,8) || SDL_GL_SetAttribute(GL_DEPTH_SIZE,24)) goto end;
    U flags=OPENGL | (test ? HIDDEN : RESIZABLE|HIGHDPI);
    window=SDL_CreateWindow("Framewake / Jumpview",CENTERED,CENTERED,WIDTH,HEIGHT,flags);
    if (!window || !(context=SDL_GL_CreateContext(window)) || !supported() ||
        !scene_start(&scene,jump_vert,jump_frag) || !create_hud()) goto end;
    int sampler=glGetUniformLocation(scene.program,"uDeck");
    if (sampler<0) goto end;
    glUseProgram(scene.program);
    glUniform1i(sampler,0);
    if (glGetError()) goto end;
    memcpy(camera,home,sizeof camera);
    const char *study_path=test?argv[2]:argc==2?argv[1]:NULL;
    int opening=study_path && is_study(study_path);
    if (opening) {
        if (!load(study_path)) {
            fprintf(stderr,"Cannot open or validate jump study\n");
            goto end;
        }
    } else if (test || argc==1) {
        if (!install(original_words,LEN(original_words),"ORIGINAL") ||
            !install(trial_words,LEN(trial_words),"RAISED")) goto end;
    } else if ((argc==3 && (is_study(argv[1]) || is_study(argv[2]))) ||
               !load(argv[1]) || (argc==3 && !load(argv[2]))) {
        fprintf(stderr,"Cannot open or validate jump pack\n");
        goto end;
    }
    if (!opening && first()>=0) seek(first());
    if (test) {
        char *path=realpath(argv[2],NULL);
        ok=path && !mkdir(argv[3],0700) && !chdir(argv[3]) && (opening?probe_study():probe(path));
        free(path);
    } else ok=interactive();
end:
    clear_drop();
    if (context) {
        release(&trial);
        release(&source);
        release(&parked);
        glDeleteBuffers(1,&hud_vbo);
        glDeleteVertexArrays(1,&hud_vao);
        glDeleteProgram(overlay);
        scene_end(&scene);
        if (glGetError()) ok=0;
        SDL_GL_DeleteContext(context);
    }
    if (!ok) fprintf(stderr,"Jumpview failed. SDL: %s Blood: %d\n",SDL_GetError(),blood_last_trap_code());
    if (window) SDL_DestroyWindow(window);
    SDL_Quit();
    return !ok;
}
