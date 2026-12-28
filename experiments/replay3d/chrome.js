// Loaded into an offline about:blank page. No server, fetch or host imports.
base64 => {
    const module = new WebAssembly.Module(Uint8Array.fromBase64(base64))
    if (WebAssembly.Module.imports(module).length) throw Error("unexpected import")
    const api = new WebAssembly.Instance(module).exports
    api.__wasm_call_ctors()
    window.api = api
    window.exchange = ({source, bytes, size}) => {
        const data = Uint8Array.fromBase64(bytes)
        const file = api.blood_alloc(data.length, 16) >>> 0
        const rows = api.blood_alloc(size, 16) >>> 0
        if (!file || !rows) throw Error("scratch allocation failed")
        const view = (ptr, len) => new Uint8Array(api.memory.buffer, ptr, len)
        view(file, data.length).set(data)
        view(rows, size).fill(0x55)
        if (!api.r3_exchange(source, file, data.length, rows, size / 4))
            throw Error("exchange failed")
        const result = [view(file, data.length).toBase64(), view(rows, size).toBase64()]
        api.blood_free(rows, size)
        api.blood_free(file, data.length)
        return result
    }
    if (!api.r3_contracts()) throw Error("contract failed")
}
