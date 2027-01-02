// The solver as a second module, and the few lines that let it do its jobs for a
// session. The page and the tests share them.
export async function openSolver(bytes) {
    let memory
    const env = {emscripten_notify_memory_growth() {}}
    // It only asks for the time to measure itself. It gets none.
    const wasi = {clock_time_get(_,__,at) { new DataView(memory.buffer).setBigUint64(at,0n,true); return 0 }}
    const {instance:{exports:x}} = await WebAssembly.instantiate(bytes,{env,wasi_snapshot_preview1:wasi})
    memory = x.memory
    x._initialize()
    const ROOM = 1<<20, at = x.malloc(ROOM) >>> 0
    if (!at) throw Error("The solver has no memory.")
    const end = (from,n) => { let k = from; while (k<from+n && new Uint8Array(memory.buffer)[k]) k++; return k }
    const title = x.sol_name() >>> 0
    let world = 0
    const close = () => { if (world) x.sol_close(world); world = 0 }
    return {
        name:new TextDecoder().decode(new Uint8Array(memory.buffer,title,end(title,500)-title)),
        open(workers=0) { close(); world = x.sol_open(workers) },
        close,
        // The words that came out, or nothing if it could not do that.
        tick(words,build) {
            if (!world || 4*words.length>ROOM/2) return null
            new Uint32Array(memory.buffer,at,words.length).set(words)
            const n = x.sol_tick(world,at,words.length,build ? 1 : 0,at+ROOM/2,ROOM/8)
            return n<0 ? null : new Uint32Array(memory.buffer,at+ROOM/2,n).slice()
        },
        save() { const n = world ? x.sol_save(world,at,ROOM) : -1; return n<0 || n>ROOM ? null : new Uint8Array(memory.buffer,at,n).slice() },
        load(bytes) {
            if (!world || bytes.length>ROOM) return false
            new Uint8Array(memory.buffer,at,bytes.length).set(bytes)
            return x.sol_load(world,at,bytes.length) >= 0
        },
        asked:() => x.sol_asked(),
        bytes:() => memory.buffer.byteLength,
    }
}

// Room in the memory of the game for the words and bytes that go between both.
export function lend(a,bytes,use) {
    const n = Math.max(bytes.byteLength,1), p = a.blood_alloc(n,16) >>> 0
    if (!p) throw Error("The game has no memory.")
    try {
        new Uint8Array(a.memory.buffer,p,bytes.byteLength).set(new Uint8Array(bytes.buffer,bytes.byteOffset,bytes.byteLength))
        return use(p)
    } finally { a.blood_free(p,n) }
}
const NOTHING = new Uint8Array(0)
// Do what session `id` asks for, until it asks for nothing or `enough` says so.
export function work(a,id,solver,enough=()=>false) {
    for (;;) {
        const job = a.hst_job(id)
        if (!job) return true
        let words = new Uint32Array(0), bytes = NOTHING, well = false
        try {
            if (job === 1) { solver.open(); well = true }
            else if (job === 2 || job === 4) {
                const n = a.hst_words(id,0,0)
                const given = lend(a,new Uint32Array(n),p=>{ a.hst_words(id,p,n); return new Uint32Array(a.memory.buffer,p,n).slice() })
                const out = solver.tick(given,job === 2)
                if (out) { well = true; words = out }
            } else if (job === 3) {
                const n = a.hst_bytes(id,0,0)
                well = solver.load(lend(a,new Uint8Array(n),p=>{ a.hst_bytes(id,p,n); return new Uint8Array(a.memory.buffer,p,n).slice() }))
            } else { const out = solver.save(); if (out) { well = true; bytes = out } }
        } catch (e) { if (!(e instanceof WebAssembly.RuntimeError)) throw e }
        lend(a,words,p=>lend(a,bytes,q=>a.hst_done(id,job,well ? 1 : 0,p,words.length,q,bytes.length)))
        if (enough()) return false
    }
}
