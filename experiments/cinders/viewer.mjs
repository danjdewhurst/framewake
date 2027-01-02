const el = id => document.getElementById(id), all = name => document.querySelectorAll("["+name+"]")
const canvas = document.querySelector("canvas"), notice = el("notice")
const FIELDS = ["seed","births","life","capacity","space","overflow"]
const PARTS = [
    ["Births in a tick","Smoke that never stops. Gantry has it on the hot vent of its third deck, and Skyhook at the edge of the lift."],
    ["Births for each landing","Sparks for each landing in the recording. Go back before one and they are gone."],
    ["Births in a tick","A trail from the feet. It is born along the way, so fast moves leave no gaps."]
]
function tell(text="",again=null) {
    notice.hidden = !text
    notice.querySelector("span").textContent = text
    el("retry").hidden = !again
    el("retry").onclick = again
}

async function start() {
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:false,preserveDrawingBuffer:true})
    if (!gl) throw Error("Cinders needs WebGL 2. Turn on hardware acceleration in this browser.")
    const wasm = await player(gl,encoded)
    let view, game = 0, take = 0, tick = 0, end = 0, what = 0, part = 0, yaw = 0, loop = 0, lost = false, drag

    function stop() {
        cancelAnimationFrame(loop)
        loop = 0
        el("play").setAttribute("aria-label","Play")
    }
    function press(name,value) { for (const b of all("data-"+name)) b.setAttribute("aria-pressed",String(Number(b.dataset[name]) === value)) }
    function draw() {
        view.draw(yaw,what)
        const s = view.read(), values = view.values(0)
        const room = values[3]+values[9]+values[15]
        take = s[0]; tick = s[1]; end = s[2]
        el("tape").max = end
        el("tape").value = tick
        el("tick").textContent = tick
        el("end").textContent = end
        el("live").textContent = s[4].toLocaleString("en")+" / "+room.toLocaleString("en")
        el("crowded").textContent = s[5].toLocaleString("en")
        el("crowded").classList.toggle("full",s[5]>0)
        el("landings").textContent = s[3]
        el("prev").disabled = tick === 0
        el("next").disabled = tick === end
        press("game",game); press("take",take); press("what",what); press("part",part)
        canvas.dataset.tick = tick
    }
    function form() {
        const values = view.values(0).subarray(6*part,6*part+6)
        FIELDS.forEach((name,i) => { el(name).value = values[i] })
        el("each").textContent = PARTS[part][0]
        el("about").textContent = PARTS[part][1]
    }
    function say(text="",wrong=false) { el("said").textContent = text; el("said").classList.toggle("wrong",wrong) }
    function guard(work) {
        return event => {
            if (lost) return
            try { work(event) }
            catch (error) { stop(); if (!gl.isContextLost()) tell(error.message,recover) }
        }
    }
    function seek(to) { view.seek(take,Math.max(0,Math.min(end,to))); draw() }
    function open(next) {
        stop()
        const fresh = wasm.open(next,canvas.width,canvas.height)
        try {
            if (view && !fresh.tune(view.values(0))) throw Error("This game cannot use these values.")
            fresh.install(el("pictures").checked)
            fresh.seek(0,fresh.first)
        } catch (error) { fresh.close(); throw error }
        view?.close()
        view = fresh
        game = next
        form()
        draw()
    }
    function other(to) { stop(); const at = tick; view.seek(to,0); view.seek(to,Math.min(at,view.read()[2])); draw() }
    function play() {
        if (loop) return stop()
        if (tick === end) seek(0)
        const from = tick, began = performance.now()
        el("play").setAttribute("aria-label","Pause")
        const next = guard(() => {
            const to = Math.min(end,from+Math.floor((performance.now()-began)*60/1000))
            if (to !== tick) seek(to)
            if (to === end) stop()
            else loop = requestAnimationFrame(next)
        })
        loop = requestAnimationFrame(next)
    }
    // A wrong value stays in its field with a reason, and the effect goes on
    // with the values that worked.
    function change() {
        const bad = FIELDS.find(name => !el(name).checkValidity())
        if (bad) return say(el(bad).validationMessage,true)
        const list = view.values(0)
        FIELDS.forEach((name,i) => { list[6*part+i] = Number(el(name).value) })
        const births = list[6*part+1], room = list[6*part+3], total = list[3]+list[9]+list[15]
        if (total > 16384) return say("The three capacities make "+total.toLocaleString("en")+". A pool has 16,384.",true)
        if (births > room) return say("A capacity of "+room+" has no room for one birth of "+births+".",true)
        if (!view.tune(list)) return say("The effect cannot use these values.",true)
        say()
        draw()
    }
    function load(which) { view.tune(view.values(which)); form(); say(); draw() }
    function size() {
        const w = Math.max(160,Math.min(1600,Math.round(canvas.clientWidth*devicePixelRatio))), h = Math.round(w*9/16)
        if (!lost && canvas.width === w && canvas.height === h) return false
        view?.resize(w,h,lost)
        lost = false
        canvas.width = w
        canvas.height = h
        return true
    }
    function recover() {
        try { size(); view ? draw() : open(0); tell() }
        catch (error) { tell(error.message,recover) }
    }
    canvas.addEventListener("webglcontextlost",event => { event.preventDefault(); stop(); lost = true; view?.lost(); tell("The browser lost the graphics device. It plays on when the device is back.") })
    canvas.addEventListener("webglcontextrestored",recover)

    size()
    open(0)
    const info = gl.getExtension("WEBGL_debug_renderer_info")
    el("device").textContent = String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER))
    new ResizeObserver(guard(() => { if (size()) draw() })).observe(canvas)
    for (const b of all("data-game")) b.onclick = guard(() => open(Number(b.dataset.game)))
    for (const b of all("data-take")) b.onclick = guard(() => other(Number(b.dataset.take)))
    for (const b of all("data-what")) b.onclick = guard(() => { what = Number(b.dataset.what); draw() })
    for (const b of all("data-part")) b.onclick = guard(() => { part = Number(b.dataset.part); form(); say(); draw() })
    for (const name of FIELDS) el(name).onchange = guard(change)
    document.querySelector("form").onsubmit = event => { event.preventDefault(); guard(change)() }
    el("own").onclick = guard(() => load(1))
    el("limit").onclick = guard(() => load(2))
    el("pictures").onchange = guard(() => {
        view.install(el("pictures").checked)
        draw()
        const missing = view.read()[7]
        say(missing ? missing+" pictures are missing. Soft discs take their place." : "",missing>0)
    })
    el("play").onclick = guard(play)
    el("prev").onclick = guard(() => { stop(); seek(tick-1) })
    el("next").onclick = guard(() => { stop(); seek(tick+1) })
    el("tape").oninput = guard(() => { stop(); seek(el("tape").valueAsNumber) })
    canvas.onpointerdown = event => { if (!event.button) { drag = {x:event.clientX,yaw}; canvas.setPointerCapture(event.pointerId) } }
    canvas.onpointermove = guard(event => { if (drag) { yaw = Math.max(-1.2,Math.min(1.2,drag.yaw+(event.clientX-drag.x)*.006)); draw() } })
    canvas.onpointerup = canvas.onpointercancel = canvas.onlostpointercapture = () => { drag = null }
    addEventListener("keydown",guard(event => {
        if (event.ctrlKey || event.metaKey || event.altKey || event.target.closest?.("input,select")) return
        if (event.code === "Space" && !event.target.closest?.("button")) { if (!event.repeat) play() }
        else if (event.code === "ArrowLeft") { stop(); seek(tick-1) }
        else if (event.code === "ArrowRight") { stop(); seek(tick+1) }
        else if (event.code === "KeyT") { if (!event.repeat) other(1-take) }
        else return
        event.preventDefault()
    }))
    addEventListener("blur",stop)
    document.addEventListener("visibilitychange",() => { if (document.hidden) stop() })
    addEventListener("pagehide",event => { if (!event.persisted) { stop(); view.close() } })
    document.body.dataset.ready = "true"
}
start().catch(error => tell(error.message))
