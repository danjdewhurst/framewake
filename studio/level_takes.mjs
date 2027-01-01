// This viewer owns only a read-only replay handle. Its clock, canvas and
// cursor are independent of the editor, including any uncommitted inputs.
function levelTakes({get, engine, beginOpen, warn, tell}) {
    const desk = el("levelDesk"), dialog = el("lvReplay"), frame = el("lvReplayFrame")
    const context = frame.getContext("2d", {alpha: false})
    const play = el("lvReplayPlay"), range = el("lvSeek"), file = el("lvTakeFile")
    let take, image, tick, end, remainder, running, label
    const loop = createFrameLoop(ns => {
        remainder += Math.min(ns, 60000000000) * 60
        const steps = Math.floor(remainder / 1e9)
        remainder -= steps * 1e9
        if (steps) seek(Math.min(end, tick + steps))
    }, pause)
    function pause() {
        loop.stop()
        running = false
        play.textContent = tick === end && tick ? "Replay" : "Play"
    }
    function seek(at) {
        try {
            const info = take.seek(at, image.data)
            tick = at
            end = info.end
            const s = info.status
            context.putImageData(image, 0, 0)
            el("lvOriginal").textContent = info.name + " · " + label + info.revision.toString(16).padStart(8, "0")
            el("lvReplayTick").textContent = "Tick " + tick + " / " + end
            el("lvReplayScore").textContent = (s.mode === "Won" ? "Won" : "Gate " + s.gate.toLowerCase()) +
                " · " + s.collected + " / " + s.total + " crystals · X " + s.position.x + " Y " + s.position.y
            range.max = end
            range.value = tick
            el("lvReplayBack").disabled = !tick
            el("lvReplayNext").disabled = tick === end
            play.disabled = !end
            if (!running || tick === end) pause()
            return true
        } catch (error) {
            pause()
            warn(error)
            if (dialog.open) dialog.close()
            return false
        }
    }
    on("lvReplayPlay", () => {
        if (running) return pause()
        if (tick === end && !seek(0)) return
        running = true
        remainder = 0
        play.textContent = "Pause"
        loop.start()
    })
    on("lvReplayBack", () => { pause(); seek(tick - 1) })
    on("lvReplayNext", () => { pause(); seek(tick + 1) })
    range.oninput = () => { pause(); seek(range.valueAsNumber) }
    on("lvReplayClose", () => dialog.close())
    function release() {
        pause()
        take?.close()
        take = image = undefined
    }
    dialog.onclose = () => { if (!dialog.open) release() }
    on("lvSaveTake", () => {
        try {
            download(get().recording(), "application/octet-stream", "playtest-" + get().state.status.tick + ".fwrn")
            tell("Playtest saved with its original scene.")
        } catch (error) { warn(error) }
    })
    on("lvOpenTake", () => {
        file.value = ""
        file.click()
    })
    function open(bytes, at = 0, title = "Original revision ") {
        if (dialog.open) return
        release()
        label = title
        try {
            take = engine().replay(bytes)
            // Main Open can be used before the first visit to Scene
            // builder. Read the engine's dimensions without installing a draft.
            const sample = get() ? null : engine().example()
            const {width, height} = (get() ?? sample).catalogue
            sample?.close()
            frame.width = width
            frame.height = height
            image = context.createImageData(width, height)
            if (!seek(at)) return release()
            el("lvNotice").hidden = true
            dialog.showModal()
        } catch (error) {
            release()
            throw error
        }
    }
    file.onchange = async () => {
        const data = file.files[0]
        if (!data) return
        const current = beginOpen()
        try {
            if (data.size > LEVEL_FILE_LIMIT) throw new Error("Choose a playtest up to 1 MiB.")
            const bytes = new Uint8Array(await data.arrayBuffer())
            if (!current() || !desk.open || dialog.open) return
            open(bytes)
        } catch (error) {
            if (current()) warn(error)
        }
    }
    function render() {
        const {status, can_save_take} = get().state
        el("lvOpenTake").hidden = status.mode !== "Editing"
        el("lvSaveTake").disabled = !can_save_take
        el("lvTakeNote").textContent = can_save_take ? "Includes the original scene and every input." :
            status.mode === "Playing" ? "Pause within 3,600 ticks to save." :
            "Start a new run. Save within 3,600 ticks, before trying live changes."
    }
    function valid(bytes) {
        try {
            engine().replay(bytes).close()
            return true
        } catch { return false }
    }
    return {render, open, valid}
}
