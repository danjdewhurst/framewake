// Keep the old pack until Blood has validated every word in the new one.
export const PACK_BYTES = 47037*4
const FLOATS = 32+768*10

export async function createDeck(bytes) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(bytes)
    api.__wasm_call_ctors()
    const size = 2*PACK_BYTES + (4+FLOATS+1024)*4
    const base = api.blood_alloc(size,16) >>> 0
    if (!base) throw Error("Cannot reserve deck memory.")
    const camera = base+2*PACK_BYTES
    const out = camera+16
    const rgba = out+4*FLOATS
    let active = base
    let words = 0
    let closed = false
    let buffer, pose, texture, frame = null
    function bind() {
        buffer = api.memory.buffer
        pose = new Float32Array(buffer,camera,4)
        texture = new Uint8Array(buffer,rgba,4096)
    }
    bind()
    return {
        open(data) {
            if (closed || !(data instanceof Uint8Array) || !data.length ||
                data.length > PACK_BYTES || data.length%4) return false
            const next = active === base ? base+PACK_BYTES : base
            new Uint8Array(buffer,next,data.length).set(data)
            const ok = api.deck_texture(next,data.length/4,rgba,1024)
            if (buffer !== api.memory.buffer) bind()
            if (!ok) return false
            active = next
            words = data.length/4
            frame = null
            return true
        },
        // Borrowed views expire on the next operation or close.
        get texture() { return !closed && words ? texture : null },
        get frame() { return closed ? null : frame },
        prepare(values) {
            if (!words || closed || values?.length !== 4) return 0
            for (let i=0; i<4; i++) {
                const value = values[i]
                if (!Number.isFinite(value)) return 0
                pose[i] = value
            }
            const count = api.deck_frame(active,words,camera,4,out,FLOATS)
            if (buffer !== api.memory.buffer) bind()
            // Expose only this pack's vertices. Its count is fixed across poses.
            if (count > 0 && frame?.buffer !== buffer)
                frame = new Float32Array(buffer,out,32+count*10)
            return count
        },
        close() {
            if (!closed) api.blood_free(base,size)
            closed = true
        }
    }
}
