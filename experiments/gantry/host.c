#define _POSIX_C_SOURCE 200809L
#include "platform.h"
#include "scene_gl.h"
#include "yard.h"
#include "art.h"
#include "shaders.h"
#include <stdlib.h>
#include <string.h>
#include "deck_form.h"
#include "pair.h"
#include "hud.h"
#include <time.h>
#include <fcntl.h>
#include <math.h>
#include <sys/stat.h>
#include <unistd.h>

enum { SEEK=1, APPEND, NEW_RUN, DEMO, EDIT, DISCARD, CONTROL, KEEP, PAUSE, TOGGLE, JUMP };
enum { LIMIT=36000, MAX_FILE=68800, BUILD_BUDGET=480 };
static uint64_t yard;
static int32_t v[64], tiles[207];
static void *window, *context;
static int swap_interval, rebuild;
static int width,height;
static SceneGL scene;
static float camera[4], frame[655392];
static int playing, live, inspect, jumps, drag;
enum { STARTUP=1, OPENING, COMPARING, RETRYING, HOLDING, MOVING_JUMP, MOVING_DECK };
static DeckForm form;
static Pair pair;
static int building, completed;
static uint8_t held[230];
static uint64_t last, debt;
static const char *save_path, *open_path, *notice;
static const char *compare_path, *save_source_path;
static uint64_t expires;

static int drawable(void) {
    SDL_GL_GetDrawableSize(window,&width,&height);
    return width>0 && height>0 && !(SDL_GetWindowFlags(window)&MINIMIZED);
}

static void reset_camera(void) {
    camera[0]=0.28f;
    camera[1]=0.4f;
    camera[2]=7.5f;
}

static int setup(void) {
    return scene_start(&scene,yard_vert,yard_frag) && create_hud();
}

static int prepare(void) {
    Layout s=layout(width,height);
    camera[3]=(float)width/(s.base*s.scale);
    v[14]=inspect;
    return art_frame(v,24,tiles,207,camera,4,frame,655392);
}

static uint32_t jump_targets(void) {
    if (pair.active || !inspect || playing || live || building || v[61] || !(v[31]&16)) return 0;
    return yard_jump_targets(yard);
}

static int draw(int count) {
    size_t words=sizeof frame/sizeof *frame;
    if (!scene_fits(words,count)) return 0;
    // Reserve the transport strip so it never hides the ghost or the feet.
    Layout s=layout(width,height);
    int scene_height=s.base*s.scale;
    glViewport(0,height-scene_height,width,scene_height);
    glClearColor(.78f,.91f,.98f,1);
    glClear(COLOR|DEPTH);
    if (!scene_draw(&scene,frame,words,count)) return 0;
    glViewport(0,0,width,height);
    if (SDL_GetTicks64()>=expires) notice=NULL;
    const char *job=!building?NULL:building==HOLDING?"HOLDING DECK":
                    building==MOVING_JUMP?"MOVING PRESS":
                    building==MOVING_DECK?"MOVING DECK":
                    building==COMPARING?"COMPARING RECORDINGS":
                    building==RETRYING?"TRYING RULE":"OPENING SCENE";
    int can_hold=inspect && !playing && !building && !v[27] && yard_moving_support(yard);
    uint32_t hold[2], moved[2];
    int edit_trial=v[27] && !pair.active;
    int held_trial=edit_trial && v[62] && yard_trial_hold(yard,hold,2);
    int moved_trial=edit_trial && yard_trial_jump(yard,moved,2);
    int32_t shift[5];
    int shifted=edit_trial && yard_trial_deck(yard,shift,5);
    int can_move=inspect && !playing && !live && !building && !v[27] && yard_fixed_decks(yard);
    return hud(width,height,v,playing,live,inspect,notice,job,completed,can_hold,
               held_trial?hold:NULL,jump_targets(),moved_trial?moved:NULL,
               can_move,&form,shifted?shift:NULL,pair.active?&pair:NULL);
}

// Contexts are unshared. Deleting one releases all of its GL resources.
// Never delete old object names in a replacement: their numbers may match.
// Return 1 for a replacement, 0 for rollback, -1 if neither is current.
static int recreate(int count) {
    void *candidate=SDL_GL_CreateContext(window);
    if (candidate) {
        SceneGL previous=scene;
        U program=overlay, vao=hud_vao, buffer=hud_vbo;
        int uniform=screen;
        scene=(SceneGL){0};
        overlay=hud_vao=hud_vbo=0;
        if (supported() && setup() && draw(count)) {
            SDL_GL_SetSwapInterval(swap_interval);
            SDL_GL_DeleteContext(context);
            context=candidate;
            return 1;
        }
        scene=previous;
        overlay=program;
        hud_vao=vao;
        hud_vbo=buffer;
        screen=uniform;
        SDL_GL_DeleteContext(candidate);
    }
    if (SDL_GL_MakeCurrent(window,context)) {
        fprintf(stderr,"Cannot rebind previous Gantry context: %s\n",SDL_GetError());
        return -1;
    }
    return 0;
}

static int paint(int count) {
    int requested=rebuild;
    rebuild=0;
    if (!requested && SDL_GL_GetCurrentContext()==context && draw(count)) return 1;
    int status=recreate(count);
    if (status!=0) return status>0;
    fprintf(stderr,"Gantry could not replace its OpenGL context. Trying the previous one.\n");
    return SDL_GL_GetCurrentContext()==context && draw(count);
}

static void tell(const char *message) {
    notice=message;
    expires=SDL_GetTicks64()+3000;
}

// Read through EOF, including one extra byte to reject oversized tapes.
// Restrict the dialog-free path to ordinary files. Never truncate a save.
static int read_recording(const char *path, int compare) {
    if (!path || !*path) return 0;
    uint8_t bytes[MAX_FILE+1];
    int fd=open(path,O_RDONLY|O_NONBLOCK|O_NOFOLLOW);
    if (fd<0) return 0;
    struct stat st;
    if (fstat(fd,&st) || !S_ISREG(st.st_mode)) { close(fd); return 0; }
    FILE *in=fdopen(fd,"rb");
    if (!in) { close(fd); return 0; }
    size_t n=fread(bytes,1,sizeof bytes,in);
    int ok=n<=MAX_FILE && !ferror(in) && feof(in);
    if (fclose(in) || !ok) return 0;
    return compare ? yard_compare(yard,bytes,n) : yard_prepare(yard,bytes,n);
}

static int load(const char *path) {
    return read_recording(path,0);
}

static const char *destination(void) {
    return save_path ? save_path : v[62] ? "gantry.gscn" : "gantry.gtry";
}

static int save_recording(const char *path, int original) {
    uint8_t bytes[MAX_FILE];
    int n=yard_save(yard,original,bytes,sizeof bytes);
    if (n<4 || n>MAX_FILE) return 0;
    // Both comparison formats use scene playback. Only the saved magic
    // identifies the format, independently for each side.
    if (!path) {
        int scene_file=!memcmp(bytes,"GSCN",4);
        if (!scene_file && memcmp(bytes,"GTRY",4)) return 0;
        if (original) path=scene_file?"gantry-source.gscn":"gantry-source.gtry";
        else path=scene_file?"gantry.gscn":"gantry.gtry";
    }
    if (!*path) return 0;
    int fd=open(path,O_WRONLY|O_CREAT|O_EXCL,0600);
    if (fd<0) return 0;
    int ok=write(fd,bytes,n)==n && !fsync(fd);
    return !close(fd) && ok;
}

static int save(const char *path) {
    return path && save_recording(path,0);
}

static int view(void) {
    return yard_view(yard,v,64,tiles,207);
}

// Read-only snapshot for the HUD and SDL wait policy.
static int schedule(uint64_t elapsed, int budget) {
    uint64_t transport[4];
    int n=yard_due(yard,elapsed,budget,transport,4);
    if (n<0) return -1;
    playing=transport[0];
    live=transport[1];
    jumps=transport[2];
    debt=transport[3];
    return n;
}

static int pause_player(void) {
    return yard_player(yard,PAUSE,0) && schedule(0,0)==0;
}

// Publication is the only point at which a candidate changes the view.
// A cancelled build leaves the previous run paused, including a live tail.
static int replacement(int kind, int status) {
    // A rejected file must leave the same paused selection whether it
    // fails during the read, during validation or after several updates.
    drag=building=0;
    if (!pause_player()) return 0;
    if (!status) {
        if (kind==STARTUP) {
            fprintf(stderr,"Unable to open recording: %s\n",open_path);
            return 0;
        }
        tell(kind==COMPARING?"COMPARE FAILED / RUN UNCHANGED":
             kind==OPENING?"OPEN FAILED / RUN UNCHANGED":
             kind==MOVING_DECK?"DECK REFUSED / RUN UNCHANGED":
             kind==MOVING_JUMP?"MOVE FAILED / RUN UNCHANGED":
             kind==HOLDING?"HOLD FAILED / RUN UNCHANGED":"RETRY FAILED / RUN UNCHANGED");
        return 1;
    }
    if (status>1) {
        building=kind;
        completed=status-2;
    } else {
        if (kind==COMPARING) {
            if (!read_pair(yard,&pair)) return 0;
            inspect=1;
        }
        if (!view()) return 0;
        // GTRY can publish immediately. A GSCN source must finish its
        // own pump before we even read the second recording.
        if (kind==STARTUP && compare_path)
            return replacement(COMPARING,read_recording(compare_path,1));
    }
    notice=NULL;
    if (status==1 && kind==OPENING) tell("OPENED RECORDING");
    return 1;
}

static int change(int op, int value) {
    if (value<0 || !yard_player(yard,op,value)) {
        tell("UNAVAILABLE AT THIS TICK");
        return 1;
    }
    if (op==DISCARD) {
        drag=0;
        pair.active=0;
    }
    notice=NULL;
    return schedule(0,0)==0 && view();
}

static void play_hint(void) {
    if (pair.active) tell("BACKSPACE TO RETURN TO A");
    else if (v[61] && !v[60] && v[24]<LIMIT) tell("END THEN P TO RESUME");
    else if (v[27]) tell("KEEP OR DISCARD TRIAL FIRST");
    else tell("R NEW RUN OR C TAKE CONTROL");
}

static int toggle(void) {
    int previous=v[0];
    if (!yard_player(yard,TOGGLE,0)) { play_hint(); return 1; }
    if (schedule(0,0)<0 || !view()) return 0;
    if (previous!=v[0]) notice=NULL;
    return 1;
}

static int form_key(int k) {
    if (k==ESC) {
        form.mask=0;
        drag=0;
    } else if (k==ENTER || k==KP_ENTER) {
        int32_t cm[3];
        if (!offsets(&form,cm)) return 1;
        int status=yard_shift_deck(yard,v[0],form.deck,cm[0],cm[1],cm[2]);
        if (!status) {
            form.error="DECK REFUSED / TRY NEW OFFSET";
            return 1;
        }
        form.mask=0;
        return replacement(MOVING_DECK,status);
    } else edit_field(&form,k);
    return 1;
}

static int trial(int kind, U action) {
    int status=yard_trial(yard,action,inspect);
    switch (status) {
    case -1: tell("KEEP OR DISCARD TRIAL FIRST"); break;
    case -2: tell("GRACE RANGE 0-8"); break;
    case -3: tell("PAUSE TO HOLD A DECK"); break;
    case -4: tell("NO HOLD AT THIS BOUNDARY"); break;
    case -5: tell("END RECORDING FIRST"); break;
    case -6: tell("PAUSE AND INSPECT A JUMP PRESS"); break;
    case -7: tell("NO MOVE FOR THIS INPUT"); break;
    default: return replacement(kind,status);
    }
    return 1;
}

static int key(int k) {
    int timing=k==KEY_Q || k==KEY_E;
    int rule=k==LBRACKET || k==RBRACKET;
    int replace=k==C || k==R || k==G || k==H || k==M || k==F9;
    if (pair.active) {
        if ((k>=KEY_1 && k<=KEY_4) || k==F) {
            inspect=1;
            pair.selected=k==F?1:k-KEY_1;
            int at=pair_boundary(&pair,pair.selected);
            if (at>=0) return change(SEEK,at);
            notice=NULL;
            return 1;
        }
        if (k==F5 || k==F6) {
            if (!save_recording(k==F6?save_source_path:save_path,k==F6))
                tell("SAVE FAILED / USE A NEW PATH");
            else tell(k==F6?"SAVED A ORIGINAL":"SAVED B VISIBLE");
            return 1;
        }
        if (replace || timing || rule || k==K || k==F10) {
            tell("READ ONLY / BACKSPACE TO EXIT");
            return 1;
        }
    }
    if (k==F10 && compare_path) {
        if (v[27]) tell("KEEP OR DISCARD TRIAL FIRST");
        else if (playing) tell("PAUSE TO COMPARE");
        else return replacement(COMPARING,read_recording(compare_path,1));
        return 1;
    }
    if (v[27] && replace) {
        tell("KEEP OR DISCARD TRIAL FIRST");
        return 1;
    }
    switch (k) {
    case SPACE:
        switch (yard_player(yard,JUMP,0)) {
        case 0: play_hint(); break;
        case 2: tell("RECORDING FULL"); break;
        }
        return schedule(0,0)==0;
    case P: return toggle();
    case LEFT: return change(SEEK,v[0]>0?v[0]-1:0);
    case RIGHT: return change(SEEK,v[0]<v[24]?v[0]+1:v[24]);
    case HOME: return change(SEEK,0);
    case END: return change(SEEK,v[24]);
    case L: return change(SEEK,v[27] && !pair.active?v[52]:v[30]);
    case J: return change(SEEK,v[27] && !pair.active?v[51]:v[29]);
    case F:
        if (v[28]>v[24]) tell("DIFFERENCE PAST TRIAL END");
        else return change(SEEK,v[28]);
        break;
    case C: return change(CONTROL,0);
    case R: return change(NEW_RUN,v[26]);
    case G: return change(DEMO,3);
    case I: inspect=!inspect; break;
    case KEY_Q: return trial(MOVING_JUMP,4);
    case KEY_E: return trial(MOVING_JUMP,5);
    case M:
        if (live) tell("END RECORDING FIRST");
        else if (playing) tell("PAUSE TO MOVE A DECK");
        else {
            form=deck_form(yard_fixed_decks(yard));
            if (!form.mask) tell("NO FIXED DECK AT THIS INPUT");
            else {
                inspect=1;
                drag=0;
                notice=NULL;
            }
        }
        break;
    case H: return trial(HOLDING,3);
    case LBRACKET: return trial(RETRYING,1);
    case RBRACKET: return trial(RETRYING,2);
    case BACKSPACE: return change(DISCARD,0);
    case K: return change(KEEP,0);
    case F5:
        if (save(destination())) {
            open_path=destination();
            tell("SAVED ACTIVE RUN");
        } else tell("SAVE FAILED / USE A NEW PATH");
        break;
    case F9:
        return replacement(OPENING,load(open_path?open_path:destination()));
    }
    return 1;
}

#ifdef GANTRY_DISPLAY_PROBE
static int displaying;
static int verify_boundary(void);
#endif

static int step(void) {
    U bits=held[W] | (held[S]<<1) | (held[A]<<2) | (held[D]<<3) |
           ((held[LSHIFT] || held[RSHIFT])<<5);
    int status=yard_step(yard,bits);
    if (!status || schedule(0,0)<0) return 0;
    if (status==2) { tell("INPUT REFUSED / RUN PAUSED"); return 1; }
    if (status==3) tell("RECORDING FULL");
    if (!view()) return 0;
#ifdef GANTRY_DISPLAY_PROBE
    if (displaying && !verify_boundary()) return 0;
#endif
    return 1;
}

// Observe every paid tick, even when several precede one SDL event.
static int advance(uint64_t now, int *budget) {
    int count=schedule(now-last,*budget);
    last=now;
    if (count<0) return 0;
    for (int i=0;i<count && playing;i++) {
        --*budget;
        if (!step()) return 0;
    }
    return 1;
}

enum { ORBIT=1, SCRUB };

static int hud_unit(int position, int logical, int pixels, int scale) {
    return (int64_t)position*pixels/logical/scale;
}

static int pointer(Event e) {
    if (e.type==WHEEL) {
        camera[2]=fminf(24,fmaxf(2,camera[2]+(e.wheel.flipped?.5f:-.5f)*e.wheel.y));
        return 1;
    }
    if (e.type!=MOTION && e.mouse.button!=1) return 1;
    if (e.type==MOUSEUP) { drag=0; return 1; }
    if (e.type==MOTION && !drag) return 1;
    int w,h;
    SDL_GetWindowSize(window,&w,&h);
    if (w<=0 || h<=0 || !drawable()) return 1;
    Layout s=layout(width,height);
    int px=e.type==MOTION?e.motion.x:e.mouse.x;
    int x=hud_unit(px,w,width,s.scale);
    if (e.type==MOUSEDOWN) {
        int y=hud_unit(e.mouse.y,h,height,s.scale);
        if (y>=s.base) {
            if (form.mask || y>=s.base+22) return 1;
            if (x>=16 && x<32) return toggle();
            if (x<s.left-6 || x>s.right+6) return 1;
            drag=SCRUB;
        } else if (e.mouse.clicks==2) { reset_camera(); return 1; }
        else { drag=ORBIT; return 1; }
    }
    if (drag==ORBIT) {
        camera[0]=remainderf(camera[0]+e.motion.dx*6.f/w,6.2831853f);
        camera[1]=fmaxf(-1.4f,fminf(1.4f,camera[1]+e.motion.dy*3.f/h));
    } else if (drag==SCRUB && s.right>s.left) {
        int span=s.right-s.left;
        int at=x<s.left?0:x>s.right?v[24]:((int64_t)(x-s.left)*v[24]+span/2)/span;
        return change(SEEK,at);
    }
    return 1;
}

static int quit;
static int dispatch(Event e) {
    int down=e.type==KEYDOWN;
    if (e.type==QUIT) quit=1;
    if (down && e.key.scan==F8) {
        if (!e.key.repeat) rebuild=1;
        return 1;
    }
    if (e.type==WINDOW && e.window.event==FOCUS_LOST) {
        memset(held,0,sizeof held);
        drag=0;
        if (!pause_player()) return 0;
    }
    if (e.type==KEYUP && (unsigned)e.key.scan<sizeof held) held[e.key.scan]=0;
    if (form.mask && e.type==TEXTINPUT) edit_text(&form,e.text.value);
    if (form.mask && down) return e.key.repeat ? 1 : form_key(e.key.scan);
    if (building) {
        if (down && e.key.scan==ESC && !e.key.repeat) {
            if (!yard_cancel(yard)) return 0;
            tell(building==HOLDING?"HOLD CANCELLED / RUN UNCHANGED":"CANCELLED / RUN UNCHANGED");
            building=0;
        }
        return 1;
    }
    if (down) {
        int k=e.key.scan;
        if (k==ESC && !e.key.repeat) quit=1;
        if ((unsigned)k<sizeof held) held[k]=1;
        if (!e.key.repeat || k==LEFT || k==RIGHT) return key(k);
    }
    if (e.type>=MOTION && e.type<=WHEEL) return pointer(e);
    return 1;
}

// Recovery must consume the deferred event before later releases or focus changes.
static Event deferred;
static int next_event(Event *e) {
    if (!deferred.type) return SDL_PollEvent(e);
    *e=deferred;
    deferred.type=0;
    return 1;
}

static int pump(void) {
    Event e;
    int budget=8;
    for (int i=0;i<256;i++) {
        if (!next_event(&e)) return advance(SDL_GetTicks64(),&budget);
        uint64_t now=SDL_GetTicks64();
        U age=(U)now-e.key.time;
        if (!advance(age<now-last?now-age:last,&budget)) return 0;
        // Losing focus during graphics recovery can pause with a backlog.
        // Leave that debt for resume without blocking the resume event.
        if (playing && debt>=1000) { deferred=e; return 1; }
        if (!dispatch(e)) return 0;
        if (quit) return 1;
    }
    return 1;
}

static int update(void) {
    if (!pump()) return 0;
    if (!building || quit) return 1;
    return replacement(building,yard_pump(yard,BUILD_BUDGET));
}

// With no working renderer, stop charging elapsed time. Keep the pending
// simulation input and fractional debt intact. Ignore blind edits and wait
// for a deliberate retry instead of allocating a new context every frame.
static int wait_for_graphics(void) {
    uint64_t blocked=SDL_GetTicks64();
    fprintf(stderr,"Gantry graphics unavailable. F8 retries, Esc exits.\n");
    memset(held,0,sizeof held);
    drag=0;
    for (;;) {
        Event e;
        if (!next_event(&e)) { SDL_Delay(15); continue; }
        int down=e.type==KEYDOWN && !e.key.repeat;
        if (e.type==WINDOW && e.window.event==FOCUS_LOST && !pause_player()) return 0;
        if (e.type==QUIT || (down && e.key.scan==ESC)) { quit=1; return 1; }
        if (down && e.key.scan==F8 && drawable()) {
            int count=prepare();
            if (!scene_fits(sizeof frame/sizeof *frame,count)) return 0;
            rebuild=1;
            if (paint(count)) {
                last+=SDL_GetTicks64()-blocked;
                return 1;
            }
        }
    }
}

static int run(void) {
    last=SDL_GetTicks64();
    while (!quit) {
        if (!update()) return 0;
        if (quit) break;
        if (drawable()) {
            int count=prepare();
            if (!scene_fits(sizeof frame/sizeof *frame,count)) return 0;
            if (!paint(count) && !wait_for_graphics()) return 0;
            if (!quit) SDL_GL_SwapWindow(window);
        }
        SDL_Delay(playing?1:15);
    }
    return 1;
}

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr,"Gantry check failed at line %d: %s\n",__LINE__,#expr); return 0; \
} } while (0)

// Use real SDL queuing and dispatch with a synthetic clock for tick assertions.
static int send(Event event) {
    // A synthetic window ID distinguishes our event from user input.
    event.key.id=UINT32_MAX;
    CHECK(SDL_PushEvent(&event)==1);
    Event e;
    int seen=0;
    for (int i=0;i<256 && SDL_PollEvent(&e);i++) {
        if (e.type!=event.type || e.key.id!=UINT32_MAX) continue;
        seen=1;
        CHECK(dispatch(e));
    }
    return seen && !quit;
}

static int press(int k) {
    return send((Event){.key={.type=KEYDOWN,.scan=k}}) &&
           send((Event){.key={.type=KEYUP,.scan=k}});
}

// Translate only the presentation snapshot. The player must give the
// same image near both grid limits, including the ghost and diagnostics.
static int translated_frame(int sign, int count, const uint8_t *reference) {
    int32_t origin[]={sign*1792012345,-sign*1799000431,sign*1794000997};
    int32_t actor[24], course[207];
    memcpy(actor,v,sizeof actor);
    memcpy(course,tiles,sizeof course);
    for (int axis=0;axis<3;axis++) {
        actor[4+axis]+=origin[axis];
        actor[7+axis]+=origin[axis];
        if (actor[10]) actor[11+axis]+=origin[axis];
        for (int j=0;j<207;j+=9) if (course[j]) {
            course[j+3+axis]+=origin[axis];
            course[j+6+axis]+=origin[axis];
        }
    }
    CHECK(art_frame_at(actor,24,course,207,camera,4,origin,3,frame,655392)==count);
    CHECK(draw(count));
    size_t size=(size_t)width*height*4;
    uint8_t *pixels=malloc(size);
    CHECK(pixels);
    glReadPixels(0,0,width,height,RGBA,UNSIGNED_BYTE,pixels);
    int same=!glGetError() && !memcmp(reference,pixels,size);
    free(pixels);
    CHECK(same);
    return 1;
}

static int capture(const char *prefix, const char *name) {
    static uint8_t pixels[1280*720*4];
    CHECK(drawable() && width>=920 && height>=560 && width<=1280 && height<=720);
    int count=prepare();
    CHECK(draw(count));
    glReadPixels(0,0,width,height,RGBA,UNSIGNED_BYTE,pixels);
    CHECK(!glGetError());
    // Keep a transient HUD notice from expiring between readbacks.
    uint64_t expiry=expires;
    expires=UINT64_MAX;
    int matched=translated_frame(1,count,pixels) && translated_frame(-1,count,pixels);
    expires=expiry;
    CHECK(matched);
    printf("Matched both grid placements for %s (%d vertices)\n",name,count);
    // The first bar of the yellow Gantry mark must survive HUD composition.
    int scale=layout(width,height).scale;
    uint8_t *logo=pixels+4*((height-1-20*scale)*width+18*scale);
    CHECK(logo[0]>245 && logo[1]>210 && logo[2]<115);
    if (!strcmp(name,"start")) {
        // Check the courier and deck inside the scene. A working HUD over
        // an otherwise clear framebuffer must fail even without a capture.
        int orange=0, teal=0;
        for (int y=130;y<574;y++) for (int x=340;x<941;x++) {
            const uint8_t *rgb=pixels+4*((height-1-y)*width+x);
            orange+=rgb[0]>=205 && rgb[1]<105 && rgb[2]<75;
            teal+=rgb[0]<70 && rgb[1]>110 && rgb[1]>rgb[2]-25 && rgb[2]>75;
        }
        CHECK(orange>500 && teal>1000);
    }
    if (!prefix) return 1;
    char path[4096];
    int len=snprintf(path,sizeof path,"%s-%s.ppm",prefix,name);
    CHECK(len>0 && (size_t)len<sizeof path);
    FILE *out=fopen(path,"wbx");
    CHECK(out);
    fprintf(out,"P6\n%d %d\n255\n",width,height);
    for (int y=height-1;y>=0;y--) {
        uint8_t row[1280*3];
        for (int x=0;x<width;x++) memcpy(row+3*x,pixels+4*(y*width+x),3);
        fwrite(row,3,width,out);
    }
    int ok=!ferror(out);
    return !fclose(out) && ok;
}

// Compare each presented view with an independent selection of the
// boundary due at this timestamp, including frames with no new tick.
static int replay_rates(void) {
    const int rates[]={30,60,144};
    uint64_t reference=yard_new();
    CHECK(reference && yard_command(reference,EDIT,4));
    int32_t info[64], scene_tiles[207];
    for (int r=0;r<3;r++) {
        CHECK(change(SEEK,0) && !v[0] && toggle());
        last=0;
        for (int frame_no=1;playing && frame_no<=22*rates[r];frame_no++) {
            int budget=8;
            uint64_t ms=frame_no*1000/rates[r];
            CHECK(advance(ms,&budget));
            int expected=ms*60/1000;
            if (expected>1286) expected=1286;
            CHECK(v[0]==expected && yard_command(reference,SEEK,expected));
            CHECK(yard_view(reference,info,64,scene_tiles,207));
            CHECK(!memcmp(info,v,sizeof info) && !memcmp(scene_tiles,tiles,sizeof tiles));
        }
        CHECK(!playing && v[0]==1286 && v[1]==31 && v[2]==3);
    }
    yard_drop(reference);
    return 1;
}

// Both demo formats reject input 36 at boundary 37. Moving the press
// earlier changes boundary 36, while J still selects the original miss.
static int jump_probe(const char *prefix) {
    uint32_t moved[2];
    int32_t miss[64], before[207];
    CHECK(view() && v[0]==37 && v[33]==3 && jump_targets()==3);
    memcpy(miss,v,sizeof miss);
    memcpy(before,tiles,sizeof before);
    CHECK(press(I) && press(KEY_Q) && !building && !v[27] && press(I));
    CHECK(press(P) && press(KEY_E) && playing && !building && !v[27] && press(P));
    CHECK(press(LEFT) && press(KEY_Q) && !building && !v[27] && press(J));
    CHECK(capture(prefix,miss[62]?"scene-jump-ready":"jump-ready") && press(KEY_Q));
    if (miss[62]) {
        CHECK(building==MOVING_JUMP && update() && building && completed==480);
        CHECK(!yard_trial_jump(yard,moved,2) && capture(prefix,"jump-progress"));
        CHECK(press(KEY_E) && press(ESC) && !building && !quit && view());
        CHECK(!memcmp(miss,v,sizeof miss) && !memcmp(before,tiles,sizeof before));
        CHECK(press(KEY_Q) && update() && update() && building && update());
    }
    CHECK(!building && v[27] && v[26]==3 && v[28]==36 && v[60]==3 && v[24]==1286);
    CHECK(yard_trial_jump(yard,moved,2) && moved[0]==36 && moved[1]==35);
    CHECK(press(F) && v[0]==36 && v[33]==1 && (v[31]&16) && !jump_targets());
    CHECK(capture(prefix,miss[62]?"scene-jump-trial":"jump-trial"));
    CHECK(press(KEY_E) && press(H) && press(C) && press(RBRACKET) && !building);
    CHECK(!live && v[26]==3 && !v[61] && yard_trial_jump(yard,moved,2));
    CHECK(press(J) && v[0]==37 && !(v[31]&16) && press(BACKSPACE));
    CHECK(!memcmp(miss,v,sizeof miss) && !memcmp(before,tiles,sizeof before));
    CHECK(!yard_trial_jump(yard,moved,2));
    return 1;
}

typedef struct {
    int32_t info[64], layout[207];
    uint64_t transport[4];
    int lengths[2];
    uint8_t tape[2][MAX_FILE];
    float camera[4];
} RecoveryState;

static int recovery_state(RecoveryState *s) {
    memset(s,0,sizeof *s);
    CHECK(yard_view(yard,s->info,64,s->layout,207) && s->info[27]);
    CHECK(!yard_due(yard,0,0,s->transport,4));
    CHECK(s->transport[0]==(U)playing && s->transport[1]==(U)live &&
          s->transport[2]==(U)jumps && s->transport[3]==debt);
    for (int i=0;i<2;i++) {
        s->lengths[i]=yard_save(yard,i,s->tape[i],MAX_FILE);
        CHECK(s->lengths[i]>0 && s->lengths[i]<=MAX_FILE);
    }
    memcpy(s->camera,camera,sizeof camera);
    return 1;
}

static int retry_graphics(void) {
    Event retry={.key={.type=KEYDOWN,.scan=F8}};
    // A failed retry must terminate the test, never wait for a user.
    Event stop={.type=QUIT}, e;
    CHECK(SDL_PushEvent(&retry)==1 && SDL_PushEvent(&stop)==1);
    CHECK(wait_for_graphics() && !quit);
    CHECK(SDL_PollEvent(&e) && e.type==QUIT);
    // Finish the SDL poll batch before the next synthetic event.
    for (int i=0;i<256 && SDL_PollEvent(&e);i++) {}
    return 1;
}

static int recovery_focus(void) {
    Event focus={.window={.type=WINDOW,.event=FOCUS_LOST}};
    for (int i=0;i<2;i++) {
        CHECK(press(R) && playing && live && schedule(400,0)==0 && debt==24000);
        Event keydown={.key={.type=KEYDOWN,.scan=i?P:W}};
        Event release=keydown;
        release.type=KEYUP;
        last=SDL_GetTicks64();
        CHECK(SDL_PushEvent(&keydown)==1 && pump() && deferred.type==KEYDOWN && v[0]==8);
        uint64_t backlog=debt;
        CHECK(SDL_PushEvent(&release)==1 && SDL_PushEvent(&focus)==1 && retry_graphics());
        CHECK(!deferred.type && !playing && live && v[0]==8 && debt==backlog);
        Event resume={.key={.type=KEYDOWN,.scan=P}};
        CHECK(SDL_PushEvent(&resume)==1 && pump() && playing && v[0]==16 && !held[W]);
        CHECK(send((Event){.key={.type=KEYUP,.scan=P}}));
    }
    CHECK(pause_player());
    Event stop={.type=QUIT};
    rebuild=1;
    CHECK(SDL_PushEvent(&stop)==1 && run() && quit && rebuild);
    quit=rebuild=0;
    Event e;
    for (int i=0;i<256 && SDL_PollEvent(&e);i++) {}
    return 1;
}

static int check_recovery(uint8_t *pixels, size_t size) {
    RecoveryState before, after;
    int count=prepare();
    CHECK(draw(count) && recovery_state(&before));
    glReadPixels(0,0,width,height,RGBA,UNSIGNED_BYTE,pixels);
    CHECK(!glGetError());
    for (int pass=0;pass<4;pass++) {
        uintptr_t old=(uintptr_t)context;
        if (!pass) {
            // Reject after creating both shader programs and all buffers.
            CHECK(!recreate(0) && (uintptr_t)context==old && SDL_GL_GetCurrentContext()==context);
            CHECK(draw(prepare()));
        } else {
            if (pass==1) CHECK(press(F8) && rebuild && paint(prepare()));
            if (pass==2) {
                CHECK(!SDL_GL_MakeCurrent(NULL,NULL) && !SDL_GL_GetCurrentContext());
                CHECK(paint(prepare()));
            }
            if (pass==3) CHECK(retry_graphics());
            CHECK((uintptr_t)context!=old && SDL_GL_GetCurrentContext()==context);
        }
        CHECK(recovery_state(&after) && !memcmp(&before,&after,sizeof before));
        CHECK(size==(size_t)width*height*4);
        glReadPixels(0,0,width,height,RGBA,UNSIGNED_BYTE,pixels+size);
        CHECK(!glGetError() && !memcmp(pixels,pixels+size,size));
    }
    printf("Matched both recordings, transport, view, tiles and RGBA at %d after context recovery\n",
           before.info[0]);
    return 1;
}

static int recovery_probe(void) {
    CHECK(drawable() && width<=1280 && height<=720);
    size_t size=(size_t)width*height*4;
    uint8_t *pixels=malloc(size*2);
    CHECK(pixels);
    uint64_t expiry=expires;
    expires=UINT64_MAX;
    int ok=check_recovery(pixels,size);
    expires=expiry;
    free(pixels);
    return ok;
}

static int trial_clock(void) {
    for (int manual=0;manual<=1;manual++) {
        int budget=8, start=manual?0:3;
        CHECK(press(R) && advance(last+(manual?10:60),&budget) && v[0]==start);
        CHECK(press(SPACE) && press(P) && live && !playing && jumps==1 && debt==600);
        if (manual) {
            CHECK(press(C) && playing && live && v[61] && !debt && !jumps);
            CHECK(step() && !v[31] && press(SPACE) && press(SPACE) && jumps==2);
            CHECK(recovery_probe());
            CHECK(step() && v[31]==16 && jumps==1);
        } else {
            CHECK(press(RBRACKET) && v[27] && !live && !jumps && !debt);
            CHECK(press(HOME) && press(RBRACKET) && v[26]==5 && !v[0]);
            CHECK(send((Event){.mouse={.type=MOUSEDOWN,.button=1,.x=586,.y=508}}) && drag==SCRUB);
        }
        CHECK(press(BACKSPACE) && !v[27] && !playing && !drag);
        CHECK(send((Event){.motion={.type=MOTION,.x=254,.y=508}}));
        CHECK(send((Event){.mouse={.type=MOUSEUP,.button=1}}));
        CHECK(v[0]==start && v[24]==start && live && debt==600 && jumps==1);
        CHECK(press(P) && advance(last+7,&budget) && v[0]==start+1 && v[31]==16);
        CHECK(!jumps && debt==20 && press(P));
    }
    CHECK(press(RBRACKET) && press(K) && !playing && !live && !debt && !jumps);
    CHECK(press(C) && press(BACKSPACE) && !live && !debt && !jumps);
    return 1;
}

static int probe(const char *prefix) {
    CHECK(width==1280 && height==720 && v[24]==91 && v[25]==1286 && !playing);
    CHECK(!save(NULL) && !load(NULL));
    CHECK(capture(prefix,"start"));
    CHECK(press(END) && v[0]==91 && capture(prefix,"fall"));
    CHECK(press(I) && inspect && press(J) && v[0]==37 && v[33]==3);
    CHECK(capture(prefix,"miss") && jump_probe(prefix));
    CHECK(press(RBRACKET) && v[26]==4 && press(KEY_E) && !building);
    uint32_t moved[2];
    CHECK(yard_trial_jump(yard,moved,2) && moved[0]==36 && moved[1]==37);
    CHECK(v[26]==4 && v[28]==33 && press(BACKSPACE) && v[0]==37 && !v[27]);
    CHECK(press(L) && v[0]==32 && v[15]);
    CHECK(send((Event){.mouse={.type=MOUSEDOWN,.button=1,.x=500,.y=300}}));
    CHECK(send((Event){.motion={.type=MOTION,.dx=367,.dy=-206}}));
    CHECK(send((Event){.mouse={.type=MOUSEUP,.button=1}}));
    CHECK(send((Event){.wheel={.type=WHEEL,.y=-1}}));
    CHECK(camera[1]<0 && camera[2]==8 && capture(prefix,"below"));
    CHECK(send((Event){.mouse={.type=MOUSEDOWN,.button=1,.clicks=2,.x=500,.y=300}}));
    CHECK(camera[1]==.4f && press(RIGHT) && v[48] && press(LEFT) && v[0]==32);
    CHECK(press(RBRACKET) && v[27] && v[24]==1286 && v[60]==3);
    CHECK(press(F) && v[0]==v[28] && press(J) && v[33]==1);
    CHECK(press(P));
    int budget=8;
    CHECK(advance(300,&budget) && debt==10000 && v[0]==45);
    budget=12;
    CHECK(advance(310,&budget) && v[0]==55 && debt==600 && press(P));
    CHECK(advance(1200,&budget) && debt==600 && press(P) && advance(1207,&budget));
    CHECK(v[0]==56 && debt==20 && press(P) && v[10] && capture(prefix,"trial"));
    CHECK(send((Event){.wheel={.type=WHEEL,.y=-1}}) && camera[2]==8);
    CHECK(recovery_probe());
    CHECK(send((Event){.wheel={.type=WHEEL,.y=1}}) && camera[2]==7.5f);
    CHECK(change(SEEK,120) && v[1]==1 && tiles[15*9]==16 && capture(prefix,"collected"));
    Layout retina=layout(1920,1200);
    CHECK(hud_unit(586,960,1920,retina.scale)==mark(retina,643,1286));
    CHECK(hud_unit(508,600,1200,retina.scale)==retina.base+12);
    SDL_SetWindowSize(window,960,600);
    CHECK(send((Event){.mouse={.type=MOUSEDOWN,.button=1,.x=254,.y=508}}) && !v[0]);
    CHECK(send((Event){.motion={.type=MOTION,.x=586,.y=508}}) && v[0]==643);
    CHECK(send((Event){.motion={.type=MOTION,.x=950,.y=508}}) && v[0]==1286);
    CHECK(send((Event){.mouse={.type=MOUSEUP,.button=1}}));
    CHECK(width==960 && height==600 && v[1]==31 && v[2]==3 && capture(prefix,"exit"));
    CHECK(press(BACKSPACE) && v[0]==32 && v[24]==91 && !v[27]);
    CHECK(press(C) && playing && live && v[61] && press(RBRACKET) && v[26]==3);
    CHECK(press(R) && press(G) && v[61] && v[0]==32);
    CHECK(send((Event){.key={.type=KEYDOWN,.scan=W}}));
    CHECK(press(SPACE) && send((Event){.key={.type=KEYDOWN,.scan=SPACE,.repeat=1}}));
    CHECK(step() && v[31]==17 && press(P) && press(KEY_Q) && v[61] && !jump_targets());
    CHECK(press(P) && step() && v[31]==1);
    CHECK(send((Event){.key={.type=KEYUP,.scan=W}}));
    CHECK(press(LEFT) && !live && press(END) && v[0]==34);
    CHECK(press(P) && live && step() && v[0]==35 && v[61]);
    CHECK(press(BACKSPACE) && !v[27] && v[0]==32 && v[24]==91);
    CHECK(press(C) && step() && step());
    CHECK(press(K) && v[24]==34 && !v[27] && !playing);
    CHECK(press(HOME) && press(P));
    budget=60;
    CHECK(advance(2207,&budget) && !playing && v[0]==34 && v[24]==34);
    CHECK(press(SPACE) && notice && press(P) && playing && !v[0] && !notice);
    CHECK(press(R) && live && !v[0] && !v[24]);
    CHECK(press(SPACE) && press(SPACE) && step() && v[31]==16);
    CHECK(step() && v[31]==16 && step() && !v[31]);
    CHECK(press(SPACE) && step() && press(P) && live && !jump_targets());
    CHECK(press(KEY_Q) && !v[27] && live && !playing);
    CHECK(trial_clock() && recovery_focus());
    CHECK(press(G) && !playing);
    CHECK(press(RBRACKET) && replay_rates() && press(K));
    CHECK(press(LBRACKET) && v[24]==91 && press(BACKSPACE) && v[2]==3);
    puts("SDL keys, orbit, scrub, resize, replay, trial, clock and GL readback passed");
    return 1;
}

static int file_test(const char *export_path, const char *import_path) {
    char tmp[]="/tmp/gantry.XXXXXX";
    CHECK(mkdtemp(tmp));
    char path[64];
    snprintf(path,sizeof path,"%s/test.gtry",tmp);
    save_path=path;
    int ok=press(F5) && open_path==path && press(G) && !save(path) && press(F9) &&
           v[0]==0 && v[24]==1286 && v[26]==4 && press(END) &&
           !truncate(path,16) && press(F9) && view() && v[0]==1286 && v[2]==3;
    save_path=export_path;
    open_path=import_path;
    unlink(path);
    rmdir(tmp);
    CHECK(ok);
    puts("Exclusive save, reopen and invalid file rollback passed");
    if (export_path) {
        CHECK(save(export_path));
        puts("Exported grace 4 demo, 1286 controls");
    }
    if (import_path) {
        int status=load(import_path);
        for (int i=0;status>1 && i<LIMIT/BUILD_BUDGET;i++)
            status=yard_pump(yard,BUILD_BUDGET);
        CHECK(status==1 && view() && v[0]==0);
        CHECK(yard_command(yard,SEEK,v[24]) && view());
        printf("Imported grace %d controls %d end %d result %s cell mask %d\n",
               v[26],v[25],v[0],result[v[2]],v[1]);
    }
    return 1;
}

#include "scene_probe.h"
#include "pair_probe.h"

static double cpu_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID,&ts);
    return ts.tv_sec*1000.+ts.tv_nsec/1e6;
}

enum { WARM=60, TICKS=1286, INTERVAL=120, SAMPLES=TICKS-WARM };

typedef struct { double tick, prep, cpu, wall, render; } Timing;

static int compare_time(const void *a, const void *b) {
    double x=*(const double *)a, y=*(const double *)b;
    return (x>y)-(x<y);
}

static void report(const char *name, double *values, int n) {
    double sum=0;
    for (int i=0;i<n;i++) sum+=values[i];
    qsort(values,n,sizeof *values,compare_time);
    printf("  %-18s n %4d mean %8.4f p50 %8.4f p95 %8.4f p99 %8.4f max %8.4f ms\n",
           name,n,sum/n,values[(n-1)/2],values[(95*n-1)/100],values[(99*n-1)/100],values[n-1]);
}

static void timings(const Timing *rows, int timed) {
    const char *names[]={"tick+view CPU","scene prep CPU","frame CPU","frame wall","GL scene+HUD"};
    const char *groups[]={"all","ordinary","checkpoint"};
    for (int group=0;group<3;group++) {
        printf("%s frames\n",groups[group]);
        for (int col=0;col<4+timed;col++) {
            double values[SAMPLES];
            int n=0;
            for (int i=0;i<SAMPLES;i++) {
                int checkpoint=(i+WARM+1)%INTERVAL==0;
                if (group && checkpoint!=group-1) continue;
                Timing r=rows[i];
                double sample[]={r.tick,r.prep,r.cpu,r.wall,r.render};
                values[n++]=sample[col];
            }
            report(names[col],values,n);
        }
    }
}

static int benchmark(void) {
    enum { SEEKS=600 };
    uint8_t demo[MAX_FILE];
    CHECK(width==1280 && height==720 && yard_save(yard,0,demo,sizeof demo)==1314);
    CHECK(change(DEMO,4) && v[24]==TICKS && change(SEEK,TICKS));
    CHECK(v[1]==31 && v[2]==3);
    int32_t expected[24];
    memcpy(expected,v,sizeof expected);
    uint64_t start=SDL_GetPerformanceCounter();
    for (int i=0;i<SEEKS;i++) {
        int at=120*(1+i%10);
        CHECK(yard_command(yard,SEEK,at) && view() && v[0]==at);
    }
    double ms=1000./SDL_GetPerformanceFrequency();
    printf("%d seeks to boundaries 120..1200 + view: %.3f ms/seek wall\n",
           SEEKS,(SDL_GetPerformanceCounter()-start)*ms/SEEKS);
    CHECK(change(NEW_RUN,4));
    int bits=0;
    U query=0;
    glGetQueryiv(TIME_ELAPSED,QUERY_COUNTER_BITS,&bits);
    if (bits>=32) glGenQueries(1,&query);
    Timing rows[SAMPLES];
    unsigned long long scene_vertices=0;
    for (int i=0;i<TICKS;i++) {
        int b=demo[24+i];
        held[W]=b&1;
        held[S]=(b>>1)&1;
        held[A]=(b>>2)&1;
        held[D]=(b>>3)&1;
        held[LSHIFT]=(b>>5)&1;
        if (b&16) CHECK(press(SPACE));
        start=SDL_GetPerformanceCounter();
        double a=cpu_ms();
        CHECK(step());
        double t=cpu_ms();
        int vertices=prepare();
        double p=cpu_ms();
        if (query) glBeginQuery(TIME_ELAPSED,query);
        CHECK(draw(vertices));
        if (query) glEndQuery(TIME_ELAPSED);
        SDL_GL_SwapWindow(window);
        glFinish();
        uint64_t stop=SDL_GetPerformanceCounter(), ns=0;
        double c=cpu_ms();
        if (query) glGetQueryObjectui64v(query,QUERY_RESULT,&ns);
        if (i>=WARM) {
            scene_vertices+=vertices;
            rows[i-WARM]=(Timing){t-a,p-t,c-a,(stop-start)*ms,ns/1e6};
        }
    }
    if (query) glDeleteQueries(1,&query);
    CHECK(!memcmp(expected,v,sizeof expected) && v[0]==TICKS && !glGetError());
    printf("%dx%d, grace 4, %d warm + %d live ticks, cell mask %d\n",width,height,WARM,SAMPLES,v[1]);
    printf("Scene stream: %llu vertices, %llu bytes after warmup\n",scene_vertices,scene_vertices*40);
    if (!query) puts("GL_TIME_ELAPSED unavailable");
    timings(rows,query!=0);
    return 1;
}

static int initial_width=1280, initial_height=720;
#ifdef GANTRY_DISPLAY_PROBE
#include "bench/display_probe.h"
#include "bench/soak_probe.h"
#endif

int main(int argc, char **argv) {
    U flags=OPENGL|RESIZABLE|HIGHDPI;
#ifdef GANTRY_DISPLAY_PROBE
    int soak=0;
    if (argc==3 && !strcmp(argv[1],"--soak-1080p")) {
        long n=strtol(argv[2],NULL,10);
        if (n>0 && n<=28800 && argv[2][strspn(argv[2],"0123456789")]==0) soak=(int)n;
    }
    if (soak || (argc==2 && !strcmp(argv[1],"--display-1080p"))) {
        initial_width=1920;
        initial_height=1080;
        displaying=1;
    } else displaying=argc==2 && !strcmp(argv[1],"--display-probe");
    if (!displaying) {
        fprintf(stderr,"usage: gantry-display --display-probe | --display-1080p | --soak-1080p SECONDS\n");
        return 2;
    }
    if (!display_deadline()) return 1;
    flags=OPENGL;
#else
    const int displaying=0;
#endif
    int test=argc>=2 && !strcmp(argv[1],"--test");
    int scene_test=argc>=2 && !strcmp(argv[1],"--test-scene");
    int pair_test=argc>=2 && !strcmp(argv[1],"--test-pair");
    int bench=argc==2 && !strcmp(argv[1],"--bench");
    const char *prefix=NULL, *reject=NULL;
    int interactive=!test && !scene_test && !pair_test && !bench && !displaying;
    int i=displaying?argc:(interactive?1:2);
    if ((test || scene_test || pair_test) && i<argc && strncmp(argv[i],"--",2)) prefix=argv[i++];
    for (;i<argc;i+=2) {
        if (i+1<argc && !strcmp(argv[i],"--open")) open_path=argv[i+1];
        else if (i+1<argc && !strcmp(argv[i],"--save")) save_path=argv[i+1];
        else if ((interactive || pair_test) && i+1<argc && !strcmp(argv[i],"--compare")) compare_path=argv[i+1];
        else if ((interactive || pair_test) && i+1<argc && !strcmp(argv[i],"--save-source")) save_source_path=argv[i+1];
        else if (pair_test && i+1<argc && !strcmp(argv[i],"--reject")) reject=argv[i+1];
        else break;
    }
    if (i<argc || (compare_path && !open_path) || ((pair_test || save_source_path) && !compare_path)) {
        fprintf(stderr,"usage: gantry [--open PATH [--compare PATH [--save-source PATH]]] [--save PATH]\n"
                       "       gantry --test [PREFIX] [--open PATH] [--save PATH] | --bench\n"
                       "       gantry --test-scene [PREFIX] --open PATH --save PATH\n"
                       "       gantry --test-pair [PREFIX] --open PATH --compare PATH [--save PATH] [--save-source PATH] [--reject PATH]\n");
        return 2;
    }
    int ok=0;
    yard=yard_new();
    if (!yard) goto end;
    if (!view() || SDL_Init(SDL_VIDEO) || SDL_GL_SetAttribute(GL_PROFILE,CORE) ||
        SDL_GL_SetAttribute(GL_MAJOR,3) || SDL_GL_SetAttribute(GL_MINOR,3) ||
        SDL_GL_SetAttribute(GL_RED_SIZE,8) || SDL_GL_SetAttribute(GL_GREEN_SIZE,8) ||
        SDL_GL_SetAttribute(GL_BLUE_SIZE,8) || SDL_GL_SetAttribute(GL_DEPTH_SIZE,24)) goto end;
    window=SDL_CreateWindow("Framewake | Gantry",CENTERED,CENTERED,initial_width,initial_height,flags);
    if (!window || !(context=SDL_GL_CreateContext(window))) goto end;
    // A single SDL pump can queue M, Tab and a minus before dispatch
    // opens the form. Only the form consumes the resulting text.
    SDL_StartTextInput();
    SDL_SetWindowMinimumSize(window,920,560);
    fprintf(stderr,"GL renderer: %s\n",glGetString(RENDERER));
    if (!supported()) {
        fprintf(stderr,"Requires OpenGL 3.3+ core, normalized RGB8+ and 24+ depth bits.\n");
        goto end;
    }
    swap_interval=interactive || displaying;
    SDL_GL_SetSwapInterval(swap_interval);
    reset_camera();
    if (setup() && (interactive || drawable())) {
        if (test) ok=probe(prefix) && file_test(save_path,open_path);
        else if (scene_test) ok=scene_probe(prefix);
        else if (pair_test) ok=pair_probe(prefix,reject);
        else if (bench) ok=benchmark();
#ifdef GANTRY_DISPLAY_PROBE
        else if (displaying) ok=soak?soak_probe(context,soak):display_probe(context,0);
#endif
        else if (!open_path || replacement(STARTUP,load(open_path))) ok=run();
    }
    if (SDL_GL_GetCurrentContext()!=context) goto end;
    scene_end(&scene);
    glDeleteBuffers(1,&hud_vbo);
    glDeleteVertexArrays(1,&hud_vao);
    glDeleteProgram(overlay);
    if (glGetError()) ok=0;
#ifdef GANTRY_DISPLAY_PROBE
    if (displaying && ok) {
        if (soak) soak_finish();
        else display_report();
        if (fflush(stdout) || ferror(stdout)) ok=0;
    }
#endif
end:
    if (!ok) fprintf(stderr,"Gantry failed. SDL: %s Blood: %d\n",SDL_GetError(),blood_last_trap_code());
    if (context) SDL_GL_DeleteContext(context);
    if (window) SDL_DestroyWindow(window);
    SDL_Quit();
    if (yard) yard_drop(yard);
    return !ok;
}
