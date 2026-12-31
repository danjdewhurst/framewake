// A mount owns a child, never its host or the rest of the document.
const mounts = new WeakMap()
const playIcon = "M6 4 L21 12 6 20 Z"
const pauseIcon = "M5 4 H10 V20 H5 Z M14 4 H19 V20 H14 Z"

function button(label,path,cls = "") {
    return '<button type="button" aria-label="'+label+'" class="'+cls+'">' +
        '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+path+'"/></svg></button>'
}

export async function mount(host, {source = "mote", tick = 0, trial = false, signal} = {}) {
    if (!(host instanceof HTMLElement) || host.ownerDocument !== document || mounts.has(host))
        throw new TypeError("Choose an unmounted HTML element in this document.")
    if (typeof trial !== "boolean") throw new TypeError("Choose a boolean trial flag.")
    signal?.throwIfAborted()
    const box = document.createElement("framewake-player")
    const root = box.attachShadow({mode:"open"})
    root.innerHTML = '<style>'+resources.css+'</style>' +
        '<div class="screen"><canvas tabindex="0"></canvas><p role="status" hidden></p></div>' +
        '<nav aria-label="Playback">' + button("Play",playIcon,"play") +
        button("Previous tick","M5 5 H8 V19 H5 Z M19 5 L9 12 19 19 Z","prev") +
        button("Next tick","M16 5 H19 V19 H16 Z M5 5 L15 12 5 19 Z","next") +
        '<input type="range" min="0" step="1" aria-label="Replay tick">' +
        '<output aria-live="off"><b></b><span></span></output></nav>'
    const find = selector => root.querySelector(selector)
    const canvas = find("canvas"), range = find("input"), notice = find("p")
    const toggle = find(".play"), previous = find(".prev"), next = find(".next")
    const listeners = new AbortController()
    const bind = (node, name, fn) => node.addEventListener(name,fn,{signal:listeners.signal})
    let model, observer, animation = 0, playing = false, disposed = false, lost = false
    let status, last, fraction = 0, yaw = .96, drag
    const alive = () => {
        if (disposed) throw new Error("This viewer was disposed.")
    }
    function state() {
        alive()
        return {game:model.title, tick, end:model.end, trial, status, playing, lost, error:notice.textContent}
    }
    function paint() {
        if (!lost && notice.hidden) model.draw(yaw)
    }
    function render() {
        const blocked = lost || !notice.hidden
        previous.disabled = blocked || tick === 0
        next.disabled = blocked || tick === model.end
        toggle.disabled = range.disabled = blocked || !model.end
        toggle.setAttribute("aria-label", playing ? "Pause" : tick === model.end ? "Replay" : "Play")
        toggle.querySelector("path").setAttribute("d", playing ? pauseIcon : playIcon)
        range.value = tick
        find("b").textContent = tick
        range.setAttribute("aria-valuetext","Tick "+tick+" of "+model.end)
        canvas.setAttribute("aria-label",model.title+" at tick "+tick+", "+status)
        host.dispatchEvent(new CustomEvent("framewakechange",{detail:state()}))
    }
    function stop() {
        playing = false
        cancelAnimationFrame(animation)
        animation = 0
    }
    function fail(error) {
        if (disposed) return
        stop()
        notice.textContent = error.message || "Playback failed."
        notice.hidden = false
        render()
    }
    function select(at) {
        status = model.seek(at)
        tick = at
        paint()
    }
    function checkTick(at) {
        if (!Number.isSafeInteger(at) || at < 0 || at > model.end)
            throw new RangeError("Choose a tick from 0 to "+model.end+".")
    }
    function seek(at) {
        alive()
        checkTick(at)
        stop()
        fraction = 0
        select(at)
        render()
    }
    // Retain fractional ticks across pauses. A queued frame timestamp may
    // precede play(). Bound catch-up by the remaining recording length.
    function advance(now) {
        // WebGL can report loss before the contextlost event reaches us.
        // Keep the last presented boundary even if a frame is already due.
        if (model.contextLost?.()) {
            stop()
            return true
        }
        const timestamp = Math.max(last,Math.round(now*1e6))
        const remaining = model.end - tick
        const elapsed = Math.min(timestamp-last,Math.ceil(remaining*1e9/60))
        last = timestamp
        const due = elapsed*60 + fraction
        fraction = due % 1e9
        const count = Math.min(remaining,Math.floor(due/1e9))
        if (!count) return false
        select(tick+count)
        if (tick === model.end) {
            fraction = 0
            stop()
        }
        return true
    }
    function frame(now) {
        if (!playing) return
        try {
            const changed = advance(now)
            if (playing) animation = requestAnimationFrame(frame)
            if (changed) render()
        } catch (error) { fail(error) }
    }
    function play() {
        alive()
        if (playing || lost || !notice.hidden || !model.end || document.hidden || model.contextLost?.()) return
        if (tick === model.end) select(0)
        last = Math.round(performance.now()*1e6)
        playing = true
        animation = requestAnimationFrame(frame)
        render()
    }
    function pause() {
        alive()
        if (!playing) return
        stop()
        advance(performance.now())
        render()
    }
    function resize() {
        alive()
        paint()
        return {width:canvas.width,height:canvas.height}
    }
    function focus() {
        alive()
        canvas.focus({preventScroll:true})
    }
    function dispose() {
        if (disposed) return
        disposed = true
        stop()
        listeners.abort()
        observer?.disconnect()
        observations.delete(viewer)
        if (mounts.get(host) === box) mounts.delete(host)
        box.remove()
        model?.close()
        model = undefined
        canvas.width = canvas.height = 1
    }
    const viewer = Object.freeze({play, pause, seek, resize, focus, dispose,
        get state() { return state() }, compare(other) { alive(); return compareAt(viewer,other) }})
    function installControls() {
        const click = () => playing ? pause() : play()
        const step = by => seek(Math.max(0,Math.min(tick+by,model.end)))
        bind(toggle,"click",click)
        bind(previous,"click",() => step(-1))
        bind(next,"click",() => step(1))
        bind(range,"input",() => seek(range.valueAsNumber))
        // Outside the shadow root these keys appear to come from the
        // player. Preserve the native control action without triggering
        // shortcuts on the embedding page. Tab still leaves the player.
        function controlKey(e) {
            if (e.metaKey || e.ctrlKey || e.altKey) return
            if (e.target === range
                ? ["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","PageUp","PageDown","Home","End"].includes(e.key)
                : e.key === " " || e.key === "Enter") e.stopPropagation()
        }
        bind(find("nav"),"keydown",controlKey)
        bind(find("nav"),"keyup",controlKey)
        bind(canvas,"keydown",e => {
            if (e.metaKey || e.ctrlKey || e.altKey || lost || !notice.hidden) return
            switch (e.key) {
            case " ": case "Enter": if (!e.repeat) click(); break
            case "Home": seek(0); break
            case "End": seek(model.end); break
            case "ArrowRight": step(1); break
            case "ArrowLeft": step(-1); break
            case "a": case "d":
                if (model.plane) return
                yaw += e.key === "a" ? -.1 : .1
                paint()
                break
            default: return
            }
            e.preventDefault()
            e.stopPropagation()
        })
        bind(canvas,"pointerdown",e => {
            if (!e.isPrimary || e.button || lost) return
            focus()
            if (!model.plane) {
                canvas.setPointerCapture(e.pointerId)
                drag = {id:e.pointerId,x:e.clientX,yaw}
            }
        })
        bind(canvas,"pointermove",e => {
            if (drag?.id !== e.pointerId || lost) return
            yaw = drag.yaw + (e.clientX-drag.x)*.01
            paint()
        })
        bind(canvas,"lostpointercapture",() => { drag = null })
        bind(document,"visibilitychange",() => { if (document.hidden) pause() })
        bind(window,"pagehide",e => { if (e.persisted) pause(); else dispose() })
        if (!model.plane) {
            bind(canvas,"webglcontextlost",e => {
                e.preventDefault()
                lost = true
                drag = null
                fail(new Error("Graphics paused. Waiting for WebGL to return."))
            })
            bind(canvas,"webglcontextrestored",() => {
                try {
                    model.restore()
                    notice.hidden = true
                    notice.textContent = ""
                    lost = false
                    paint()
                    render()
                } catch (error) { fail(error) }
            })
        }
        observer = new ResizeObserver(() => {
            if (disposed || lost || model.plane) return
            try { resize() } catch (error) { fail(error) }
        })
        observer.observe(canvas)
    }
    try {
        mounts.set(host,box)
        if (signal) bind(signal,"abort",dispose)
        const scene = source === "gantry" || source === "blood-rush"
        const session = await (scene ? sceneViewer : projectViewer)(canvas,source,trial)
        if (disposed) {
            session.close()
            throw new DOMException("Mount cancelled.","AbortError")
        }
        model = session
        checkTick(tick)
        box.setAttribute("role","group")
        box.setAttribute("aria-label",model.title+" replay")
        canvas.setAttribute("aria-description","Space plays or pauses. Arrow keys step." +
            (scene ? " Drag or press A and D to orbit." : ""))
        range.max = model.end
        find("output span").textContent = " / "+model.end
        host.append(box)
        select(tick)
        installControls()
        observations.set(viewer,() => ({...model.observe(),tick,scope:model.scope}))
        render()
        if (disposed) throw new DOMException("Mount cancelled.","AbortError")
        return viewer
    } catch (error) { dispose(); throw error }
}
