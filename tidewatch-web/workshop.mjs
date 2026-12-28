// Pack edits do not own the voyage, its undo cursor or its retained branch.
function workshop(game, sound, current, resume) {
    const panel = byId("workshop")
    const file = byId("assetFile")
    const effect = byId("effect")
    const undo = [], redo = []
    let job = 0, request, atlasURL
    const sample = byId("sample").getContext("2d", {alpha: false})
    const image = sample.createImageData(WIDTH, HEIGHT)
    const wave = byId("waveform").getContext("2d")
    const buttons = [...panel.querySelectorAll("button:not(.close), select")]

    function notice(message, failed = false) {
        text("notice", message)
        byId("notice").classList.toggle("error", failed)
        if (failed) byId("notice").scrollIntoView({block: "nearest"})
    }
    function enabled(value) {
        for (const button of buttons) button.disabled = !value
        byId("undoAsset").disabled = !value || !undo.length
        byId("redoAsset").disabled = !value || !redo.length
    }
    function showEffect() {
        const pcm = game.effect(effect.selectedIndex)
        const {width, height} = wave.canvas
        wave.clearRect(0, 0, width, height)
        wave.fillStyle = "#6de6c4"
        let loudest = 0
        for (const value of pcm) loudest = Math.max(loudest, Math.abs(value))
        for (let x = 0; x < width; x += 4) {
            const start = Math.floor(x * pcm.length / width)
            const end = Math.ceil((x + 4) * pcm.length / width)
            let peak = 0
            for (let i = start; i < end; i++) peak = Math.max(peak, Math.abs(pcm[i]))
            const length = Math.max(2, Math.round(peak * (height - 8) / (loudest || 1)))
            wave.fillRect(x, (height - length) / 2, 3, length)
        }
        text("duration", "Mono · 48 kHz · " + (pcm.length / 48).toFixed(1) + " ms")
    }
    function show() {
        const {run, turn} = current()
        text("sceneLabel", game.title(run.district) + " · Turn " + two(turn))
        game.paint(run, turn, image.data)
        sample.putImageData(image, 0, 0)
        if (atlasURL) URL.revokeObjectURL(atlasURL)
        atlasURL = URL.createObjectURL(new Blob([game.atlasPNG()], {type: "image/png"}))
        byId("sheet").src = atlasURL
        showEffect()
        enabled(true)
    }
    function update(message) {
        sound.invalidate()
        show()
        notice(message)
    }
    function edit(apply) {
        const before = game.pack()
        apply()
        const after = game.pack()
        if (before.length === after.length && before.every((n, i) => n === after[i])) {
            notice("These assets are already in use.")
            return
        }
        undo.push(before)
        if (undo.length > 12) undo.shift()
        redo.length = 0
        update("Changes applied. Save a pack or export the game to keep them.")
    }
    function history(from, to, message) {
        if (!from.length) return
        to.push(game.pack())
        game.usePack(from.pop())
        update(message)
    }
    on("undoAsset", () => history(undo, redo, "Undid the last asset edit."))
    on("redoAsset", () => history(redo, undo, "Restored the asset edit."))
    on("resetAsset", () => edit(() => game.resetAssets()))
    on("art", () => {
        byId("logbook").close()
        sound.stop()
        show()
        notice("Export starts a fresh game with these sprites and sounds. Save voyages separately.")
        panel.showModal()
        panel.scrollTop = 0
    })
    panel.addEventListener("close", () => {
        // Discard a file that finished reading after the editor was closed.
        ++job
        request = null
        URL.revokeObjectURL(atlasURL)
        atlasURL = null
        sound.stop()
        resume()
    })
    effect.onchange = () => { sound.stop(); showEffect() }
    on("listen", async () => {
        try { await sound.preview(effect.selectedIndex) }
        catch { notice("Sound is unavailable on this device.", true) }
    })
    function open(accept, limit, apply, error) {
        file.value = ""
        file.accept = accept
        request = {limit, apply, error}
        file.click()
    }
    on("openPng", () => open(".png", MAX_ASSET_BYTES, bytes => game.replaceAtlas(bytes),
        "Choose a 96 × 96 RGB or RGBA PNG up to 1 MiB. Use 8-bit colour without interlacing."))
    on("openWav", () => {
        const index = effect.selectedIndex
        open(".wav", MAX_ASSET_BYTES, bytes => game.replaceEffect(index, bytes),
            "Choose a mono 48 kHz, 16-bit PCM WAV up to 500 ms and 1 MiB.")
    })
    on("openPack", () => open(".twap", MAX_PACK_BYTES, bytes => game.usePack(bytes),
        "Choose a complete Tidewatch pack (.twap)."))
    file.onchange = async () => {
        const item = file.files[0]
        if (!panel.open || !item || !request) return
        const {apply, limit, error} = request
        request = null
        const ticket = ++job
        enabled(false)
        try {
            if (item.size > limit) throw new Error()
            const bytes = new Uint8Array(await item.arrayBuffer())
            if (ticket === job && panel.open) edit(() => apply(bytes))
        } catch {
            if (ticket === job && panel.open) notice(error, true)
        } finally {
            if (ticket === job) enabled(true)
        }
    }
    on("savePng", () => download(game.atlasPNG(), "tidewatch.png", "image/png"))
    on("saveWav", () => download(game.effectWAV(effect.selectedIndex),
        "tidewatch-" + effect.value.toLowerCase() + ".wav", "audio/wav"))
    on("savePack", () => download(game.pack(), "tidewatch.twap", "application/octet-stream"))
    on("exportGame", () => {
        const page = gamePage(byId("source").textContent, byId("module").textContent, encode64(game.pack()))
        download(page, "tidewatch.html", "text/html")
    })
}
