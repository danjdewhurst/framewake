// The calls of the Wasm module, for the page and for its check. The packs sit in
// the page as they would on a server: each one alone, and compressed.
async function unpack(encoded) {
    const bytes = Uint8Array.from(atob(encoded),c => c.charCodeAt(0))
    return new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer())
}
async function player(gl) {
    let a
    const device = webGL(gl,() => a.memory)
    a = (await WebAssembly.instantiate(await unpack(FILES.module),{env:device.env})).instance.exports
    a.__wasm_call_ctors()
    const LOG = 4096, log = a.blood_alloc(LOG+512,16)>>>0, data = log+LOG
    if (!log) throw Error("There is no memory for the level.")
    function check(ok,otherwise="The graphics device refused this.") {
        if (ok) return ok
        const text = new Uint8Array(a.memory.buffer,log,LOG), why = new TextDecoder().decode(text.subarray(0,text.indexOf(0)))
        text[0] = 0
        throw Error(why || otherwise)
    }
    // Lend some bytes to the module for one call.
    function lend(bytes,call) {
        const at = a.blood_alloc(Math.max(1,bytes.length),16)>>>0
        if (!at) throw Error("There is no memory for a region.")
        new Uint8Array(a.memory.buffer,at,bytes.length).set(bytes)
        try { return call(at,bytes.length) } finally { a.blood_free(at,Math.max(1,bytes.length)) }
    }
    return {
        api: a,
        open(map,take,w,h,budget=0) {
            const id = lend(map,(m,n) => lend(take,(t,k) => a.shore_open(m,n,t,k,w,h,budget)))
            check(id,"The level did not open.")
            return {
                id,
                install: (w,h) => check(a.shore_install(id,w,h,log,LOG)),
                resize: (w,h) => check(a.shore_resize(id,w,h,log,LOG)),
                look: (route,yaw,pitch,options,pixels) => check(a.shore_look(id,route,yaw,pitch,options,pixels)),
                seek: tick => check(a.shore_seek(id,tick),"There is no tick "+tick+"."),
                play: tick => check(a.shore_play(id,tick)),
                run: most => Boolean(a.shore_run(id,most)),
                plan: () => check(a.shore_plan(id)),
                ask: () => a.shore_ask(id),
                give: (tile,bytes) => check(lend(bytes,(p,n) => a.shore_give(id,tile,p,n,log,LOG))),
                retry: () => check(a.shore_retry(id)),
                draw: () => check(a.shore_draw(id,log,LOG)),
                write: () => check(a.shore_write(id)),
                pick: (x,y) => Boolean(a.shore_pick(id,x,y)),
                read() { check(a.shore_read(id,data,40)); return new Int32Array(a.memory.buffer,data,40).slice() },
                regions() { check(a.shore_regions(id,data,96)); return new Uint8Array(a.memory.buffer,data,96).slice() },
                sums() { check(a.shore_sums(id,data,2)); return Array.from(new BigUint64Array(a.memory.buffer,data,2),n => n.toString(16).padStart(16,"0")) },
                counters() { check(a.shore_counters(data,3)); return Array.from(new BigUint64Array(a.memory.buffer,data,3),Number) },
                bytes: () => Number(a.shore_device_bytes(id)),
                lost() { device.lost(); a.shore_lost(id) },
                close: () => Boolean(a.shore_close(id))
            }
        }
    }
}
