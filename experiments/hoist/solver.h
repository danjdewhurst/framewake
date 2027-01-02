// One physics world behind a small C interface. Every tick goes in as a list of
// commands and comes out as one list of results. All of it is 32-bit words, and a
// decimal number is the bits of a float. Metres, seconds and kilograms.
//
// The commands are in yard.blood. A result has four counts, then bodies by ID,
// then touching pairs by ID, then what the queries hit.
//   head   bodies, touches, hits, bodies awake
//   body   id, place 3, turn 4, speed 3, spin 3, asleep
//   touch  lower id, higher id, points, normal 3 from the lower to the higher, depth.
//          The same pair can come twice.
//   hit    query, id, fraction of the way, normal 3
#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
#define SOL_API __attribute__((visibility("default")))
enum { SOL_HEAD = 4, SOL_BODY = 15, SOL_TOUCH = 7, SOL_HIT = 6, SOL_BODIES = 128, SOL_TOUCHES = 512, SOL_HITS = 64,
       SOL_ROOM = SOL_HEAD + SOL_BODY * SOL_BODIES + SOL_TOUCH * SOL_TOUCHES + SOL_HIT * SOL_HITS };
// The name and version, and what it was built with.
SOL_API const char *sol_name(void);
// Without workers everything runs on the calling thread.
SOL_API void *sol_open(int workers);
SOL_API void sol_close(void *world);
// Do the commands, go on by one tick and write what came out. With `build` only
// bodies and joints come and go, and no time passes. Less than zero is a command
// that is not possible, or too little room. Throw the world away then.
SOL_API int sol_tick(void *world, const uint32_t *commands, int count, int build, uint32_t *out, int room);
// The state of a world that has exactly the same bodies and joints. Only the same
// build of the same solver can read it. Both return bytes, or less than zero.
SOL_API int sol_save(void *world, uint8_t *out, int room);
SOL_API int sol_load(void *world, const uint8_t *bytes, int count);
// How often the solver asked for memory since the last call, if it can tell.
SOL_API int sol_asked(void);
#ifdef __cplusplus
}
#endif
