// Play a separate view over immutable poses. Neither seeking nor exporting
// touches the game clock, selected boundary, input history or audio device.
function setupClip(editor, engine, stem, apply) {
    const dialog = el("clipDialog"), status = el("clipStatus")
    const ctx = el("clipView").getContext("2d", {alpha: false})
    const image = ctx.createImageData(WIDTH, HEIGHT)
    let run, draft, tick, request, exporting = false, cancelled = false
    const count = () => draft.last - draft.first + 1
    const selected = () => draft.keys.find(key => key.tick === tick)
    const camera = at => engine.camera(draft.keys, at, run.at(at)[7])
    function paint(at, x) {
        engine.paint(run, at, image.data, x)
        ctx.putImageData(image, 0, 0)
    }
    function pause() {
        cancelAnimationFrame(request)
        request = 0
        el("clipPlay").textContent = "Play clip"
    }
    function show(at) {
        tick = at
        const x = camera(tick), key = selected()
        el("clipScrub").value = el("clipTick").value = tick
        el("clipPan").value = el("cameraX").value = x
        el("keyMode").value = key?.cut ? "cut" : "pan"
        el("keyAdd").textContent = key ? "Update key" : "Add key"
        el("keyAdd").disabled = !key && draft.keys.length >= 128
        el("keyRemove").disabled = !key
        el("clipKeys").value = key ? String(tick) : ""
        el("clipPrev").disabled = !tick
        el("clipNext").disabled = tick === run.end
        el("clipIn").disabled = tick > draft.last
        el("clipOut").disabled = tick < draft.first
        paint(tick, x)
    }
    function seek(at) {
        pause()
        show(Number.isFinite(at) ? clamp(Math.round(at), 0, run.end) : tick)
    }
    function refresh() {
        const scale = 100 / Math.max(1, run.end)
        const {first, last, keys} = draft
        el("clipRange").style.left = first * scale + "%"
        el("clipRange").style.width = (last-first) * scale + "%"
        el("clipDuration").textContent = (count()/60).toFixed(2) + " s"
        el("clipIn").textContent = "Set in · " + first
        el("clipOut").textContent = "Set out · " + last
        const markers = el("clipMarks"), list = el("clipKeys")
        markers.replaceChildren()
        list.replaceChildren(new Option(keys.length ? "Go to key (" + keys.length + ")" : "Following courier", ""))
        list.firstChild.disabled = true
        list.disabled = el("clipFollow").disabled = !keys.length
        for (const key of keys) {
            const option = new Option(key.tick + " · X " + key.x + (key.cut ? " · Cut" : ""), key.tick)
            option.disabled = key.tick > run.end
            list.append(option)
            if (option.disabled) continue
            const mark = make("i")
            mark.style.left = key.tick * scale + "%"
            markers.append(mark)
        }
        el("clipExport").disabled = count() > 600
        status.textContent = count() > 600 ? "Trim to 600 frames or fewer to export." :
            count() + " frames · 60 fps · Silent"
        seek(tick)
    }
    on("clip", () => {
        run = editor.player.run
        tick = editor.player.tick
        const saved = editor.project.clip
        draft = saved ? structuredClone(saved) :
            {first: 0, last: run.end, keys: []}
        draft.first = Math.min(draft.first, run.end)
        draft.last = Math.min(draft.last, run.end)
        el("clipSide").textContent = editor.side === "trial" ? "Trial" : "Original"
        el("clipTick").max = el("clipScrub").max = run.end
        el("clipEnd").textContent = "/ " + run.end
        el("clipPan").max = Math.max(480, ...run.doc.solids.map(s => s.x+s.width-WIDTH), ...draft.keys.map(k => k.x))
        refresh()
        dialog.showModal()
        dialog.scrollTop = 0
    })
    on("clipPrev", () => seek(tick-1))
    on("clipNext", () => seek(tick+1))
    el("clipScrub").oninput = e => seek(e.target.valueAsNumber)
    el("clipTick").onchange = e => seek(e.target.valueAsNumber)
    el("clipTick").onkeydown = e => { if (e.key === "Enter") e.target.blur() }
    el("clipKeys").onchange = e => seek(Number(e.target.value))
    on("clipIn", () => { draft.first = tick; refresh() })
    on("clipOut", () => { draft.last = tick; refresh() })
    function preview(x) {
        pause()
        if (Number.isInteger(x) && x >= 0 && x <= 16384) {
            el("clipPan").max = Math.max(Number(el("clipPan").max), x)
            el("clipPan").value = x
            paint(tick, x)
        }
    }
    el("clipPan").oninput = e => {
        el("cameraX").value = e.target.value
        preview(e.target.valueAsNumber)
    }
    el("cameraX").oninput = e => preview(e.target.valueAsNumber)
    el("keyMode").onchange = pause
    function addKey() {
        const x = el("cameraX").valueAsNumber
        if (!Number.isInteger(x) || x < 0 || x > 16384) {
            status.textContent = "Enter a whole X coordinate from 0 to 16384."
            return false
        }
        if (el("keyAdd").disabled) { status.textContent = "Remove a key first. The limit is 128."; return false }
        draft.keys = draft.keys.filter(k => k.tick !== tick)
        draft.keys.push({tick, x, cut: el("keyMode").value === "cut"})
        draft.keys.sort((a, b) => a.tick-b.tick)
        refresh()
        return true
    }
    function ready() {
        const same = el("cameraX").valueAsNumber === camera(tick) &&
            (el("keyMode").value === "cut") === Boolean(selected()?.cut)
        return same || addKey()
    }
    on("keyAdd", addKey)
    on("keyRemove", () => { draft.keys = draft.keys.filter(k => k.tick !== tick); refresh() })
    on("clipFollow", () => { draft.keys = []; refresh() })
    on("clipPlay", () => {
        if (request) return pause()
        const start = tick >= draft.first && tick < draft.last ? tick : draft.first
        show(start)
        const then = performance.now()
        el("clipPlay").textContent = "Pause"
        function advance(now) {
            const at = Math.min(draft.last, start + Math.floor(Math.max(0, now-then)*60/1000))
            if (at !== tick) show(at)
            if (at === draft.last) pause()
            else request = requestAnimationFrame(advance)
        }
        request = requestAnimationFrame(advance)
    })
    window.addEventListener("blur", pause)
    document.addEventListener("visibilitychange", () => { if (document.hidden) pause() })
    on("clipApply", () => {
        if (!ready()) return
        if (apply(draft) || JSON.stringify(editor.project.clip) === JSON.stringify(draft)) dialog.close()
    })
    on("clipClose", () => dialog.close())
    dialog.oncancel = e => {
        if (exporting) { e.preventDefault(); cancelled = true }
    }
    dialog.onclose = () => { pause(); editor.draw() }
    on("clipExport", async () => {
        if (exporting) { cancelled = true; return }
        if (!ready()) return
        pause()
        exporting = true
        cancelled = false
        el("clipControls").disabled = el("clipApply").disabled = el("clipClose").disabled = true
        el("clipExport").textContent = "Cancel"
        try {
            const parts = []
            let size = 0
            for (let i = 0; i < count(); ++i) {
                if (i % 4 === 0) {
                    status.textContent = "Rendering " + i + " / " + count()
                    await new Promise(resolve => setTimeout(resolve, 0))
                    if (cancelled) { status.textContent = "Export cancelled."; return }
                }
                const at = draft.first + i
                engine.paint(run, at, image.data, camera(at))
                const part = engine.clipFrame(i, count())
                size += part.length
                if (size > 64 * 1024 * 1024) throw new Error("Over 64 MiB. Trim a shorter clip.")
                parts.push(part)
            }
            download(new Blob(parts, {type: "image/apng"}), "image/apng", stem() + "-" + editor.side + ".apng")
            status.textContent = "Download started. Apply to keep the edit."
        } catch (error) { status.textContent = error.message }
        finally {
            exporting = false
            el("clipControls").disabled = el("clipApply").disabled = el("clipClose").disabled = false
            el("clipExport").textContent = "Export APNG"
        }
    })
}
