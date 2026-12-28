// The two Wasm instances share no memory. Keep a stable JS snapshot when
// a successful open or trial expands the simulation's memory.
export const Op = Object.freeze({seek:1, tick:2, restart:3, demo:4, edit:5, discard:6, branch:7, keep:8})
export const MAX_BYTES = 36028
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
        open(data) {
            if (closed || !(data instanceof Uint8Array) || data.length > MAX_BYTES || data.length < 28) return false
            new Uint8Array(api.memory.buffer, ptr, data.length).set(data)
            if (!api.yard_open(id, ptr, data.length)) return false
            read()
            return true
        },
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
