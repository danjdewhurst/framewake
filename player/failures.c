// Test-only SDL callbacks. recovery.py appends this to an isolated copy of host.c.
// Drive one tick per frame and fail either the priming write or the first block.
#include <stdlib.h>

static uint64_t fake_now(void) {
    static uint64_t ms;
    return ms += 17;
}

static int fail_audio(U dev, const void *bytes, U size) {
    (void)dev; (void)bytes; (void)size;
    static int writes;
    ++writes;
    int limit = atoi(getenv("FAIL_WRITE"));
    if (writes > limit) abort(); // no retries on a dead device
    return writes == limit ? -1 : 0;
}

static int update(void *tex, const void *area, const void *data, int pitch) {
    (void)tex; (void)area; (void)data; (void)pitch;
    static int frames;
    ++frames;
    if (frames == 4) {
        Event shortcut = {.key = {.type = 0x300, .scancode = 21, .modifiers = 0x40}};
        if (PushEvent(&shortcut) != 1) abort(); // Ctrl+R must not reset
    }
    if (frames == 9) {
        if (getenv("FAIL_VIDEO")) return -1;
        if (fw_key(41) != 1) abort(); // successful close
    }
    return 0;
}

#undef fw_open
int fw_open(const char *title, int w, int h) {
    int audio = real_open(title, w, h);
    if (audio == 1 && getenv("FAIL_WRITE")) {
        GetTicks64 = fake_now;
        QueueAudio = fail_audio;
        UpdateTexture = update;
        if (fw_key(79) != 1) abort(); // hold Right
    }
    return audio;
}
