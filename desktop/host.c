// Single-window SDL 2.0.18+ host for little-endian Linux x86-64.
// Keep the ABI subset here so building the workspace needs no SDL SDK.
#include <dlfcn.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

typedef uint32_t U;
typedef struct {
    int freq;
    uint16_t format;
    uint8_t channels, silence;
    uint16_t samples, padding;
    U size;
    void (*callback)(void *, uint8_t *, int);
    void *userdata;
} Spec;
typedef union {
    uint64_t alignment;
    U type;
    struct {
        U type, timestamp, window;
        uint8_t state, repeat, pad[2];
        int scancode, symbol;
        uint16_t modifiers;
    } key;
    struct { U type, timestamp, window; uint8_t event; } win;
    uint8_t bytes[56];
} Event;
_Static_assert(sizeof(Event) == 56 && offsetof(Event, key.scancode) == 16 &&
               offsetof(Event, key.modifiers) == 24 &&
               sizeof(Spec) == 32 && offsetof(Spec, callback) == 16, "unexpected SDL ABI");

#define API(X) \
    X(int, Init, (U)) X(int, InitSubSystem, (U)) X(void, Quit, (void)) \
    X(const char *, GetError, (void)) X(uint64_t, GetTicks64, (void)) X(void, Delay, (U)) \
    X(void *, CreateWindow, (const char *, int, int, int, int, U)) X(void, DestroyWindow, (void *)) \
    X(void, SetWindowMinimumSize, (void *, int, int)) X(void, SetWindowTitle, (void *, const char *)) \
    X(void *, CreateRenderer, (void *, int, U)) X(void, DestroyRenderer, (void *)) \
    X(int, RenderSetLogicalSize, (void *, int, int)) X(int, RenderSetIntegerScale, (void *, int)) \
    X(void *, CreateTexture, (void *, U, int, int, int)) X(void, DestroyTexture, (void *)) \
    X(int, UpdateTexture, (void *, const void *, const void *, int)) X(int, RenderClear, (void *)) \
    X(int, RenderCopy, (void *, void *, const void *, const void *)) X(void, RenderPresent, (void *)) \
    X(uint8_t, EventState, (U, int)) X(int, PollEvent, (Event *)) X(int, PushEvent, (Event *)) \
    X(U, OpenAudioDevice, (const char *, int, const Spec *, Spec *, int)) \
    X(int, QueueAudio, (U, const void *, U)) X(U, GetQueuedAudioSize, (U)) \
    X(void, ClearQueuedAudio, (U)) X(void, PauseAudioDevice, (U, int)) X(void, CloseAudioDevice, (U))
#define DECL(ret, name, args) static ret (*name) args;
API(DECL)

static void *lib, *window, *renderer, *texture;
static U device;
static int width, height;
enum { MAX_SIDE = 4096, ABGR8888 = 0x16762004, CENTERED = 0x2fff0000 };

void fw_close(void) {
    if (device) CloseAudioDevice(device);
    if (texture) DestroyTexture(texture);
    if (renderer) DestroyRenderer(renderer);
    if (window) DestroyWindow(window);
    if (lib) { Quit(); dlclose(lib); }
    lib = texture = renderer = window = NULL;
    device = 0;
}

int fw_open(const char *title, int w, int h) {
    // Bound both the streaming texture and the initial 2x software surface.
    if (lib || !title || w < 1 || h < 1 || w > MAX_SIDE || h > MAX_SIDE) return -1;
    lib = dlopen("libSDL2-2.0.so.0", RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "%s\n", dlerror()); return -1; }
#define LOAD(ret, name, args) if (!(name = dlsym(lib, "SDL_" #name))) { \
        fprintf(stderr, "%s\n", dlerror()); dlclose(lib); lib = NULL; return -1; }
    API(LOAD)
    if (Init(0x20 | 1)) goto fail; // video and timer
    // We never accept drops. Disable them before SDL can queue owned strings.
    EventState(0x1000, 0); // SDL_DROPFILE
    EventState(0x1001, 0); // SDL_DROPTEXT
    window = CreateWindow(title, CENTERED, CENTERED, 2*w, 2*h, 0x20); // resizable
    if (!window) goto fail;
    SetWindowMinimumSize(window, w, h);
    renderer = CreateRenderer(window, -1, 1); // software, including the dummy driver
    if (!renderer || RenderSetLogicalSize(renderer, w, h) || RenderSetIntegerScale(renderer, 1)) goto fail;
    texture = CreateTexture(renderer, ABGR8888, 1, w, h); // streaming RGBA bytes
    if (!texture) goto fail;

    width = w;
    height = h;
    Spec spec = {.freq = 48000, .format = 0x8010, .channels = 2, .samples = 512};
    if (!InitSubSystem(0x10)) device = OpenAudioDevice(NULL, 0, &spec, NULL, 0);
    if (!device) fprintf(stderr, "Playing without sound: %s\n", GetError());
    return device != 0;
fail:
    fprintf(stderr, "SDL video: %s\n", GetError());
    fw_close();
    return -1;
}

uint64_t fw_now(void) { return window ? GetTicks64() : 0; }
void fw_delay(U ms) { if (window) Delay(ms); }
void fw_title(const char *s) { if (window && s) SetWindowTitle(window, s); }

int fw_present(const U *pixels, size_t count) {
    if (!window || !pixels || count != (size_t)width * (size_t)height) return -1;
    if (UpdateTexture(texture, NULL, pixels, 4*width) || RenderClear(renderer) ||
        RenderCopy(renderer, texture, NULL, NULL)) {
        fprintf(stderr, "SDL render: %s\n", GetError());
        return -1;
    }
    RenderPresent(renderer);
    return 0;
}

// Return one edge at a time. SDL scancodes occupy 1..511. Releases are negative.
static int poll_edge(int plain) {
    if (!window) return 0;
    Event e;
    while (PollEvent(&e)) {
        if (e.type == 0x100) return 514;
        if (e.type == 0x200) {
            switch (e.win.event) {
                case 12: return 512; // focus gained
                case 13: return 513; // focus lost
                case 14: return 514; // close
                case 3: case 6: return 515; // exposed or size changed
            }
        }
        // Use the modifiers at the time of the press. Preserve releases
        // even if a shortcut modifier went down while the key was held.
        if (plain && e.type == 0x300 && (e.key.modifiers & 0x0fc0)) continue; // Ctrl, Alt or GUI
        if ((e.type == 0x300 || e.type == 0x301) && !e.key.repeat &&
            e.key.scancode > 0 && e.key.scancode < 512)
            return e.type == 0x300 ? e.key.scancode : -e.key.scancode;
    }
    return 0;
}

int fw_poll(void) { return poll_edge(0); }
int fw_poll_game(void) { return poll_edge(1); }

int fw_key(int scan) {
    Event e = {0};
    if (!window || !scan || scan <= -512 || scan >= 512) return -1;
    e.type = scan > 0 ? 0x300 : 0x301;
    e.key.state = scan > 0;
    e.key.scancode = scan > 0 ? scan : -scan;
    return PushEvent(&e);
}

void fw_pause(int paused) { if (device) PauseAudioDevice(device, paused); }
void fw_clear(void) { if (device) ClearQueuedAudio(device); }
U fw_queued(void) { return device ? GetQueuedAudioSize(device) : 0; }
int fw_queue(const int16_t *samples, size_t n) {
    if (!device || !samples || n != 1600) return -1;
    return QueueAudio(device, samples, (U)(n * sizeof(*samples)));
}
