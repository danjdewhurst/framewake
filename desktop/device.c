// Deterministic SDL2 test library. One iteration of the player loop per frame.
#include "test_sdl.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>

static unsigned hz, frame, queued, peak, blocks, gaps, phase, pull;
static unsigned presentations;
static int paused = 1, starved;
static const char *events;
static FILE *pcm;
static int window, renderer, texture, width, height;
// A successful upload must lead to exactly one presentation before
// the next upload or teardown. A pixel readback alone cannot test this.
static enum { IDLE, UPDATED, CLEARED, COPIED } stage;

static U initialized;

U SDL_WasInit(U flags) { return flags ? initialized & flags : initialized; }

int SDL_Init(U flags) {
    assert(!initialized && flags == 0x21);
    initialized = flags;
    hz = (unsigned)atoi(getenv("HZ"));
    phase = (unsigned)atoi(getenv("PHASE"));
    pull = (unsigned)atoi(getenv("PULL"));
    events = getenv("EVENTS");
    pcm = fopen("device.pcm", "wb");
    assert(pcm && hz && phase < hz && pull < 512);
    return 0;
}

int SDL_InitSubSystem(U flags) {
    assert(flags == 0x10);
    initialized |= flags;
    return 0;
}
const char *SDL_GetError(void) { return "simulated failure"; }
uint8_t SDL_EventState(U type, int state) {
    assert((type == 0x1000 || type == 0x1001) && !state);
    return 0;
}

void *SDL_CreateWindow(const char *title, int x, int y, int w, int h, U flags) {
    assert(title && x == 0x2fff0000 && y == x && flags == 0x20);
    width = w / 2;
    height = h / 2;
    window = 1;
    return &window;
}
void SDL_SetWindowMinimumSize(void *win, int w, int h) {
    assert(win == &window && w == width && h == height);
}
void SDL_SetWindowTitle(void *win, const char *title) { assert(win == &window && title); }
void SDL_DestroyWindow(void *win) {
    assert(win == &window && window && !renderer);
    window = 0;
}
void *SDL_CreateRenderer(void *win, int index, U flags) {
    assert(win == &window && index == -1 && flags == 1);
    renderer = 1;
    return &renderer;
}
int SDL_RenderSetLogicalSize(void *r, int w, int h) {
    assert(r == &renderer && w == width && h == height);
    return 0;
}
int SDL_RenderSetIntegerScale(void *r, int enabled) {
    assert(r == &renderer && enabled == 1);
    return 0;
}
void SDL_DestroyRenderer(void *r) {
    assert(r == &renderer && renderer && !texture);
    renderer = 0;
}
void *SDL_CreateTexture(void *r, U format, int access, int w, int h) {
    assert(r == &renderer && format == 0x16762004 && access == 1 && w > 0 && h > 0);
    assert(w == width && h == height);
    if (getenv("FAIL_TEXTURE")) return NULL;
    texture = 1;
    return &texture;
}
void SDL_DestroyTexture(void *tex) {
    assert(tex == &texture && texture && stage == IDLE);
    texture = 0;
}
int SDL_RenderClear(void *r) {
    assert(r == &renderer && stage == UPDATED);
    stage = CLEARED;
    return 0;
}
int SDL_RenderCopy(void *r, void *tex, const void *src, const void *dst) {
    assert(r == &renderer && tex == &texture && !src && !dst && stage == CLEARED);
    stage = COPIED;
    return 0;
}
void SDL_RenderPresent(void *r) {
    assert(r == &renderer && stage == COPIED);
    stage = IDLE;
    ++presentations;
}

// A reset ends the previous flight. Report the final flight at shutdown.
static void report_flight(void) {
    if (presentations && getenv("TRACE_FLIGHTS"))
        fprintf(stderr, "presents %u blocks %u queued %u\n", presentations, blocks, queued);
    presentations = 0;
}

U SDL_OpenAudioDevice(const char *name, int capture, const Spec *spec, Spec *got, int changes) {
    assert(!name && !got && !capture && !changes && spec->freq == 48000 && spec->format == 0x8010);
    assert(spec->channels == 2 && spec->samples == 512 && !spec->callback);
    return getenv("SILENT") ? 0 : 2;
}

void SDL_Quit(void) {
    assert(initialized && !window && !renderer && !texture);
    initialized = 0;
    report_flight();
    assert(!fclose(pcm));
    fprintf(stderr, "peak %u gaps %u remaining %u\n", peak, gaps, queued);
}

uint64_t SDL_GetTicks64(void) {
    // At 60 Hz, one slow frame leaves eleven simulation ticks due.
    // The next two frames repay the debt while device reads continue.
    if (getenv("RECOVER") && frame >= 106) {
        if (frame == 106) return 1934;
        if (frame == 107) return 1945;
        if (frame == 108) return 1947;
        return ((frame + 8) * 1000 + phase) / hz;
    }
    // A long presentation followed by a short one, then the steady clock.
    if (getenv("BURST") && frame) {
        if (frame == 1) return 75;
        return 84 + ((frame - 2) * 1000 + phase) / hz;
    }
    return (frame * 1000 + phase) / hz;
}

static unsigned callbacks(void) { return ((unsigned)SDL_GetTicks64() * 48 + pull) / 512; }

void SDL_Delay(unsigned ms) {
    // Drain in whole SDL callbacks. Count a gap only if more writes follow.
    unsigned before = callbacks();
    ++frame;
    assert(ms && frame < 10000);
    if (paused || getenv("STALL")) return;
    // At 25 Hz, miss two groups of callbacks during the second measured
    // flight. Keep the presentation clock running and resume normal reads.
    if (frame >= 1100 && frame < 1102 && getenv("HITCH")) return;
    unsigned frames = (callbacks() - before) * 512;
    if (frames > queued) starved = 1;
    queued = frames >= queued ? 0 : queued - frames;
}

// A partial SDL implementation. Reading this device is optional. The
// start of the first flight has an unknown refresh rate. Mid-flight
// the test moves the window to another display and resizes it.
static int resized;
const char *SDL_GetCurrentVideoDriver(void) {
    assert(getenv("OBSERVE") && window && renderer && texture);
    fprintf(stderr, "device read\n");
    return getenv("VIDEO");
}

void SDL_GetWindowSize(void *win, int *w, int *h) {
    assert(win == &window && window);
    *w = width * (resized ? 3 : 2);
    *h = height * 2;
}

int SDL_GetRendererOutputSize(void *r, int *w, int *h) {
    assert(r == &renderer && renderer);
    *w = 1500;
    *h = 820;
    return resized ? 0 : -1;
}

int SDL_GetWindowDisplayIndex(void *win) {
    assert(win == &window && window);
    return resized;
}

typedef struct { U format; int w, h, refresh; void *data; } Display;
int SDL_GetCurrentDisplayMode(int index, Display *mode) {
    assert(index == resized);
    *mode = (Display){0, 1920, 1080, resized ? 144 : 0, NULL};
    return 0;
}

int SDL_PollEvent(Event *event) {
    int at, scan, n = 0;
    if (sscanf(events, "%d:%d,%n", &at, &scan, &n) != 2 || at != (int)frame) return 0;
    assert(n > 0);
    events += n;
    // Separate event batches when the host polls again before the next delay.
    if (scan == 0) return 0;
    if (scan == 515) {
        resized = 1;
        *event = (Event){.win = {.type = 0x200, .event = 6}};
    } else if (scan == 512 || scan == 513) {
        *event = (Event){.win = {.type = 0x200, .event = scan == 512 ? 12 : 13}};
    } else {
        assert(scan && abs(scan) < 512);
        *event = (Event){.key = {.type = scan > 0 ? 0x300 : 0x301, .state = scan > 0,
                                .scancode = abs(scan)}};
    }
    return 1;
}

int SDL_PushEvent(Event *event) { assert(event); return 1; }

void SDL_CloseAudioDevice(U dev) { assert(dev == 2); }
void SDL_PauseAudioDevice(U dev, int value) { assert(dev == 2); paused = value; }
void SDL_ClearQueuedAudio(U dev) {
    assert(dev == 2);
    fprintf(stderr, "clear %u %u\n", frame, blocks);
    report_flight();
    queued = starved = 0;
}
U SDL_GetQueuedAudioSize(U dev) { assert(dev == 2); return queued * 4; }
int SDL_QueueAudio(U dev, const void *samples, U n) {
    assert(dev == 2 && !getenv("SILENT") && n == 3200);
    const char *fail = getenv("FAIL_WRITE");
    if (fail && blocks + 1 == (unsigned)atoi(fail)) return -1;
    if (starved) ++gaps;
    starved = 0;
    queued += 800;
    if (queued > peak) peak = queued;
    ++blocks;
    assert(fwrite(samples, 1, n, pcm) == n);
    return 0;
}

int SDL_UpdateTexture(void *tex, const void *area, const void *pixels, int pitch) {
    assert(tex == &texture && !area && pixels && pitch == 4 * width && stage == IDLE);
    stage = UPDATED;
    if ((!frame && getenv("CAPTURE")) || getenv("CAPTURE_LAST")) {
        FILE *capture = fopen("device.rgba", "wb");
        size_t n = (size_t)pitch * (size_t)height;
        assert(capture && fwrite(pixels, 1, n, capture) == n);
        assert(!fclose(capture));
    }
    return 0;
}
