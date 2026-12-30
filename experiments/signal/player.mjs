// Borrow Wasm buffers only until the next call. The browser supplies
// controls and a clock. It never interprets a game or its shader inputs.
async function player(gl, encoded) {
    let api
    const device = webGL(gl, () => api.memory)
    const wasm = Uint8Array.from(atob(encoded),ch => ch.charCodeAt(0))
    const {instance} = await WebAssembly.instantiate(wasm,{env:device.env})
    api = instance.exports
    api.__wasm_call_ctors()
    const logSize = 4096, max = 16384, words = 280
    const length = logSize+max+words*4
    const log = api.blood_alloc(length,16)>>>0
    if (!log) throw Error("Could not reserve player memory")
    const edit = log+logSize, state = edit+max
    const encoder = new TextEncoder(), decoder = new TextDecoder()
    function message() {
        const bytes = new Uint8Array(api.memory.buffer,log,logSize)
        return decoder.decode(bytes.subarray(0,bytes.indexOf(0)))
    }
    function check(ok) {
        if (!ok) throw Error(message() || "The graphics device refused the operation")
        return ok
    }
    function open(game,w,h) {
        const id = api.signal_open(game,w,h)
        if (!id) throw Error("Cannot open recording")
        return {
            id,
            preset() {
                if (!api.signal_preset(game,state,3)) throw Error("No camera preset")
                return new Uint32Array(api.memory.buffer,state,3).slice()
            },
            label(camera) {
                check(api.signal_label(game,+camera,log,logSize))
                return message()
            },
            source() {
                check(api.signal_source(game,log,logSize))
                return message()
            },
            install(enabled,code="") {
                if (code.length>max) throw Error("Shader limit is 16384 bytes")
                const data = encoder.encode(code)
                if (data.length>max) throw Error("Shader limit is 16384 bytes")
                new Uint8Array(api.memory.buffer,edit,max).set(data)
                check(api.signal_install(id,+enabled,edit,data.length,log,logSize))
            },
            seek(tick) {
                if (!Number.isInteger(tick) || tick<0 || tick>0xffffffff || !api.signal_seek(id,tick))
                    throw Error("No recorded boundary "+tick)
            },
            read() {
                if (!api.signal_state(id,state,words)) throw Error("No selected state")
                return new Int32Array(api.memory.buffer,state,words).slice()
            },
            resize(w,h,restore=false) { check(api.signal_resize(id,w,h,+restore,log,logSize)) },
            draw(focus,channel,left) { return check(api.signal_draw(id,focus,channel,+left,log,logSize)) },
            bytes() { return Number(api.signal_bytes(id)) },
            lost() {
                device.lost()
                if (!api.signal_lost(id)) throw Error("No context to retire")
            },
            close() { if (!api.signal_close(id)) throw Error("Viewer already closed") }
        }
    }
    return {api, open, close() { api.blood_free(log,length) }}
}
