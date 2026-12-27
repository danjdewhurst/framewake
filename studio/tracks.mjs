// Two tracks share a time scale, including each run's unmatched tail.
// A tick marker selects the boundary immediately before that input.
function setupTracks(editor) {
    const {project, player} = editor
    const scrub = el("scrub")
    let extent = 1, pointer = null
    function track(id, run) {
        const lane = el(id + "Track")
        lane.style.width = (run.end / extent * 100) + "%"
        lane.replaceChildren()
        // Dense input logs can contain 36,000 jump presses. Keep at most
        // one mark per column of the rail, even when it is very narrow.
        const width = Math.max(1, lane.parentElement.clientWidth)
        let last = -1
        for (let i = 0; i < run.end; ++i) {
            if (!(run.doc.inputs[i] & 4)) continue
            const x = Math.floor(i * width / extent)
            if (last === x) continue
            last = x
            const marker = make("i")
            marker.style.left = (i / extent * 100) + "%"
            lane.append(marker)
        }
        const result = ["End", "Fell", "Arrived"][run.at(run.end)[6]]
        el(id + "End").textContent = result + " · " + run.end
        el(id + "End").title = "Go to boundary " + run.end
    }
    function plot() {
        const {original, trial} = project
        extent = Math.max(1, original.end, trial.end)
        const ruler = el("ruler")
        ruler.replaceChildren()
        const labels = Math.max(1, Math.floor(ruler.clientWidth / 62))
        const ideal = extent / labels
        const base = 10 ** Math.floor(Math.log10(ideal))
        const step = Math.max(1, [1, 2, 5, 10].find(n => n * base >= ideal) * base)
        for (let i = 0; i <= extent; i += step) {
            const label = make("span", String(i))
            label.style.left = (i / extent * 100) + "%"
            ruler.append(label)
        }
        track("a", original)
        track("b", trial)
        setPressed("selectA", editor.side === "original")
        setPressed("selectB", editor.side === "trial")
        scrub.setAttribute("aria-valuemax", player.run.end)
    }
    function transport(reason) {
        const {tick, live, run, playing} = player
        const limit = live ? LIMIT : run.end
        el("needle").style.left = (tick / Math.max(extent, tick) * 100) + "%"
        el("tick").max = limit
        if (el("tick") !== document.activeElement || playing) el("tick").value = tick
        el("total").textContent = live ? "live" : run.end
        el("elapsed").textContent = (tick / 60).toFixed(2) + " s"
        scrub.setAttribute("aria-valuenow", tick)
        for (const name of ["prev", "start"]) el(name).disabled = live || tick === 0
        for (const name of ["next", "end"]) el(name).disabled = live || tick === run.end
        if (reason === "frame") return
        const play = el("play")
        play.disabled = live ? player.ended() : !run.end
        play.title = (playing ? "Pause" : "Play") + (live ? " (P)" : " (Space)")
        play.setAttribute("aria-label", playing ? "Pause" : "Play")
        play.querySelector("use").setAttribute("href", playing ? "#pauseIcon" : "#playIcon")
        el("tick").disabled = live
        el("tracks").hidden = live
        el("speed").disabled = live
    }
    function seek(event) {
        const bounds = scrub.getBoundingClientRect()
        const t = Math.round((event.clientX - bounds.left) * extent / Math.max(bounds.width, 1))
        editor.seek(t)
    }
    scrub.onpointerdown = event => {
        if (player.live || pointer !== null || event.button !== 0) return
        pointer = event.pointerId
        scrub.setPointerCapture(pointer)
        const y = event.clientY
        if (y >= el("bRow").getBoundingClientRect().top) editor.select("trial")
        else if (y >= el("aRow").getBoundingClientRect().top) editor.select("original")
        seek(event)
    }
    scrub.onpointermove = event => {
        if (event.pointerId === pointer) seek(event)
    }
    scrub.onlostpointercapture = () => { pointer = null }
    on("play", () => editor.toggle())
    on("start", () => editor.seek(0))
    on("end", () => editor.seek(player.run.end))
    on("prev", () => editor.seek(player.tick - 1))
    on("next", () => editor.seek(player.tick + 1))
    on("selectA", () => editor.select("original"))
    on("selectB", () => editor.select("trial"))
    on("aEnd", () => editor.select("original", project.original.end))
    on("bEnd", () => editor.select("trial", project.trial.end))
    el("tick").onchange = event => {
        event.target.value = editor.seek(event.target.valueAsNumber)
    }
    el("tick").onkeydown = event => { if (event.key === "Enter") event.target.blur() }
    el("speed").onchange = () => player.setRate(Number(el("speed").value))
    new ResizeObserver(plot).observe(el("aRow"))
    return {plot, transport}
}
