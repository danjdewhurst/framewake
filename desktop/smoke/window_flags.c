// Variant of the playback device with the optional SDL2 window flags query.
#include "../device.c"

U SDL_GetWindowFlags(void *win) {
    assert(getenv("OBSERVE") && win == &window && window);
    // Start and end of warmup and three flights. Mouse focus (0x400)
    // and a shown window (0x4) are independent of keyboard focus.
    static const U flags[] = {0x204, 0x404, 0, 0x200, 0x604, 0x604, 0x4, 0};
    static unsigned sample;
    assert(sample < sizeof flags / sizeof flags[0]);
    return flags[sample++];
}
