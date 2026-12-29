// One Blood instance owns the two independent recordings. All simulation,
// edit and timing decisions stay in skyhook. Commands target a selection.
export const Op = Object.freeze({
    run:1, pause:2, slow:3, step:4, seek:5, grace:6, lift:7, discard:8, steer:9
})
const fields = [
    "boundary","end","planned","status","outcome","practice","trial","writable",
    "running","slow","grace","remaining","pending","dwell","departure","press",
    "launch","pad","fromLift","support","floor","eligible","pressed","jump",
    "walkedOff","beforeGrace","beforePending","x","z","y","velocity","overlap",
    "steerX","steerZ","queued","replay"
]
export async function openSkyhook(encoded) {
    const {instance:{exports:a}} = await WebAssembly.instantiate(Uint8Array.from(atob(encoded), c=>c.charCodeAt(0)))
    a.__wasm_call_ctors()
    const capacity = 32 + 10*65536
    const bytes = (capacity+fields.length)*4
    const ptr = a.blood_alloc(bytes,16) >>> 0
    if (!ptr) throw Error("No space for the flight scene.")
    const data = ptr + fields.length*4
    let id = a.sky_open(0)
    const ids = [id, 0n]
    const info = {}
    let revision, memory, snapshot, vertices
    function bind() {
        // Recording a new trial can grow the Wasm memory.
        if (memory === a.memory.buffer) return
        memory = a.memory.buffer
        snapshot = new Int32Array(memory,ptr,fields.length)
        vertices = new Float32Array(memory,data,capacity)
    }
    function read(handle=id) {
        const nextRevision = a.sky_read(handle,ptr,fields.length)
        if (!nextRevision) throw Error("Cannot read the selection.")
        bind()
        for (let i=0;i<fields.length;i++) info[fields[i]]=snapshot[i]
        revision = nextRevision
        id = handle
    }
    function send(op,arg=0) {
        if (!Number.isInteger(arg) || arg < -2147483648 || arg > 2147483647) return false
        const ok = !!a.sky_cmd(id,revision,op,arg)
        if (ok) read()
        return ok
    }
    read()
    return {
        info, send,
        // A reset first builds a replacement. Keep the practice run if it fails.
        select(practice,reset=false) {
            const mode = practice ? 1 : 0
            const old = ids[mode]
            const next = old && !reset ? old : a.sky_open(mode)
            if (!next) return false
            try {
                read(next)
            } catch (error) {
                if (next !== old) a.sky_drop(next)
                throw error
            }
            ids[mode] = next
            if (old && old !== next) a.sky_drop(old)
            return true
        },
        pump(ns) {
            if (!info.running || ns <= 0) return 0
            const count = a.sky_pump(id,BigInt(ns))
            if (count) read()
            if (count < 0) throw Error("Playback stopped at the last completed tick.")
            return count
        },
        draw(renderer,aspect,yaw,pitch,follow) {
            const n = a.sky_frame(id,revision,aspect,yaw,pitch,Number(follow),data,capacity)
            if (!n) throw Error("Cannot frame this selection.")
            bind()
            renderer.draw(vertices,n)
        },
        close() {
            if (!id) return
            for (const handle of ids) if (handle) a.sky_drop(handle)
            a.blood_free(ptr,bytes)
            id = 0n
        }
    }
}
