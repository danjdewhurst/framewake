// Preview changes in a second instance. Only the final, validated WPAP
// crosses into the running workshop. Cancel and Escape discard the draft.
function setupArt(game, module, download, applied) {
    const dialog = $("art"), picker = $("artFile"), select = $("clip")
    const form = $("artControls"), apply = $("applyArt")
    let loading, draft, day, dusk, original, isDay, changed
    let revision = 0, audio, voice, audition = 0
    const current = id => dialog.open && revision === id

    function message(text, error = false) {
        const status = $("artStatus")
        status.classList.toggle("error", error)
        status.textContent = text
    }

    function stop() {
        ++audition
        const playing = voice
        voice = null
        playing?.stop()
    }
    $("hearClip").onclick = async () => {
        stop()
        const request = audition
        try {
            audio ??= new AudioContext()
            await audio.resume()
            if (request !== audition || !dialog.open) return
            const pcm = draft.sound(select.selectedIndex)
            const clip = audio.createBuffer(1, pcm.length, SAMPLE_RATE)
            clip.copyToChannel(pcm, 0)
            const source = audio.createBufferSource()
            source.buffer = clip
            source.connect(audio.destination)
            source.start()
            voice = source
        } catch {
            if (request === audition) message("Sound preview unavailable. You can still save the WAV.", true)
        }
    }

    function waveform() {
        stop()
        const pcm = draft.sound(select.selectedIndex)
        $("duration").textContent = (pcm.length * 1000 / SAMPLE_RATE).toLocaleString("en", {maximumFractionDigits: 2}) + " ms"
        const canvas = $("wave"), ctx = canvas.getContext("2d")
        const middle = canvas.height / 2
        ctx.clearRect(0, 0, canvas.width, canvas.height)
        ctx.fillStyle = "#117c73"
        const scale = pcm.length / canvas.width
        for (let x = 0; x < canvas.width; x += 4) {
            let peak = 0
            for (let i = Math.floor(x * scale); i < Math.min(pcm.length, (x + 4) * scale); ++i)
                peak = Math.max(peak, Math.abs(pcm[i]))
            // Use the same square-root scale for every effect. Soft tails
            // stay visible and a quieter pack still shows smaller peaks.
            const height = Math.max(1, Math.round(Math.sqrt(peak) * (middle - 3)))
            ctx.fillRect(x, middle - height, 3, height * 2)
        }
    }
    select.onchange = waveform

    function showPack(text) {
        const bytes = draft.assets()
        isDay = equal(bytes, day)
        changed = !equal(bytes, original)
        pressed($("day"), isDay)
        pressed($("dusk"), equal(bytes, dusk))
        $("sheet").src = "data:image/png;base64," + base64(draft.atlas())
        waveform()
        apply.disabled = !changed
        message(text)
    }

    $("openAssets").onclick = async () => {
        $("importer").close()
        const token = ++revision
        form.disabled = apply.disabled = true
        message("Loading preview…")
        dialog.showModal()
        dialog.scrollTop = 0
        try {
            loading ??= createWorkshop(decode(module))
            const preview = await loading
            if (!current(token)) return
            if (!draft) {
                day = preview.assets()
                if (!preview.preset("dusk")) throw new Error()
                dusk = preview.assets()
                draft = preview
            }
            original = game.assets()
            if (!draft.loadAssets(original)) throw new Error()
            select.selectedIndex = 0
            showPack("Open a .wpap pack or edit individual files.")
            form.disabled = false
        } catch {
            if (!current(token)) return
            loading = draft = null
            message("Cannot start a preview. Both routes are unchanged.", true)
        }
    }
    dialog.onclose = () => {
        if (dialog.open) return
        ++revision
        stop()
        audio?.close().catch(() => {})
        audio = null
    }
    for (const name of ["day", "dusk"]) $(name).onclick = () => {
        ++revision
        if (draft.loadAssets(name === "day" ? day : dusk))
            showPack(name === "day" ? "Day · Teal cap and original effects." : "Dusk · Plum cap and softer effects.")
    }

    // A delayed read must never replace a newer edit, a different clip or
    // the contents of a later dialog. Keep the last successful draft on error.
    function open(accept, limit, load, error, success) {
        const token = ++revision
        picker.value = ""
        picker.accept = accept
        apply.disabled = !changed
        picker.onchange = async () => {
            const file = picker.files[0]
            if (!file || !current(token)) return
            apply.disabled = true
            try {
                if (file.size > limit) throw new Error()
                const data = new Uint8Array(await file.arrayBuffer())
                if (!current(token)) return
                if (!load(data)) throw new Error()
            } catch {
                if (!current(token)) return
                apply.disabled = !changed
                message(error, true)
                $("artStatus").scrollIntoView({block: "nearest"})
                return
            }
            showPack(success)
        }
        picker.click()
    }
    $("loadPack").onclick = () => open(".wpap", MAX_PACK_BYTES, draft.loadAssets,
        "Use an intact Windpost .wpap pack.", "Loaded the sheet and all five effects.")
    $("loadSheet").onclick = () => open(".png", MAX_ASSET_BYTES, draft.loadAtlas,
        "Use a 240 × 24 RGB or RGBA PNG up to 1 MiB.", "Loaded the courier sheet.")
    $("loadClip").onclick = () => {
        // Keep the selected slot even if another effect is previewed while reading.
        const index = select.selectedIndex
        open(".wav", MAX_ASSET_BYTES, bytes => draft.loadEffect(index, bytes),
            "Use a mono 48 kHz PCM16 WAV with a 16-byte format chunk, up to 520 ms and 1 MiB.",
            "Loaded the " + select.value.toLowerCase() + " effect.")
    }
    $("getSheet").onclick = () => download(new Blob([draft.atlas()], {type: "image/png"}), "courier.png")
    $("getClip").onclick = () => download(new Blob([draft.effect(select.selectedIndex)], {type: "audio/wav"}),
        select.value.toLowerCase() + ".wav")
    apply.onclick = () => {
        if (!game.loadAssets(draft.assets())) {
            message("Could not apply the pack. Both routes are unchanged.", true)
            return
        }
        dialog.close()
        applied(isDay)
    }
}
