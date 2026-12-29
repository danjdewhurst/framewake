// The two panes share one Wasm instance and a scratch frame. Consume a
// frame before making another call. A load can grow and detach the memory.
export const PACK_BYTES = 47037*4

export async function createFlight(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    api.__wasm_call_ctors()
    const floats = 32+65536*10
    const scratch = api.blood_alloc(PACK_BYTES+4096+160+16+floats*4,16) >>> 0
    if (!scratch) throw new Error("Cannot allocate the jump viewer")
    const rgba = scratch+PACK_BYTES
    const values = rgba+4096
    const pose = values+160
    const out = pose+16

    let buffer, params, words, vertices
    function bind() {
        if (buffer === api.memory.buffer) return
        buffer = api.memory.buffer
        params = new Float32Array(buffer,pose,4)
        words = new Int32Array(buffer,values,40)
        vertices = new Float32Array(buffer,out,floats)
    }

    return {
        load(data,source=0n) {
            if (!(data instanceof Uint8Array) || !data.length || data.length > PACK_BYTES || data.length%4)
                return 0n
            new Uint8Array(api.memory.buffer,scratch,data.length).set(data)
            return api.jump_load(source,scratch,data.length/4)
        },
        later(id) { return api.jump_later(id) },
        drop(id) { if (id) api.jump_drop(id) },
        recording(id) {
            const n = api.jump_save(id,scratch,PACK_BYTES)
            if (!n) throw new Error("Cannot save this recording")
            return new Uint8Array(api.memory.buffer,scratch,n).slice()
        },
        texture(id) {
            if (!api.jump_texture(id,rgba,1024)) throw new Error("Cannot read this deck texture")
            return new Uint8Array(api.memory.buffer,rgba,4096).slice()
        },
        read(id,at,row) {
            if (!(row instanceof Int32Array) || row.length !== 40 || !Number.isInteger(at) ||
                at < 0 || at > 180 || !api.jump_view(id,at,values,40)) return false
            bind()
            row.set(words)
            return true
        },
        paint(id,other,at,flags,camera,draw) {
            if (camera.length !== 4 || !Number.isInteger(at) || at < 0 || at > 180 ||
                !Number.isInteger(flags) || flags < 0 || flags > 7) return false
            bind()
            params.set(camera)
            const n = api.jump_frame(id,other,at,flags,pose,4,out,floats)
            if (!n) return false
            bind()
            draw(vertices,n)
            return true
        }
    }
}
