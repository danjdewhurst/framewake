#define _POSIX_C_SOURCE 200809L
#include "policy.h"
#include <rapier.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>

enum { TICKS = 3600, BODIES = 119, EVENTS = 512, SAVES = 10, FORK = 300, TRIAL_TICKS = 60 };
#define CHECK(test) do { if (!(test)) { \
    fprintf(stderr, "line %d: %s (Rapier status %d, Blood trap %d)\n", \
            __LINE__, #test, r3LastStatus(), blood_last_trap_code()); \
    exit(1); \
} } while (0)

static double ms(void) {
    struct timespec t;
    CHECK(clock_gettime(CLOCK_MONOTONIC, &t) == 0);
    return t.tv_sec * 1000.0 + t.tv_nsec / 1e6;
}

// Keep handles local to their owning world. Only entity IDs survive a restore.
typedef struct {
    R3World *world;
    R3EventCollector *events;
    R3RigidBodyHandle bodies[BODIES];
    R3ColliderHandle colliders[BODIES];
    uint32_t ids[BODIES];
    size_t count;
} Sim;

static bool same(R3ColliderHandle a, R3ColliderHandle b) {
    return a.world == b.world && a.index == b.index && a.generation == b.generation;
}

static uint32_t entity(const Sim *s, R3ColliderHandle c) {
    for (size_t i = 0; i < s->count; ++i)
        if (same(s->colliders[i], c)) return s->ids[i];
    return 0;
}

static void bind_body(Sim *s, R3RigidBodyHandle body) {
    R3UserData id = r3RigidBody_UserData(body);
    CHECK(id.low > 0 && id.low <= 202 && !id.high && s->count < BODIES);
    R3ColliderHandle c;
    CHECK(r3RigidBody_Colliders(body, &c, 1) == 1 && r3LastStatus() == R3_OK);
    CHECK(!entity(s, c));
    // A restored arena can enumerate bodies in any order.
    size_t i = s->count++;
    while (i && s->ids[i - 1] > id.low) {
        s->ids[i] = s->ids[i - 1];
        s->bodies[i] = s->bodies[i - 1];
        s->colliders[i] = s->colliders[i - 1];
        --i;
    }
    CHECK(!i || s->ids[i - 1] != id.low);
    s->ids[i] = id.low;
    s->bodies[i] = body;
    s->colliders[i] = c;
}

static R3Vector v(float x, float y, float z) { return (R3Vector){x, y, z}; }
static R3ColliderDesc box(float x, float y, float z) {
    return r3CuboidColliderDesc(v(x, y, z));
}

static void add(Sim *s, uint32_t id, R3RigidBodyDesc b, R3ColliderDesc c, R3Vector p) {
    b.position.translation = p;
    b.userData.low = id;
    c.activeEvents = R3_COLLISION_EVENTS;
    R3RigidBodyHandle h = r3InsertRigidBody(s->world, &b);
    CHECK(r3LastStatus() == R3_OK);
    r3InsertCollider(h, &c);
    CHECK(r3LastStatus() == R3_OK);
    bind_body(s, h);
}

static void scene(Sim *s) {
    CHECK(r3SetGravity(s->world, v(0, -9.81f, 0)) == R3_OK);
    CHECK(r3SetTimeStep(s->world, 1.f / 60) == R3_OK);
    R3RigidBodyDesc fixed = r3FixedRigidBodyDesc(), dynamic = r3DynamicRigidBodyDesc();
    R3ColliderDesc cube = box(.5, .5, .5);
    add(s, 1, fixed, box(45, .5, 20), v(0, -.5, 0));
    add(s, 2, dynamic, cube, v(0, 5, 0));
    R3RigidBodyDesc spin = r3KinematicVelocityBasedRigidBodyDesc();
    spin.angvel = v(0, 1, 0);
    add(s, 3, spin, box(2, .2, 2), v(-8, 1, 0));
    add(s, 4, dynamic, box(.3, .3, .3), v(-7, 1.5, 0));
    add(s, 5, r3KinematicPositionBasedRigidBodyDesc(), box(2, .2, 2), v(8, 3.4, 0));
    add(s, 6, dynamic, cube, v(8, 4.1, 0));
    R3RigidBodyDesc slope = fixed;
    slope.position.rotation = (R3Rotation){0, 0, -.1305262f, .9914449f};
    add(s, 7, slope, box(4, .1, 2), v(-16, 1.1, 7));
    add(s, 8, dynamic, r3BallColliderDesc(.4), v(-19, 2.5, 7));
    add(s, 9, fixed, box(.04, 2, 1), v(20, 2, 0));
    R3RigidBodyDesc shot = dynamic;
    shot.ccdEnabled = true;
    shot.linvel = v(600, 0, 0);
    add(s, 10, shot, r3BallColliderDesc(.1), v(15, 1, 0));
    add(s, 11, fixed, box(.1, 1.5, .1), v(28, 1.5, 0));
    R3RigidBodyDesc door = dynamic;
    door.angvel = v(0, 3, 0);
    add(s, 12, door, box(1, 1, .1), v(29.2, 1.5, 0));
    R3JointDesc hinge = r3RevoluteJointDesc(v(0, 1, 0));
    hinge.localFrame1.translation = v(.2, 0, 0);
    hinge.localFrame2.translation = v(-1, 0, 0);
    r3InsertImpulseJoint(s->bodies[10], s->bodies[11], &hinge);
    CHECK(r3LastStatus() == R3_OK);
    R3RigidBodyDesc rolling = dynamic;
    rolling.linvel = v(2, 0, 0);
    add(s, 13, rolling, r3BallColliderDesc(.3), v(0, 2, 12));
    for (int i = 0; i < 5; ++i) {
        float h = (5 - i) * .15;
        add(s, 14 + i, fixed, box(.5, h, 1), v(i, h, 12));
    }
    for (int i = 0; i < 100; ++i)
        add(s, 100 + i, dynamic, cube, v(i % 10 - 5, i / 10 + .5, -10));
    CHECK(s->count == 118);
}

static Sim open_sim(const R3Bytes *saved) {
    Sim s = {.events = r3NewEventCollector()};
    CHECK(s.events);
    if (saved) {
        // Borrow only bytes created by this process, with this exact solver build.
        R3ByteView bytes = r3Bytes_Data(saved);
        s.world = r3DeserializeWorld(bytes.data, bytes.count);
        CHECK(s.world);
        R3RigidBodyHandle handles[BODIES];
        size_t n = r3RigidBodyHandles(s.world, handles, BODIES);
        CHECK(r3LastStatus() == R3_OK && n >= 118 && n <= BODIES);
        for (size_t i = 0; i < n; ++i) bind_body(&s, handles[i]);
    } else {
        s.world = r3NewWorld();
        CHECK(s.world);
        scene(&s);
    }
    CHECK(r3NumThreads(s.world) == 1 && r3TimeStep(s.world) == 1.f / 60);
    CHECK(r3ColliderCount(s.world) == s.count && r3ImpulseJointCount(s.world) == 1);
    for (int i = 0; i < 18; ++i) CHECK(s.ids[i] == (uint32_t)i + 1);
    return s;
}

static void close_sim(Sim *s) {
    CHECK(r3FreeEventCollector(s->events) == R3_OK);
    CHECK(r3FreeWorld(s->world) == R3_OK);
}

enum { ACTION, SUPPORT, COUNT, NORMAL, POINTS, HEADER, STRIDE = 15 };
typedef struct {
    size_t len;
    float words[HEADER + BODIES * STRIDE + EVENTS + 1]; // Trial rows append the gap.
} Row;

static void support(Sim *s, float *row) {
    R3ColliderHandle rider = s->colliders[5];
    R3ContactPair pairs[BODIES];
    size_t n = r3Collider_ContactPairs(rider, pairs, BODIES);
    CHECK(r3LastStatus() == R3_OK && n <= BODIES);
    row[SUPPORT] = row[NORMAL] = row[POINTS] = 0;
    for (size_t i = 0; i < n; ++i) {
        R3ColliderHandle a = pairs[i].collider1, b = pairs[i].collider2;
        bool first = same(a, rider);
        CHECK(first || same(b, rider));
        uint32_t other = entity(s, first ? b : a);
        CHECK(other);
        R3ContactManifold m[4];
        size_t count = r3ContactManifolds(a, b, m, 4);
        CHECK(r3LastStatus() == R3_OK && count <= 4);
        for (size_t j = 0; j < count; ++j) {
            float y = first ? -m[j].normal.y : m[j].normal.y;
            uint32_t points = m[j].num_solver_contacts;
            uint32_t next = probe_support(row[SUPPORT], other, y, points);
            CHECK(!blood_last_trap_code());
            if (next != row[SUPPORT]) {
                row[SUPPORT] = next;
                row[NORMAL] = y;
                row[POINTS] = points;
            }
        }
    }
}

static void step(Sim *s, int tick, bool trial, Row *out) {
    CHECK(r3EventCollector_Clear(s->events) == R3_OK);
    int action = probe_action(tick, trial);
    CHECK(!blood_last_trap_code());
    if (action == 6) {
        CHECK(r3RigidBody_SetLinvel(s->bodies[5], v(0, 6, 0), true) == R3_OK);
    } else if (action > 0) {
        add(s, action, r3DynamicRigidBodyDesc(), r3BallColliderDesc(.5), v(16, 3, -8));
    } else if (action < 0) {
        // Only the last entity retires. Keep its mapping for stop events this tick.
        size_t last = s->count - 1;
        CHECK(s->ids[last] == (uint32_t)-action);
        CHECK(r3RemoveRigidBody(s->bodies[last], true) == R3_OK);
        CHECK(!r3RigidBody_Contains(s->bodies[last]) && !r3Collider_Contains(s->colliders[last]));
    }
    float y = (1000 + probe_lift(tick)) / 1000.f;
    CHECK(!blood_last_trap_code());
    CHECK(r3RigidBody_SetNextKinematicTranslation(s->bodies[4], v(8, y, 0)) == R3_OK);
    CHECK(r3Step(s->world, NULL, s->events) == R3_OK);

    uint32_t ordered[EVENTS];
    size_t count = 0;
    if (out) {
        R3CollisionEvent events[EVENTS];
        count = r3EventCollector_CollisionEvents(s->events, events, EVENTS);
        CHECK(r3LastStatus() == R3_OK && count <= EVENTS);
        for (size_t i = 0; i < count; ++i) {
            R3CollisionEvent e = events[i];
            ordered[i] = probe_pair(entity(s, e.collider1), entity(s, e.collider2), e.started);
            CHECK(!blood_last_trap_code());
        }
        CHECK(probe_order(ordered, count) && !blood_last_trap_code());
    }
    if (action < 0) --s->count;
    if (!out) return;

    float *row = out->words;
    row[ACTION] = action;
    row[COUNT] = count;
    support(s, row);
    CHECK(r3RigidBodyCount(s->world) == s->count);
    R3RigidBodyState states[BODIES];
    CHECK(r3RigidBodyReadStates(s->world, s->bodies, s->count, states, BODIES) == s->count);
    size_t k = HEADER;
    for (size_t i = 0; i < s->count; ++i) {
        R3RigidBodyState b = states[i];
        CHECK(b.enabled && b.userData.low == s->ids[i]);
        R3Vector p = b.position.translation, l = b.linvel, a = b.angvel;
        R3Rotation q = b.position.rotation;
        float fields[STRIDE] = {s->ids[i], p.x, p.y, p.z, q.x, q.y, q.z, q.w,
                                l.x, l.y, l.z, a.x, a.y, a.z, b.sleeping};
        memcpy(row + k, fields, sizeof fields);
        k += STRIDE;
    }
    for (size_t i = 0; i < count; ++i) row[k++] = ordered[i];
    for (size_t i = 0; i < k; ++i) CHECK(isfinite(row[i]));
    out->len = k;
}

static void compare(const Row *expected, const Row *actual, int tick) {
    if (expected->len != actual->len) {
        fprintf(stderr, "tick %d: expected %zu words, got %zu\n", tick, expected->len, actual->len);
        exit(1);
    }
    for (size_t i = 0; i < expected->len; ++i) {
        if (memcmp(&expected->words[i], &actual->words[i], sizeof(float))) {
            fprintf(stderr, "tick %d word %zu: expected %a, got %a\n",
                    tick, i, expected->words[i], actual->words[i]);
            exit(1);
        }
    }
}

// Inspect the event suffix of an unmodified step row.
static bool has_event(const Row *row, uint32_t event) {
    for (size_t i = row->len - (size_t)row->words[COUNT]; i < row->len; ++i)
        if (row->words[i] == event) return true;
    return false;
}

static void without_ccd(uint32_t shot_wall) {
    Sim control = open_sim(NULL);
    CHECK(r3SetMaxCcdSubsteps(control.world, 0) == R3_OK);
    CHECK(r3MaxCcdSubsteps(control.world) == 0 && r3LastStatus() == R3_OK);
    CHECK(r3RigidBody_IsCcdEnabled(control.bodies[9]));
    for (int t = 1; t <= 2; ++t) {
        Row row;
        step(&control, t, false, &row);
        CHECK(!has_event(&row, shot_wall));
        if (t == 1) {
            float x = r3RigidBody_Translation(control.bodies[9]).x;
            CHECK(x > 20 + .04f + .1f);
            fprintf(stderr, "world CCD off tick 1 shot x=%g\n", x);
        }
    }
    close_sim(&control);
}

static int trial(const R3Bytes *saved, const Row *reference, Row *rows) {
    Sim fork = open_sim(saved);
    for (int i = 0; i < TRIAL_TICKS; ++i) {
        int t = FORK + i + 1;
        const float *source = reference[t].words;
        Row *row = &rows[i];
        step(&fork, t, true, row);
        const float *branch = row->words;
        CHECK(source[SUPPORT] == 5);
        if (!i) {
            size_t rider_y = HEADER + 5 * STRIDE + 2;
            CHECK(branch[ACTION] == 6 && branch[rider_y] > source[rider_y]);
        }
        // Current world bounds give a lower bound on separation even for a tilted rider.
        R3Aabb rider = r3Collider_ComputeAabb(fork.colliders[5]);
        CHECK(r3LastStatus() == R3_OK);
        R3Aabb lift = r3Collider_ComputeAabb(fork.colliders[4]);
        CHECK(r3LastStatus() == R3_OK);
        float gap = rider.mins.y - lift.maxs.y;
        CHECK(isfinite(gap) && gap > .05f);
        row->words[row->len++] = gap;
        fprintf(stderr, "tick %d vertical gap=%g m original(id,y,points)=(%g,%g,%g) "
                "trial=(%g,%g,%g)\n", t, gap, source[SUPPORT], source[NORMAL], source[POINTS],
                branch[SUPPORT], branch[NORMAL], branch[POINTS]);
        if (!branch[SUPPORT]) {
            close_sim(&fork);
            return i + 1;
        }
    }
    CHECK(false);
}

static void write_row(const Row *r) {
    CHECK(fwrite(&r->len, sizeof r->len, 1, stdout) == 1);
    CHECK(fwrite(r->words, sizeof(float), r->len, stdout) == r->len);
}

static R3Vector position(const Sim *s, int id) {
    return r3RigidBody_Translation(s->bodies[id - 1]);
}

static void measure(const Row *reference, const R3Bytes *final) {
    Row *rows = calloc(TICKS + 1, sizeof *rows);
    CHECK(rows);
    for (int i = 0; i < 6; ++i) {
        Sim s = open_sim(NULL);
        bool record = i % 2;
        double start = ms();
        for (int t = 1; t <= TICKS; ++t)
            step(&s, t, false, record ? &rows[t] : NULL);
        double elapsed = ms() - start;
        R3Bytes *snapshot = r3SerializeWorld(s.world);
        CHECK(snapshot);
        R3ByteView a = r3Bytes_Data(snapshot), b = r3Bytes_Data(final);
        CHECK(a.count == b.count && !memcmp(a.data, b.data, a.count));
        CHECK(r3FreeBytes(snapshot) == R3_OK);
        if (record)
            for (int t = 1; t <= TICKS; ++t) compare(&reference[t], &rows[t], t);
        fprintf(stderr, "%s %.6f ms/tick\n", record ? "trace" : "baseline", elapsed / TICKS);
        close_sim(&s);
    }
    free(rows);
}

int main(void) {
    CHECK(r3CheckAbi(R3_ABI_VERSION, R3_DIMENSION, sizeof(R3Real), sizeof(R3Vector),
                     sizeof(R3Pose), R3_ABI_FEATURES) == R3_OK);
    R3BuildFeatures f = r3BuildFeatures();
    fprintf(stderr, "Rapier %s enhanced=%d parallel=%d profiling=%d SIMD lanes=%u\n",
            r3Version(), f.enhanced_determinism, f.parallel, f.profiling, f.simd_lanes);
    CHECK(!strcmp(r3Version(), "0.36.0+c.0") && f.enhanced_determinism && !f.parallel);
    Row *reference = calloc(TICKS + 1, sizeof *reference);
    CHECK(reference);
    R3Bytes *saves[SAVES];
    int ticks[SAVES], n = 0;
    size_t total = 0, trace_bytes = 0;
    Sim s = open_sim(NULL);
    R3RigidBodyHandle stale = {0};
    R3ColliderHandle retired = {0};
    int impact = 0, stairs = 0;
    uint32_t stair_start[5];
    for (int i = 0; i < 5; ++i) {
        stair_start[i] = probe_pair(13, 14 + i, true);
        CHECK(stair_start[i] && !blood_last_trap_code());
    }
    uint32_t shot_wall = probe_pair(9, 10, true);
    CHECK(shot_wall && !blood_last_trap_code());
    without_ccd(shot_wall);
    CHECK(r3MaxCcdSubsteps(s.world) > 0 && r3RigidBody_IsCcdEnabled(s.bodies[9]));
    size_t state_bytes = 0;
    for (int t = 1; t <= TICKS; ++t) {
        Row *r = &reference[t];
        step(&s, t, false, r);
        total += r->words[COUNT];
        state_bytes += s.count * sizeof(R3RigidBodyState);
        trace_bytes += r->len * sizeof(float);
        if (t == 1) {
            CHECK(position(&s, 10).x > 19.5f && position(&s, 10).x < 20);
            fprintf(stderr, "world CCD on tick 1 shot x=%g\n", position(&s, 10).x);
        }
        if (t <= 60) {
            CHECK(position(&s, 10).x < 20);
            if (!impact && has_event(r, shot_wall)) impact = t;
        }
        // A later re-contact must not hide an out-of-order first start.
        for (int i = stairs + 1; i < 5; ++i) CHECK(!has_event(r, stair_start[i]));
        if (stairs < 5 && has_event(r, stair_start[stairs])) {
            fprintf(stderr, "stair %d start tick %d\n", 14 + stairs, t);
            ++stairs;
        }
        if (t == 60) {
            CHECK(position(&s, 2).y < .6 && position(&s, 4).z < -.5);
            CHECK(position(&s, 8).x > -19 && r3RigidBody_Angvel(s.bodies[7]).z < 0);
            CHECK(impact && position(&s, 12).z < -.5);
            fprintf(stderr, "wall start tick %d\n", impact);
        }
        if (t == 120) {
            CHECK(position(&s, 13).x > 2 && position(&s, 13).y < 1);
            CHECK(position(&s, 6).y < 1.8);
            for (int i = 0; i < 100; ++i) {
                R3RigidBodyHandle body = s.bodies[18 + i];
                CHECK(s.ids[18 + i] == 100u + i && r3RigidBody_IsSleeping(body));
                CHECK(fabsf(r3RigidBody_Translation(body).y - (i / 10 + .5f)) < .1f);
            }
        }
        if (t == 449) {
            CHECK(s.count == 119 && s.ids[118] == 201);
            stale = s.bodies[118];
            retired = s.colliders[118];
        }
        if (t == 451) {
            CHECK(s.count == 119 && s.ids[118] == 202);
            CHECK(!r3RigidBody_Contains(stale) && !r3Collider_Contains(retired));
            CHECK(stale.index == s.bodies[118].index && stale.generation != s.bodies[118].generation);
            CHECK(retired.index == s.colliders[118].index && !same(retired, s.colliders[118]));
            fprintf(stderr, "reused body and collider slots reject stale generations\n");
        }
        if (t == 900) CHECK(s.count == 118);
        if (t % 360 == FORK) {
            CHECK(n < SAVES && r->words[SUPPORT] == 5);
            if (t == FORK)
                fprintf(stderr, "tick 300 support=5 normal_y=%g points=%g\n",
                        r->words[NORMAL], r->words[POINTS]);
            ticks[n] = t;
            double start = ms();
            saves[n] = r3SerializeWorld(s.world);
            double elapsed = ms() - start;
            CHECK(saves[n]);
            fprintf(stderr, "save %d %zu bytes %.3f ms\n", t, r3Bytes_Data(saves[n]).count, elapsed);
            ++n;
        }
    }
    CHECK(total && n == SAVES && stairs == 5 && ticks[0] == FORK);
    R3Bytes *final = r3SerializeWorld(s.world);
    CHECK(final);
    close_sim(&s);

    Row *departure = calloc(TRIAL_TICKS, sizeof *departure);
    Row *replay = calloc(TRIAL_TICKS, sizeof *replay);
    CHECK(departure && replay);
    int length = trial(saves[0], reference, departure);
    Sim repeat = open_sim(NULL);
    Row row;
    for (int t = 1; t <= TICKS; ++t) {
        step(&repeat, t, false, &row);
        compare(&reference[t], &row, t);
        if (t == FORK) {
            R3Bytes *saved = r3SerializeWorld(repeat.world);
            CHECK(saved);
            CHECK(trial(saved, reference, replay) == length);
            CHECK(r3FreeBytes(saved) == R3_OK);
            for (int i = 0; i < length; ++i)
                compare(&departure[i], &replay[i], FORK + i + 1);
        }
    }
    close_sim(&repeat);
    free(replay);
    fprintf(stderr, "trial rows matched=%d first unsupported=%d\n", length, FORK + length);
    int continued = 0;
    for (int i = 0; i < n; ++i) {
        double start = ms();
        Sim restored = open_sim(saves[i]);
        fprintf(stderr, "restore %d %.3f ms\n", ticks[i], ms() - start);
        CHECK(r3FreeBytes(saves[i]) == R3_OK);
        for (int t = ticks[i] + 1; t <= TICKS; ++t) {
            step(&restored, t, false, &row);
            compare(&reference[t], &row, t);
            ++continued;
        }
        close_sim(&restored);
    }
    CHECK(continued == 16800);
    fprintf(stderr, "repeat=%d continued=%d events=%zu trace=%zu bytes\n",
            TICKS, continued, total, trace_bytes);
    fprintf(stderr, "body state readback=%zu bytes/run\n", state_bytes);
    measure(reference, final);
    CHECK(r3FreeBytes(final) == R3_OK);
    // Prefix each row with its length for exact cross-process comparisons.
    for (int t = 1; t <= TICKS; ++t) write_row(&reference[t]);
    CHECK(fwrite(&length, sizeof length, 1, stdout) == 1);
    for (int i = 0; i < length; ++i) write_row(&departure[i]);
    free(departure);
    CHECK(!fflush(stdout));
    struct rusage usage;
    CHECK(getrusage(RUSAGE_SELF, &usage) == 0);
    fprintf(stderr, "probe peak RSS=%ld KiB\n", usage.ru_maxrss);
    free(reference);
    return 0;
}
