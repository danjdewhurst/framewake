// SDL2 ABI used by the Linux test devices. No SDL development headers needed.
#include <stddef.h>
#include <stdint.h>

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
