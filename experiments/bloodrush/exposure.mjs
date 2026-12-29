// An offline view of the exact recording used in frames.py. Draw once
// into RGBA16F, then expose that one view three ways without ticking.
function referencePatches(gl,target) {
    const values = [0,1/1024,1/256,1/16,0.25,0.5,1,2,4,8,16,64]
    const stored = new Float32Array(values.length*4)
    target.bind()
    gl.enable(gl.SCISSOR_TEST)
    for (const [x,v] of values.entries()) {
        gl.scissor(x,0,1,1)
        gl.clearBufferfv(gl.COLOR,0,[v,v/2,v/4,1])
    }
    gl.disable(gl.SCISSOR_TEST)
    gl.readPixels(0,0,values.length,1,gl.RGBA,gl.FLOAT,stored)
    for (const [x,v] of values.entries()) for (let c=0;c<3;c++)
        if (stored[4*x+c]!==v/(1<<c)) throw Error("Lost linear patch at "+x)
    const result = []
    for (const exposure of [0.5,1,2]) {
        const pixels = new Uint8Array(stored.length)
        target.present(exposure)
        gl.readPixels(0,0,values.length,1,gl.RGBA,gl.UNSIGNED_BYTE,pixels)
        result.push({exposure,values,rgba:Array.from(pixels)})
    }
    return result
}

window.exposeFrames = async (assets,tone,measure,disable) => {
    if (!assets.frag.includes(tone) || !assets.frag.includes("#ifdef RUSH_LINEAR"))
        throw Error("Build the player with the matching tone mapping shader")
    const canvas = document.querySelector("canvas")
    const {width,height} = canvas
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:false})
    if (!gl || gl.drawingBufferWidth!==width || gl.drawingBufferHeight!==height)
        throw Error("Cannot create capture context")
    const ext = gl.getExtension("WEBGL_debug_renderer_info")
    const device = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : "unknown"
    gl.disable(gl.DITHER)
    const arena = await loadArena(assets.wasm)
    const states = recordPath(arena)
    const aspect = width/height
    function seek(t) {
        const s = arena.scrub(t)
        if (!s || Object.entries(states[t-1]).some(([key,v])=>s[key]!==v))
            throw Error("Replay diverged at "+t)
    }
    function check() {
        if (gl.isContextLost() || gl.getError()!==gl.NO_ERROR) throw Error("Exposure capture failed")
    }
    const captures = {}, limits = {}
    const submit=[],wait=[],pixel = new Uint8Array(4)
    const stills = [...expected.keys()]
    const png = () => canvas.toDataURL("image/png").split(",")[1]

    function select(standard) {
        const target = standard ? null : createHdrTarget(gl,tone)
        const source = target ? {...assets,frag:"#define RUSH_LINEAR\n"+assets.frag} : assets
        return {target,source,hdr:!!target}
    }
    // Refuse a capability only while selecting the capture path. The
    // ordinary renderer still needs real textures and its shadow map.
    function ordinary(mode) {
        if (mode.hdr || mode.target) {
            mode.target?.destroy()
            throw Error("Accepted an unavailable target")
        }
        const regular = createRushRenderer(canvas,mode.source,arena)
        try {
            seek(43)
            arena.draw(regular,aspect)
            check()
            return png()
        } finally { regular.destroy() }
    }
    const before = ordinary(select(true))
    for (const [method,reply] of [["getExtension",null],["createTexture",null],["createShader",null],
                                 ["checkFramebufferStatus",gl.FRAMEBUFFER_UNSUPPORTED]]) {
        let refused
        gl[method] = () => {
            // Exercise a pending GL error without exhausting device memory.
            if (method==="createTexture" || method==="createShader") gl.bindBuffer(0,null)
            return reply
        }
        try { refused = select(false) }
        finally { delete gl[method] }
        check()
        if (ordinary(refused)!==before) throw Error("Fallback changed the image after "+method)
    }

    const {target,source,hdr} = select(disable)
    const passes = hdr ? [0.5,1,2] : [1]
    let view
    try {
        const patches = target ? referencePatches(gl,target) : []
        check()
        view = createRushRenderer(canvas,source,arena)
        const renderer = target ? {cast:view.cast,draw(buffer,count,gun) {
            target.bind()
            view.draw(buffer,count,gun)
        }} : view
        const draw = () => arena.draw(renderer,aspect)
        function flush() {
            gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
        }
        const frames = measure ? states.map(s=>s.tick) : stills
        for (let i=0;i<2;i++) for (const t of stills) {
            seek(t)
            draw()
            target?.present(1)
            flush()
            check()
        }
        for (const t of frames) {
            seek(t)
            const begin = performance.now()
            draw()
            target?.present(1)
            const submitted = performance.now()
            flush()
            wait.push(performance.now()-submitted)
            submit.push(submitted-begin)
            check()
        }
        const linear = target ? new Float32Array(width*height*4) : null
        for (const t of stills) {
            seek(t)
            draw()
            if (target) {
                gl.readPixels(0,0,width,height,gl.RGBA,gl.FLOAT,linear)
                let peak = 0, bright = 0
                for (let i=0;i<linear.length;i++) {
                    const v = linear[i]
                    if (!Number.isFinite(v) || v<0) throw Error("Invalid linear sample at "+t)
                    if (v>1) bright++
                    peak = Math.max(v,peak)
                }
                limits[t]={peak,bright}
            }
            for (const exposure of passes) {
                target?.present(exposure)
                captures[t+"-"+exposure] = png()
                check()
            }
            if (target) {
                if (new Set(passes.map(e=>captures[t+"-"+e])).size!==passes.length)
                    throw Error("Indistinguishable exposures at "+t)
                target.present(1)
                if (png()!==captures[t+"-1"]) throw Error("Re-exposure changed source pixels")
            }
        }
        if (!target && captures["43-1"]!==before) throw Error("Incorrect fallback")
        if (target && !Object.values(limits).some(f=>f.bright)) throw Error("No HDR signal")
        return {device,states,frames,submit,wait,captures,limits,patches,hdr,light:!!view.cast}
    } finally {
        view?.destroy()
        target?.destroy()
    }
}
