// The Rapier C binding behind solver.h. It gets the same commands as jolt.cpp. What
// it cannot do is in the README.
#include "solver.h"
#include <rapier.h>
#include <math.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

enum { ADD = 1, REMOVE, JOIN, CUT, MOVE, PUSH, SPEED, RAY, SWEEP, OVERLAP, MEET };
enum { MAX_ID = 1024, MAX_JOINTS = 64, PAIRS = 1024 };
static const int LENGTH[] = {0, 19, 2, 13, 2, 9, 5, 5, 11, 14, 11, 4};

typedef struct { uint32_t query, id; float at; R3Vector normal; } Hit;
typedef struct {
    R3World *world;
    R3RigidBodyHandle bodies[MAX_ID];
    R3ColliderHandle colliders[MAX_ID];
    bool used[MAX_ID];
    R3ImpulseJointHandle joints[MAX_JOINTS];
    uint32_t ends[MAX_JOINTS][2];
    Hit hits[SOL_HITS];
    int count;
} World;

static bool well(void) { return r3LastStatus() == R3_OK; }
static float number(const uint32_t *p) { float f; memcpy(&f, p, 4); return f; }
static R3Vector vec(const uint32_t *p) { return (R3Vector){number(p), number(p + 1), number(p + 2)}; }
static R3Rotation turn(const uint32_t *p) { return (R3Rotation){number(p), number(p + 1), number(p + 2), number(p + 3)}; }
static bool known(const World *w, uint32_t id) { return id && id < MAX_ID && w->used[id]; }
static uint32_t name(const World *w, R3ColliderHandle c) {
    for (uint32_t id = 1; id < MAX_ID; ++id)
        if (w->used[id] && w->colliders[id].index == c.index && w->colliders[id].generation == c.generation) return id;
    return 0;
}

const char *sol_name(void) { return "Rapier C binding b716d375, enhanced determinism"; }
// This build has one thread. It takes no notice of `workers`.
void *sol_open(int workers) {
    (void)workers;
    World *w = calloc(1, sizeof *w);
    if (!w || !(w->world = r3NewWorld())) return NULL;
    r3SetGravity(w->world, (R3Vector){0, -9.81f, 0});
    r3SetTimeStep(w->world, 1.f / 60);
    return w;
}
void sol_close(void *p) { World *w = p; if (w) r3FreeWorld(w->world); free(w); }
// The binding cannot tell.
int sol_asked(void) { return -1; }

static bool add(World *w, const uint32_t *p) {
    const uint32_t id = p[0], kind = p[1], motion = p[2];
    const float a = number(p + 15), b = number(p + 16), c = number(p + 17);
    if (!id || id >= MAX_ID || w->used[id] || motion > 2) return false;
    R3RigidBodyDesc body = motion == 0 ? r3FixedRigidBodyDesc() : motion == 1 ? r3KinematicPositionBasedRigidBodyDesc() : r3DynamicRigidBodyDesc();
    body.position = (R3Pose){vec(p + 8), turn(p + 11)};
    body.ccdEnabled = p[3] & 1;
    body.userData.low = id;
    R3ColliderDesc shape;
    const R3Vector wedge[] = {{-a, -b, -c}, {-a, -b, c}, {a, -b, -c}, {a, -b, c}, {a, b, -c}, {a, b, c}};
    switch (kind) {
    case 1: shape = r3CuboidColliderDesc((R3Vector){a, b, c}); break;
    case 2: shape = r3BallColliderDesc(a); break;
    case 3: shape = r3CylinderColliderDesc(a, b); break;
    case 4: shape = r3CapsuleYColliderDesc(a, b); break;
    case 5:
        shape = r3CuboidColliderDesc((R3Vector){a, b, c});
        if (r3ShapeDesc_SetConvexHull(&shape.shape, (R3VectorView){wedge, 6}) != R3_OK) return false;
        break;
    default: return false;
    }
    shape.friction = number(p + 6);
    shape.density = number(p + 7);
    shape.collisionGroups = (R3InteractionGroups){p[4], p[5], 0};
    w->bodies[id] = r3InsertRigidBody(w->world, &body);
    if (!well()) return false;
    w->colliders[id] = r3InsertCollider(w->bodies[id], &shape);
    return w->used[id] = well();
}

// A place of the world as a body has it.
static R3Vector inside(R3RigidBodyHandle body, R3Vector at) {
    const R3Pose p = r3RigidBody_Position(body);
    const R3Vector d = {at.x - p.translation.x, at.y - p.translation.y, at.z - p.translation.z}, u = {-p.rotation.x, -p.rotation.y, -p.rotation.z};
    const float w = p.rotation.w;
    const R3Vector t = {2 * (u.y * d.z - u.z * d.y), 2 * (u.z * d.x - u.x * d.z), 2 * (u.x * d.y - u.y * d.x)};
    return (R3Vector){d.x + w * t.x + u.y * t.z - u.z * t.y, d.y + w * t.y + u.z * t.x - u.x * t.z, d.z + w * t.z + u.x * t.y - u.y * t.x};
}
static bool join(World *w, const uint32_t *p) {
    const uint32_t id = p[0], type = p[1], a = p[2], b = p[3];
    // Nothing can hang on the world itself. It needs a fixed body.
    if (!id || id >= MAX_JOINTS || w->ends[id][0] || a == b || !known(w, a) || !known(w, b)) return false;
    R3JointDesc joint;
    const R3Vector from = vec(p + 4), to = type == 3 ? vec(p + 7) : from;
    if (type == 1) joint = r3SphericalJointDesc();
    else if (type == 2) {
        // The axis counts in both bodies, so they must not be turned yet.
        joint = r3RevoluteJointDesc(vec(p + 7));
        if (r3JointDesc_SetLimits(&joint, R3_AXIS_ANG_X, number(p + 10), number(p + 11)) != R3_OK) return false;
    } else if (type == 3) {
        // A rope has only a longest length.
        if (number(p + 10) != 0) return false;
        joint = r3RopeJointDesc(number(p + 11));
    } else return false;
    joint.localFrame1.translation = inside(w->bodies[a], from);
    joint.localFrame2.translation = inside(w->bodies[b], to);
    joint.userData.low = id | (uint64_t)a << 16 | (uint64_t)b << 32;
    w->joints[id] = r3InsertImpulseJoint(w->bodies[a], w->bodies[b], &joint);
    if (!well()) return false;
    w->ends[id][0] = a;
    w->ends[id][1] = b;
    return true;
}

typedef struct { const R3ColliderHandle *list; int count; } Seen;
static R3Bool fresh(void *data, const struct R3ReadContext *context, R3ColliderHandle c) {
    (void)context;
    const Seen *seen = data;
    for (int i = 0; i < seen->count; ++i) if (seen->list[i].index == c.index && seen->list[i].generation == c.generation) return 0;
    return 1;
}
static int nearer(const void *x, const void *y) {
    const Hit *a = x, *b = y;
    return a->query != b->query ? (a->query > b->query) - (a->query < b->query) : a->at != b->at ? (a->at > b->at) - (a->at < b->at) : (a->id > b->id) - (a->id < b->id);
}
static bool query(World *w, uint32_t op, const uint32_t *p) {
    R3QueryOptions options = r3DefaultQueryOptions();
    options.filter.use_groups = 1;
    options.filter.groups = (R3InteractionGroups){p[1], p[2], 0};
    if (known(w, p[3])) options.filter.exclude_rigid_body = w->bodies[p[3]];
    const R3Vector at = vec(p + 4);
    const int first = w->count;
    if (op == RAY) {
        R3RayHit all[SOL_HITS];
        const size_t n = r3IntersectRay(w->world, &options, at, vec(p + 7), 1, 1, all, SOL_HITS);
        if (!well() || n > (size_t)(SOL_HITS - w->count)) return false;
        for (size_t i = 0; i < n; ++i) w->hits[w->count++] = (Hit){p[0], name(w, all[i].collider), all[i].time_of_impact, all[i].normal};
    } else {
        R3SharedShape *box = r3CuboidSharedShape(vec(p + (op == SWEEP ? 10 : 7)));
        if (!box) return false;
        const R3Pose pose = {at, {0, 0, 0, 1}};
        R3ColliderHandle seen[SOL_HITS];
        bool good = true;
        if (op == SWEEP) {
            // A cast gives one hit. So it asks again without all that it knows.
            Seen known_ones = {seen, 0};
            options.predicate = fresh;
            options.userData = &known_ones;
            R3ShapeCastOptions cast = r3DefaultShapeCastOptions();
            cast.max_time_of_impact = 1;
            while (good) {
                const R3OptionalShapeCastHit h = r3TryCastShape(w->world, &options, pose, vec(p + 7), box, cast);
                if (!well() || w->count == SOL_HITS) good = false;
                else if (!h.found) break;
                else {
                    seen[known_ones.count++] = h.hit.collider;
                    w->hits[w->count++] = (Hit){p[0], name(w, h.hit.collider), h.hit.time_of_impact, h.hit.normal1};
                }
            }
        } else {
            // Nobody says which way out is the shortest, so there is no normal.
            const size_t n = r3IntersectShape(w->world, &options, pose, box, seen, SOL_HITS);
            good = well() && n <= (size_t)(SOL_HITS - w->count);
            for (size_t i = 0; good && i < n; ++i) w->hits[w->count++] = (Hit){p[0], name(w, seen[i]), 0, {0, 0, 0}};
        }
        r3FreeSharedShape(box);
        if (!good) return false;
    }
    qsort(w->hits + first, w->count - first, sizeof(Hit), nearer);
    return true;
}

static bool command(World *w, const uint32_t *p) {
    const uint32_t id = p[1];
    if (*p == ADD) return add(w, p + 1);
    if (*p == JOIN) return join(w, p + 1);
    if (*p == CUT) {
        if (!id || id >= MAX_JOINTS || !w->ends[id][0]) return false;
        w->ends[id][0] = 0;
        return r3RemoveImpulseJoint(w->joints[id], 1) == R3_OK;
    }
    if (!known(w, id)) return false;
    const R3RigidBodyHandle b = w->bodies[id];
    switch (*p) {
    case REMOVE:
        for (int i = 0; i < MAX_JOINTS; ++i) if (w->ends[i][0] && (w->ends[i][0] == id || w->ends[i][1] == id)) return false;
        w->used[id] = false;
        return r3RemoveRigidBody(b, 1) == R3_OK;
    case MOVE: {
        const R3Pose to = {vec(p + 2), turn(p + 5)}, at = r3RigidBody_Position(b);
        return memcmp(&to, &at, sizeof to) == 0 || r3RigidBody_SetNextKinematicPosition(b, to) == R3_OK;
    }
    case PUSH: return r3RigidBody_ApplyImpulse(b, vec(p + 2), 1) == R3_OK;
    case SPEED: return r3RigidBody_SetLinvel(b, vec(p + 2), 1) == R3_OK;
    case MEET: {
        const R3InteractionGroups was = r3Collider_CollisionGroups(w->colliders[id]);
        // The same groups again would count as a change, and nothing would sleep.
        return (was.memberships == p[2] && was.filter == p[3]) || r3Collider_SetCollisionGroups(w->colliders[id], (R3InteractionGroups){p[2], p[3], 0}) == R3_OK;
    }
    }
    return false;
}

static uint32_t *put(uint32_t *o, const float *v, int n) {
    for (int i = 0; i < n; ++i) { const float f = v[i] + 0.f; memcpy(o++, &f, 4); }
    return o;
}
typedef struct { uint32_t a, b, points; float v[4]; } Touch;
static int lower(const void *x, const void *y) { const Touch *a = x, *b = y; return a->a != b->a ? (a->a > b->a) - (a->a < b->a) : (a->b > b->b) - (a->b < b->b); }

int sol_tick(void *world, const uint32_t *commands, int count, int build, uint32_t *out, int room) {
    World *w = world;
    w->count = 0;
    for (int pass = 0; pass < 2; ++pass) {
        for (int at = 0; at < count;) {
            const uint32_t op = commands[at];
            if (op < ADD || op > MEET || at + LENGTH[op] > count) return -1;
            const bool asks = op >= RAY && op <= OVERLAP;
            if (asks == (pass == 0) && !(build && op > CUT && op != MEET) && !(asks ? query(w, op, commands + at + 1) : command(w, commands + at))) return -1;
            at += LENGTH[op];
        }
    }
    if (build) return 0;
    if (r3Step(w->world, NULL, NULL) != R3_OK) return -1;
    static _Thread_local R3ContactPair pairs[PAIRS];
    static _Thread_local Touch touches[PAIRS];
    const size_t all = r3ContactPairs(w->world, pairs, PAIRS);
    if (all > PAIRS || !well()) return -1;
    int met = 0;
    for (size_t i = 0; i < all; ++i) {
        R3ContactPoint points[16];
        const size_t n = r3ContactPoints(pairs[i].collider1, pairs[i].collider2, points, 16);
        if (!n || n > 16) continue;
        Touch t = {name(w, pairs[i].collider1), name(w, pairs[i].collider2), (uint32_t)n, {points[0].normal.x, points[0].normal.y, points[0].normal.z, -points[0].distance}};
        for (size_t k = 1; k < n; ++k) t.v[3] = fmaxf(t.v[3], -points[k].distance);
        if (t.a > t.b) { const uint32_t a = t.a; t.a = t.b; t.b = a; for (int k = 0; k < 3; ++k) t.v[k] = -t.v[k]; }
        touches[met++] = t;
    }
    qsort(touches, met, sizeof *touches, lower);
    int bodies = 0;
    for (int id = 1; id < MAX_ID; ++id) bodies += w->used[id];
    const int total = SOL_HEAD + SOL_BODY * bodies + SOL_TOUCH * met + SOL_HIT * w->count;
    if (total > room) return -1;
    uint32_t *o = out + SOL_HEAD, awake = 0;
    for (uint32_t id = 1; id < MAX_ID; ++id) {
        if (!w->used[id]) continue;
        const R3RigidBodyHandle b = w->bodies[id];
        const R3Pose p = r3RigidBody_Position(b);
        const R3Vector v = r3RigidBody_Linvel(b), s = r3RigidBody_Angvel(b);
        const float k = p.rotation.w < 0 ? -1 : 1;
        *o++ = id;
        o = put(o, (float[]){p.translation.x, p.translation.y, p.translation.z, k * p.rotation.x, k * p.rotation.y, k * p.rotation.z, k * p.rotation.w, v.x, v.y, v.z, s.x, s.y, s.z}, 13);
        const bool free = r3RigidBody_BodyType(b) == R3_DYNAMIC, asleep = free && r3RigidBody_IsSleeping(b);
        *o++ = asleep;
        awake += free && !asleep;
    }
    for (int i = 0; i < met; ++i) { *o++ = touches[i].a; *o++ = touches[i].b; *o++ = touches[i].points; o = put(o, touches[i].v, 4); }
    for (int i = 0; i < w->count; ++i) { const Hit *h = &w->hits[i]; *o++ = h->query; *o++ = h->id; o = put(o, (float[]){h->at, h->normal.x, h->normal.y, h->normal.z}, 4); }
    out[0] = bodies;
    out[1] = met;
    out[2] = w->count;
    out[3] = awake;
    return total;
}

int sol_save(void *world, uint8_t *out, int room) {
    R3Bytes *bytes = r3SerializeWorld(((World *)world)->world);
    if (!bytes) return -1;
    const R3ByteView v = r3Bytes_Data(bytes);
    if (v.count <= (size_t)room) memcpy(out, v.data, v.count);
    r3FreeBytes(bytes);
    return (int)v.count;
}
// The bytes have the whole world, with new handles.
int sol_load(void *world, const uint8_t *bytes, int count) {
    World *w = world;
    R3World *made = r3DeserializeWorld(bytes, count);
    if (!made) return -1;
    r3FreeWorld(w->world);
    memset(w, 0, sizeof *w);
    w->world = made;
    R3RigidBodyHandle bodies[SOL_BODIES];
    R3ImpulseJointHandle joints[MAX_JOINTS];
    const size_t n = r3RigidBodyHandles(made, bodies, SOL_BODIES), m = r3ImpulseJointHandles(made, joints, MAX_JOINTS);
    if (n > SOL_BODIES || m > MAX_JOINTS) return -1;
    for (size_t i = 0; i < n; ++i) {
        const uint64_t id = r3RigidBody_UserData(bodies[i]).low;
        if (!id || id >= MAX_ID || w->used[id] || r3RigidBody_Colliders(bodies[i], &w->colliders[id], 1) != 1) return -1;
        w->bodies[id] = bodies[i];
        w->used[id] = true;
    }
    for (size_t i = 0; i < m; ++i) {
        const uint64_t v = r3ImpulseJoint_UserData(joints[i]).low, id = v & 0xffff;
        if (!id || id >= MAX_JOINTS || w->ends[id][0]) return -1;
        w->joints[id] = joints[i];
        w->ends[id][0] = v >> 16 & 0xffff;
        w->ends[id][1] = v >> 32 & 0xffff;
    }
    return count;
}
