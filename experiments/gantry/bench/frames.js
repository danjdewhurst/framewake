// Use the shipped app and real keyboard handler under a controlled 60 Hz
// clock. Keep the wall clock for measurements. No code enters the download.
(() => {
    const wall = performance.now.bind(performance)
    const present = requestAnimationFrame.bind(window)
    let now = 0, callback = null, prep, tick, draws, vertices
    performance.now = () => now
    window.requestAnimationFrame = fn => {
        if (callback) throw Error("Unexpected second frame loop")
        callback = fn
        return 1
    }
    // Time individual Wasm calls, without rebuilding the shipped modules.
    const instantiate = WebAssembly.instantiate.bind(WebAssembly)
    WebAssembly.instantiate = async (...args) => {
        const result = await instantiate(...args)
        const exports = {...result.instance.exports}
        for (const name of ["yard_command", "yard_view", "art_frame"]) {
            const original = exports[name]
            if (!original) continue
            exports[name] = (...params) => {
                const start = wall()
                const value = original(...params)
                if (name === "art_frame") {
                    draws++
                    prep += wall()-start
                    vertices = value
                } else tick += wall()-start
                return value
            }
        }
        return {instance:{exports}}
    }
    function key(code, down=true) {
        document.dispatchEvent(new KeyboardEvent(down ? "keydown" : "keyup",{code}))
    }
    window.measureGantry = async controls => {
        const canvas = document.getElementById("sky")
        const gl = canvas.getContext("webgl2")
        const ext = gl.getExtension("WEBGL_debug_renderer_info")
        const renderer = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)
        const timer = !!gl.getExtension("EXT_disjoint_timer_query_webgl2")
        const pixel = new Uint8Array(4), rows = []
        const label = document.getElementById("tick")
        const held = ["KeyW","KeyS","KeyA","KeyD",null,"ShiftLeft"]
        key("BracketRight")
        key("KeyK")
        key("KeyR")
        let previous = 0, sceneVertices = 0
        for (let i=0;i<controls.length;i++) {
            const mask = controls[i]
            now = (i+.25)*1000/60
            held.forEach((code,k) => {
                if (code && ((previous^mask) & (1<<k))) key(code,!!(mask & (1<<k)))
            })
            if (mask & 16) { key("Space"); key("Space",false) }
            previous = mask
            now = (i+1+.125)*1000/60
            // Allow a browser presentation between samples. Exclude the
            // compositor wait, but include a synchronous renderer fence.
            await new Promise(resolve => present(resolve))
            const run = callback
            callback = null
            prep = tick = draws = 0
            const start = wall()
            run(now)
            const submitted = wall()
            gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
            const end = wall()
            if (draws!==1 || gl.getError() || !pixel[3] || Number(label.textContent)!==i+1) {
                throw Error("Unexpected frame at "+(i+1))
            }
            if (i>=60) {
                sceneVertices += vertices
                rows.push([i+1, tick, prep, submitted-start, end-start])
            }
        }
        if (document.getElementById("headline").textContent!=="Delivery complete" ||
            document.getElementById("total").textContent!=="5 / 5") throw Error("Did not finish")
        return {renderer, timer, rows, sceneVertices, width:canvas.width, height:canvas.height}
    }
})()
