// Shared by the small exported player and the editor. Only animation timing,
// input edges, device audio and the canvas live on this side of the ABI.
function unpack64(text) {
    return Uint8Array.from(atob(text), ch => ch.charCodeAt(0))
}
function download(data, type, name) {
    const link = document.createElement("a")
    const url = URL.createObjectURL(new Blob([data], {type}))
    link.href = url
    link.download = name
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 30000)
}
function createPlayback(engine, canvas, changed, failed) {
    const context = canvas.getContext("2d", {alpha: false})
    const image = context.createImageData(WIDTH, HEIGHT)
    const held = new Map(), voices = new Set()
    let run, boundary = 0, live = false, armed = false, playing = false, pressed = 0
    let audio, clips, audible = false, last = 0, request = 0, rate = 1
    function quiet() {
        for (const voice of voices) voice.stop()
        voices.clear()
    }
    async function toggleSound() {
        if (audible) {
            audible = false
            quiet()
            return false
        }
        if (!audio) {
            audio = new AudioContext()
            clips = [0, 1, 2, 3].map(i => {
                const samples = engine.sound(i)
                const clip = audio.createBuffer(1, samples.length, 48000)
                clip.copyToChannel(samples, 0)
                return clip
            })
        }
        await audio.resume()
        audible = audio.state === "running"
        return audible
    }
    function sound(index) {
        if (!audible || index < 0 || audio.state !== "running") return
        const source = audio.createBufferSource()
        source.buffer = clips[index]
        source.connect(audio.destination)
        source.onended = () => voices.delete(source)
        voices.add(source)
        source.start()
    }
    function controls(id, mask, pulse = false) {
        if (!mask) return held.delete(id)
        if (armed) resume()
        if (!playing || !live || held.has(id)) return
        if ((mask & 4) && ![...held.values()].some(value => value & 4)) pressed |= 4
        if (pulse) pressed |= mask & 3
        else held.set(id, mask)
    }
    function consume() {
        let input = pressed
        pressed = 0
        for (const mask of held.values()) input |= mask & 3
        return input
    }
    function draw(camera) {
        engine.paint(run, boundary, image.data, camera)
        context.putImageData(image, 0, 0)
    }
    function stop() {
        cancelAnimationFrame(request)
        armed = false
        playing = false
        held.clear()
        pressed = 0
    }
    function pause() {
        if (!playing) return
        stop()
        quiet()
        changed("pause")
    }
    function ended() {
        return run.at(boundary)[6] !== 0 || boundary >= (live ? LIMIT : run.end)
    }
    function animate(timestamp) {
        if (!playing) return
        try {
            // Round timestamps before subtracting so partitions telescope.
            const now = Math.max(last, Math.round(timestamp * 1e6))
            const elapsed = Math.round(now * rate) - Math.round(last * rate)
            last = now
            const due = engine.ticks(elapsed)
            for (let i = 0; i < due && !ended(); ++i) {
                if (live && !run.append(consume())) throw new Error("Cannot advance this recording.")
                sound(run.at(++boundary)[12])
            }
            if (ended()) {
                stop()
                changed("end")
            } else {
                if (due) changed("frame")
                request = requestAnimationFrame(animate)
            }
        } catch (error) {
            stop()
            failed(error)
        }
    }
    function resume() {
        if (playing || ended()) return false
        armed = false
        last = Math.round(performance.now() * 1e6)
        playing = true
        changed("start")
        request = requestAnimationFrame(animate)
        return true
    }
    function load(next, i = 0, mode = "replay") {
        next.at(i)
        if (mode !== "replay" && i !== next.end) throw new Error("Live input needs a branch at the selected tick.")
        stop()
        quiet()
        engine.resetClock()
        run = next
        boundary = i
        live = mode !== "replay"
        // A take at a late jump can have only one tick of grace left.
        // Start its clock on the first input or an explicit play command.
        armed = mode === "armed"
        changed("load")
    }
    function seek(i) {
        if (live) throw new Error("Stop recording before seeking.")
        run.at(i)
        stop()
        quiet()
        engine.resetClock()
        boundary = i
        changed("seek")
    }
    window.addEventListener("blur", pause)
    document.addEventListener("visibilitychange", () => { if (document.hidden) pause() })
    return {
        get run() { return run }, get tick() { return boundary },
        get live() { return live }, get playing() { return playing }, get armed() { return armed },
        setRate(value) { rate = value },
        draw, load, pause, resume, seek, controls, ended, toggleSound
    }
}

function bindGameKeys(playback, touch, shortcut) {
    const buttons = {ArrowLeft: 1, KeyA: 1, ArrowRight: 2, KeyD: 2, Space: 4, ArrowUp: 4, KeyW: 4}
    window.addEventListener("keydown", event => {
        if (event.altKey || event.metaKey || event.ctrlKey ||
            event.target.closest("input, select, textarea, [contenteditable], dialog")) return
        const code = event.code
        // Native buttons click on every repeated Enter keydown.
        if (event.repeat && event.key === "Enter" && event.target.closest("button[data-mask]")) {
            event.preventDefault()
            return
        }
        if (code === "Space" && event.target.closest(playback.playing ? "button[data-mask]" : "button")) return
        const mask = buttons[code]
        if (mask && playback.live && (playback.armed || playback.playing)) {
            event.preventDefault()
            if (!event.repeat) playback.controls(code, mask)
        } else if (!event.repeat && shortcut(code, mask)) {
            event.preventDefault()
        }
    })
    window.addEventListener("keyup", event => playback.controls(event.code, 0))
    for (const button of touch.querySelectorAll("[data-mask]")) {
        // Keyboard and assistive clicks have no pointerdown or release.
        // Emit one tick and ignore the click following a pointer press.
        button.addEventListener("click", event => {
            if (event.detail === 0) playback.controls(button, Number(button.dataset.mask), true)
        })
        button.addEventListener("pointerdown", event => {
            event.preventDefault()
            button.setPointerCapture(event.pointerId)
            playback.controls(event.pointerId, Number(button.dataset.mask))
            button.classList.add("pressed")
        })
        function release(event) {
            playback.controls(event.pointerId, 0)
            button.classList.remove("pressed")
        }
        for (const type of ["pointerup", "pointercancel", "lostpointercapture"])
            button.addEventListener(type, release)
        button.addEventListener("contextmenu", event => event.preventDefault())
    }
}
