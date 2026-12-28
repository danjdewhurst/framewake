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
    bodies.get(5).setNextKinematicTranslation(v(8, 1 + api.probe_lift(tick) / 1000, 0))
    world.step(queue)
    if (!events) return
    let count = 0
    queue.drainCollisionEvents((a, b, start) => {
        check(count < events.length, "event overflow")
        events[count++] = api.probe_pair(ids.get(a), ids.get(b), start)
    })
    if (retired !== undefined) ids.delete(retired) // Stops may reference the removed collider.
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
    const row = new Float32Array(5 + bodies.size * 15 + count)
    row.set([action, support, count, normal, points])
    let i = 5
    for (const [id, b] of bodies) {
        const p = b.translation(), q = b.rotation(), l = b.linvel(), a = b.angvel()
        row.set([id, p.x, p.y, p.z, q.x, q.y, q.z, q.w, l.x, l.y, l.z,
            a.x, a.y, a.z, Number(b.isSleeping())], i)
        i += 15
    }
    row.set(events.subarray(0, count), i)
    check(row.every(Number.isFinite), "non-finite state")
    return new Uint32Array(row.buffer)
}

function compare(a, b, tick) {
    check(a.length === b.length, 'row length at ' + tick)
    const word = a.findIndex((x, i) => x !== b[i])
    check(word < 0, 'tick ' + tick + ' word ' + word + ': ' + a[word] + ' vs ' + b[word])
}

export function run(api) {
    api.__wasm_call_ctors()
    const ptr = api.blood_alloc(2048, 4)
    check(ptr, "no scratch")
    const events = new Uint32Array(api.memory.buffer, ptr, 512)
    const reference = [], saves = new Map()
    const original = open()
    let stale, alias, totalEvents = 0, contact
    for (let t = 1; t <= ticks; t++) {
        const row = step(original, t, false, api, events)
        reference[t] = row
        const [action, support, count] = new Float32Array(row.buffer, 0, 3)
        totalEvents += count
        const b = id => original.bodies.get(id)
        if (t === 60) {
            check(b(2).translation().y < 0.6 && b(4).translation().z < -0.5, "fall or rotation")
            check(b(8).translation().x > -19 && b(8).angvel().z < 0, "rolling")
            check(b(10).translation().x < 20 && b(12).translation().z < -0.5, "CCD or hinge")
        }
        if (t === 120) {
            check(b(13).translation().x > 2 && b(13).translation().y < 1, "stairs")
            check(b(6).translation().y < 1.8 && b(199).isSleeping(), "lift or stack")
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
    check(totalEvents > 0 && saves.size === 10, "incomplete reference")
    const final = original.save().bytes
    original.close()
    const repeat = open()
    for (let t = 1; t <= ticks; t++) {
        compare(reference[t], step(repeat, t, false, api, events), t)
        if (t === 300) {
            const fork = open(repeat.save())
            const changed = step(fork, 301, true, api, events)
            check(changed[5 + 5 * 15 + 2] !== reference[301][5 + 5 * 15 + 2], "trial had no effect")
            fork.close()
        }
    }
    repeat.close()
    let continued = 0
    for (const [tick, saved] of saves) {
        const sim = open(saved)
        for (let t = tick + 1; t <= ticks; t++) {
            compare(reference[t], step(sim, t, false, api, events), t)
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
            compare(final, sim.save().bytes, ticks)
            if (record) for (let t = 1; t <= ticks; t++) compare(reference[t], rows[t], t)
            sim.close()
        }
    }
    api.blood_free(ptr, 2048)
    return {version: R.version(), alias, contact, totalEvents, continued, times,
        rapierBytes: globalThis.rapierMemory.buffer.byteLength, bloodBytes: api.memory.buffer.byteLength,
        traceBytes: reference.reduce((n, r) => n + r.byteLength, 0),
        snapshots: Array.from(saves.values(), s => s.bytes.length)}
}
