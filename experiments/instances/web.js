// A detached canvas keeps this offline measurement independent of the display.
function check(ok, what) {
    if (!ok) throw Error(what)
}

async function run() {
    const wasm = Uint8Array.from(atob(encoded), c => c.charCodeAt(0))
    const api = (await WebAssembly.instantiate(wasm)).instance.exports
    api.__wasm_call_ctors()
    const alloc = bytes => {
        const ptr = api.blood_alloc(bytes,16) >>> 0
        check(ptr,"allocation")
        return ptr
    }
    const before = alloc(24), after = alloc(24)
    const stats = ptr => check(api.tiles_stats(ptr,3),"counters")
    stats(before)
    check(api.tiles_control(42) === 42,"clone")
    stats(after)
    const positions = alloc(132*4)
    const indices = alloc(300*2)
    const records = alloc(10000*16)
    const pixels = alloc(1600*1600*4)
    check(api.tiles_mesh(positions,132,indices,300),"mesh")
    const memory = api.memory.buffer

    const first = new BigUint64Array(memory,before,3)
    const last = new BigUint64Array(memory,after,3)
    check(last.every((value,i) => value > first[i]),"counter control")

    const canvas = document.createElement("canvas")
    canvas.width = canvas.height = 1600
    const gl = canvas.getContext("webgl2",{antialias:false,depth:false})
    check(gl && gl.drawingBufferWidth === 1600 && gl.drawingBufferHeight === 1600,"WebGL2")
    check([gl.RED_BITS,gl.GREEN_BITS,gl.BLUE_BITS].every(key => gl.getParameter(key) === 8)
        && gl.getParameter(gl.SAMPLE_BUFFERS) === 0 && gl.getParameter(gl.SAMPLES) === 0,
        "RGB8 without multisampling")
    const info = gl.getExtension("WEBGL_debug_renderer_info")
    const renderer = gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER)
    const program = gl.createProgram()
    function attach(stage,source) {
        const shader = gl.createShader(stage)
        gl.shaderSource(shader,"#version 300 es\nprecision highp float;\n"+source)
        gl.compileShader(shader)
        check(gl.getShaderParameter(shader,gl.COMPILE_STATUS),gl.getShaderInfoLog(shader))
        gl.attachShader(program,shader)
        gl.deleteShader(shader)
    }
    attach(gl.VERTEX_SHADER,shaders.vertex)
    attach(gl.FRAGMENT_SHADER,shaders.fragment)
    gl.linkProgram(program)
    check(gl.getProgramParameter(program,gl.LINK_STATUS),gl.getProgramInfoLog(program))
    gl.useProgram(program)
    const xy = gl.createBuffer(), elements = gl.createBuffer(), stream = gl.createBuffer()
    gl.bindBuffer(gl.ARRAY_BUFFER,xy)
    gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(memory,positions,132),gl.STATIC_DRAW)
    gl.enableVertexAttribArray(0)
    gl.vertexAttribPointer(0,2,gl.FLOAT,false,0,0)
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,elements)
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(memory,indices,300),gl.STATIC_DRAW)
    gl.bindBuffer(gl.ARRAY_BUFFER,stream)
    gl.bufferData(gl.ARRAY_BUFFER,10000*16,gl.STREAM_DRAW)
    gl.vertexAttribPointer(1,4,gl.FLOAT,false,0,0)
    gl.vertexAttribDivisor(1,1)
    gl.disable(gl.DITHER)
    gl.enable(gl.SCISSOR_TEST)
    gl.viewport(0,0,1600,1600)
    gl.clearColor(0,0,0,1)
    check(gl.getError() === gl.NO_ERROR,"setup")

    const ext = gl.getExtension("EXT_disjoint_timer_query_webgl2")
    const timer = ext && gl.getQuery(ext.TIME_ELAPSED_EXT,ext.QUERY_COUNTER_BITS_EXT) ?
        gl.createQuery() : null
    async function elapsed() {
        for (let i = 0; i < 100; i++) {
            await new Promise(resolve => setTimeout(resolve,5))
            if (gl.getQueryParameter(timer,gl.QUERY_RESULT_AVAILABLE)) {
                if (gl.getParameter(ext.GPU_DISJOINT_EXT)) return null
                return gl.getQueryParameter(timer,gl.QUERY_RESULT)
            }
        }
        throw Error("timer timeout")
    }

    const samples = []
    for (const n of [10,1000,10000]) {
        const w = n === 10 ? 160 : 1600, h = n*256/w
        const data = new Float32Array(memory,records,4*n)
        const image = new Uint8Array(memory,pixels,n*1024)
        for (let tick = 0; tick < 7; tick++) {
            for (let pass = 0; pass < 2; pass++) {
                const batch = (tick+pass)%2
                if (batch) gl.enableVertexAttribArray(1)
                else gl.disableVertexAttribArray(1)
                gl.scissor(0,0,w,h)
                gl.clear(gl.COLOR_BUFFER_BIT)
                gl.finish()

                stats(before)
                const start = performance.now()
                check(api.tiles_frame(n,tick,records,4*n),"frame")
                const build_ns = Math.round((performance.now()-start)*1e6)
                if (timer) gl.beginQuery(ext.TIME_ELAPSED_EXT,timer)
                const begin = performance.now()
                if (batch) {
                    gl.bufferSubData(gl.ARRAY_BUFFER,0,data)
                    gl.drawElementsInstanced(gl.TRIANGLES,300,gl.UNSIGNED_SHORT,0,n)
                } else {
                    for (let i = 0; i < data.length; i += 4) {
                        gl.vertexAttrib4f(1,data[i],data[i+1],data[i+2],data[i+3])
                        gl.drawElements(gl.TRIANGLES,300,gl.UNSIGNED_SHORT,0)
                    }
                }
                const submit_ns = Math.round((performance.now()-begin)*1e6)
                if (timer) gl.endQuery(ext.TIME_ELAPSED_EXT)
                gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,image)
                const through_read_ns = Math.round((performance.now()-begin)*1e6)
                stats(after)
                const gpu_ns = timer ? await elapsed() : null
                check(!gl.isContextLost() && gl.getError() === gl.NO_ERROR,"draw/readback")
                check(api.tiles_verify(n,tick,pixels,image.length),"pixel comparison")
                check(api.memory.buffer === memory,"Wasm memory grew")
                if (tick >= 2) samples.push({
                    n,tick,draws:batch ? 1 : n,build_ns,submit_ns,through_read_ns,gpu_ns,
                    allocs:Number(last[0]-first[0]),bytes:Number(last[1]-first[1]),
                    copies:Number(last[2]-first[2])
                })
            }
        }
    }
    if (timer) gl.deleteQuery(timer)
    for (const buffer of [xy,elements,stream]) gl.deleteBuffer(buffer)
    gl.deleteProgram(program)
    return {renderer,format:"RGB8, no MSAA",linear_bytes:memory.byteLength,samples}
}
