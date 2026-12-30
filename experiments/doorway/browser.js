// Exercise the same camera code and the offline Gantry WebGL 2 draw path.
async ({wasm, viewer, vertex, fragment, trace, views, words}) => {
    const {createRenderer} = await import("data:text/javascript;base64,"+viewer)
    const {instance: {exports: api}} = await WebAssembly.instantiate(
        Uint8Array.from(atob(wasm), c => c.charCodeAt(0)))
    api.__wasm_call_ctors()
    const t = api.blood_alloc(4*trace,4) >>> 0
    const v = api.blood_alloc(4*views,4) >>> 0
    const f = api.blood_alloc(4*words,4) >>> 0
    if (!t || !v || !f) throw Error("Probe buffer allocation failed")
    const canvas = document.createElement("canvas")
    // Match the single-sample native framebuffer before attaching the renderer.
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:false})
    if (!gl || gl.getContextAttributes().antialias) throw Error("Need single-sample WebGL 2")
    const renderer = createRenderer(canvas,vertex,fragment)
    window.run = ([active,w,h]) => {
        new Uint32Array(api.memory.buffer,t,trace).fill(active ? 0xeeeeeeee : 0x11111111)
        new Float32Array(api.memory.buffer,v,views).fill(NaN)
        if (!api.door_run(active,w,h,t,trace,v,views)) throw Error("Wasm route failed")
        return [Array.from(new Uint32Array(api.memory.buffer,t,trace)),
                active ? Array.from(new Float32Array(api.memory.buffer,v,views)) : []]
    }
    window.frame = ([at,w,h]) => {
        if (at === 56) {
            const before = new Uint32Array(api.memory.buffer,f,words).slice()
            const result = api.door_frame(at,6,w,h,f,words)
            const after = new Uint32Array(api.memory.buffer,f,words)
            if (result || before.some((x,i) => x !== after[i])) throw Error("Removed runner")
        }
        const count = api.door_frame(at,5,w,h,f,words)
        const data = new Float32Array(api.memory.buffer,f,words)
        canvas.width = w
        canvas.height = h
        gl.clearColor(0.54,0.79,0.89,1)
        renderer.draw(data,count)
        const pixels = new Uint8Array(w*h*4)
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixels)
        if (gl.isContextLost() || gl.getError()) throw Error("WebGL readback failed")
        let raw = ""
        for (let i=0;i<pixels.length;i+=32768)
            raw += String.fromCharCode(...pixels.subarray(i,i+32768))
        return [count,Array.from(data.subarray(0,32)),btoa(raw)]
    }
    window.finish = () => {
        renderer.destroy()
        api.blood_free(f,4*words)
        api.blood_free(v,4*views)
        api.blood_free(t,4*trace)
    }
    const debug = gl.getExtension("WEBGL_debug_renderer_info")
    return gl.getParameter(debug ? debug.UNMASKED_RENDERER_WEBGL : gl.RENDERER)
}
