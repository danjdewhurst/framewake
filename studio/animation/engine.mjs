// The Blood module owns validation, simulation and recording. Views into
// its memory expire on the next call. Retain only independent results.
export async function animationEngine(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    api.__wasm_call_ctors()
    const inputBytes = 512 * 1024, outputBytes = 1024 * 1024
    const buffer = api.blood_alloc(inputBytes + outputBytes, 16) >>> 0
    if (!buffer) throw Error("Could not reserve the animation workspace.")
    const encoder = new TextEncoder(), decoder = new TextDecoder("utf-8", {fatal: true})
    function request(mode, source, solo = -1) {
        if (!Number.isInteger(solo) || solo < -1 || solo > 31) throw RangeError("Select a clip.")
        const data = source instanceof Uint8Array ? source : encoder.encode(JSON.stringify(source))
        if (mode && (!data.length || data.length > inputBytes)) throw RangeError("Choose a nonempty file up to 512 KiB.")
        new Uint8Array(api.memory.buffer, buffer, data.length).set(data)
        const output = buffer + inputBytes
        const length = api.animation_bake(mode, solo + 1, buffer, data.length, output, outputBytes)
        if (!length || length > outputBytes) throw Error("Check the clip lengths, keys, transitions and atlas revision. The current take is unchanged.")
        const result = new Uint8Array(api.memory.buffer, output, length)
        return mode === 2 ? result.slice() : JSON.parse(decoder.decode(result))
    }
    return {
        demo: () => request(0, new Uint8Array()),
        preview: (source, solo) => request(1, source, solo),
        save: source => request(2, source),
        memory: () => api.memory.buffer.byteLength
    }
}
