"use strict"

function check(ok, label) {
    if (!ok) throw Error(label)
}

async function run() {
    const canvas = document.querySelector("#device")
    const gl = canvas.getContext("webgl2", {alpha:false, antialias:false, preserveDrawingBuffer:true})
    check(gl,"WebGL 2 unavailable")
    const release = []
    let result
    try {
        result = await measure(canvas,gl,release)
    } finally {
        gl.useProgram(null)
        gl.bindVertexArray(null)
        gl.bindBuffer(gl.ARRAY_BUFFER,null)
        let failure
        for (const free of release.reverse()) {
            try { free() } catch (error) { failure ??= error }
        }
        // Preserve the measurement error when both measurement and teardown fail.
        if (result && failure) throw failure
    }
    check(!gl.isContextLost() && gl.getError() === gl.NO_ERROR,"WebGL 2")
    return result
}

async function measure(canvas, gl, release) {
    const W = 640, H = 360, WORDS = 32+65536*10, POINTS = 49*49, INDICES = 48*48*6, RECORD = 13
    check(gl.drawingBufferWidth === W && gl.drawingBufferHeight === H &&
          gl.getParameter(gl.DEPTH_BITS) >= 24 && !gl.getParameter(gl.SAMPLES), "WebGL 2 format")
    const info = gl.getExtension("WEBGL_debug_renderer_info")
    const renderer = gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER)
    gl.disable(gl.DITHER)
    gl.enable(gl.DEPTH_TEST)
    gl.enable(gl.BLEND)
    gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA)
    gl.clearColor(0,0,0,1)

    function create(kind) {
        const object = gl["create"+kind]()
        check(object,kind)
        release.push(() => {
            gl["delete"+kind](object)
            check(!gl["is"+kind](object),kind+" disposal")
        })
        return object
    }
    function program(name) {
        const p = create("Program")
        for (const [stage,kind] of [[gl.VERTEX_SHADER,"vert"],[gl.FRAGMENT_SHADER,"frag"]]) {
            const shader = gl.createShader(stage)
            check(shader,"shader")
            try {
                gl.shaderSource(shader,"#version 300 es\nprecision highp float;\nprecision highp int;\n"+
                                shaders[name+"_"+kind])
                gl.compileShader(shader)
                check(gl.getShaderParameter(shader,gl.COMPILE_STATUS),gl.getShaderInfoLog(shader))
                gl.attachShader(p,shader)
            } finally { gl.deleteShader(shader) }
        }
        gl.linkProgram(p)
        check(gl.getProgramParameter(p,gl.LINK_STATUS),gl.getProgramInfoLog(p))
        const vp = gl.getUniformLocation(p,"uVP")
        const aux = gl.getUniformLocation(p,name === "net" ? "uEye" : "uData[0]")
        check(vp && aux,"uniforms")
        return {p,vp,aux}
    }

    function buffers(indexed) {
        const vao = create("VertexArray"), vbo = create("Buffer")
        gl.bindVertexArray(vao)
        gl.bindBuffer(gl.ARRAY_BUFFER,vbo)
        const stride = indexed ? RECORD*4 : 40
        let offset = 0
        for (const [i,size] of (indexed ? [3,3,3,1,2] : [3,3,3,1]).entries()) {
            gl.enableVertexAttribArray(i)
            gl.vertexAttribPointer(i,size,gl.FLOAT,false,stride,offset)
            offset += size*4
        }
        if (!indexed) return {vao,vbo}
        gl.enableVertexAttribArray(5)
        gl.vertexAttribIPointer(5,1,gl.UNSIGNED_INT,stride,offset)
        gl.bufferData(gl.ARRAY_BUFFER,POINTS*stride,gl.STREAM_DRAW)
        const ebo = create("Buffer")
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ebo)
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,INDICES*4,gl.STREAM_DRAW)
        return {vao,vbo,ebo}
    }

    const api = (await WebAssembly.instantiate(Uint8Array.fromBase64(encoded))).instance.exports
    api.__wasm_call_ctors()
    function reserve(bytes) {
        const p = api.blood_alloc(bytes,16) >>> 0
        check(p,"Wasm allocation")
        release.push(() => api.blood_free(p,bytes))
        return p
    }
    // A skipped write must leave this path's own old bytes in staging.
    const stages = [0,1].map(() => ({
        out:reserve(WORDS*4), data:reserve(POINTS*RECORD*4), elements:reserve(INDICES*4), range:reserve(12),
    }))
    const state = reserve(16), before = reserve(24), after = reserve(24)
    check(api.mesh_stats(before,3) && api.mesh_control(19) === 19 && api.mesh_stats(after,3),"control")
    let id = api.mesh_open()
    check(id,"open")
    release.push(() => { if (id) api.mesh_close(id) })
    const memory = api.memory.buffer
    const first = new BigUint64Array(memory,before,3), last = new BigUint64Array(memory,after,3)
    check(last.every((n,i) => n > first[i]),"allocation counters")
    for (const path of stages) {
        path.frame = new Float32Array(memory,path.out,WORDS)
        path.bits = new Uint32Array(memory,path.out,WORDS)
        path.vertices = new Uint32Array(memory,path.data,POINTS*RECORD)
        path.indices = new Uint32Array(memory,path.elements,INDICES)
        path.span = new Uint32Array(memory,path.range,3)
    }
    const obs = new Int32Array(memory,state,4)
    const programs = [program("yard"),program("sky"),program("net")]
    const scene = buffers(false), nets = [buffers(true),buffers(true)]
    const pixels = [new Uint8Array(W*H*4),new Uint8Array(W*H*4)]
    const samples = [], images = {}

    function draw(shader, buf, frame) {
        gl.useProgram(shader.p)
        gl.uniformMatrix4fv(shader.vp,false,frame,0,16)
        gl.uniform4fv(shader.aux,frame,16,buf.ebo ? 4 : 16)
        gl.bindVertexArray(buf.vao)
        gl.bindBuffer(gl.ARRAY_BUFFER,buf.vbo)
    }
    function base(game, count, frame) {
        gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
        draw(programs[game],scene,frame)
        gl.bufferData(gl.ARRAY_BUFFER,frame,gl.STREAM_DRAW,32,count*10)
        gl.drawArrays(gl.TRIANGLES,0,count)
    }
    function net(mode) {
        const {span,vertices,indices,frame} = stages[mode]
        check(span[0]+span[1] <= POINTS && span[2] <= INDICES,"span")
        draw(programs[2],nets[mode],frame)
        const start = span[0]*RECORD, size = span[1]*RECORD
        // A zero WebGL length means "to the end". Skip unchanged buffers.
        if (size) gl.bufferSubData(gl.ARRAY_BUFFER,start*4,vertices,start,size)
        if (span[2]) gl.bufferSubData(gl.ELEMENT_ARRAY_BUFFER,0,indices,0,span[2])
        gl.drawElements(gl.TRIANGLES,INDICES,gl.UNSIGNED_INT,0)
        return (size+span[2])*4
    }
    function read(mode) {
        gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,pixels[mode])
    }
    function equal(a,b,words=a.length) {
        for (let j=0;j<words;j++) if (a[j] !== b[j]) return false
        return true
    }
    for (let game=0;game<2;game++) {
        for (let i=0;i<28;i++) {
            const tick = (game ? 260 : 24)+i
            check(api.mesh_select(id,game,tick,state,4) && obs[0] === tick,"selection")
            let count, firstCount
            for (let pass=0;pass<2;pass++) {
                const mode = (i+pass)%2
                const {out,data,elements,range,span,frame} = stages[mode]
                check(api.mesh_stats(before,3),"counters")
                const start = performance.now()
                count = api.mesh_frame(id,mode,out,WORDS,data,POINTS*RECORD,elements,INDICES,range,3)
                const built = performance.now()
                check(count > 0 && count <= 65536 && count%3 === 0,"mesh draw")
                base(game,count,frame)
                const grid = game ? net(mode) : 0
                read(mode)
                const end = performance.now()
                check(api.mesh_stats(after,3) && memory === api.memory.buffer &&
                    gl.getError() === gl.NO_ERROR && !gl.isContextLost(),"readback")
                if (!pass) firstCount = count
                else check(count === firstCount,"vertex count at "+tick)
                samples.push([game,tick,mode,obs[1],obs[2],obs[3],count,span[0],span[1],span[2],
                    count*40,grid,Math.round((built-start)*1e6),Math.round((end-start)*1e6),
                    Number(last[0]-first[0]),Number(last[1]-first[1]),Number(last[2]-first[2])])
            }
            const [original,candidate] = stages
            const words = 32+count*10
            check(equal(original.bits,candidate.bits,words),"game stream at "+tick)
            if (game) {
                check(equal(original.indices,candidate.indices),"packed indices at "+tick)
                check(equal(original.vertices,candidate.vertices),"packed attributes at "+tick)
            }
            check(api.mesh_verify(id,candidate.out,words),"rejected edit or mesh comparison")
            check(equal(...pixels),"reference image at "+tick)
            if (i === 12) {
                show(game,tick,canvas)
                const name = game ? "sky" : "yard"
                images[name+"-reference"] = pixels[0].toBase64()
                images[name+"-after"] = pixels[1].toBase64()
                if (game) {
                    base(game,count,candidate.frame)
                    read(0)
                    check(!equal(...pixels) && gl.getError() === gl.NO_ERROR,"visible net")
                    images["sky-before"] = pixels[0].toBase64()
                }
            }
        }
    }
    const old = id
    check(api.mesh_close(id),"close")
    id = 0n
    check(!api.mesh_close(old),"double close")
    id = api.mesh_open()
    check(id && id !== old && !api.mesh_select(old,0,36,state,4) && api.mesh_close(id),"stale")
    id = 0n
    return {renderer,images,samples}
}

// Copy the selected framebuffer after comparison, outside the timing.
function show(game, tick, device) {
    const section = document.createElement("section")
    section.innerHTML = `<header><h2>${game ? "Skyhook" : "Gantry"}</h2><span>Boundary ${tick}</span></header>
        <canvas width="640" height="360"></canvas><table>
        <thead><tr><th>Path</th><th>Upload</th><th>Build</th><th>Frame</th><th>Allocs</th></tr></thead>
        <tbody></tbody></table>`
    const image = section.querySelector("canvas")
    image.setAttribute("aria-label",game ? "Pilot above the downdraft grid" : "Courier leaving the lift")
    image.getContext("2d").drawImage(device,0,0)
    document.querySelector("main").append(section)
}

function report(result) {
    document.querySelectorAll("tbody").forEach((table,game) => {
        for (const mode of [0,1]) {
            const rows = result.samples.filter(s => s[0] === game && s[2] === mode).slice(4)
            const median = fn => {
                const sorted = rows.map(fn).sort((a,b) => a-b)
                return (sorted[11]+sorted[12])/2
            }
            const name = (game ? ["Rebuild","Patch"] : ["Writer","Mesh"])[mode]
            const ms = i => (median(s => s[i])/1e6).toFixed(2)+" ms"
            const cells = [name,median(s => s[10]+s[11]).toLocaleString("en")+" B",
                           ms(12),ms(13),Math.max(...rows.map(s => s[14]))]
            const row = table.insertRow()
            for (const value of cells) row.insertCell().textContent = value
        }
    })
    document.querySelector("main").hidden = false
    document.querySelector("small").textContent = result.renderer
    document.querySelector("#status").textContent =
        "All 56 frame pairs matched pixel for pixel. Invalid edits and stale handles were rejected."
    return result
}

window.proof = run().then(report)
window.proof.catch(error => { document.querySelector("#status").textContent = String(error) })
