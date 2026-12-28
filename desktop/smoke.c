// Exercise the native boundary, including pointer and length pairs that a
// safe Blood slice cannot construct. Use the host's SDL table to inject events.
#define _POSIX_C_SOURCE 200809L
#undef NDEBUG
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include "host.c"

static U pixels[480*270 + 1];
static int16_t samples[1601];

static void closed(void) {
    fw_close();
    fw_title("closed");
    fw_delay(1);
    fw_pause(0);
    fw_clear();
    assert(fw_queued() == 0 && fw_now() == 0 && fw_poll() == 0);
    assert(fw_present(pixels, 480*270) == -1);
    assert(fw_queue(samples, 1600) == -1);
    assert(fw_key(44) == -1);
}

static void events(void) {
    while (fw_poll()) {} // drain initial window events
    assert(fw_key(0) == -1 && fw_key(512) == -1 && fw_key(-512) == -1);
    assert(fw_key(44) == 1 && fw_key(-44) == 1);
    Event e = {.win = {.type = 0x200, .event = 13}};
    assert(PushEvent(&e) == 1);
    e.win.event = 12;
    assert(PushEvent(&e) == 1);
    e.win.event = 6;
    assert(PushEvent(&e) == 1);
    e.type = 0x100;
    assert(PushEvent(&e) == 1);
    assert(fw_poll() == 44 && fw_poll() == -44);
    assert(fw_poll() == 513 && fw_poll() == 512);
    assert(fw_poll() == 515 && fw_poll() == 514);
    assert(fw_poll() == 0);
}

static void dimensions(int w, int h) {
    void (*get_size)(void *, int *, int *) = dlsym(lib, "SDL_GetWindowSize");
    void (*get_min)(void *, int *, int *) = dlsym(lib, "SDL_GetWindowMinimumSize");
    void (*get_logical)(void *, int *, int *) = dlsym(lib, "SDL_RenderGetLogicalSize");
    int (*integer_scale)(void *) = dlsym(lib, "SDL_RenderGetIntegerScale");
    assert(get_size && get_min && get_logical && integer_scale);
    int x, y;
    get_size(window, &x, &y);
    assert(x == 2*w && y == 2*h);
    get_min(window, &x, &y);
    assert(x == w && y == h);
    get_logical(renderer, &x, &y);
    assert(x == w && y == h && integer_scale(renderer));
}

static void exercise(int w, int h, int audio) {
    const size_t n = (size_t)w * (size_t)h;
    assert(fw_open("Smoke", w, h) == audio);
    const char *(*get_title)(void *) = dlsym(lib, "SDL_GetWindowTitle");
    assert(get_title && !strcmp(get_title(window), "Smoke"));
    dimensions(w, h);
    fw_title("Updated");
    assert(fw_open("Duplicate", 10, 10) == -1);
    assert(!strcmp(get_title(window), "Updated"));
    assert(fw_present(NULL, n) == -1);
    assert(fw_present(pixels, n-1) == -1 && fw_present(pixels, n+1) == -1);
    assert(fw_present(pixels, SIZE_MAX) == -1);
    assert(fw_present(pixels, n) == 0);
    events();

    fw_pause(1);
    assert(fw_queue(NULL, 1600) == -1);
    assert(fw_queue(samples, 1599) == -1 && fw_queue(samples, 1601) == -1);
    assert(fw_queue(samples, SIZE_MAX) == -1);
    assert(fw_queued() == 0);
    assert(fw_queue(samples, 1600) == (audio ? 0 : -1));
    assert(fw_queued() == (audio ? 3200u : 0u));
    fw_clear();
    assert(fw_queued() == 0);
    fw_pause(0);
    fw_close();
    closed();
}

int main(void) {
    closed();
    assert(fw_open(NULL, 480, 270) == -1);
    assert(fw_open("Invalid", 0, 270) == -1);
    assert(fw_open("Invalid", 480, -1) == -1);
    assert(fw_open("Invalid", 4097, 1) == -1);
    assert(fw_open("Invalid", 1, INT32_MAX) == -1);
    assert(setenv("SDL_VIDEODRIVER", "missing", 1) == 0);
    assert(fw_open("Missing video", 480, 270) == -1);
    closed();
    assert(setenv("SDL_VIDEODRIVER", "dummy", 1) == 0);
    assert(setenv("SDL_AUDIODRIVER", "dummy", 1) == 0);
    exercise(480, 270, 1);
    assert(setenv("SDL_AUDIODRIVER", "missing", 1) == 0);
    exercise(456, 264, 0);
    assert(setenv("SDL_AUDIODRIVER", "dummy", 1) == 0);
    exercise(456, 264, 1);
}
