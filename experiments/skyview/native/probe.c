// Test-only translation unit. Keep the SDL event queue, the Blood main
// loop and the GL draws intact. Set elapsed time and capture before swap.
#define SDL_GL_SwapWindow capture
#define SDL_PollEvent stamped_poll
#define SDL_GetWindowFlags window_flags
#define skydev_now monotonic_now
#define skydev_open device_open
#include "device.c"
#undef skydev_open
#undef skydev_now
#undef SDL_PollEvent
#undef SDL_GetWindowFlags
#undef SDL_GL_SwapWindow
#include <stdlib.h>

void SDL_GL_SwapWindow(void *);
static uint64_t ms;
static U lag;
static U minimized;
static int step;
#define REQUIRE(test) do { if (!(test)) { fprintf(stderr,"Skyhook probe failed at %d\n",__LINE__); exit(1); } } while (0)

int skydev_open(int hidden) {
    REQUIRE(!hidden && device_open(1));
    REQUIRE(!device_open(1));
    uint64_t before=monotonic_now();
    REQUIRE(monotonic_now()>=before);
    fprintf(stderr,"Skyhook renderer %s\n",glGetString(RENDERER));
    return 1;
}

uint64_t skydev_now(void) { return ms; }

U SDL_GetWindowFlags(void *);
U window_flags(void *w) { return SDL_GetWindowFlags(w)|minimized; }

// SDL stamps pushed events at enqueue. Substitute our test clock after
// polling so the second focus loss can sit in the queue for 200 ms.
int SDL_PollEvent(Event *);
int stamped_poll(Event *e) {
    int ok=SDL_PollEvent(e);
    if (ok) {
        e->key.time=(U)ms;
        if (e->type==WINDOW && (e->window.event==FOCUS_LOST || e->window.event==WINDOW_MINIMIZED))
            e->key.time-=lag;
        if (e->type==KEYUP && e->key.scan==D) e->key.time-=lag+50;
        if (e->type==WINDOW && e->window.event==WINDOW_RESTORED) minimized=0;
    }
    return ok;
}

static void push(Event event) {
    REQUIRE(SDL_PushEvent(&event)==1);
}

static void key(int scan) {
    push((Event){.key={.type=KEYDOWN,.scan=scan}});
    push((Event){.key={.type=KEYUP,.scan=scan}});
}

static void click(int x,int y) {
    push((Event){.mouse={.type=MOUSEDOWN,.button=1,.x=x,.y=y}});
    push((Event){.mouse={.type=MOUSEUP,.button=1,.x=x,.y=y}});
}

static void save(const char *name) {
    int size[2];
    REQUIRE(skydev_size(size));
    int w=size[0], h=size[1];
    REQUIRE(w>=800 && w<=1280 && h>=520 && h<=800);
    uint8_t *rgba=malloc((size_t)w*h*4);
    REQUIRE(rgba);
    glReadPixels(0,0,w,h,RGBA,UNSIGNED_BYTE,rgba);
    REQUIRE(!glGetError());
    // A changing HUD alone must not pass the scene test. Look for the
    // amber lift inside the game viewport, away from buttons and labels.
    if (!strcmp(name,"miss.ppm") || !strcmp(name,"small.ppm") || !strcmp(name,"dock.ppm")) {
        int amber=0;
        for (int y=170;y<h-120;y+=3) for (int x=16;x<w-340;x+=3) {
            const uint8_t *p=rgba+4*(y*w+x);
            if (p[0]>195 && p[1]>110 && p[1]<210 && p[2]<110) amber++;
        }
        REQUIRE(amber>200);
    }
    FILE *out=fopen(name,"wbx");
    REQUIRE(out && fprintf(out,"P6\n%d %d\n255\n",w,h)>0);
    for (int row=h-1;row>=0;--row) {
        uint8_t *p=rgba+(size_t)row*w*4;
        for (int x=0;x<w;x++) memmove(p+3*x,p+4*x,3);
        REQUIRE(fwrite(p,3,w,out)==(size_t)w);
    }
    free(rgba);
    REQUIRE(!fclose(out));
}

void capture(void *w) {
    REQUIRE(w==window);
    switch (step++) {
    case 0: save("miss.ppm"); key(G); break;
    case 1: save("grace.ppm"); key(END); break;
    case 2: save("dock.ppm"); key(ESC); break;
    case 3: save("undo.ppm"); click(1060,356); break;
    case 4: save("lift.ppm"); key(ESC); break;
    case 5: save("restored.ppm"); key(25); break;
    case 6: save("rider.ppm"); key(25); key(KEY_2); break;
    case 7: save("practice.ppm"); push((Event){.key={.type=KEYDOWN,.scan=D}}); break;
    case 8:
        ms+=70;
        push((Event){.window={.type=WINDOW,.event=FOCUS_LOST}});
        break;
    case 9: save("paused.ppm"); ms+=2000; key(KEY_1); break;
    case 10: save("sample.ppm"); key(KEY_2); break;
    case 11: save("resumed.ppm"); key(R); break;
    case 12: save("reset.ppm"); key(ESC); break;
    case 13:
        save("cancel.ppm");
        key(R); key(40);
        push((Event){.key={.type=KEYDOWN,.scan=D}});
        break;
    case 14:
        lag=200;
        ms+=70+lag;
        push((Event){.window={.type=WINDOW,.event=FOCUS_LOST}});
        break;
    case 15:
        save("delayed.ppm");
        key(R); key(40);
        push((Event){.key={.type=KEYDOWN,.scan=D}});
        break;
    case 16:
        lag=0;
        ms+=70;
        push((Event){.key={.type=KEYUP,.scan=D}});
        push((Event){.window={.type=WINDOW,.event=FOCUS_LOST}});
        break;
    case 17:
        save("released.ppm");
        key(R); key(40);
        push((Event){.key={.type=KEYDOWN,.scan=D}});
        break;
    case 18:
        // The current window flag already reflects a later event. Release
        // at 20 ms still precedes the first 15 Hz tick and minimize at 70.
        lag=200;
        ms+=70+lag;
        minimized=MINIMIZED;
        push((Event){.key={.type=KEYUP,.scan=D}});
        push((Event){.window={.type=WINDOW,.event=WINDOW_MINIMIZED}});
        push((Event){.key={.type=KEYDOWN,.scan=W}});
        push((Event){.window={.type=WINDOW,.event=WINDOW_RESTORED}});
        break;
    case 19:
        save("minimized.ppm");
        SDL_SetWindowSize(window,800,520);
        key(KEY_1);
        break;
    case 20: {
        int size[2];
        REQUIRE(skydev_size(size) && size[0]==800 && size[1]==520);
        save("small.ppm");
        key(H);
        break;
    }
    case 21: save("help.ppm"); push((Event){.type=QUIT}); break;
    default: REQUIRE(0);
    }
    SDL_GL_SwapWindow(w);
}
