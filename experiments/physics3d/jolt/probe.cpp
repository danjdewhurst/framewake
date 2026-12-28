// One fixture, two ABIs. Blood owns the action tape, event keys, order and support.
#include <Jolt/Jolt.h>
#include <Jolt/RegisterTypes.h>
#include <Jolt/ConfigurationString.h>
#include <Jolt/Core/Factory.h>
#include <Jolt/Core/JobSystemSingleThreaded.h>
#include <Jolt/Core/JobSystemThreadPool.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/StateRecorderImpl.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Collision/Shape/SphereShape.h>
#include <Jolt/Physics/Constraints/HingeConstraint.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iterator>
#include <mutex>
#include <vector>

#ifdef __EMSCRIPTEN__
#include <emscripten.h>
EM_JS(int, probe_action, (int t, int trial), { return policy.probe_action(t, trial); });
EM_JS(int, probe_lift, (int t), { return policy.probe_lift(t); });
EM_JS(int, probe_pair, (int a, int b, int start), { return policy.probe_pair(a,b,start); });
EM_JS(int, probe_support, (int old, int id, float y, int n), { return policy.probe_support(old,id,y,n); });
EM_JS(int, probe_order, (uint32_t *events, int n), {
    scratch.set(HEAPU32.subarray(events/4,events/4+n));
    if (!policy.probe_order(scratch.byteOffset,n)) return 0;
    HEAPU32.set(scratch.subarray(0,n),events/4);
    return 1;
});
#else
#include "policy.h"
#endif

using namespace JPH;
using Clock = std::chrono::steady_clock;
constexpr int ticks = 3600;
constexpr float dt = 1.0f / 60;

static void check(bool ok, const char *message) {
    if (!ok) {
        fprintf(stderr, "Failed: %s\n", message);
        abort();
    }
}

struct Layers : BroadPhaseLayerInterface, ObjectVsBroadPhaseLayerFilter, ObjectLayerPairFilter {
    uint GetNumBroadPhaseLayers() const override { return 2; }
    BroadPhaseLayer GetBroadPhaseLayer(ObjectLayer layer) const override { return BroadPhaseLayer(layer); }
    bool ShouldCollide(ObjectLayer a, ObjectLayer b) const override { return a || b; }
    bool ShouldCollide(ObjectLayer a, BroadPhaseLayer b) const override { return a || b == BroadPhaseLayer(1); }
};

// Callbacks may run on workers. Pass only values to Blood, after Update joins.
struct Contacts : ContactListener {
    struct Event { BodyID a, b; bool start; };
    struct Surface { BodyID other; float y; uint points; };
    std::mutex lock;
    Event changes[512];
    Surface surfaces[16];
    uint count = 0, candidates = 0;
    BodyID rider;

    void contact(const Body &a, const Body &b, const ContactManifold &m, bool start) {
        const auto x = a.GetID(), y = b.GetID();
        if (!start && x != rider && y != rider) return;
        std::lock_guard guard(lock);
        if (start) {
            check(count < 512, "start overflow");
            changes[count++] = {x, y, true};
        }
        if (x == rider || y == rider) {
            check(candidates < 16, "rider overflow");
            const float ny = m.mWorldSpaceNormal.GetY();
            surfaces[candidates++] = {x == rider ? y : x, x == rider ? -ny : ny,
                                      uint(m.mRelativeContactPointsOn1.size())};
        }
    }
    void OnContactAdded(const Body &a, const Body &b, const ContactManifold &m, ContactSettings &) override {
        contact(a, b, m, true);
    }
    void OnContactPersisted(const Body &a, const Body &b, const ContactManifold &m, ContactSettings &) override {
        contact(a, b, m, false);
    }
    void OnContactRemoved(const SubShapeIDPair &pair) override {
        std::lock_guard guard(lock);
        check(count < 512, "stop overflow");
        changes[count++] = {pair.GetBody1ID(), pair.GetBody2ID(), false};
    }
};

struct Row {
    uint32_t size = 0;
    float data[5 + 119 * 15 + 512 + 4]; // Fork rows append gap and original support.
    void put(float x) {
        check(std::isfinite(x) && size < std::size(data), "row");
        data[size++] = x;
    }
    void vec(Vec3 v) { put(v.GetX()); put(v.GetY()); put(v.GetZ()); }
    bool has(uint a, uint b, bool start) const {
        auto end = data + size;
        return std::find(end - int(data[2]), end, probe_pair(a, b, start)) != end;
    }
    void compare(const Row &other, int t) const {
        if (size == other.size && !memcmp(data, other.data, size * sizeof(float))) return;
        for (uint i = 0; i < std::min(size, other.size); ++i) {
            if (memcmp(&data[i], &other.data[i], 4)) {
                fprintf(stderr, "tick %d word %u: %.9g vs %.9g\n", t, i, data[i], other.data[i]);
                break;
            }
        }
        check(false, "trace mismatch");
    }
};

struct World {
    Layers layers;
    Contacts contacts;
    PhysicsSystem physics;
    BodyID ids[203];
    uint reverse[256]{};
    BodyID retired;
    uint retiredEntity = 0;
    BodyInterface &api = physics.GetBodyInterface();
    JobSystem &jobs;
    TempAllocatorImpl temp{8 << 20};

    Body *lookup(BodyID id) const {
        return physics.GetBodyLockInterfaceNoLock().TryGetBody(id);
    }
    Body &body(uint key) const {
        auto b = lookup(ids[key]);
        check(b && b->GetUserData() == key, "missing body");
        return *b;
    }
    uint entity(BodyID id) const {
        if (id == retired && retiredEntity) return retiredEntity;
        check(id.GetIndex() < 256, "invalid index");
        auto key = reverse[id.GetIndex()];
        check(key && ids[key] == id, "stale callback");
        return key;
    }
    void add(uint key, EMotionType type, const Shape *shape, Vec3 pos, Quat q = Quat::sIdentity()) {
        const bool moving = type != EMotionType::Static;
        BodyCreationSettings settings(shape, pos, q, type, moving);
        settings.mUserData = key;
        if (key == 10) {
            settings.mMotionQuality = EMotionQuality::LinearCast;
            settings.mMaxLinearVelocity = 700;
        }
        const auto id = api.CreateAndAddBody(settings, moving ? EActivation::Activate : EActivation::DontActivate);
        check(!id.IsInvalid() && ids[key].IsInvalid() && !reverse[id.GetIndex()], "duplicate or full");
        ids[key] = id;
        reverse[id.GetIndex()] = key;
    }
    void edit(int action) {
        if (action == 6) api.SetLinearVelocity(ids[6], Vec3(0,6,0));
        else if (action > 0) {
            add(action, EMotionType::Dynamic, new SphereShape(.5f), Vec3(16,3,-8));
            if (action == 202) {
                check(retired.GetIndex() == ids[202].GetIndex() && !lookup(retired) &&
                      ids[201].IsInvalid(), "stale body after reuse");
            }
        } else if (action < 0) {
            retiredEntity = -action;
            retired = ids[retiredEntity];
            api.RemoveBody(retired);
            api.DestroyBody(retired);
            reverse[retired.GetIndex()] = 0;
            ids[retiredEntity] = BodyID();
            check(!lookup(retired), "stale body after removal");
        }
    }
    World(JobSystem &pool, int tick = 0, StateRecorderImpl *save = nullptr) : jobs(pool) {
        physics.Init(256, 0, 4096, 4096, layers, layers, layers);
        check(physics.GetPhysicsSettings().mDeterministicSimulation, "determinism disabled");
        constexpr auto fixed = EMotionType::Static, dyn = EMotionType::Dynamic, kin = EMotionType::Kinematic;
        auto box = [](float x, float y, float z) { return new BoxShape(Vec3(x,y,z), .01f); };
        add(1, fixed, box(45,.5,20), Vec3(0,-.5,0));
        add(2, dyn, box(.5,.5,.5), Vec3(0,5,0));
        add(3, kin, box(2,.2,2), Vec3(-8,1,0));
        api.SetAngularVelocity(ids[3], Vec3(0,1,0));
        add(4, dyn, box(.3,.3,.3), Vec3(-7,1.5,0));
        add(5, kin, box(2,.2,2), Vec3(8,3.4,0));
        add(6, dyn, box(.5,.5,.5), Vec3(8,4.1,0));
        contacts.rider = ids[6];
        add(7, fixed, box(4,.1,2), Vec3(-16,1.1,7), Quat(0,0,-.1305262f,.9914449f));
        add(8, dyn, new SphereShape(.4f), Vec3(-19,2.5,7));
        add(9, fixed, box(.04,2,1), Vec3(20,2,0));
        add(10, dyn, new SphereShape(.1f), Vec3(15,1,0));
        api.SetLinearVelocity(ids[10], Vec3(600,0,0));
        add(11, fixed, box(.1,1.5,.1), Vec3(28,1.5,0));
        add(12, dyn, box(1,1,.1), Vec3(29.2,1.5,0));
        api.SetAngularVelocity(ids[12], Vec3(0,3,0));
        HingeConstraintSettings hinge;
        hinge.mPoint1 = hinge.mPoint2 = Vec3(28.2,1.5,0);
        physics.AddConstraint(hinge.Create(body(11), body(12)));
        add(13, dyn, new SphereShape(.3f), Vec3(0,2,12));
        api.SetLinearVelocity(ids[13], Vec3(2,0,0));
        for (int i = 0; i < 5; i++) {
            const float h = (5-i)*150 / 1000.f;
            add(14+i, fixed, box(.5,h,1), Vec3(i,h,12));
        }
        for (int i = 0; i < 100; i++)
            add(100+i, dyn, box(.5,.5,.5), Vec3(i%10-5,i/10+.5f,-10));
        // SaveState assumes matching bodies, IDs and constraints. Replay topology only.
        if (save) {
            for (int t = 1; t <= tick; t++) edit(probe_action(t, false));
            retiredEntity = 0;
            save->Rewind();
            check(physics.RestoreState(*save) && !save->IsFailed(), "restore");
        }
        physics.SetContactListener(&contacts);
    }
    void step(int t, Row *row, bool trial = false) {
        const int action = probe_action(t, trial);
        edit(action);
        api.MoveKinematic(ids[5], Vec3(8,(1000 + probe_lift(t))/1000.f,0), Quat::sIdentity(), dt);
        contacts.count = contacts.candidates = 0;
        check(physics.Update(dt, 1, &temp, &jobs) == EPhysicsUpdateError::None, "update");
        if (row) record(*row, action);
        retiredEntity = 0;
    }
    void record(Row &row, int action) const {
        uint32_t events[512];
        for (uint i = 0; i < contacts.count; i++) {
            auto &e = contacts.changes[i];
            events[i] = probe_pair(entity(e.a), entity(e.b), e.start);
        }
        check(probe_order(events, contacts.count), "event order");
        uint support = 0, points = 0;
        float normal = 0;
        for (uint i = 0; i < contacts.candidates; i++) {
            auto &s = contacts.surfaces[i];
            uint other = entity(s.other);
            check(other != support, "ambiguous manifold");
            const uint next = probe_support(support, other, s.y, s.points);
            if (next != support) {
                support = next;
                normal = s.y;
                points = s.points;
            }
        }
        row.size = 0;
        row.put(action); row.put(support); row.put(contacts.count); row.put(normal); row.put(points);
        for (uint id = 1; id < std::size(ids); id++) if (!ids[id].IsInvalid()) {
            const Body &b = body(id);
            row.put(id); row.vec(b.GetPosition());
            const auto q = b.GetRotation();
            row.put(q.GetX()); row.put(q.GetY()); row.put(q.GetZ()); row.put(q.GetW());
            row.vec(b.GetLinearVelocity()); row.vec(b.GetAngularVelocity());
            row.put(b.IsDynamic() && !b.IsActive());
        }
        for (uint i = 0; i < contacts.count; i++) row.put(events[i]);
    }
};

static std::atomic<size_t> calls, requested;
static AllocateFunction alloc;
static AlignedAllocateFunction aligned;
static ReallocateFunction resizeBlock;
static void count(size_t n) { ++calls; requested += n; }
static void watchAllocations() {
    RegisterDefaultAllocator();
    alloc = Allocate;
    aligned = AlignedAllocate;
    resizeBlock = Reallocate;
    Allocate = [](size_t n) { count(n); return alloc(n); };
    AlignedAllocate = [](size_t n, size_t a) { count(n); return aligned(n,a); };
    Reallocate = [](void *p, size_t old, size_t n) { count(n); return resizeBlock(p,old,n); };
}

static double ms(Clock::time_point start) {
    return std::chrono::duration<double, std::milli>(Clock::now()-start).count();
}

static void withoutCCD(JobSystem &jobs) {
    World control(jobs);
    control.api.SetMotionQuality(control.ids[10], EMotionQuality::Discrete);
    Row row;
    for (int t = 1; t <= 2; ++t) {
        control.step(t, &row);
        check(!row.has(9, 10, true), "unexpected discrete wall hit");
        if (t == 1) {
            float x = control.body(10).GetPosition().GetX();
            check(x > 20 + .04f + .1f, "discrete shot did not clear wall");
            printf("discrete tick 1 x %.6f\n", x);
        }
    }
}

static void verify(World &w, int t, const Row &row) {
    auto pos = [&](int id) { return w.body(id).GetPosition(); };
    // Match JS Math.fround after one division, including the turnarounds.
    if (t <= 240) {
        float expected = float((1000 + probe_lift(t)) / 1000.0);
        float actual = pos(5).GetY();
        check(!memcmp(&actual, &expected, sizeof(float)), "lift phase bits");
    }
    if (t == 1) {
        // Check both stored dimensions against the JS inputs rounded once to f32.
        for (int i = 0; i < 5; ++i) {
            const float expected = float((5-i) * 0.15);
            const auto *step = static_cast<const BoxShape *>(w.body(14+i).GetShape());
            check(pos(14+i).GetY() == expected && step->GetHalfExtent().GetY() == expected,
                  "stair centre or half-height");
        }
        float x = pos(10).GetX();
        check(x > 19.5f && row.has(9, 10, true), "linear cast travel or wall hit");
        printf("linear cast tick 1 hit 9/10 x %.6f\n", x);
    }
    if (t <= 60) check(pos(10).GetX() < 20, "CCD missed wall");
    if (t == 60) {
        check(pos(2).GetY() < .6f && pos(4).GetZ() < -.5f, "fall or rotation");
        check(pos(8).GetX() > -19 && w.body(8).GetAngularVelocity().GetZ() < 0, "rolling");
        check(pos(12).GetZ() < -.5f, "hinge");
    }
    if (t == 120) {
        check(pos(13).GetX() > 2 && pos(13).GetY() < 1, "stairs");
        check(pos(6).GetY() < 1.8f, "lift");
        for (int i = 0; i < 100; ++i)
            check(!w.body(100+i).IsActive() && std::abs(pos(100+i).GetY() - (i/10 + .5f)) < .1f,
                  "stack sleep or height");
        puts("tick 120 stack asleep 100/100");
    }
}

// Export only the occupied fork rows after the original. File length encodes fork length.
constexpr int forkLimit = 60;
static Row reference[ticks+1+forkLimit];
static int runFork(JobSystem &jobs, StateRecorderImpl &branch, Row *rows) {
    World trial(jobs, 300, &branch);
    for (int i = 0; i < forkLimit; ++i) {
        const int t = 301+i;
        auto &row = rows[i];
        trial.step(t, &row, true);
        const auto &source = reference[t];
        check(source.data[1] == 5, "source lost support");
        // A positive vertical gap between world bounds proves separation even with rotation.
        float gap = trial.body(6).GetWorldSpaceBounds().mMin.GetY()
                  - trial.body(5).GetWorldSpaceBounds().mMax.GetY();
        check(gap > .05f, "fork failed to separate");
        constexpr int riderY = 5 + 5 * 15 + 2;
        if (t == 301) check(row.data[0] == 6 && row.data[riderY] > source.data[riderY], "trial unchanged");
        const bool stopped = row.has(5, 6, false);
        printf("fork %d gap %.6f support/normal/points original %.0f/%.6f/%.0f trial %.0f/%.6f/%.0f stop %d\n",
               t, gap, source.data[1], source.data[3], source.data[4],
               row.data[1], row.data[3], row.data[4], stopped);
        // Append evidence after querying events. The trial support is in the row header.
        row.put(gap);
        row.put(source.data[1]); row.put(source.data[3]); row.put(source.data[4]);
        if (!row.data[1]) {
            check(stopped, "missing lift stop");
            return i+1;
        }
    }
    check(false, "fork never lost support");
    return 0;
}

static void run(JobSystem &jobs) {
    puts(GetConfigurationString());
    // A Jolt sequence number is only eight bits. Keep it inside the adapter.
    {
        World churn(jobs);
        churn.edit(201);
        const BodyID first = churn.ids[201];
        churn.edit(-201);
        for (int n = 1; n <= 256; ++n) {
            churn.add(202, EMotionType::Dynamic, new SphereShape(.5f), Vec3(16,3,-8));
            check((churn.lookup(first) != nullptr) == (n == 256), "sequence period");
            check(churn.ids[201].IsInvalid() && churn.body(202).GetUserData() == 202, "entity alias");
            churn.edit(-202);
        }
        puts("BodyID alias after 256 reuses, entity 201 absent");
    }
    withoutCCD(jobs);
    StateRecorderImpl saves[10];
    size_t bytes = 0, events = 0;
    {
        World original(jobs);
        int stair = 14;
        for (int t = 1; t <= ticks; t++) {
            auto &row = reference[t];
            original.step(t, &row);
            verify(original, t, row);
            // A later re-contact cannot repair an out-of-order first start.
            for (int next = stair + 1; next <= 18; ++next)
                check(!row.has(13, next, true), "stair order");
            if (stair <= 18 && row.has(13, stair, true)) {
                printf("stair %d tick %d\n", stair, t);
                ++stair;
            }
            if (t == 91) {
                // A stop callback can mean sleep while the box still rests on the floor.
                auto &box = original.body(2);
                check(row.has(1, 2, false) &&
                      !box.IsActive() && box.GetPosition().GetY() < .5f, "sleep event");
                printf("tick 91 stop 1/2 asleep y %.6f\n", box.GetPosition().GetY());
            }
            events += row.data[2];
            bytes += row.size * sizeof(float);
            if (t % 360 == 300) {
                check(row.data[1] == 5, "lift support");
                auto &save = saves[t/360];
                auto start = Clock::now();
                original.physics.SaveState(save);
                const double elapsed = ms(start);
                check(!save.IsFailed(), "save");
                printf("checkpoint %d support %.0f normal %.6f points %.0f bytes %zu ms %.3f\n",
                       t, row.data[1], row.data[3], row.data[4], save.GetDataSize(), elapsed);
            }
        }
        check(stair == 19, "missing stair contact");
    }
    printf("trace bytes %zu changes %zu\n", bytes, events);
    Row *forkRows = &reference[ticks+1];
    const int forkCount = runFork(jobs, saves[0], forkRows);
    Row row;
    {
        World repeat(jobs);
        for (int t = 1; t <= ticks; t++) {
            repeat.step(t, &row);
            reference[t].compare(row,t);
            if (t == 300) {
                StateRecorderImpl branch;
                repeat.physics.SaveState(branch);
                check(!branch.IsFailed(), "fork save");
                std::vector<Row> other(forkLimit);
                check(runFork(jobs, branch, other.data()) == forkCount, "fork length mismatch");
                for (int i = 0; i < forkCount; ++i) forkRows[i].compare(other[i],301+i);
            }
        }
    }
    int continued = 0;
    for (int tick = 300; tick <= ticks; tick += 360) {
        auto start = Clock::now();
        World restored(jobs, tick, &saves[tick/360]);
        printf("rebuild+restore %d ms %.3f\n", tick, ms(start));
        for (int t = tick+1; t <= ticks; t++) {
            restored.step(t, &row);
            reference[t].compare(row,t);
            ++continued;
        }
    }
    printf("continued %d\n", continued);
    std::vector<Row> rows(ticks+1);
    for (int i = 0; i < 3; i++) for (bool record : {false,true}) {
        World sim(jobs);
        calls = requested = 0;
        auto start = Clock::now();
        for (int t = 1; t <= ticks; t++)
            sim.step(t, record ? &rows[t] : nullptr);
        double elapsed = ms(start);
        printf("record %d us/tick %.3f Jolt calls %zu requested %zu\n",
               record, elapsed*1000/ticks, calls.load(), requested.load());
        if (record) {
            for (int t = 1; t <= ticks; t++) reference[t].compare(rows[t],t);
        } else {
            sim.record(row, probe_action(ticks,false));
            reference[ticks].compare(row,ticks);
        }
    }
    const size_t count = ticks + forkCount;
#ifdef __EMSCRIPTEN__
    EM_ASM({ globalThis.trace = HEAPU8.subarray($0, $0+$1); }, &reference[1], count*sizeof(Row));
#else
    auto file = fopen("trace.bin","wb");
    check(file && fwrite(&reference[1], sizeof(Row), count, file) == count && !fclose(file), "trace export");
#endif
}

int main([[maybe_unused]] int argc, char **) {
    setbuf(stdout, nullptr);
    watchAllocations();
    Factory::sInstance = new Factory();
    RegisterTypes();
#ifndef __EMSCRIPTEN__
    if (argc > 1) {
        JobSystemThreadPool jobs(cMaxPhysicsJobs, cMaxPhysicsBarriers, 2);
        run(jobs);
    } else
#endif
    {
        JobSystemSingleThreaded jobs(cMaxPhysicsJobs);
        run(jobs);
    }
    UnregisterTypes();
    delete Factory::sInstance;
    Factory::sInstance = nullptr;
    puts("pass");
    return 0;
}
