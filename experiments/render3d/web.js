"use strict"
const shaders = @SHADERS@
const canvas = document.querySelector("canvas")
const statusLine = document.querySelector("#status")
const clock = document.querySelector("output")
const pauseButton = document.querySelector("#pause")
const perspective = document.querySelector("#perspective")
const ortho = document.querySelector("#ortho")
const stateWords = 3, frameWords = 20 + 26*24
const limitUs = 2**31 * 1000
let gl, api, state, frame, vertices, indices, pixels, gpu
let projection = 0, selected = false, paused = false
let elapsedUs = 0, lastUs = 0, running = false, pending = 0

function requireOK(value, message = "Scene generation failed") {
    if (!value) throw new Error(message)
    return value
}

function release(g) {
    gl.bindVertexArray(null)
    gl.useProgram(null)
    gl.deleteTexture(g.texture)
    gl.deleteBuffer(g.positions)
    gl.deleteBuffer(g.indices)
    gl.deleteVertexArray(g.vao)
    gl.deleteProgram(g.program)
}

function upload() {
    const g = {}
    try {
        g.program = requireOK(gl.createProgram())
        for (const [kind, source] of [[gl.VERTEX_SHADER, shaders.vertex], [gl.FRAGMENT_SHADER, shaders.fragment]]) {
            const shader = requireOK(gl.createShader(kind))
            try {
                gl.shaderSource(shader, "#version 300 es\nprecision highp float;\n" + source)
                gl.compileShader(shader)
                requireOK(gl.getShaderParameter(shader, gl.COMPILE_STATUS), gl.getShaderInfoLog(shader))
                gl.attachShader(g.program, shader)
            } finally { gl.deleteShader(shader) }
        }
        gl.linkProgram(g.program)
        requireOK(gl.getProgramParameter(g.program, gl.LINK_STATUS), gl.getProgramInfoLog(g.program))
        gl.useProgram(g.program)
        for (const name of ["camera","model","tint","sun"])
            g[name] = requireOK(gl.getUniformLocation(g.program, name))

        g.vao = requireOK(gl.createVertexArray())
        gl.bindVertexArray(g.vao)
        g.positions = requireOK(gl.createBuffer())
        gl.bindBuffer(gl.ARRAY_BUFFER, g.positions)
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(api.memory.buffer, vertices, 384), gl.STATIC_DRAW)
        for (let i=0; i<3; i++) {
            gl.enableVertexAttribArray(i)
            gl.vertexAttribPointer(i,i === 2 ? 2 : 3,gl.FLOAT,false,32,i*12)
        }
        g.indices = requireOK(gl.createBuffer())
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, g.indices)
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(api.memory.buffer, indices, 114), gl.STATIC_DRAW)
        g.texture = requireOK(gl.createTexture())
        gl.bindTexture(gl.TEXTURE_2D, g.texture)
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,256,256,0,gl.RGBA,gl.UNSIGNED_BYTE,
                      new Uint8Array(api.memory.buffer,pixels,256*256*4))
        gl.generateMipmap(gl.TEXTURE_2D)
        gl.enable(gl.DEPTH_TEST)
        gl.enable(gl.CULL_FACE)
        gl.polygonOffset(1,1)
        requireOK(!gl.getError(), "WebGL upload failed")
        return g
    } catch (error) {
        release(g)
        throw error
    }
}

function render() {
    if (!gpu) return
    // The browser stretches any reduced buffer over the requested canvas.
    // Project and pick in display space. Rasterize into the actual buffer.
    const width = gl.drawingBufferWidth, height = gl.drawingBufferHeight
    if (!width || !height || !canvas.width || !canvas.height) return
    const count = requireOK(api.deck_frame(state,stateWords,canvas.width,canvas.height,
                                          projection | (selected ? 2 : 0),frame,frameWords))
    const f = new Float32Array(api.memory.buffer,frame,frameWords)
    gl.viewport(0,0,width,height)
    gl.clearColor(224/255,235/255,246/255,1)
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT)
    gl.uniformMatrix4fv(gpu.camera,false,f,0,16)
    gl.uniform3fv(gpu.sun,f,16,3)
    for (let i=0; i<count; i++) {
        const k = 20+i*24
        gl.uniformMatrix4fv(gpu.model,false,f,k,16)
        gl.uniform4fv(gpu.tint,f,k+16,4)
        gl.frontFace(f[k+22] < 0 ? gl.CW : gl.CCW)
        if (f[k+23]) gl.enable(gl.POLYGON_OFFSET_FILL)
        gl.drawElements(gl.TRIANGLES,f[k+21],gl.UNSIGNED_SHORT,f[k+20]*2)
        if (f[k+23]) {
            gl.disable(gl.POLYGON_OFFSET_FILL)
            gl.uniform4f(gpu.tint,0.05,0.13,0.25,-1)
            gl.drawElements(gl.LINES,48,gl.UNSIGNED_SHORT,66*2)
        }
    }
}

function resize() {
    canvas.width = Math.round(canvas.clientWidth * devicePixelRatio)
    canvas.height = Math.round(canvas.clientHeight * devicePixelRatio)
    render()
}

function advance(ms) {
    const target = api.deck_ticks(ms)
    let tick = new Int32Array(api.memory.buffer,state,stateWords)[0]
    while (tick < target) {
        requireOK(api.deck_step(state,stateWords))
        tick++
    }
    clock.value = "TICK " + String(tick).padStart(6,"0")
}

// RAF timestamps describe the previous paint and can predate a resume.
// Sample the same monotonic clock in every callback. Accumulate integer
// microseconds so splitting an interval across frames cannot lose a tick.
function account() {
    const nowUs = Math.max(lastUs, Math.round(performance.now()*1000))
    if (running) {
        elapsedUs = Math.min(limitUs, elapsedUs + (nowUs-lastUs))
        // Never pass 2^31 to the signed Wasm export, even on a late frame.
        advance(Math.floor(Math.min(elapsedUs,limitUs-1)/1000))
    }
    lastUs = nowUs
}

function animate() {
    if (!running) return
    account()
    render()
    if (elapsedUs >= limitUs) sync()
    else pending = requestAnimationFrame(animate)
}

function describe() {
    statusLine.textContent = elapsedUs >= limitUs ? "Time limit reached. Reload to restart." :
        !gpu ? "Graphics unavailable" :
        selected ? "Cargo selected. Select empty space to clear." : "Select the gold cube to inspect its edges."
}

function sync() {
    cancelAnimationFrame(pending)
    // Close the previous interval before applying the new activity flags.
    if (elapsedUs < limitUs) {
        account()
        if (running && gpu) render()
    }
    pauseButton.disabled = elapsedUs >= limitUs
    pauseButton.textContent = pauseButton.disabled ? "Stopped" : paused ? "Resume" : "Pause"
    running = !pauseButton.disabled && !paused && !!gpu && !document.hidden
    if (running) pending = requestAnimationFrame(animate)
    describe()
}

function camera(mode) {
    projection = mode
    perspective.setAttribute("aria-pressed", String(!mode))
    ortho.setAttribute("aria-pressed", String(!!mode))
    render()
}

function restore() {
    try {
        gpu = upload()
        resize()
        sync()
    } catch (error) { statusLine.textContent = error.message }
}

async function start() {
    const wasm = Uint8Array.from(atob("@WASM@"), c => c.charCodeAt(0))
    api = (await WebAssembly.instantiate(wasm)).instance.exports
    api.__wasm_call_ctors()
    const alloc = bytes => requireOK(api.blood_alloc(bytes,16) >>> 0)
    state = alloc(stateWords*4)
    new Int32Array(api.memory.buffer,state,stateWords).fill(0)
    frame = alloc(frameWords*4)
    vertices = alloc(384*4)
    indices = alloc(114*2)
    pixels = alloc(256*256*4)
    requireOK(api.deck_mesh(vertices,384,indices,114))
    requireOK(api.deck_texture(pixels,256*256))
    // Acquire WebGL only after the asynchronous Wasm setup has finished.
    gl = requireOK(canvas.getContext("webgl2", {alpha:false, depth:true, antialias:true}),
                   "This experiment requires WebGL2.")
    canvas.addEventListener("webglcontextlost", event => {
        event.preventDefault()
        gpu = null
        sync()
    })
    canvas.addEventListener("webglcontextrestored", restore)
    window.addEventListener("pagehide", () => {
        if (gpu) release(gpu)
        gpu = null
        sync()
    })
    window.addEventListener("pageshow", event => { if (event.persisted && !gl.isContextLost()) restore() })
    window.addEventListener("resize", resize)
    new ResizeObserver(resize).observe(canvas)
    document.addEventListener("visibilitychange", sync)
    perspective.onclick = () => camera(0)
    ortho.onclick = () => camera(1)
    pauseButton.onclick = () => { paused = !paused; sync() }
    canvas.onkeydown = event => {
        if (!gpu || !["Enter"," ","Escape"].includes(event.key)) return
        event.preventDefault()
        if (event.repeat) return
        selected = event.key === "Escape" ? false : !selected
        render()
        describe()
    }
    canvas.onclick = event => {
        if (!gpu) return
        const rect = canvas.getBoundingClientRect()
        const width = canvas.width, height = canvas.height
        if (!gl.drawingBufferWidth || !gl.drawingBufferHeight) return
        if (!width || !height || !rect.width || !rect.height) return
        selected = !!api.deck_pick(state,stateWords,width,height,projection,
            Math.floor((event.clientX-rect.left)*width/rect.width),
            Math.floor((event.clientY-rect.top)*height/rect.height))
        render()
        describe()
    }
    advance(0)
    if (!gl.isContextLost()) restore()
}
start().catch(error => { statusLine.textContent = error.message })
