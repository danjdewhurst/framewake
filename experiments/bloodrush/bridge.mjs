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
    let memory, snapshot, vertices
    function bind() {
        if (memory === a.memory.buffer) return
        memory = a.memory.buffer
        snapshot = new Int32Array(memory,ptr,fields.length)
        vertices = new Float32Array(memory,data,capacity)
    }
    const maxBytes = a.rush_max_bytes()
    if (maxBytes <= 0 || maxBytes > capacity*4) throw Error("Recording buffer too small")
    // Synchronous views share Wasm scratch buffers, never simulation
    // state. Keep a separate pose when looking around a trial.
    function view(desk) {
        const info = {}
        function read() {
            if (!a.rush_read(desk.id,ptr,fields.length)) throw Error("Cannot read the current run")
            bind()
            for (let i=0;i<fields.length;i++) info[fields[i]]=snapshot[i]
            return info
        }
        function draw(renderer, aspect, title=false) {
            if (renderer.cast) {
                const count = a.rush_frame(desk.id,aspect,title ? 4 : 3,data,capacity)
                if (!count) throw Error("Cannot project the searchlight")
                bind()
                renderer.cast(vertices,count)
            }
            const project = renderer.inspect && !title ? a.rush_inspect : a.rush_frame
            for (let layer=title ? 2 : 0;layer<(title ? 3 : 2);layer++) {
                const count = project(desk.id,aspect,layer,data,capacity)
                if (!count) throw Error("Cannot project the current state")
                bind()
                renderer.draw(vertices,count,layer===1)
            }
        }
        function save() {
            const n = a.rush_save(desk.id,data,maxBytes)
            if (!n) throw Error("Recording unavailable")
            return new Uint8Array(a.memory.buffer,data,n).slice()
        }
        function compare() {
            // The report fits in the pose buffer. Keep the live pose in info.
            if (!a.rush_compare(desk.id,ptr,14)) return null
            bind()
            const [through,originalExtra,retryExtra,input,first,last,count,
                hp,originalHp,retryHp,score,originalScore,retryScore,mask] = snapshot
            return {through,originalExtra,retryExtra,input,first,last,count,
                hp,originalHp,retryHp,score,originalScore,retryScore,mask}
        }
        function watch(t) { return Number.isInteger(t) && t>=-1 && t<=info.original && a.rush_watch(desk.id,t) ? read() : null }
        function scrub(t) { return Number.isInteger(t) && t>=-1 && t<=info.end && a.rush_scrub(desk.id,t) ? read() : null }
        function route(index) {
            if (!a.rush_route(desk.id,index,data,2)) throw Error("Audio pose unavailable")
            bind()
            return [vertices[0], vertices[1]]
        }
        return {info, read, draw, save, compare, watch, scrub, route}
    }

    const live = {id:0n}
    const game = view(live)
    const {read,info} = game
    function reset() {
        const next = a.rush_open()
        if (!next) throw Error("No space for a recording")
        if (live.id) a.rush_drop(live.id)
        live.id = next
        return read()
    }
    function clip(index) {
        const n = a.rush_clip(live.id,index,data,capacity*2)
        if (!n) throw Error("Audio clip unavailable")
        return new Int16Array(a.memory.buffer,data,n).slice()
    }
    function load(bytes) {
        if (!(bytes instanceof Uint8Array) || !bytes.length || bytes.length>maxBytes) return false
        new Uint8Array(a.memory.buffer,data,bytes.length).set(bytes)
        if (!a.rush_load(live.id,data,bytes.length)) return false
        read()
        return true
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
        const flags = a.rush_step(live.id,c.buttons,c.turn,c.look,c.weapon,c.speed,c.damage)
        if (flags < 0) throw Error("Input refused")
        return read()
    }
    function elapsed(ns) { return a.rush_elapsed(live.id,BigInt(ns)) }
    function audioTick() { return a.rush_audio_tick(live.id) }
    function branch(t) { return Number.isInteger(t) && t>=0 && t<=info.end && a.rush_branch(live.id,t) ? read() : null }

    function tuning(source,tick) {
        if (source !== (source|0) || tick !== (tick|0) || !a.rush_tuning(live.id,source,tick,ptr,2)) return null
        bind()
        return {speed:snapshot[0], damage:snapshot[1]}
    }
    function retune(source,tick,field,value) {
        // Reject values that would wrap or truncate at the Wasm boundary.
        if (![source,tick,field,value].every(n=>n === (n|0))) return null
        const size = a.rush_retune(live.id,source,tick,field,value,data,maxBytes)
        if (!size) return null
        const desk = {id:a.rush_open_replay(data,size)}
        if (!desk.id) return null
        function dispose() {
            if (desk.id) a.rush_drop(desk.id)
            desk.id = 0n
        }
        try {
            const trial = view(desk)
            trial.read()
            return {...trial, dispose}
        } catch (error) {
            dispose()
            throw error
        }
    }
    reset()
    return {...game, reset, clip, steel, step, elapsed, audioTick, branch, tuning, retune, maxBytes, load}
}
