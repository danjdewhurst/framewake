// Offline render test. Loaded in place of the UI entry point by frames.py.
// The positions are lower corners in 36,000 units per metre.
const expected = new Map([
    // boundary,  x,       z,   yaw, pitch, drone HP
    [1,   [-334800,  -10800, 63036, 1800, 75]],
    [2,   [-333600,  -10800,     0,    0, 75]],
    [43,  [  -7200,  -10800,     0,    0, 75]],
    [44,  [      0,  -10800,     0,    0,  0]],
    [52,  [  18000,  -10800,     0,    0,  0]],
    [53,  [  18000,  -12000, 49152,    0,  0]],
    [108, [  18000, -456000, 49152,    0,  0]]
])

function recordPath(arena) {
    // First look along the floor, approach the drone, fire a close scatter
    // shot, watch it break up, then turn left and approach a wall panel.
    const steps = [
        [1, 0, -2500, 1800], [2, 1, 2500, -1800], [43, 1], [44, 32],
        [52, 0], [53, 1, -16384], [108, 1]
    ]
    const states = []
    arena.elapsed(1800000000)
    const s = arena.info
    for (const [end,buttons,turn=0,look=0] of steps) {
        while (s.tick < end) {
            arena.step({buttons,turn,look,weapon:1,speed:1400,damage:25})
            if (s.tick !== states.length + 1) throw Error("Path stalled")
            const {original,end,watching,originalHp,...state} = s
            states.push(state)
        }
        const pose = [s.x,s.z,s.yaw,s.pitch,s.botHp]
        if (s.y || pose.some((v,i)=>v!==expected.get(end)[i]) || (end===44 && s.cues!==26)) {
            throw Error("Camera or encounter changed at "+end)
        }
    }
    return states
}

window.captureFrames = async (assets, measure) => {
    const canvas = document.querySelector("canvas")
    const arena = await loadArena(assets.wasm)
    const states = recordPath(arena)
    // Keep the original untextured player measurable with the same path.
    const renderer = typeof createRushRenderer === "function"
        ? createRushRenderer(canvas, assets, arena)
        : createRenderer(canvas, assets.vert, assets.frag)
    const gl = canvas.getContext("webgl2")
    const debug = gl.getExtension("WEBGL_debug_renderer_info")
    const device = debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : "unknown"
    const stills = [...expected.keys()]
    const frames = measure ? states.map(s=>s.tick) : stills
    const pixel = new Uint8Array(4)
    const captures = {}, submit = [], wait = []
    const timer = displayTimer(gl, frames.length)
    let gpu
    function seek(t) {
        const s = arena.scrub(t)
        if (!s || Object.entries(states[t-1]).some(([k,v])=>s[k]!==v)) {
            throw Error("Replay diverged at "+t)
        }
    }
    const draw = () => arena.draw(renderer,canvas.width/canvas.height)
    function check() {
        if (gl.isContextLost() || gl.getError() !== gl.NO_ERROR) throw Error("Frame failed")
    }
    const next = () => new Promise(resolve=>requestAnimationFrame(resolve))
    try {
        for (let i=0; i<2; i++) {
            for (const t of stills) {
                seek(t)
                draw()
                // Flush outstanding work before the first timed draw.
                gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
                check()
            }
        }
        for (const t of frames) {
            await next()
            timer.poll()
            seek(t)
            timer.begin()
            const begin = performance.now()
            draw()
            const sent = performance.now()
            timer.end()
            // This includes the wait for rendering. Never label it GPU time.
            const before = performance.now()
            gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
            wait.push(performance.now()-before)
            submit.push(sent-begin)
            check()
        }
        // Yield to the driver after the final draw. Limit the number of
        // polls even if the driver never returns the outstanding queries.
        for (let i=0; i<8 && timer.pending; i++) {
            await new Promise(resolve=>setTimeout(resolve,4))
            timer.poll()
        }
        gpu = timer.finish()
        // PNG encoding and full readback are outside the measured loop.
        for (const t of stills) {
            seek(t)
            draw()
            captures[t] = canvas.toDataURL("image/png").split(",")[1]
            check()
        }
    } finally {
        if (!gpu) timer.finish()
        renderer.destroy()
    }
    // A matching actor pose would miss a changed lens, eye or gun camera.
    // Check both headers at every boundary outside the timing interval.
    const cameras = []
    const inspect = {draw(buffer,count,gun) {
        if (gun !== (cameras.length%2 === 1)) throw Error("Wrong camera order")
        const header = Array.from(buffer.subarray(0,32))
        if (!header.every(Number.isFinite)) throw Error("Invalid camera header")
        cameras.push(header)
    }}
    for (const {tick} of states) {
        seek(tick)
        arena.draw(inspect,canvas.width/canvas.height)
        if (cameras.length !== tick*2) throw Error("Missing camera pass")
    }
    const materials = typeof createRushRenderer === "function"
        ? checkFinish(arena, canvas, assets, gl) : null
    const queries = {available:timer.available, issued:timer.issued}
    return {device,states,cameras,frames,submit,wait,gpu,queries,captures,materials}
}

// Probe the production shaders with one channel at a time. Render the same
// triangles with a class mask so a changed gun or sky pixel also fails the test.
function checkFinish(arena, canvas, assets, gl) {
    const mask = `
        flat in int surface;
        in vec3 relative;
        uniform int uGun;
        out vec4 fragColor;
        void main() {
            fragColor = vec4(uGun==0 && surface==4 ? 1.0 : 0.0,
                             uGun==0 && surface==5 ? 1.0 : 0.0,
                             clamp(relative.y,0.0,1.0),1.0);
        }`
    const {width,height} = canvas
    function read(renderer) {
        try {
            const bytes = new Uint8Array(width*height*4)
            arena.draw(renderer,width/height)
            gl.readPixels(0,0,width,height,gl.RGBA,gl.UNSIGNED_BYTE,bytes)
            if (gl.isContextLost() || gl.getError() !== gl.NO_ERROR) throw Error("Readback failed")
            return bytes
        } finally {
            renderer.destroy()
        }
    }
    const shade = maps => read(createRushRenderer(canvas,assets,{steel:()=>maps}))
    const detail = Uint8Array.of(128,128,153,188)
    const albedo = Uint8Array.of(116,125,131,255)
    const report = {}
    for (const [tick,channel] of [[1,0],[108,1]]) {
        if (!arena.scrub(tick)) throw Error("Cannot seek material probe")
        const classes = read(createRenderer(canvas,assets.vert,mask))
        const flat = shade(null)
        if (shade({detail,albedo}).some((v,i)=>v!==flat[i])) throw Error("Wrong neutral fallback")
        const totals = report[tick] = {inside:0, outside:0}
        for (let i=0;i<classes.length;i+=4) {
            if (classes[i+channel]===255) totals.inside++
            if (!classes[i] && !classes[i+1]) totals.outside++
        }
        if (totals.inside < 1000 || totals.outside < 1000) throw Error("Incomplete coverage")
        // Count bright red samples in the warm reflection, after tone mapping.
        const highlights = totals.highlights = {flat:0}
        for (let i=0;i<flat.length;i+=4) {
            if (classes[i+channel]===255 && flat[i]>=220) highlights.flat++
        }
        const variants = {
            normalX:{detail:Uint8Array.of(157,128,153,188)},
            normalY:{detail:Uint8Array.of(128,157,153,188)},
            roughness:{detail:Uint8Array.of(128,128,66,188)},
            metallic:{detail:Uint8Array.of(128,128,153,0)},
            colour:{albedo:Uint8Array.of(164,125,131,255)},
            baked:arena.steel()
        }
        for (const [name,maps] of Object.entries(variants)) {
            const bytes = shade(maps)
            let changed = 0
            highlights[name] = 0
            for (let i=0;i<bytes.length;i+=4) {
                const delta = Math.max(Math.abs(bytes[i]-flat[i]), Math.abs(bytes[i+1]-flat[i+1]),
                                       Math.abs(bytes[i+2]-flat[i+2]))
                // Exclude partially covered samples from both assertions.
                if (delta && !classes[i] && !classes[i+1]) throw Error(name+" leaked at "+i/4)
                if (delta>=3 && classes[i+channel]===255) changed++
                if (classes[i+channel]===255 && bytes[i]>=220) highlights[name]++
            }
            if (changed < 0.05*totals.inside) throw Error(name+" missing at "+tick)
            totals[name] = changed
        }
        if (tick === 1 && highlights.roughness <= highlights.flat) {
            throw Error("The polished floor lost the sunset highlight")
        }
    }
    if (assets.frag.includes("#define RUSH_COATED")) {
        // The foreground weapon would otherwise mask the floor and keep
        // changing after the drone's death. Compare world passes alone.
        function world(source) {
            const view = createRushRenderer(canvas,source,arena)
            return read({...view, draw(buffer,count,gun) {
                if (!gun) view.draw(buffer,count,false)
            }})
        }
        const plain = {...assets,frag:assets.frag.replace("#define RUSH_COATED","")}
        for (const t of [43,44]) {
            if (!arena.scrub(t)) throw Error("Cannot seek lighting probe")
            const a = world(plain), b = world(assets)
            let red = 0, blue = 0
            for (let y=0; y<height; y++) for (let x=0; x<width; x++) {
                const i = 4*(y*width+x)
                if (t===44 && [0,1,2].some(c=>Math.abs(b[i+c]-a[i+c])>1))
                    throw Error("Drone lighting remained after a kill")
                // The front mask fills the central 10% of the image at 43.
                if (Math.abs(x-width/2)<width/20 && Math.abs(y-height/2)<height/20 && b[i]-a[i]>30) red++
                if (y<height/5 && b[i+2]-a[i+2]>10) blue++
            }
            if (t===43) {
                if (red<100 || blue<100) throw Error("Missing lens or jet illumination "+red+"/"+blue)
                report.coated = {red,blue}
            }
        }
    }
    return report
}
