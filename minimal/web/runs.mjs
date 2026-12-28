// The two tapes belong to Blood. Scrubbing only paints those observations,
// so reviewing an older file never advances or replaces the live player.
function setupRuns(game, pause) {
    const panel = byId("recorder"), picker = byId("runFile")
    const range = byId("scrub"), at = byId("at"), jump = byId("jump")
    const live = byId("live"), error = byId("runError")
    const tick = n => `${n} tick${n === 1 ? "" : "s"}`
    let report, imported = false, request = 0

    function drawSide(side, state, input) {
        const lane = byId(side)
        const canvas = lane.querySelector("canvas")
        const text = (key, value) => { lane.querySelector("." + key).textContent = value }
        canvas.hidden = !state
        if (!state) {
            text("lamplight", "No replay here")
            text("position", "Ended at " + report.replay_end)
            text("direction", "Unpaired")
            return
        }
        if (canvas.width !== game.width || canvas.height !== game.height) {
            canvas.width = game.width
            canvas.height = game.height
        }
        const pixels = game.recordingPixels(side, state.tick)
        canvas.getContext("2d", {alpha: false}).putImageData(new ImageData(pixels, game.width, game.height), 0, 0)
        const lamps = [1, 2, 3].filter(i => state.lit & (1 << (i - 1)))
        text("lamplight", lamps.length ? "Lit " + lamps.join(" · ") : "None lit")
        text("position", `X ${state.x}   Y ${state.y}`)
        const directions = input && ["left", "right", "up", "down"].filter(key => input[key])
        text("direction", input ? "Next · " + (directions.join(" + ") || "still") : "End of run")
    }
    function seek(i) {
        const pair = game.inspect(i)
        range.value = at.value = i
        byId("previous").disabled = i === 0
        byId("next").disabled = i === report.original_end
        drawSide("original", pair.original, pair.input)
        drawSide("replay", pair.replay, pair.replay_input)
        for (const name of ["lamplight", "position"]) {
            const differs = pair.replay && (name === "lamplight" ? pair.original.lit !== pair.replay.lit :
                pair.original.x !== pair.replay.x || pair.original.y !== pair.replay.y)
            for (const el of panel.querySelectorAll("." + name)) el.classList.toggle("changed", !!differs)
        }
    }
    function review(bytes, fromFile) {
        report = game.open(bytes)
        imported = fromFile
        live.setAttribute("aria-pressed", !imported)
        byId("original").querySelector("h3").textContent = imported ? "Original" : "Live run"
        byId("saveOriginal").textContent = imported ? "Save original" : "Save live"
        const field = {x: "X position", y: "Y position", lit: "Lanterns"}[report.field]
        const extra = report.unmatched_original
        byId("verdict").textContent = report.count ? `${field} first differ${field === "Lanterns" ? "" : "s"} at ${report.first}` :
            report.equal ? "All observations match" : "Shared observations match"
        byId("interval").textContent = `Boundaries 0–${report.compared_through}` +
            (report.count ? ` · ${report.count} changed` : "") +
            (report.count > 1 ? ` · last at ${report.last}` : "") +
            (extra ? ` · ${extra} unpaired` : "")
        jump.hidden = report.equal
        jump.textContent = report.count ? "First change" : "First unpaired"
        range.max = at.max = byId("end").textContent = report.original_end
        range.disabled = report.original_end === 0
        byId("comparison").hidden = false
        error.hidden = true
        seek(report.first ?? (extra ? report.compared_through + 1 : report.original_end))
    }

    function problem(e) {
        error.textContent = e.message
        error.hidden = false
    }
    function reviewLive() {
        ++request
        try { review(game.save(), false) }
        catch (e) {
            // Never label the previous live run as the current one.
            if (!imported) byId("comparison").hidden = true
            problem(e)
        }
    }
    function download(side) {
        try {
            const link = document.createElement("a")
            link.download = `pond-${side === "original" && !imported ? "live" : side}.mote`
            link.href = URL.createObjectURL(new Blob([game.save(side)], {type: "application/octet-stream"}))
            link.click()
            setTimeout(() => URL.revokeObjectURL(link.href), 30000)
        } catch (e) { problem(e) }
    }

    byId("runs").onclick = () => {
        ++request
        pause()
        live.textContent = "Live · " + tick(game.state().tick)
        if (!imported) reviewLive()
        panel.showModal()
        panel.scrollTop = 0
    }
    byId("closeRuns").onclick = () => panel.close()
    live.onclick = reviewLive
    byId("openRun").onclick = () => picker.click()
    picker.onchange = async () => {
        const file = picker.files[0]
        picker.value = ""
        if (!file) return
        const id = ++request
        try {
            if (!file.size || file.size > game.maxRecordingBytes) throw Error("Invalid .mote size.")
            const bytes = new Uint8Array(await file.arrayBuffer())
            if (panel.open && id === request) review(bytes, true)
        } catch (e) {
            if (panel.open && id === request) problem(e)
        }
    }
    byId("saveOriginal").onclick = () => download("original")
    byId("saveReplay").onclick = () => download("replay")
    byId("previous").onclick = () => seek(range.valueAsNumber - 1)
    byId("next").onclick = () => seek(range.valueAsNumber + 1)
    range.oninput = () => seek(range.valueAsNumber)
    jump.onclick = () => seek(report.first ?? report.compared_through + 1)
    at.onchange = () => seek(at.validity.valid ? at.valueAsNumber : range.valueAsNumber)
    at.onkeydown = e => { if (e.key === "Enter") at.blur() }
}
