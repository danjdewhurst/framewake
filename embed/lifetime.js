// Run inside the host page. Count what the module leaves installed on
// each teardown, including work scheduled before cancellation.
async () => {
    const {mount} = await import("./framewake.mjs")
    const a = document.getElementById("first"), b = document.getElementById("second")
    const initial = a.innerHTML
    const check = (ok,reason) => { if (!ok) throw Error(reason) }
    async function refuses(run) {
        try { await run() } catch { return }
        throw Error("Accepted an invalid request")
    }
    const events = new Set(), observers = new Set(), frames = new Map()
    const {addEventListener:add,removeEventListener:remove} = EventTarget.prototype
    EventTarget.prototype.addEventListener = function(name, fn, options) {
        if (this === window || this === document || this instanceof HTMLCanvasElement ||
            this.getRootNode?.() instanceof ShadowRoot) {
            const row = {node:this,name,fn}
            events.add(row)
            if (options?.signal) add.call(options.signal,"abort",() => events.delete(row),{once:true})
        }
        add.call(this,name,fn,options)
    }
    EventTarget.prototype.removeEventListener = function(name,fn,options) {
        for (const row of events)
            if (row.node === this && row.name === name && row.fn === fn) events.delete(row)
        remove.call(this,name,fn,options)
    }
    window.ResizeObserver = class extends ResizeObserver {
        observe(node) { super.observe(node); observers.add(this) }
        disconnect() { super.disconnect(); observers.delete(this) }
    }
    let audio = 0, now = 500, next = 1
    window.AudioContext = window.Audio = class { constructor() { audio++ } }
    performance.now = () => now
    window.requestAnimationFrame = fn => { frames.set(next,fn); return next++ }
    window.cancelAnimationFrame = id => frames.delete(id)
    function frame(time) {
        now = time
        for (const [id,fn] of [...frames]) if (frames.delete(id)) fn(time)
    }
    function empty() {
        check(!events.size && !frames.size && !audio && !observers.size,"Callbacks or audio left")
        check(a.innerHTML === initial && !b.childElementCount,"Host content changed")
    }
    // Suspend the first activation until a replacement owns its host.
    // Even an immediate Wasm cache hit must exercise this race.
    const pending = new AbortController()
    const instantiate = WebAssembly.instantiate
    const gate = Promise.withResolvers()
    WebAssembly.instantiate = async (...args) => {
        WebAssembly.instantiate = instantiate
        await gate.promise
        return instantiate(...args)
    }
    const failed = mount(a,{source:"gantry",signal:pending.signal})
    const cancelled = refuses(() => failed)
    check(WebAssembly.instantiate === instantiate,"Did not reach the pending load")
    await refuses(() => mount(a))
    pending.abort()
    const active = await mount(a)
    gate.resolve()
    await cancelled
    check(active.state.game === "Mote","Late completion overwrote replacement")
    await refuses(() => mount(a))
    active.dispose()
    empty()
    for (const options of [{tick:125},{tick:-1},{tick:.5},{trial:true},{source:"wrong"},
                           {source:new Uint8Array(12)},{source:new Uint8Array(4194305)}]) {
        await refuses(() => mount(a,options))
        empty()
    }
    const source = "gantry"
    const first = await mount(a,{source,tick:455})
    const second = await mount(b,{source,tick:455})
    check(first.compare(second).equal,"Different initial states")
    first.focus()
    const canvas = a.querySelector("framewake-player").shadowRoot.querySelector("canvas")
    check(canvas.matches(":focus"),"Focus missed the canvas")
    check(first.resize().width === 480,"Resize did not fit the host")
    a.style.width = "4000px"
    const fit = first.resize()
    check(fit.width === 1920 && fit.height === 1080,"Exceeded the GPU budget")
    a.style.width = "480px"
    first.resize()
    first.play()
    first.play()
    check(frames.size === 1,"Multiple scheduled callbacks")
    frame(490)
    check(first.state.tick === 455,"Frame from before play moved the cursor")
    now = 510
    first.pause()
    now = 560
    first.play()
    frame(570)
    check(first.state.tick === 456,"Lost fractional time")
    await refuses(() => first.seek(1287))
    check(first.state.playing,"Invalid seek paused the viewer")
    frame(1560)
    check(first.state.tick === 515,"Dropped elapsed time")
    check(second.state.tick === 455 && first.compare(second).equal === null,"Cross-player mutation")
    first.seek(455)
    check(!frames.size && first.compare(second).equal,"Seek or compare failed")
    const loss = canvas.getContext("webgl2").getExtension("WEBGL_lose_context")
    const once = name => new Promise((resolve,reject) => {
        const timeout = setTimeout(() => reject(Error("Missing "+name)),5000)
        add.call(canvas,name,() => {
            clearTimeout(timeout)
            // Allow the cancelable loss event to finish dispatching before
            // asking the device to restore the context.
            setTimeout(resolve,0)
        },{once:true})
    })
    const paused = once("webglcontextlost")
    first.play()
    second.play()
    loss.loseContext()
    frame(now+100)
    check(first.state.tick === 455 && second.state.tick === 461,"Advanced after context loss or paused peer")
    second.pause()
    await paused
    check(first.state.lost && !first.state.playing,"Context loss was not reported")
    const back = once("webglcontextrestored")
    loss.restoreContext()
    await back
    check(!first.state.lost && first.state.tick === 455 && !first.state.playing,"Failed to recover at original tick")
    second.seek(455)
    first.play()
    const gpu = canvas.framewakeMemory
    first.dispose()
    first.dispose()
    check(!frames.size && gpu().disposed && second.state.tick === 455,"First disposal affected its peer")
    await refuses(() => second.compare(first))
    await refuses(() => first.play())
    second.seek(second.state.end)
    second.play()
    check(second.state.tick === 0,"Replay at end")
    frame(now+30000)
    check(!frames.size && !second.state.playing && second.state.tick === 1286,"End did not stop")
    second.dispose()
    empty()

    for (let i = 0; i < 16; i++) {
        const abort = new AbortController()
        const p = await mount(a,{source:["mote","blood-rush","crossing","gantry"][i%4],signal:abort.signal})
        p.play()
        if (i % 3) abort.abort()
        else p.dispose()
        empty()
    }
    return "Cancelled mount, rejected inputs, clock, replay, focus, limits and 16 teardown cycles passed."
}
