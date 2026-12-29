// The two Wasm instances share no memory. Keep a stable JS snapshot when
// a successful open or trial expands the simulation's memory.
export const Op = Object.freeze({seek:1, tick:2, restart:3, demo:4, edit:5, discard:6, branch:7, keep:8})
export const MAX_BYTES = 68800
export const statuses = ["On course", "Fell", "Vent hit", "Delivered"]

async function instance(bytes) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(bytes)
    api.__wasm_call_ctors()
    return api
}

function reserve(api, size) {
    const ptr = api.blood_alloc(size, 16) >>> 0
    if (!ptr) throw Error("Gantry ran out of memory.")
    return ptr
}

export async function createCourse(bytes) {
    const api = await instance(bytes)
    const ptr = reserve(api, MAX_BYTES)
    const id = api.yard_new()
    if (!id) throw Error("Cannot start the course.")
    let closed = false
    const words = new Int32Array(64 + 207)
    const info = words.subarray(0,64)
    const tiles = words.subarray(64)
    function read() {
        if (closed || !api.yard_view(id, ptr, 64, ptr+256, 207)) throw Error("Cannot read this boundary.")
        words.set(new Int32Array(api.memory.buffer, ptr, words.length))
    }
    // The session keeps its published state until a complete candidate
    // succeeds. Results above one report completed controls plus two.
    function progress(result) {
        if (result === 1) read()
        return result
    }
    function load(data, start) {
        if (closed || !(data instanceof Uint8Array) || data.length > MAX_BYTES || data.length < 28) return 0
        new Uint8Array(api.memory.buffer, ptr, data.length).set(data)
        return progress(start(id, ptr, data.length))
    }
    function centimetres(value) {
        // Conversion to controller units multiplies by 360 in a signed i32.
        return Number.isInteger(value) && Math.abs(value) <= 5965232
    }
    read()
    return {
        info, tiles,
        command(op, value = 0) {
            if (closed || !Number.isInteger(op) || op < 1 || op > 8 ||
                !Number.isInteger(value) || value < 0 || value > 36000 ||
                !api.yard_command(id, op, value)) return false
            read()
            return true
        },
        open(data) { return load(data, api.yard_open) === 1 },
        prepare(data) { return load(data, api.yard_prepare) },
        compare(data) { return load(data, api.yard_compare) },
        comparison() {
            if (closed || !api.yard_comparison(id,ptr,12)) return null
            // Copy the words before the three labels reuse our scratch space.
            const [shared,unusedSource,unusedCandidate,first,last,count,source,candidate,
                   courier,trace,collider,body] = new Int32Array(api.memory.buffer,ptr,12)
            function change(group,at) {
                if (at < 0) return null
                const n = api.yard_comparison_change(id,group,ptr,MAX_BYTES)
                if (n <= 0 || n > MAX_BYTES) throw Error("Cannot read this difference.")
                const detail = new TextDecoder().decode(new Uint8Array(api.memory.buffer,ptr,n))
                return {at,detail}
            }
            return {
                shared,unusedSource,unusedCandidate,
                input: count ? {first,last,count,source,candidate} : null,
                courier: change(1,courier), trace: change(2,trace),
                collider: collider < 0 ? null : {...change(3,collider),body},
            }
        },
        retry(grace) {
            if (closed || !Number.isInteger(grace) || grace < 0 || grace > 8) return 0
            return progress(api.yard_retry(id,grace))
        },
        jumpTargets() { return closed ? 0 : api.yard_jump_targets(id) },
        moveJump(at, direction) {
            if (closed || !Number.isInteger(at) || at < 1 || at > 36000 ||
                (direction !== 1 && direction !== 2)) return 0
            return progress(api.yard_move_jump(id,at,direction))
        },
        trialJump() {
            if (closed || !api.yard_trial_jump(id,ptr,2)) return null
            const [source,target] = new Uint32Array(api.memory.buffer,ptr,2)
            return {source,target}
        },
        movingSupport() { return closed ? 0 : api.yard_moving_support(id) },
        hold(at, deck) {
            if (closed || !Number.isInteger(at) || at < 0 || at >= 36000 ||
                !Number.isInteger(deck) || deck < 1 || deck > 23) return 0
            return progress(api.yard_hold(id,at,deck))
        },
        trialHold() {
            if (closed || !api.yard_trial_hold(id,ptr,2)) return null
            const [at,deck] = new Uint32Array(api.memory.buffer,ptr,2)
            return {at,deck}
        },
        fixedDecks() { return closed ? 0 : api.yard_fixed_decks(id) },
        shiftDeck(at, deck, x, y, z) {
            if (closed || !Number.isInteger(at) || at < 0 || at >= 36000 ||
                !Number.isInteger(deck) || deck < 1 || deck > 23 ||
                !centimetres(x) || !centimetres(y) || !centimetres(z) ||
                (x === 0 && y === 0 && z === 0)) return 0
            return progress(api.yard_shift_deck(id,at,deck,x,y,z))
        },
        trialDeck() {
            if (closed || !api.yard_trial_deck(id,ptr,5)) return null
            const [at,deck,x,y,z] = new Int32Array(api.memory.buffer,ptr,5)
            return {at,deck,x,y,z}
        },
        pump(budget) {
            if (closed || !Number.isInteger(budget) || budget < 0 || budget > 36000) return 0
            return progress(api.yard_pump(id,budget))
        },
        cancel() { return !closed && !!api.yard_cancel(id) },
        save(original = false) {
            if (closed) throw Error("Course closed.")
            const count = api.yard_save(id, original ? 1 : 0, ptr, MAX_BYTES)
            if (count < 28 || count > MAX_BYTES) throw Error("Cannot save this recording.")
            return new Uint8Array(api.memory.buffer, ptr, count).slice()
        },
        close() {
            if (closed) return
            closed = true
            api.yard_drop(id)
            api.blood_free(ptr, MAX_BYTES)
        },
    }
}

export async function createScene(bytes) {
    const api = await instance(bytes)
    const size = 655392, header = 24 + 207 + 1 + 4
    const ptr = reserve(api, (header+size)*4)
    let buffer, records, camera, vertices, closed = false
    function bind() {
        buffer = api.memory.buffer
        records = new Int32Array(buffer, ptr, 231)
        camera = new Float32Array(buffer, ptr+232*4, 4)
        vertices = new Float32Array(buffer, ptr+header*4, size)
    }
    bind()
    return {
        draw(renderer, course, pose, diagnostic) {
            if (closed) throw Error("Scene closed.")
            records.set(course.info.subarray(0,24))
            records[14] = diagnostic ? 1 : 0
            records.set(course.tiles,24)
            camera.set(pose)
            const count = api.art_frame(ptr,24,ptr+96,207,ptr+232*4,4,ptr+header*4,size)
            if (buffer !== api.memory.buffer) bind()
            if (count <= 0) throw Error("Cannot draw the course.")
            renderer.draw(vertices,count)
        },
        close() {
            if (!closed) api.blood_free(ptr, (header+size)*4)
            closed = true
        },
    }
}
