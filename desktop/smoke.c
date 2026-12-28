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
    Event repeat = {.key = {.type = 0x300, .repeat = 1, .scancode = 44}};
    assert(PushEvent(&repeat) == 1);
    assert(fw_key(1) == 1 && fw_key(-511) == 1);
    assert(fw_key(44) == 1 && fw_key(-44) == 1);
    Event e = {.win = {.type = 0x200, .event = 13}};
    assert(PushEvent(&e) == 1);
    e.win.event = 12;
    assert(PushEvent(&e) == 1);
    e.win.event = 6;
    assert(PushEvent(&e) == 1);
    e.type = 0x100;
    assert(PushEvent(&e) == 1);
    assert(fw_poll() == 1 && fw_poll() == -511);
    assert(fw_poll() == 44 && fw_poll() == -44);
    assert(fw_poll() == 513 && fw_poll() == 512);
    assert(fw_poll() == 515 && fw_poll() == 514);
    assert(fw_poll() == 0);

    // Never reset a voyage on Ctrl+R. A later plain press still counts.
    for (U mod = 0x40; mod <= 0x800; mod <<= 1) {
        Event chord = {.key = {.type = 0x300, .scancode = 21, .modifiers = (uint16_t)mod}};
        assert(PushEvent(&chord) == 1);
        assert(fw_poll() == 21); // Raw input remains available.
        while (fw_poll()) {}
        assert(PushEvent(&chord) == 1);
        chord.key.type = 0x301;
        assert(PushEvent(&chord) == 1);
        assert(fw_poll_game() == -21);
        assert(fw_poll_game() == 0);
    }
    Event focus = {.win = {.type = 0x200, .event = 13}};
    assert(PushEvent(&focus) == 1);
    focus.win.event = 12;
    assert(PushEvent(&focus) == 1);
    Event shift_w = {.key = {.type = 0x300, .scancode = 26, .modifiers = 1}};
    assert(PushEvent(&shift_w) == 1 && fw_key(21) == 1);
    assert(fw_poll_game() == 513 && fw_poll_game() == 512);
    assert(fw_poll_game() == 26 && fw_poll_game() == 21 && fw_poll_game() == 0);
}

// Read the completed software back buffer just before SDL presents it.
static void (*present)(void *);
static int expected_scale, presented;
static void check_frame(void *r) {
    ++presented;
    int (*read_pixels)(void *, const void *, U, void *, int) = dlsym(lib, "SDL_RenderReadPixels");
    int w = width * expected_scale + 24, h = height * expected_scale + 12;
    const int area[] = {0, 0, w, h};
    // Read RGB bytes independently of the host's packed texture format.
    const U rgb24 = 0x17101803;
    uint8_t *frame = calloc((size_t)w * (size_t)h, 3);
    assert(frame && read_pixels && read_pixels(r, area, rgb24, frame, w * 3) == 0);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            U expected = 0;
            if (x >= 12 && x < w - 12 && y >= 6 && y < h - 6) {
                expected = pixels[(y - 6) / expected_scale * width + (x - 12) / expected_scale];
            }
            const uint8_t *rgb = frame + 3 * (y*w+x);
            assert(rgb[0] == (expected & 255));
            assert(rgb[1] == ((expected >> 8) & 255));
            assert(rgb[2] == ((expected >> 16) & 255));
        }
    }
    free(frame);
    present(r);
}

static void resize(int w, int h) {
    void (*set_size)(void *, int, int) = dlsym(lib, "SDL_SetWindowSize");
    int (*output_size)(void *, int *, int *) = dlsym(lib, "SDL_GetRendererOutputSize");
    void (*get_scale)(void *, float *, float *) = dlsym(lib, "SDL_RenderGetScale");
    assert(set_size && output_size && get_scale);
    const size_t n = (size_t)w * (size_t)h;
    for (size_t i = 0; i < n; ++i) pixels[i] = 0xff000000u | (U)(i + 1);
    present = RenderPresent;
    RenderPresent = check_frame;
    for (int scale = 1; scale <= 3; ++scale) {
        // Leave spare pixels on both axes to catch a fractional stretch.
        set_size(window, scale*w + 24, scale*h + 12);
        int redraw = 0, code;
        while ((code = fw_poll())) {
            if (code == 515) redraw = 1;
        }
        assert(redraw);
        int width_px, height_px;
        assert(output_size(renderer, &width_px, &height_px) == 0);
        assert(width_px == scale*w + 24 && height_px == scale*h + 12);
        float sx, sy;
        get_scale(renderer, &sx, &sy);
        assert(sx == (float)scale && sy == (float)scale);
        expected_scale = scale;
        presented = 0;
        assert(fw_present(pixels, n) == 0);
        assert(presented == 1);
    }
    RenderPresent = present;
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
    resize(w, h);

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
    // A failed open must clean up without help from the caller.
    assert(setenv("SDL_VIDEODRIVER", "dummy", 1) == 0);
    assert(setenv("SDL_AUDIODRIVER", "dummy", 1) == 0);
    exercise(480, 270, 1);
    assert(setenv("SDL_AUDIODRIVER", "missing", 1) == 0);
    exercise(456, 264, 0);
    assert(setenv("SDL_AUDIODRIVER", "dummy", 1) == 0);
    exercise(456, 264, 1);
}
