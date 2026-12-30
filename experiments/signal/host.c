// Key and window events only. The game owns each recording and all draws.
#include "linux.h"

void SDL_SetWindowTitle(void *,const char *);
uint8_t SDL_EventState(U,int);
enum { EDIT_EXT=0x305, DROP_FILE=0x1000, DROP_TEXT=0x1001 };
static const char *modes[]={"Effect","Colour","Depth","Off"};
typedef struct {
    uint64_t id, since;
    U tick, start, end, focus, mode;
    int w,h,rejected_w,rejected_h;
    uint8_t label[32];
    bool left, playing, dirty, lost;
} Player;

static bool install(uint64_t id,bool enabled) {
    if (signal_install(id,enabled,NULL,0,message,sizeof message)) return true;
    require(!blood_last_trap_code(),"installation");
    fprintf(stderr,"Cannot change view. %s\n",message);
    return false;
}

static void choose(Player *p,U game) {
    U preset[3];
    require(signal_preset(game,preset,3),"preset");
    uint64_t id=signal_open(game,p->w,p->h);
    require(id && signal_seek(id,preset[0]),"recording");
    bool enabled=install(id,true);
    if (!enabled && !install(id,false)) {
        require(signal_close(id),"discard");
        require(p->id!=0,"first view");
        return;
    }
    int32_t state[280];
    require(signal_state(id,state,280),"state");
    if (p->id) require(signal_close(p->id),"switch");
    *p=(Player){.id=id,.tick=preset[0],.end=(U)state[1],.focus=preset[1],.left=preset[2],
                .w=p->w,.h=p->h,.dirty=true,.mode=enabled?0:3};
    require(signal_label(game,false,p->label,sizeof p->label)>0,"effect label");
}

static void seek(Player *p,U tick) {
    require(signal_seek(p->id,tick),"seek");
    p->tick=tick;
    p->dirty=true;
}

// SDL2 does not promise a reset event for a raw GL context. Allow a
// manual reset, including a second attempt if allocation failed.
static void reset(Player *p) {
    p->playing=false;
    if (!p->lost) require(signal_lost(p->id),"retire context");
    p->lost=true;
    drop_context();
    if (!create_context()) {
        fprintf(stderr,"Cannot restore GL 3.3 core. %s\n",SDL_GetError());
    } else if (!signal_resize(p->id,p->w,p->h,true,message,sizeof message)) {
        require(!blood_last_trap_code(),"restore");
        fprintf(stderr,"Cannot restore effect. %s\n",message);
    } else {
        SDL_GL_SetSwapInterval(1);
        p->lost=false;
        return;
    }
    SDL_SetWindowTitle(window,"Signal  |  Context lost. Press R to retry");
}

static bool key(Player *p,int scan) {
    if (scan==ESC) return false;
    if (p->lost && scan!=R) return true;
    p->dirty=true;
    p->rejected_w=0;
    switch(scan) {
        case R: reset(p); break;
        case KEY_1: case KEY_2: choose(p,(U)(scan-KEY_1)); break;
        case LEFT: p->playing=false; if (p->tick) seek(p,p->tick-1); break;
        case RIGHT: p->playing=false; if (p->tick<p->end) seek(p,p->tick+1); break;
        case HOME: case END: p->playing=false; seek(p,scan==HOME?0:p->end); break;
        case SPACE:
            if (p->tick==p->end) seek(p,0);
            p->start=p->tick;
            p->since=SDL_GetTicks64();
            p->playing=!p->playing;
            break;
        case M: if (p->mode!=3) p->left=!p->left; break;
        case TAB: {
            U next=(p->mode+1)%4;
            if ((next==3)==(p->mode==3) || install(p->id,next!=3)) p->mode=next;
            break;
        }
        case LBRACKET: if (p->focus>20) p->focus--; break;
        case RBRACKET: if (p->focus<100) p->focus++; break;
    }
    return true;
}

static void present(Player *p) {
    if (p->lost) { SDL_Delay(16); return; }
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    if (w<=0 || h<=0 || (SDL_GetWindowFlags(window)&MINIMIZED) ||
        (p->rejected_w==w && p->rejected_h==h)) {
        p->playing=false;
        SDL_Delay(16);
        return;
    }
    p->rejected_w=0;
    if (p->w!=w || p->h!=h) {
        if (!signal_resize(p->id,w,h,false,message,sizeof message)) {
            require(!blood_last_trap_code(),"resize");
            fprintf(stderr,"Cannot resize targets. %s\n",message);
            p->playing=false;
            p->rejected_w=w;
            p->rejected_h=h;
            SDL_SetWindowTitle(window,"Signal  |  Resize the window or press a key to retry");
            return;
        }
        p->w=w;
        p->h=h;
        p->dirty=true;
    }
    if (p->playing) {
        uint64_t tick=p->start+(SDL_GetTicks64()-p->since)*60/1000;
        if (tick>=p->end) { p->playing=false; tick=p->end; }
        if (tick!=p->tick) seek(p,(U)tick);
    }
    if (!p->dirty) { SDL_Delay(p->playing?1:8); return; }
    if (!signal_draw(p->id,p->focus/10.f,p->mode%3,p->left,message,sizeof message)) {
        require(!blood_last_trap_code(),"draw");
        fprintf(stderr,"Cannot draw. %s\n",message);
        p->playing=false;
        p->rejected_w=w;
        p->rejected_h=h;
        SDL_SetWindowTitle(window,"Signal  |  Draw failed. Press R to reset graphics");
        return;
    }
    SDL_GL_SwapWindow(window);
    char title[144];
    snprintf(title,sizeof title,"Signal  |  %s  |  Tick %u / %u  |  %s  |  Focus %.1f m",
             p->label,p->tick,p->end,modes[p->mode],p->focus/10.);
    SDL_SetWindowTitle(window,title);
    p->dirty=false;
}

int main(int argc,char **argv) {
    bool smoke=argc==2 && !strcmp(argv[1],"--smoke");
    if (argc!=1 && !smoke) { fprintf(stderr,"usage: signal [--smoke]\n"); return 2; }
    start(smoke?640:1280,smoke?360:720,smoke);
    // The viewer accepts no dropped files or text. Disable these events
    // before polling so SDL does not transfer an allocated string to us.
    const U unused[]={DROP_FILE,DROP_TEXT,EDIT_EXT};
    for (size_t i=0;i<sizeof unused/sizeof *unused;i++) {
        SDL_EventState(unused[i],0);
        if (smoke) require(!SDL_EventState(unused[i],-1),"disabled text events");
    }
    SDL_GL_SetSwapInterval(1);
    SDL_SetWindowMinimumSize(window,320,180);
    Player p={.w=smoke?640:1280,.h=smoke?360:720};
    choose(&p,0);
    bool run=true;
    const int keys[]={RIGHT,M,TAB,TAB,TAB,R,TAB,KEY_2,LEFT,LBRACKET,RBRACKET,HOME,END,R,ESC};
    int at=0;
    while (run) {
        Event e;
        while (SDL_PollEvent(&e)) {
            if (e.type==QUIT) run=false;
            if (e.type==WINDOW) {
                if (e.window.event==FOCUS_LOST) p.playing=false;
                p.dirty=true;
            }
            if (e.type==KEYDOWN && (!e.key.repeat || e.key.scan==LEFT || e.key.scan==RIGHT))
                run=key(&p,e.key.scan);
            if (!run) break;
        }
        if (!run) break;
        present(&p);
        if (smoke) {
            require(at<(int)(sizeof keys/sizeof keys[0]),"key input");
            e=(Event){.key={.type=KEYDOWN,.scan=keys[at++]}};
            require(SDL_PushEvent(&e)==1,"inject key");
        }
    }
    if (smoke) require(p.tick==351 && p.mode==0 && p.left && !p.dirty && !p.lost,"dock");
    require(signal_close(p.id),"close");
    teardown();
    return 0;
}
