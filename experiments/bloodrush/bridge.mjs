// The engine owns both histories, timing, movement, attacks and scene data.
// WebGL consumes one world buffer and a separate foreground pass.
const fields = [
    "tick","hp","score","kills","weapon","cooldown","fired","hit","hurt",
    "speed","damage","x","y","z","yaw","pitch","botHp","botX","botY","botZ",
    "warning","cues","branched","original","end","watching","finished","limit","originalHp","recovery"
]
export async function loadArena(encoded) {
    const bytes = Uint8Array.from(atob(encoded), c => c.charCodeAt(0))
    const {instance:{exports:a}} = await WebAssembly.instantiate(bytes)
    a.__wasm_call_ctors()
    const capacity = 32 + 10*65536
    const ptr = a.blood_alloc(4*(capacity+fields.length),16) >>> 0
    if (!ptr) throw Error("No room for the arena")
    const data = ptr+4*fields.length
    const info = {}
    let memory, snapshot, vertices, id = 0n
    function bind() {
        if (memory === a.memory.buffer) return
        memory = a.memory.buffer
        snapshot = new Int32Array(memory,ptr,fields.length)
        vertices = new Float32Array(memory,data,capacity)
    }
    function read() {
        if (!a.rush_read(id,ptr,fields.length)) throw Error("Cannot read the current run")
        bind()
        for (let i=0;i<fields.length;i++) info[fields[i]]=snapshot[i]
        return info
    }
    function reset() {
        const next = a.rush_open()
        if (!next) throw Error("No space for a recording")
        if (id) a.rush_drop(id)
        id = next
        return read()
    }
    function draw(renderer, aspect, title=false) {
        if (renderer.cast) {
            const count = a.rush_frame(id,aspect,title ? 4 : 3,data,capacity)
            if (!count) throw Error("Cannot project the searchlight")
            bind()
            renderer.cast(vertices,count)
        }
        const project = renderer.inspect && !title ? a.rush_inspect : a.rush_frame
        for (let layer=title ? 2 : 0;layer<(title ? 3 : 2);layer++) {
            const count = project(id,aspect,layer,data,capacity)
            if (!count) throw Error("Cannot project the current state")
            bind()
            renderer.draw(vertices,count,layer===1)
        }
    }
    function clip(index) {
        const n = a.rush_clip(id,index,data,capacity*2)
        if (!n) throw Error("Audio clip unavailable")
        return new Int16Array(a.memory.buffer,data,n).slice()
    }
    const maxBytes = a.rush_max_bytes()
    if (maxBytes <= 0 || maxBytes > capacity*4) throw Error("Recording buffer too small")
    function save() {
        const n = a.rush_save(id,data,maxBytes)
        if (!n) throw Error("Recording unavailable")
        return new Uint8Array(a.memory.buffer,data,n).slice()
    }
    function load(bytes) {
        if (!(bytes instanceof Uint8Array) || !bytes.length || bytes.length>maxBytes) return false
        new Uint8Array(a.memory.buffer,data,bytes.length).set(bytes)
        if (!a.rush_load(id,data,bytes.length)) return false
        read()
        return true
    }
    function compare() {
        // The report fits in the pose buffer. Keep the live pose in info.
        if (!a.rush_compare(id,ptr,14)) return null
        bind()
        const [through,originalExtra,retryExtra,input,first,last,count,
            hp,originalHp,retryHp,score,originalScore,retryScore,mask] = snapshot
        return {through,originalExtra,retryExtra,input,first,last,count,
            hp,originalHp,retryHp,score,originalScore,retryScore,mask}
    }
    // The frame buffer is scratch space. Copy both maps before the first draw.
    function steel() {
        const bytes = a.rush_steel_bytes()
        if (bytes <= 0 || 2*bytes > capacity*4) return null
        if (!a.rush_steel(data,bytes,data+bytes,bytes)) return null
        const detail = new Uint8Array(a.memory.buffer,data,bytes).slice()
        const albedo = new Uint8Array(a.memory.buffer,data+bytes,bytes).slice()
        return {detail, albedo}
    }
    function step(c) {
        const flags = a.rush_step(id,c.buttons,c.turn,c.look,c.weapon,c.speed,c.damage)
        if (flags < 0) throw Error("Input refused")
        return read()
    }
    function elapsed(ns) { return a.rush_elapsed(id,BigInt(ns)) }
    function audioTick() { return a.rush_audio_tick(id) }
    function watch(t) { return Number.isInteger(t) && t>=-1 && t<=info.original && a.rush_watch(id,t) ? read() : null }
    function scrub(t) { return Number.isInteger(t) && t>=-1 && t<=info.end && a.rush_scrub(id,t) ? read() : null }
    function branch(t) { return Number.isInteger(t) && t>=0 && t<=info.end && a.rush_branch(id,t) ? read() : null }
    reset()
    return {info, read, reset, draw, clip, steel, step, elapsed, audioTick, watch, scrub, branch, compare, maxBytes, save, load}
}
