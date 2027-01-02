// Jolt 5.5.0 behind solver.h. It has no rule of the game in it.
#include <Jolt/Jolt.h>
#include <Jolt/RegisterTypes.h>
#include <Jolt/ConfigurationString.h>
#include <Jolt/Core/Factory.h>
#include <Jolt/Core/JobSystemSingleThreaded.h>
#include <Jolt/Core/JobSystemThreadPool.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/StateRecorder.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Collision/CastResult.h>
#include <Jolt/Physics/Collision/CollideShape.h>
#include <Jolt/Physics/Collision/CollisionCollectorImpl.h>
#include <Jolt/Physics/Collision/RayCast.h>
#include <Jolt/Physics/Collision/ShapeCast.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Collision/Shape/CapsuleShape.h>
#include <Jolt/Physics/Collision/Shape/ConvexHullShape.h>
#include <Jolt/Physics/Collision/Shape/CylinderShape.h>
#include <Jolt/Physics/Collision/Shape/SphereShape.h>
#include <Jolt/Physics/Constraints/DistanceConstraint.h>
#include <Jolt/Physics/Constraints/HingeConstraint.h>
#include <Jolt/Physics/Constraints/PointConstraint.h>
#include <Jolt/Physics/Constraints/SwingTwistConstraint.h>
#include <algorithm>
#include <atomic>
#include <cstring>
#include <memory>
#include <mutex>
#include <tuple>
#include <vector>
#include "solver.h"

using namespace JPH;

namespace {
enum { ADD = 1, REMOVE, JOIN, CUT, MOVE, PUSH, SPEED, RAY, SWEEP, OVERLAP, MEET, PUSH_AT, LIMB };
enum { MAX_ID = 1024, MAX_JOINTS = 64, MAX_LAYERS = 64 };
constexpr float DT = 1.0f / 60;
constexpr int LENGTH[] = {0, 19, 2, 13, 2, 9, 5, 5, 11, 14, 11, 4, 8, 24};

std::atomic<int> asked;
AllocateFunction plain;
AlignedAllocateFunction aligned;
ReallocateFunction again;
void start() {
    static std::once_flag once;
    std::call_once(once, [] {
        RegisterDefaultAllocator();
        plain = Allocate;
        aligned = AlignedAllocate;
        again = Reallocate;
        Allocate = [](size_t n) { ++asked; return plain(n); };
        AlignedAllocate = [](size_t n, size_t a) { ++asked; return aligned(n, a); };
        Reallocate = [](void *p, size_t old, size_t n) { ++asked; return again(p, old, n); };
        Factory::sInstance = new Factory();
        RegisterTypes();
    });
}

// Each pair of layer and mask is one object layer of Jolt. Two bodies meet if each
// mask has a bit of the other layer. This is the rule of controller3d.
struct Layers final : BroadPhaseLayerInterface, ObjectVsBroadPhaseLayerFilter, ObjectLayerPairFilter {
    struct Rule { uint32 layer, mask; bool moving; } rules[MAX_LAYERS];
    uint count = 0;
    int find(uint32 layer, uint32 mask, bool moving) {
        for (uint i = 0; i < count; ++i)
            if (rules[i].layer == layer && rules[i].mask == mask && rules[i].moving == moving) return int(i);
        if (count == MAX_LAYERS) return -1;
        rules[count] = {layer, mask, moving};
        return int(count++);
    }
    bool meets(uint32 layer, uint32 mask, ObjectLayer b) const { return (layer & rules[b].mask) && (rules[b].layer & mask); }
    uint GetNumBroadPhaseLayers() const override { return 2; }
    BroadPhaseLayer GetBroadPhaseLayer(ObjectLayer a) const override { return BroadPhaseLayer(rules[a].moving); }
    bool ShouldCollide(ObjectLayer a, ObjectLayer b) const override { return meets(rules[a].layer, rules[a].mask, b); }
    bool ShouldCollide(ObjectLayer a, BroadPhaseLayer b) const override { return rules[a].moving || b == BroadPhaseLayer(1); }
};

struct Touch { uint32 a, b, points; Vec3 normal; float depth; };
// A fast body can touch the same one twice in a tick, in the step and in the search
// of its way. Workers tell of both in any order, so the numbers decide.
bool before(const Touch &a, const Touch &b) {
    const auto key = [](const Touch &t) { return std::make_tuple(t.a, t.b, t.depth, t.points, t.normal.GetX(), t.normal.GetY(), t.normal.GetZ()); };
    return key(a) < key(b);
}
// Workers can call this at the same time.
struct Touches final : ContactListener {
    std::mutex lock;
    Touch list[SOL_TOUCHES];
    int count = 0;
    bool full = false;
    void add(const Body &a, const Body &b, const ContactManifold &m) {
        const uint32 x = uint32(a.GetUserData()), y = uint32(b.GetUserData());
        const Touch t{std::min(x, y), std::max(x, y), uint32(m.mRelativeContactPointsOn1.size()),
                      x < y ? m.mWorldSpaceNormal : -m.mWorldSpaceNormal, m.mPenetrationDepth};
        std::lock_guard guard(lock);
        if (count == SOL_TOUCHES) full = true;
        else list[count++] = t;
    }
    void OnContactAdded(const Body &a, const Body &b, const ContactManifold &m, ContactSettings &) override { add(a, b, m); }
    void OnContactPersisted(const Body &a, const Body &b, const ContactManifold &m, ContactSettings &) override { add(a, b, m); }
};

struct Bytes final : StateRecorder {
    std::vector<uint8_t> data;
    size_t at = 0;
    bool failed = false;
    void WriteBytes(const void *from, size_t n) override { auto p = static_cast<const uint8_t *>(from); data.insert(data.end(), p, p + n); }
    void ReadBytes(void *to, size_t n) override {
        if (failed || n > data.size() - at) { failed = true; memset(to, 0, n); return; }
        memcpy(to, data.data() + at, n);
        at += n;
    }
    bool IsEOF() const override { return at >= data.size(); }
    bool IsFailed() const override { return failed; }
};

struct Hit { uint32 query, id; float at; Vec3 normal; };

struct World {
    Layers layers;
    Touches touches;
    PhysicsSystem physics;
    TempAllocatorImpl temp{8 << 20};
    std::unique_ptr<JobSystem> jobs;
    BodyID ids[MAX_ID];
    Ref<Constraint> joints[MAX_JOINTS];
    uint32 ends[MAX_JOINTS][2]{};
    std::vector<Hit> hits;

    explicit World(int workers) {
        if (workers > 0) jobs = std::make_unique<JobSystemThreadPool>(cMaxPhysicsJobs, cMaxPhysicsBarriers, workers);
        else jobs = std::make_unique<JobSystemSingleThreaded>(cMaxPhysicsJobs);
        physics.Init(SOL_BODIES, 0, 2048, 2048, layers, layers, layers);
        physics.SetContactListener(&touches);
    }
    BodyInterface &api() { return physics.GetBodyInterface(); }
    Body *body(uint32 id) {
        if (!id || id >= MAX_ID || ids[id].IsInvalid()) return nullptr;
        return physics.GetBodyLockInterfaceNoLock().TryGetBody(ids[id]);
    }
};

struct Reader {
    const uint32_t *p;
    uint32 word() { return *p++; }
    float number() { float f; memcpy(&f, p++, 4); return f; }
    Vec3 vec() { const float x = number(), y = number(), z = number(); return {x, y, z}; }
    Quat turn() { const float x = number(), y = number(), z = number(), w = number(); return {x, y, z, w}; }
};

const Shape *shape(uint32 kind, float a, float b, float c) {
    ShapeSettings::ShapeResult made;
    const float round = std::min(.01f, .25f * std::min({a, b, c}));
    switch (kind) {
    case 1: made = BoxShapeSettings(Vec3(a, b, c), round).Create(); break;
    case 2: made = SphereShapeSettings(a).Create(); break;
    case 3: made = CylinderShapeSettings(a, b, .01f).Create(); break;
    case 4: made = CapsuleShapeSettings(a, b).Create(); break;
    case 5: {
        // A wedge that climbs to +X.
        const Vec3 points[] = {{-a, -b, -c}, {-a, -b, c}, {a, -b, -c}, {a, -b, c}, {a, b, -c}, {a, b, c}};
        made = ConvexHullShapeSettings(points, 6, .01f).Create();
        break;
    }
    default: return nullptr;
    }
    if (!made.IsValid()) return nullptr;
    const Shape *out = made.Get();
    out->AddRef();
    return out;
}

bool add(World &w, Reader r) {
    const uint32 id = r.word(), kind = r.word(), motion = r.word(), flags = r.word(), layer = r.word(), mask = r.word();
    const float friction = r.number(), density = r.number();
    const Vec3 at = r.vec();
    const Quat turn = r.turn();
    const float a = r.number(), b = r.number(), c = r.number();
    if (!id || id >= MAX_ID || !w.ids[id].IsInvalid() || motion > 2 || !turn.IsNormalized(1.0e-3f)) return false;
    const int rule = w.layers.find(layer, mask, motion != 0);
    const Shape *s = rule < 0 ? nullptr : shape(kind, a, b, c);
    if (!s) return false;
    BodyCreationSettings settings(s, at, turn.Normalized(), EMotionType(motion), ObjectLayer(rule));
    s->Release();
    settings.mUserData = id;
    settings.mFriction = friction;
    settings.mMaxLinearVelocity = 1000;
    if (flags & 1) settings.mMotionQuality = EMotionQuality::LinearCast;
    if (motion == 2) {
        settings.mOverrideMassProperties = EOverrideMassProperties::CalculateMassAndInertia;
        auto mass = settings.GetShape()->GetMassProperties();
        mass.ScaleToMass(density * settings.GetShape()->GetVolume());
        settings.mMassPropertiesOverride = mass;
        settings.mOverrideMassProperties = EOverrideMassProperties::MassAndInertiaProvided;
    }
    w.ids[id] = w.api().CreateAndAddBody(settings, motion ? EActivation::Activate : EActivation::DontActivate);
    return !w.ids[id].IsInvalid();
}

bool join(World &w, Reader r) {
    const uint32 id = r.word(), type = r.word(), a = r.word(), b = r.word();
    const Vec3 p = r.vec(), q = r.vec();
    const float lo = r.number(), hi = r.number();
    Body *x = w.body(a), *y = b ? w.body(b) : &Body::sFixedToWorld;
    if (!id || id >= MAX_JOINTS || w.joints[id] || !x || !y || a == b) return false;
    TwoBodyConstraint *made = nullptr;
    if (type == 1) {
        PointConstraintSettings s;
        s.mPoint1 = s.mPoint2 = p;
        made = s.Create(*x, *y);
    } else if (type == 2) {
        if (!q.IsNormalized(1.0e-3f)) return false;
        HingeConstraintSettings s;
        s.mPoint1 = s.mPoint2 = p;
        s.mHingeAxis1 = s.mHingeAxis2 = q.Normalized();
        s.mNormalAxis1 = s.mNormalAxis2 = q.Normalized().GetNormalizedPerpendicular();
        s.mLimitsMin = lo;
        s.mLimitsMax = hi;
        s.mMaxFrictionTorque = 2;
        made = s.Create(*x, *y);
    } else if (type == 3) {
        DistanceConstraintSettings s;
        s.mPoint1 = p;
        s.mPoint2 = q;
        s.mMinDistance = lo;
        s.mMaxDistance = hi;
        made = s.Create(*x, *y);
    } else return false;
    w.joints[id] = made;
    w.ends[id][0] = a;
    w.ends[id][1] = b;
    w.physics.AddConstraint(made);
    return true;
}

// A joint of a body such as a knee or a shoulder. Each side has its own axes, so the
// limits count from the pose where both are the same, and not from the one of now.
bool limb(World &w, Reader r) {
    const uint32 id = r.word(), type = r.word(), a = r.word(), b = r.word();
    const Vec3 p = r.vec(), axis1 = r.vec(), side1 = r.vec(), axis2 = r.vec(), side2 = r.vec();
    const float lo = r.number(), hi = r.number(), cone = r.number(), friction = r.number();
    Body *x = w.body(a), *y = w.body(b);
    if (!id || id >= MAX_JOINTS || w.joints[id] || !x || !y || a == b) return false;
    for (const Vec3 v : {axis1, side1, axis2, side2}) if (!v.IsNormalized(1.0e-3f)) return false;
    if (std::abs(axis1.Dot(side1)) > 1.0e-3f || std::abs(axis2.Dot(side2)) > 1.0e-3f) return false;
    if (!(lo >= -JPH_PI && lo <= 0 && hi >= 0 && hi <= JPH_PI && cone >= 0 && cone <= JPH_PI && friction >= 0)) return false;
    TwoBodyConstraint *made = nullptr;
    if (type == 1) {
        HingeConstraintSettings s;
        s.mPoint1 = s.mPoint2 = p;
        s.mHingeAxis1 = axis1;
        s.mNormalAxis1 = side1;
        s.mHingeAxis2 = axis2;
        s.mNormalAxis2 = side2;
        s.mLimitsMin = lo;
        s.mLimitsMax = hi;
        s.mMaxFrictionTorque = friction;
        made = s.Create(*x, *y);
    } else if (type == 2) {
        SwingTwistConstraintSettings s;
        s.mPosition1 = s.mPosition2 = p;
        s.mTwistAxis1 = axis1;
        s.mPlaneAxis1 = side1;
        s.mTwistAxis2 = axis2;
        s.mPlaneAxis2 = side2;
        s.mNormalHalfConeAngle = s.mPlaneHalfConeAngle = cone;
        s.mTwistMinAngle = lo;
        s.mTwistMaxAngle = hi;
        s.mMaxFrictionTorque = friction;
        made = s.Create(*x, *y);
    } else return false;
    // A hit pulls a chain of light parts apart. These need more rounds than a crate.
    made->SetNumVelocityStepsOverride(24);
    made->SetNumPositionStepsOverride(10);
    w.joints[id] = made;
    w.ends[id][0] = a;
    w.ends[id][1] = b;
    w.physics.AddConstraint(made);
    return true;
}

// What is asleep can lean on this one.
void wake(World &w, const Body &b) {
    AABox box = b.GetWorldSpaceBounds();
    box.ExpandBy(Vec3::sReplicate(.05f));
    w.api().ActivateBodiesInAABox(box, {}, {});
}

bool remove(World &w, uint32 id) {
    const Body *b = w.body(id);
    if (!b) return false;
    for (uint i = 0; i < MAX_JOINTS; ++i) if (w.joints[i] && (w.ends[i][0] == id || w.ends[i][1] == id)) return false;
    wake(w, *b);
    w.api().RemoveBody(w.ids[id]);
    w.api().DestroyBody(w.ids[id]);
    w.ids[id] = BodyID();
    return true;
}

bool cut(World &w, uint32 id) {
    if (!id || id >= MAX_JOINTS || !w.joints[id]) return false;
    w.physics.RemoveConstraint(w.joints[id]);
    w.joints[id] = nullptr;
    for (const uint32 end : w.ends[id]) if (const Body *b = w.body(end); b && b->IsDynamic()) w.api().ActivateBody(b->GetID());
    return true;
}

// The rule of controller3d for queries: each side needs a bit of the other one.
struct Wanted final : ObjectLayerFilter {
    const Layers &layers;
    uint32 layer, mask;
    Wanted(const Layers &all, uint32 l, uint32 m) : layers(all), layer(l), mask(m) {}
    bool ShouldCollide(ObjectLayer other) const override { return layers.meets(layer, mask, other); }
};
struct Other final : BodyFilter {
    BodyID not_this;
    bool ShouldCollide(const BodyID &id) const override { return id != not_this; }
};

bool query(World &w, uint32 op, Reader r) {
    const uint32 number = r.word(), layer = r.word(), mask = r.word(), exclude = r.word();
    const Wanted wanted(w.layers, layer, mask);
    Other other;
    if (w.body(exclude)) other.not_this = w.ids[exclude];
    const auto &scene = w.physics.GetNarrowPhaseQuery();
    const auto name = [&](const BodyID &id) { return uint32(w.physics.GetBodyLockInterfaceNoLock().TryGetBody(id)->GetUserData()); };
    const auto first = w.hits.size();
    const Vec3 at = r.vec();
    if (op == RAY) {
        const RRayCast ray(at, r.vec());
        AllHitCollisionCollector<CastRayCollector> all;
        RayCastSettings settings;
        settings.mBackFaceModeConvex = EBackFaceMode::IgnoreBackFaces;
        scene.CastRay(ray, settings, all, {}, wanted, other);
        for (const auto &h : all.mHits) {
            const Body *b = w.physics.GetBodyLockInterfaceNoLock().TryGetBody(h.mBodyID);
            w.hits.push_back({number, name(h.mBodyID), h.mFraction, b->GetWorldSpaceSurfaceNormal(h.mSubShapeID2, ray.GetPointOnRay(h.mFraction))});
        }
    } else {
        const Vec3 way = op == SWEEP ? r.vec() : Vec3::sZero(), half = r.vec();
        if (half.ReduceMin() <= 0) return false;
        const BoxShape box(half, 0);
        box.SetEmbedded();
        if (op == SWEEP) {
            AllHitCollisionCollector<CastShapeCollector> all;
            // A box that is in something already has hit it, also on its way out.
            ShapeCastSettings settings;
            settings.mBackFaceModeConvex = EBackFaceMode::CollideWithBackFaces;
            scene.CastShape(RShapeCast(&box, Vec3::sReplicate(1), RMat44::sTranslation(at), way), settings, at, all, {}, wanted, other);
            for (const auto &h : all.mHits) w.hits.push_back({number, name(h.mBodyID2), h.mFraction, -h.mPenetrationAxis.NormalizedOr(Vec3::sZero())});
        } else {
            AllHitCollisionCollector<CollideShapeCollector> all;
            scene.CollideShape(&box, Vec3::sReplicate(1), RMat44::sTranslation(at), {}, at, all, {}, wanted, other);
            // A touch alone is no overlap.
            for (const auto &h : all.mHits) if (h.mPenetrationDepth > 1.0e-4f) w.hits.push_back({number, name(h.mBodyID2), 0, -h.mPenetrationAxis.NormalizedOr(Vec3::sZero())});
        }
    }
    std::sort(w.hits.begin() + first, w.hits.end(), [](const Hit &a, const Hit &b) { return a.at != b.at ? a.at < b.at : a.id < b.id; });
    return w.hits.size() <= SOL_HITS;
}

bool command(World &w, const uint32_t *p) {
    Reader r{p + 1};
    switch (*p) {
    case ADD: return add(w, r);
    case REMOVE: return remove(w, r.word());
    case JOIN: return join(w, r);
    case CUT: return cut(w, r.word());
    case LIMB: return limb(w, r);
    case MOVE: {
        const Body *b = w.body(r.word());
        const Vec3 at = r.vec();
        if (!b || !b->IsKinematic()) return false;
        w.api().MoveKinematic(b->GetID(), at, r.turn().Normalized(), DT);
        return true;
    }
    case PUSH: case SPEED: {
        const Body *b = w.body(r.word());
        if (!b || !b->IsDynamic()) return false;
        if (*p == PUSH) w.api().AddImpulse(b->GetID(), r.vec());
        else w.api().SetLinearVelocity(b->GetID(), r.vec());
        return true;
    }
    case PUSH_AT: {
        const Body *b = w.body(r.word());
        const Vec3 by = r.vec();
        if (!b || !b->IsDynamic()) return false;
        w.api().AddImpulse(b->GetID(), by, r.vec());
        return true;
    }
    case MEET: {
        const uint32 id = r.word(), layer = r.word();
        const Body *b = w.body(id);
        const int rule = b && !b->IsStatic() ? w.layers.find(layer, r.word(), true) : -1;
        if (rule < 0) return false;
        w.api().SetObjectLayer(b->GetID(), ObjectLayer(rule));
        return true;
    }
    }
    return false;
}

struct Writer {
    uint32_t *p;
    void word(uint32 v) { *p++ = v; }
    void number(float v) { v += 0.0f; memcpy(p++, &v, 4); }
    void vec(Vec3 v) { number(v.GetX()); number(v.GetY()); number(v.GetZ()); }
};
}

const char *sol_name(void) {
    start();
    static const String name = String("Jolt ") + std::to_string(JPH_VERSION_MAJOR).c_str() + "." + std::to_string(JPH_VERSION_MINOR).c_str() + "." +
        std::to_string(JPH_VERSION_PATCH).c_str() + ", " + GetConfigurationString();
    return name.c_str();
}
void *sol_open(int workers) { start(); return new World(workers); }
void sol_close(void *p) { delete static_cast<World *>(p); }
int sol_asked(void) { return asked.exchange(0); }

int sol_tick(void *world, const uint32_t *commands, int count, int build, uint32_t *out, int room) {
    World &w = *static_cast<World *>(world);
    // Questions are about the boundary at which this tick begins.
    w.hits.clear();
    for (int pass = 0; pass < 2; ++pass) {
        for (int at = 0; at < count;) {
            const uint32 op = commands[at];
            if (op < ADD || op > LIMB || at + LENGTH[op] > count) return -1;
            const bool asks = op >= RAY && op <= OVERLAP;
            if (asks == (pass == 0) && !(build && op > CUT && op != MEET && op != LIMB)) {
                if (!(asks ? query(w, op, Reader{commands + at + 1}) : command(w, commands + at))) return -1;
            }
            at += LENGTH[op];
        }
    }
    if (build) return 0;
    w.touches.count = 0;
    w.touches.full = false;
    if (w.physics.Update(DT, 1, &w.temp, w.jobs.get()) != EPhysicsUpdateError::None || w.touches.full) return -1;
    auto *list = w.touches.list;
    std::sort(list, list + w.touches.count, before);
    const int bodies = int(w.physics.GetNumBodies()), total = SOL_HEAD + SOL_BODY * bodies + SOL_TOUCH * w.touches.count + SOL_HIT * int(w.hits.size());
    if (total > room) return -1;
    Writer o{out + SOL_HEAD};
    uint32 awake = 0;
    for (uint32 id = 1; id < MAX_ID; ++id) {
        const Body *b = w.body(id);
        if (!b) continue;
        o.word(id);
        o.vec(b->GetPosition());
        // Both signs are the same turn.
        const Quat q = b->GetRotation().EnsureWPositive();
        for (const float v : {q.GetX(), q.GetY(), q.GetZ(), q.GetW()}) o.number(v);
        o.vec(b->GetLinearVelocity());
        o.vec(b->GetAngularVelocity());
        const bool asleep = b->IsDynamic() && !b->IsActive();
        o.word(asleep);
        awake += b->IsDynamic() && !asleep;
    }
    for (int i = 0; i < w.touches.count; ++i) { o.word(list[i].a); o.word(list[i].b); o.word(list[i].points); o.vec(list[i].normal); o.number(list[i].depth); }
    for (const Hit &h : w.hits) { o.word(h.query); o.word(h.id); o.number(h.at); o.vec(h.normal); }
    out[0] = uint32_t(bodies);
    out[1] = uint32_t(w.touches.count);
    out[2] = uint32_t(w.hits.size());
    out[3] = awake;
    return total;
}

int sol_save(void *world, uint8_t *out, int room) {
    Bytes b;
    static_cast<World *>(world)->physics.SaveState(b);
    if (b.data.size() <= size_t(room)) memcpy(out, b.data.data(), b.data.size());
    return int(b.data.size());
}
int sol_load(void *world, const uint8_t *bytes, int count) {
    Bytes b;
    b.data.assign(bytes, bytes + count);
    if (!static_cast<World *>(world)->physics.RestoreState(b) || b.failed || b.at != b.data.size()) return -1;
    return count;
}
