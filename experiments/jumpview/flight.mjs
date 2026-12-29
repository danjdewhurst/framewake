// The two panes share one Wasm instance and a scratch frame. Consume a
// frame before making another call. A load can grow and detach the memory.
export const PACK_BYTES = 47037*4
export const STUDY_BYTES = 2097152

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
    // Offline studies fit in the unused vertex buffer between frames.
    // The pack scratch area is 16-byte aligned for the three u64 handles.
    const infoAt = scratch+24
    if (floats*4 < STUDY_BYTES) throw new Error("Insufficient study buffer")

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
            // Wasm returns i64 as signed BigInt. Keep the same u64 handles
            // as openStudy, including handles with bit 63 set.
            return BigInt.asUintN(64,api.jump_load(source,scratch,data.length/4))
        },
        later(id) { return BigInt.asUintN(64,api.jump_later(id)) },
        drop(id) { if (id) api.jump_drop(id) },
        saveStudy(ids,info,camera) {
            if (ids.length !== 3 || info.length !== 3 || camera.length !== 3 ||
                !ids.every(x => typeof x === "bigint" && x >= 0n && x <= 0xffffffffffffffffn) ||
                !info.every(x => Number.isInteger(x) && x >= 0 && x <= 0xffffffff) ||
                !camera.every(Number.isFinite)) return null
            bind()
            new BigUint64Array(buffer,scratch,3).set(ids)
            new Uint32Array(buffer,infoAt,3).set(info)
            params.set(camera)
            const n = api.jump_study_save(scratch,3,infoAt,3,pose,3,out,STUDY_BYTES)
            return n > 0 ? new Uint8Array(api.memory.buffer,out,n).slice() : null
        },
        openStudy(data) {
            if (!(data instanceof Uint8Array) || !data.length || data.length > STUDY_BYTES) return null
            new Uint8Array(api.memory.buffer,out,data.length).set(data)
            if (!api.jump_study_open(out,data.length,scratch,3,infoAt,3,pose,3)) return null
            bind()
            return {ids:Array.from(new BigUint64Array(buffer,scratch,3)),
                info:Array.from(new Uint32Array(buffer,infoAt,3)),camera:Array.from(params.subarray(0,3))}
        },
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
