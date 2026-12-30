const byId = id => document.getElementById(id)
const canvas = document.querySelector("canvas")
const notice = byId("notice"), retry = byId("retry")
const keep = byId("keep")
function report(message="",action=null,cancel=null) {
    notice.hidden = !message
    for (const panel of document.querySelectorAll("header,.transport,.tools,aside"))
        panel.inert = !!message
    notice.querySelector("span").textContent = message
    retry.hidden = !action
    retry.onclick = action
    keep.hidden = !cancel
    keep.onclick = cancel
}

async function start() {
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:false,preserveDrawingBuffer:true})
    if (!gl) throw Error("Signal needs WebGL 2. Check hardware acceleration in your browser.")
    const controls = document.querySelectorAll("[data-mode]")
    const games = document.querySelectorAll("[data-game]")
    const play = byId("play"), tape = byId("tape"), focus = byId("focus")
    const editor = byId("editor"), source = byId("source"), feedback = byId("feedback")
    const saved = new Map()
    let view, selected, last, mode, left, request, lost = false
    const active = () => mode !== 3
    function range(input) {
        const percent = 100*(input.value-input.min)/(input.max-input.min)
        input.style.setProperty("--done",percent+"%")
    }
    function pause() {
        cancelAnimationFrame(request)
        request = 0
        play.setAttribute("aria-label","Play")
    }
    function draw() {
        view.draw(focus.valueAsNumber,active()?mode:0,left)
        byId("tick").textContent = tape.value
        byId("metres").textContent = focus.valueAsNumber.toFixed(1)+" m"
        byId("prev").disabled = tape.valueAsNumber === 0
        byId("next").disabled = tape.valueAsNumber === last
        focus.disabled = !active() || mode === 1
        byId("side").disabled = !active()
        for (const button of controls) button.setAttribute("aria-pressed",+button.dataset.mode === mode)
        range(tape)
        range(focus)
        const offscreen = active()
            ? " · Target "+Math.max(1,canvas.width>>1)+" × "+Math.max(1,canvas.height>>1)+" · RGBA8 + D24"
            : " · Single pass"
        byId("resources").textContent = canvas.width+" × "+canvas.height+offscreen
    }
    function seek(tick) {
        view.seek(tick)
        tape.value = tick
        draw()
    }
    function guarded(fn) {
        return (...args) => {
            if (lost || !notice.hidden) return
            try { fn(...args) }
            catch (error) {
                pause()
                if (!gl.isContextLost()) report(error.message,recover)
            }
        }
    }
    function toggle() {
        if (request) return pause()
        if (tape.valueAsNumber >= last) seek(0)
        const base = tape.valueAsNumber, start = performance.now()
        const frame = guarded(() => {
            const tick = Math.min(last,base+Math.floor((performance.now()-start)*60/1000))
            if (tick !== tape.valueAsNumber) seek(tick)
            if (tick === last) pause()
            else request = requestAnimationFrame(frame)
        })
        play.setAttribute("aria-label","Pause")
        request = requestAnimationFrame(frame)
    }

    function choose(button) {
        pause()
        const game = Number(button.dataset.game)
        const fresh = device.open(game,canvas.width,canvas.height)
        let warning = ""
        try {
            const [first,tenths,side] = fresh.preset()
            fresh.seek(first)
            try { fresh.install(true,saved.get(button)) }
            catch (error) {
                if (gl.isContextLost()) throw error
                fresh.install(false)
                warning = error.message
            }
            const end = fresh.read()[1]
            view?.close()
            view = fresh
            selected = button
            last = end
            tape.max = last
            tape.value = first
            byId("last").textContent = last
            focus.value = tenths/10
            left = !!side
            mode = warning ? 3 : 0
        } catch (error) {
            fresh.close()
            throw error
        }
        for (const tab of games) tab.setAttribute("aria-pressed",tab===button)
        byId("title").textContent = view.label(false)
        byId("description").textContent = button.textContent+" · "+view.label(true)
        source.value = saved.get(button) || view.source()
        feedback.textContent = warning
        feedback.classList.toggle("error",!!warning)
        if (warning) showEditor(true)
        draw()
    }
    function showEditor(on) {
        pause()
        editor.hidden = !on
        byId("edit").setAttribute("aria-expanded",on)
        if (on) source.focus()
        else byId("edit").focus()
    }
    function apply(reset) {
        pause()
        const code = reset ? view.source() : source.value
        try {
            if (!code.trim()) throw Error("Write a shade function or choose Reset.")
            view.install(true,code)
        } catch (error) {
            feedback.className = "error"
            feedback.textContent = "Kept the previous view. "+error.message
            return
        }
        saved.set(selected,code)
        mode = 0
        draw()
        source.value = code
        feedback.className = ""
        feedback.textContent = reset ? "Original shader restored." : "Shader applied."
    }
    function move() { if (active()) { left = !left; draw() } }
    function step(delta) {
        pause()
        seek(Math.max(0,Math.min(last,tape.valueAsNumber+delta)))
    }
    function resize() {
        const w = Math.max(2,Math.min(1920,Math.round(canvas.clientWidth*devicePixelRatio)))
        const h = Math.round(w*9/16)
        if (!lost && canvas.width === w && canvas.height === h) return false
        // Keep the old canvas intact until all replacements are complete.
        view?.resize(w,h,lost)
        lost = false
        canvas.width = w
        canvas.height = h
        return true
    }
    function recover() {
        try {
            resize()
            draw()
            report()
        } catch (error) { report(error.message,recover) }
    }
    // Loss can interrupt Wasm compilation, installation or the first
    // draw. A failed first view has no live descriptor to restore.
    let resume
    canvas.addEventListener("webglcontextlost",event => {
        event.preventDefault()
        pause()
        lost = true
        view?.lost()
        report("Graphics context lost. Playback paused.")
    })
    canvas.addEventListener("webglcontextrestored",() => {
        if (view) return recover()
        lost = false
        report()
        resume?.()
        resume = undefined
    })
    const device = await player(gl,encoded)
    while (!view) {
        if (lost || gl.isContextLost()) await new Promise(resolve => { resume = resolve })
        try {
            resize()
            choose(games[0])
        } catch (error) {
            view?.close()
            view = null
            if (!gl.isContextLost()) {
                device.close()
                throw error
            }
        }
    }
    const observer = new ResizeObserver(guarded(() => { if (resize()) draw() }))
    observer.observe(canvas)
    for (const button of games) button.onclick = guarded(() => {
        if (selected!==button) choose(button)
    })
    for (const button of controls) button.onclick = guarded(() => {
        const next = +button.dataset.mode
        if ((next!==3) !== active()) {
            try {
                // A blocked resize observer may have missed a smaller
                // drawable while the previous allocation error was shown.
                if (!active() && resize()) draw()
                view.install(next!==3,saved.get(selected))
            } catch (error) {
                pause()
                if (!gl.isContextLost()) report(error.message,() => {
                    report()
                    button.click()
                }, recover)
                return
            }
            if (next!==3 && source.value===(saved.get(selected) || view.source())) {
                feedback.className = ""
                feedback.textContent = ""
            }
        }
        mode = next
        // The observer also pauses on a failed switch to single pass.
        if (!active()) resize()
        draw()
    })
    tape.oninput = guarded(() => { pause(); seek(tape.valueAsNumber) })
    focus.oninput = guarded(draw)
    play.onclick = guarded(toggle)
    byId("side").onclick = guarded(move)
    byId("prev").onclick = guarded(() => step(-1))
    byId("next").onclick = guarded(() => step(1))
    byId("edit").onclick = guarded(() => showEditor(editor.hidden))
    byId("apply").onclick = guarded(() => apply(false))
    byId("reset").onclick = guarded(() => apply(true))
    window.addEventListener("keydown",guarded(event => {
        if (event.key === "Escape" && !editor.hidden) return showEditor(false)
        if (event.target === source) {
            if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
                event.preventDefault()
                apply(false)
            }
            return
        }
        if (event.altKey || event.ctrlKey || event.metaKey || event.target.tagName==="INPUT") return
        if (event.code === "Space" && event.target.tagName!=="BUTTON") {
            if (!event.repeat) toggle()
        } else if (event.key === "ArrowLeft") step(-1)
        else if (event.key === "ArrowRight") step(1)
        else if (event.code === "KeyM" && !event.repeat) move()
        else return
        event.preventDefault()
    }))
    window.addEventListener("blur",pause)
    document.addEventListener("visibilitychange",() => { if (document.hidden) pause() })
    window.addEventListener("pagehide",event => {
        pause()
        if (!event.persisted) {
            observer.disconnect()
            view.close()
            device.close()
        }
    })
    document.body.dataset.ready = "true"
}
start().catch(error => report(error.message))
