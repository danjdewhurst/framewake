// Override three calls during recording. Other symbols come from real SDL2.
#include "../desktop/test_sdl.h"
#include <dlfcn.h>
#include <stdlib.h>

extern int SDL_PushEvent(Event *);

static void press(int scan, uint16_t modifiers) {
    Event event = {.key = {.type = 0x300, .state = 1, .scancode = scan, .modifiers = modifiers}};
    if (SDL_PushEvent(&event) != 1) abort();
}

uint64_t SDL_GetTicks64(void) {
    static uint64_t ms;
    if (!ms) press(79, 0); // hold Right before the first poll
    return ms += 17;
}

int SDL_QueueAudio(U dev, const void *bytes, U size) {
    static int writes;
    int limit = atoi(getenv("FAIL_WRITE"));
    if (++writes > limit) abort(); // no retries on a dead device
    if (writes == limit) return -1;
    int (*queue)(U, const void *, U) = dlsym(RTLD_NEXT, "SDL_QueueAudio");
    if (!queue || queue(dev, bytes, size)) abort();
    return 0;
}

int SDL_UpdateTexture(void *tex, const void *area, const void *data, int pitch) {
    static int frames;
    if (++frames == 4) press(21, 0x40); // Ctrl+R must not reset
    if (frames == 9) {
        if (getenv("FAIL_VIDEO")) return -1;
        press(41, 0); // successful close
    }
    int (*update)(void *, const void *, const void *, int) = dlsym(RTLD_NEXT, "SDL_UpdateTexture");
    if (!update) abort();
    return update(tex, area, data, pitch);
}
