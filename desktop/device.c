// Test replacement for host.c. One iteration of the player loop per frame.
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static unsigned hz, frame, queued, peak, blocks, gaps, phase, pull;
static int paused = 1, starved;
static const char *events;
static FILE *pcm;

int fw_open(const char *title, int w, int h) {
    hz = (unsigned)atoi(getenv("HZ"));
    phase = (unsigned)atoi(getenv("PHASE"));
    pull = (unsigned)atoi(getenv("PULL"));
    events = getenv("EVENTS");
    pcm = fopen("device.pcm", "wb");
    assert(pcm && hz && phase < hz && pull < 512 && title && w && h);
    return !getenv("SILENT");
}

void fw_close(void) {
    assert(!fclose(pcm));
    fprintf(stderr, "peak %u gaps %u remaining %u\n", peak, gaps, queued);
}

uint64_t fw_now(void) {
    // A long presentation followed by a short one, then the steady clock.
    if (getenv("BURST") && frame) {
        if (frame == 1) return 75;
        return 84 + ((frame - 2) * 1000 + phase) / hz;
    }
    return (frame * 1000 + phase) / hz;
}

static unsigned callbacks(void) { return ((unsigned)fw_now() * 48 + pull) / 512; }

void fw_delay(unsigned ms) {
    // Drain in whole SDL callbacks. Count a gap only if more writes follow.
    unsigned before = callbacks();
    ++frame;
    assert(ms && frame < 10000);
    if (paused || getenv("STALL")) return;
    unsigned frames = (callbacks() - before) * 512;
    if (frames > queued) starved = 1;
    queued = frames >= queued ? 0 : queued - frames;
}

int fw_poll_game(void) {
    int at, scan, n = 0;
    if (sscanf(events, "%d:%d,%n", &at, &scan, &n) != 2 || at != (int)frame) return 0;
    assert(n > 0);
    events += n;
    return scan;
}

void fw_pause(int value) { paused = value; }
void fw_clear(void) {
    fprintf(stderr, "clear %u %u\n", frame, blocks);
    queued = starved = 0;
}
unsigned fw_queued(void) { return queued * 4; }
int fw_queue(const int16_t *samples, size_t n) {
    assert(!getenv("SILENT") && n == 1600);
    const char *fail = getenv("FAIL_WRITE");
    if (fail && blocks + 1 == (unsigned)atoi(fail)) return -1;
    if (starved) ++gaps;
    starved = 0;
    queued += 800;
    if (queued > peak) peak = queued;
    ++blocks;
    assert(fwrite(samples, sizeof(*samples), n, pcm) == n);
    return 0;
}

int fw_present(const uint32_t *pixels, size_t n) {
    if (!pixels || !n) return -1;
    if (!frame && getenv("CAPTURE")) {
        FILE *first = fopen("device.rgba", "wb");
        assert(first && fwrite(pixels, sizeof(*pixels), n, first) == n);
        assert(!fclose(first));
    }
    return 0;
}
void fw_title(const char *title) { (void)title; }
int fw_key(int scan) { return scan != 0; }
