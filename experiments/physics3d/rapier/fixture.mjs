import R from "./package/rapier.js"

const ticks = 3600
const v = (x, y, z) => ({x, y, z})
const box = R.ColliderDesc.cuboid
const ball = R.ColliderDesc.ball
const body = R.RigidBodyDesc

function check(condition, message) {
    if (!condition) throw Error(message)
}

function open(saved) {
    const world = saved ? R.World.restoreSnapshot(saved.bytes) : new R.World(v(0, -9.81, 0))
    const bodies = new Map()
    const ids = new Map()
    const queue = new R.EventQueue(true)
    function bind(id, rigid) {
        check(rigid && !bodies.has(id) && rigid.numColliders() === 1, "invalid body")
        const handle = rigid.collider(0).handle
        check(!ids.has(handle), "duplicate collider")
        bodies.set(id, rigid)
        ids.set(handle, id)
        return rigid
    }
    function add(id, desc, shape, x, y, z) {
        const rigid = world.createRigidBody(desc.setTranslation(x, y, z))
        world.createCollider(shape.setActiveEvents(R.ActiveEvents.COLLISION_EVENTS), rigid)
        return bind(id, rigid)
    }
    function save() {
        check(ids.size === bodies.size, "stale collider mapping")
        return {bytes: world.takeSnapshot(), handles: Array.from(bodies, ([id, b]) => [id, b.handle])}
    }
    function close() {
        queue.free()
        world.free()
    }
    if (saved) {
        for (const [id, handle] of saved.handles) {
            const restored = world.getRigidBody(handle)
            check(restored?.handle === handle, "stale saved handle")
            bind(id, restored)
        }
    } else {
        world.timestep = 1 / 60
        add(1, body.fixed(), box(45, 0.5, 20), 0, -0.5, 0)
        add(2, body.dynamic(), box(0.5, 0.5, 0.5), 0, 5, 0)
        add(3, body.kinematicVelocityBased().setAngvel(v(0, 1, 0)), box(2, 0.2, 2), -8, 1, 0)
        add(4, body.dynamic(), box(0.3, 0.3, 0.3), -7, 1.5, 0)
        add(5, body.kinematicPositionBased(), box(2, 0.2, 2), 8, 3.4, 0)
        add(6, body.dynamic(), box(0.5, 0.5, 0.5), 8, 4.1, 0)
        add(7, body.fixed().setRotation({x: 0, y: 0, z: -0.1305262, w: 0.9914449}),
            box(4, 0.1, 2), -16, 1.1, 7)
        add(8, body.dynamic(), ball(0.4), -19, 2.5, 7)
        add(9, body.fixed(), box(0.04, 2, 1), 20, 2, 0)
        add(10, body.dynamic().setCcdEnabled(true).setLinvel(600, 0, 0), ball(0.1), 15, 1, 0)
        const post = add(11, body.fixed(), box(0.1, 1.5, 0.1), 28, 1.5, 0)
        const door = add(12, body.dynamic().setAngvel(v(0, 3, 0)), box(1, 1, 0.1), 29.2, 1.5, 0)
        world.createImpulseJoint(R.JointData.revolute(v(0.2, 0, 0), v(-1, 0, 0), v(0, 1, 0)), post, door, true)
        add(13, body.dynamic().setLinvel(2, 0, 0), ball(0.3), 0, 2, 12)
        for (let i = 0; i < 5; i++) {
            const h = (5 - i) * 0.15
            add(14 + i, body.fixed(), box(0.5, h, 1), i, h, 12)
        }
        for (let i = 0; i < 100; i++) {
            add(100 + i, body.dynamic(), box(0.5, 0.5, 0.5), i % 10 - 5, Math.floor(i / 10) + 0.5, -10)
        }
    }
    return {world, bodies, ids, queue, add, save, close}
}

const header = ["action", "support", "eventCount", "normalY", "points"]
const fields = ["id", "position.x", "position.y", "position.z", "rotation.x", "rotation.y",
    "rotation.z", "rotation.w", "linvel.x", "linvel.y", "linvel.z", "angvel.x",
    "angvel.y", "angvel.z", "sleeping"]

function step(sim, tick, trial, api, events) {
    const {world, bodies, ids, queue, add} = sim
    const action = api.probe_action(tick, trial)
    let retired
    if (action === 6) bodies.get(6).setLinvel(v(0, 6, 0), true)
    else if (action > 0) add(action, body.dynamic(), ball(0.5), 16, 3, -8)
    else if (action < 0) {
        const old = bodies.get(-action)
        retired = old.collider(0).handle
        bodies.delete(-action)
        world.removeRigidBody(old)
        check(!world.getRigidBody(old.handle), "stale body")
    }
    bodies.get(5).setNextKinematicTranslation(v(8, Math.fround((1000 + api.probe_lift(tick)) / 1000), 0))
    world.step(queue)
    let count = 0
    if (events) queue.drainCollisionEvents((a, b, start) => {
        check(count < events.length, "event overflow")
        events[count++] = api.probe_pair(ids.get(a), ids.get(b), start)
    })
    if (retired !== undefined) ids.delete(retired) // Stops may reference the removed collider.
    if (!events) return
    check(api.probe_order(events.byteOffset, count), "unknown pair at " + tick)
    let support = 0, normal = 0, points = 0
    const rider = bodies.get(6).collider(0)
    world.contactPairsWith(rider, other => {
        world.contactPair(rider, other, (m, flipped) => {
            const y = flipped ? m.normal().y : -m.normal().y
            const n = m.numSolverContacts()
            const id = ids.get(other.handle)
            check(id, "unknown support")
            const next = api.probe_support(support, id, y, n)
            if (next !== support) {
                support = next
                normal = y
                points = n
            }
        })
    })
    // All IDs are inserted in increasing order, including respawn.
    const row = new Float32Array(header.length + bodies.size * fields.length + count)
    row.set([action, support, count, normal, points])
    let i = header.length
    for (const [id, b] of bodies) {
        const p = b.translation(), q = b.rotation(), l = b.linvel(), a = b.angvel()
        row.set([id, p.x, p.y, p.z, q.x, q.y, q.z, q.w, l.x, l.y, l.z,
            a.x, a.y, a.z, Number(b.isSleeping())], i)
        i += fields.length
    }
    row.set(events.subarray(0, count), i)
    check(row.every(Number.isFinite), "non-finite state")
    return new Uint32Array(row.buffer)
}

const forkFields = ["gap", "source.support", "source.normalY", "source.points"]

function field(row, word, suffix = []) {
    if (word >= row.length) return "end"
    if (word < header.length) return header[word]
    const values = new Float32Array(row.buffer, row.byteOffset, row.length)
    const end = row.length - suffix.length
    if (word >= end) return suffix[word - end]
    const firstEvent = end - values[2]
    if (word >= firstEvent) return "event[" + (word - firstEvent) + "]"
    const offset = (word - header.length) % fields.length
    return "body " + values[word - offset] + " " + fields[offset]
}

function compare(a, b, tick, label, suffix) {
    // Check the common prefix first. A changed event count can also change row length.
    const words = Math.max(a.length, b.length)
    for (let i = 0; i < words; i++) {
        if (a[i] !== b[i]) {
            const describe = row => field(row, i, suffix) + (i < row.length ? " 0x" + row[i].toString(16) : "")
            throw Error(label + " tick " + tick + " word " + i + ": " + describe(a) + " vs " + describe(b))
        }
    }
}

function compareFork(a, b, label) {
    check(a.length === b.length, label + " fork length " + a.length + " vs " + b.length)
    for (let i = 0; i < a.length; i++) compare(a[i], b[i], 301 + i, label + " fork", forkFields)
}

function trial(saved, reference, api, events) {
    const sim = open(saved)
    const lift = sim.bodies.get(5).collider(0)
    const rider = sim.bodies.get(6).collider(0)
    const rows = [], evidence = []
    for (let t = 301; t <= 360; t++) {
        const source = new Float32Array(reference[t].buffer)
        const row = new Float32Array(step(sim, t, true, api, events).buffer)
        check(source[1] === 5, "source lost lift at " + t)
        // The solver can still report support after the shapes have separated.
        const gap = rider.contactCollider(lift, 2)?.distance
        check(Number.isFinite(gap) && gap > 0.05, "no rider separation at " + t)
        const riderY = header.length + 5 * fields.length + 2
        if (t === 301) check(row[0] === 6 && row[riderY] > source[riderY], "trial had no effect")
        // The trial header already contains the rider's support record.
        const full = new Float32Array(row.length + forkFields.length)
        full.set(row)
        full.set([gap, source[1], source[3], source[4]], row.length)
        rows.push(new Uint32Array(full.buffer))
        evidence.push({tick: t, gap, source: [source[1], source[3], source[4]],
            trial: [row[1], row[3], row[4]]})
        if (!row[1]) {
            sim.close()
            return {rows, evidence}
        }
    }
    throw Error("trial never lost support")
}

function withoutCcd(api, events, wall) {
    const sim = open()
    const shot = sim.bodies.get(10)
    // Disable world CCD. Switching only the body flag still clamps this shot.
    sim.world.maxCcdSubsteps = 0
    check(sim.world.maxCcdSubsteps === 0, "CCD control still enabled")
    let x
    for (let t = 1; t <= 2; t++) {
        const row = new Float32Array(step(sim, t, false, api, events).buffer)
        if (t === 1) x = shot.translation().x
        check(!events.subarray(0, row[2]).includes(wall), "unexpected control hit")
    }
    // Clear the far wall face by at least the projectile radius.
    check(x > 20 + 0.04 + 0.1, "CCD control did not tunnel")
    sim.close()
    return x
}

export function run(api) {
    api.__wasm_call_ctors()
    const ptr = api.blood_alloc(2048, 4)
    check(ptr, "no scratch")
    const events = new Uint32Array(api.memory.buffer, ptr, 512)
    const reference = [], saves = new Map()
    const wall = api.probe_pair(9, 10, true)
    const ccd = {disabledX: withoutCcd(api, events, wall)}
    const stairHits = [14, 15, 16, 17, 18].map(id => api.probe_pair(13, id, true))
    const stairs = []
    const original = open()
    let stale, alias, totalEvents = 0, contact
    for (let t = 1; t <= ticks; t++) {
        const row = step(original, t, false, api, events)
        reference[t] = row
        const [action, support, count] = new Float32Array(row.buffer, 0, 3)
        totalEvents += count
        const b = id => original.bodies.get(id)
        if (t === 1) {
            for (let i = 0; i < 5; i++) {
                const stair = b(14 + i)
                const expected = Math.fround((5 - i) * 150 / 1000)
                check(stair.translation().y === expected && stair.collider(0).halfExtents().y === expected,
                    "stair centre or half-height " + (14 + i))
            }
            ccd.enabledX = b(10).translation().x
            check(original.world.maxCcdSubsteps > 0 && b(10).isCcdEnabled() && ccd.enabledX > 19.5, "CCD travel")
        }
        if (t <= 60) {
            check(b(10).translation().x < 20, "CCD missed wall at " + t)
            if (events.subarray(0, count).includes(wall)) ccd.hit ??= t
        }
        const hits = events.subarray(0, count)
        for (let i = stairs.length + 1; i < stairHits.length; i++) {
            check(!hits.includes(stairHits[i]), "stair order at " + t)
        }
        if (stairs.length < stairHits.length && hits.includes(stairHits[stairs.length])) {
            stairs.push(t)
        }
        if (t === 60) {
            check(b(2).translation().y < 0.6 && b(4).translation().z < -0.5, "fall or rotation")
            check(b(8).translation().x > -19 && b(8).angvel().z < 0, "rolling")
            check(ccd.hit && b(12).translation().z < -0.5, "CCD or hinge")
        }
        if (t === 120) {
            check(b(13).translation().x > 2 && b(13).translation().y < 1, "stairs")
            check(b(6).translation().y < 1.8, "lift")
            for (let id = 100; id < 200; id++) {
                const y = Math.floor((id - 100) / 10) + 0.5
                check(b(id).isSleeping() && Math.abs(b(id).translation().y - y) < 0.1, "stack " + id)
            }
        }
        if (t === 449) stale = b(201).handle
        if (t === 451) {
            check(action === 202 && !b(201) && stale !== b(202).handle, "reuse")
            alias = original.world.getRigidBody(stale) === b(202)
        }
        if (t % 360 === 300) {
            check(support === 5, "missing lift support")
            if (t === 300) contact = Array.from(new Float32Array(row.buffer, 0, 5))
            saves.set(t, original.save())
        }
    }
    check(stairs.length === stairHits.length, "stair contacts " + stairs)
    check(totalEvents > 0 && saves.size === 10, "incomplete reference")
    const final = original.save().bytes
    original.close()
    const {rows: fork, evidence: departure} = trial(saves.get(300), reference, api, events)
    const repeat = open()
    for (let t = 1; t <= ticks; t++) {
        compare(reference[t], step(repeat, t, false, api, events), t, "repeat")
        if (t === 300) compareFork(fork, trial(repeat.save(), reference, api, events).rows, "repeat")
    }
    repeat.close()
    let continued = 0
    for (const [tick, saved] of saves) {
        const sim = open(saved)
        for (let t = tick + 1; t <= ticks; t++) {
            compare(reference[t], step(sim, t, false, api, events), t, "restore " + tick)
            continued++
        }
        sim.close()
    }
    // Same solver and inputs. The baseline auto-discards events and skips readback.
    const times = []
    for (let i = 0; i < 3; i++) {
        for (const record of [false, true]) {
            const sim = open()
            const rows = []
            const start = performance.now()
            for (let t = 1; t <= ticks; t++) {
                rows[t] = step(sim, t, false, api, record ? events : null)
            }
            times.push((performance.now() - start) / ticks)
            const bytes = sim.save().bytes
            check(bytes.length === final.length && bytes.every((x, j) => x === final[j]), "final snapshot")
            if (record) for (let t = 1; t <= ticks; t++) compare(reference[t], rows[t], t, "recording " + i)
            sim.close()
        }
    }
    api.blood_free(ptr, 2048)
    const summary = {ccd, stairs, departure, version: R.version(), alias, contact, totalEvents, continued, times,
        rapierBytes: globalThis.rapierMemory.buffer.byteLength, bloodBytes: api.memory.buffer.byteLength,
        forkBytes: fork.reduce((n, r) => n + r.byteLength, 0),
        traceBytes: reference.reduce((n, r) => n + r.byteLength, 0),
        snapshots: Array.from(saves.values(), s => s.bytes.length)}
    return {summary, reference, compare, fork, compareFork}
}
