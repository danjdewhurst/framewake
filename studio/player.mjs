const byId = id => document.getElementById(id)
function titleArt() {
    const glyphs = {
        C: [31, 48, 48, 48, 48, 48, 31],
        R: [62, 51, 51, 62, 54, 51, 51],
        O: [30, 51, 51, 51, 51, 51, 30],
        S: [31, 48, 48, 30, 3, 3, 62],
        I: [63, 12, 12, 12, 12, 12, 63],
        N: [51, 59, 59, 63, 55, 55, 51],
        G: [31, 48, 48, 55, 51, 51, 31]
    }
    let path = "", offset = 0
    for (const ch of "CROSSING") {
        glyphs[ch].forEach((row, y) => {
            for (let x = 0; x < 6; x++) {
                if (row & (32 >> x)) path += "M" + (offset+x) + " " + (y+1) + "h1v1h-1Z"
            }
        })
        offset += 8
    }
    byId("wordmark").setAttribute("d", path)
}
function label(id, text, icon) {
    const button = byId(id)
    button.querySelector("span").textContent = text
    button.querySelector("use").setAttribute("href", "#" + icon)
}
function message(error) {
    byId("message").textContent = error.message
}
function time(ticks) {
    const two = n => String(n).padStart(2, "0")
    return Math.floor(ticks / 3600) + ":" + two(Math.floor(ticks / 60) % 60) + "." + two(Math.floor(ticks % 60 * 100 / 60))
}
async function startPlayer() {
    titleArt()
    const engine = await createEngine(unpack64(byId("module").textContent))
    const sourceDoc = engine.open(unpack64(byId("recording").textContent))
    const demo = engine.run(sourceDoc)
    let home = true, lastRun = null
    const player = createPlayback(engine, byId("view"), update, message)
    const primary = byId("primary"), watch = byId("watch"), saveRun = byId("saveRun")
    function update(reason) {
        const {tick, run, playing, live} = player
        const row = run.at(tick)
        player.draw()
        byId("clock").textContent = time(tick)
        const distance = sourceDoc.beacon.x - sourceDoc.spawn.x
        const fraction = row[6] === 2 ? 1 : distance === 0 ? 0 : (row[0] - sourceDoc.spawn.x) / distance
        byId("route").firstElementChild.style.transform = "scaleX(" + Math.min(1, Math.max(0, fraction)) + ")"
        if (reason === "frame") return
        const ended = !home && player.ended()
        const paused = !home && !playing && !ended
        if (live && (paused || ended) && tick) lastRun = run.doc
        byId("intro").hidden = !home
        byId("game").classList.toggle("paused", paused)
        byId("pad").hidden = !live || ended
        for (const button of byId("pad").children) {
            if (button.tagName === "BUTTON") button.disabled = paused
        }
        byId("hud").hidden = !playing
        byId("mode").textContent = live ? "Live" : "Replay"
        byId("route").hidden = !playing
        byId("banner").hidden = home || playing
        const result = ["Recording complete", "Overboard!", "Beacon reached"][row[6]]
        byId("result").textContent = paused ? "Paused" : live && !row[6] ? "Time limit" : result
        byId("detail").textContent = (live ? "Live" : "Replay") + " · " + tick + " ticks · " + time(tick)
        if (playing) label("primary", "Pause", "pause")
        else if (paused) label("primary", "Resume", "play")
        else label("primary", home ? "Start run" : "New run", "play")
        watch.hidden = playing || (!paused && !lastRun && !demo.end)
        label("watch", paused ? "Restart" : lastRun && live ? "Watch run" : "Watch demo", "again")
        if (!paused && !live && !demo.end) watch.hidden = true
        saveRun.hidden = playing || home || !tick
        primary.disabled = false
    }
    function startRun() {
        home = false
        player.load(engine.live(sourceDoc), 0, "live")
        player.resume()
    }
    function toggle() {
        if (home || player.ended()) startRun()
        else if (player.playing) player.pause()
        else player.resume()
    }
    primary.onclick = toggle
    watch.onclick = () => {
        if (!home && !player.ended()) {
            if (player.live) return startRun()
            player.seek(0)
            player.resume()
            return
        }
        const run = lastRun && player.live ? engine.run(lastRun) : demo
        home = false
        player.load(run)
        player.resume()
    }
    saveRun.onclick = () => download(engine.save(player.run.doc), "application/json", "crossing-run.json")
    byId("audio").onclick = async () => {
        try {
            const on = await player.toggleSound()
            if (on === undefined) return
            const button = byId("audio")
            button.title = on ? "Mute sound" : "Enable sound"
            button.setAttribute("aria-label", button.title)
            button.setAttribute("aria-pressed", String(on))
            button.querySelector("use").setAttribute("href", on ? "#sound" : "#mute")
        } catch { message(new Error("Audio is unavailable. You can continue playing.")) }
    }
    byId("full").hidden = !document.fullscreenEnabled
    document.addEventListener("fullscreenchange", () => {
        const label = document.fullscreenElement ? "Exit full screen" : "Full screen"
        byId("full").title = label
        byId("full").setAttribute("aria-label", label)
    })
    byId("full").onclick = async () => {
        try {
            if (document.fullscreenElement) await document.exitFullscreen()
            else await byId("game").requestFullscreen()
        } catch { message(new Error("Full screen is unavailable.")) }
    }
    bindGameKeys(player, byId("pad"), (code, mask) => {
        if (code === "KeyR") startRun()
        else if (code === "KeyP" && !home && !player.ended()) toggle()
        else if (mask && (home || player.ended())) {
            startRun()
            player.controls(code, mask)
        } else return false
        return true
    })
    player.load(demo)
}
startPlayer().catch(message)
