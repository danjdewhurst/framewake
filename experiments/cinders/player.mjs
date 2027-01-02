// The calls of the Wasm module, for the page and for its check. Buffers are
// borrowed until the next call only, because the memory can grow.
async function player(gl,encoded) {
    let a
    const device = webGL(gl,() => a.memory)
    const bytes = Uint8Array.from(atob(encoded),c => c.charCodeAt(0))
    a = (await WebAssembly.instantiate(bytes,{env:device.env})).instance.exports
    a.__wasm_call_ctors()
    const LOG = 4096, log = a.blood_alloc(LOG+256,16)>>>0, data = log+LOG
    if (!log) throw Error("There is no memory for the player.")
    function check(ok,otherwise="The graphics device refused this.") {
        if (ok) return ok
        const text = new Uint8Array(a.memory.buffer,log,LOG), why = new TextDecoder().decode(text.subarray(0,text.indexOf(0)))
        text[0] = 0
        throw Error(why || otherwise)
    }
    new Uint8Array(a.memory.buffer,log,1)[0] = 0
    return {
        api: a,
        probe: (parallel,ahead) => check(a.cinders_probe(+parallel,ahead,log,LOG)),
        open(game,w,h) {
            const id = a.cinders_open(game,w,h)
            check(id,"The recording did not open.")
            return {
                id, first: a.cinders_first(game),
                install: pictures => check(a.cinders_install(id,+pictures,log,LOG)),
                seek: (take,tick) => check(a.cinders_seek(id,take,tick),"There is no tick "+tick+"."),
                take: take => check(a.cinders_take(id,take)),
                read() { check(a.cinders_read(id,data,20)); return new Int32Array(a.memory.buffer,data,20).slice() },
                values(which) { check(a.cinders_values(id,which,data,18)); return new Uint32Array(a.memory.buffer,data,18).slice() },
                tune(list) { new Uint32Array(a.memory.buffer,data,18).set(list); return Boolean(a.cinders_tune(id,data,18)) },
                draw: (yaw,what) => check(a.cinders_draw(id,yaw,what,log,LOG)),
                resize: (w,h,again=false) => check(a.cinders_resize(id,w,h,+again,log,LOG)),
                fill: () => check(a.cinders_fill(id)),
                counters() { check(a.cinders_counters(data,3)); return Array.from(new BigUint64Array(a.memory.buffer,data,3),Number) },
                bytes: own => Number(a.cinders_bytes(id,+own)),
                lost() { device.lost(); a.cinders_lost(id) },
                close: () => a.cinders_close(id)
            }
        }
    }
}
