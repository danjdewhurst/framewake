const el = id => document.getElementById(id)
const clamp = (n, min, max) => Math.min(max, Math.max(min, n))
function make(tag, text) {
    const node = document.createElement(tag)
    if (text !== undefined) node.textContent = text
    return node
}
function on(id, fn) { el(id).addEventListener("click", fn) }
function setPressed(id, value) { el(id).setAttribute("aria-pressed", String(value)) }
let noticeTimer
function notice(text, error = false) {
    clearTimeout(noticeTimer)
    const box = el("notice")
    box.hidden = false
    box.classList.toggle("error", error)
    box.textContent = text
    noticeTimer = setTimeout(() => { box.hidden = true }, error ? 5500 : 2300)
}
function failure(error) { notice(error.message, true) }
// Decode Studio's embedded modules directly when possible. Keep the
// existing offline player decoder for browsers without typed-array Base64.
function studioBytes(text) {
    return Uint8Array.fromBase64 ? Uint8Array.fromBase64(text) : unpack64(text)
}
function base64(data) {
    let raw = ""
    for (let offset = 0; offset < data.length; offset += 8192)
        raw += String.fromCharCode(...data.subarray(offset, offset + 8192))
    return btoa(raw)
}

async function startStudio() {
    const moduleText = el("wasm").textContent
    const engine = await createEngine(studioBytes(moduleText))
    const project = createProject(engine)
    let side = "trial", tab = "inspect", showGhost = false, returnTo = null
    const ghost = el("other").getContext("2d")
    const ghostImage = ghost.createImageData(WIDTH, HEIGHT)
    // Device observations are local to the current pair of reconstructed runs.
    const attempts = new WeakMap()
    const player = createPlayback(engine, el("view"), changed, failure, (run, tick, status) => {
        if (!attempts.has(run)) attempts.set(run, new Map())
        attempts.get(run).set(tick, status)
    })
    const editor = {
        project, player, draw, toggle, seek, select, edit, preview, attempts,
        get side() { return side }, get tab() { return tab },
        get editable() { return side === "trial" && !player.live }
    }
    // A newer picker, project, take or dialog supersedes an asynchronous open,
    // even if the take or dialog has ended by the time the file is ready.
    let pendingOpen
    function beginOpen() {
        const request = {}
        pendingOpen = request
        return () => request === pendingOpen
    }
    let projects
    function projectsEngine() {
        return projects ??= createShelf(studioBytes(el("projectWasm").textContent)).catch(error => {
            projects = null
            throw error
        })
    }
    const gameProjects = setupGameProjects(player, beginOpen, projectsEngine)
    const levels = setupLevels(player, beginOpen, projectsEngine)
    const tracks = setupTracks(editor), inspector = setupInspector(editor, engine)
    const inputs = setupInputs(editor), scene = setupScene(editor)
    function draw() {
        const {run, tick} = player
        const camera = tab === "scene" ? scene.camera : run.at(tick)[7]
        player.draw(camera)
        el("view").parentElement.dataset.boundary = (side === "original" ? "Original" : "Trial") + " · " + tick
        const other = side === "trial" || player.live ? project.original : project.trial
        const visible = showGhost && tick <= other.end
        el("other").hidden = !visible
        el("ghost").title = tick > other.end ? "The other run has no pose at this boundary" : "Show the other actor at this boundary"
        if (visible) {
            engine.actor(other, tick, ghostImage.data, camera)
            ghost.putImageData(ghostImage, 0, 0)
        }
        scene.draw()
    }
    function configure() {
        document.title = project.name + " · Framewake Studio"
        el("name").textContent = project.name
        el("unsaved").hidden = !project.dirty
        el("undo").disabled = player.live || !project.canUndo
        el("redo").disabled = player.live || !project.canRedo
        for (const id of ["projectMenu", "browseProjects", "browseLevels", "open", "save", "exportMenu", "original", "trial", "take", "sceneTab", "inputTab", "audioTab"])
            el(id).disabled = player.live
        for (const id of ["original", "trial"]) setPressed(id, side === id)
        for (const id of ["inspect", "scene", "input", "audio"]) {
            setPressed(id + "Tab", id === tab)
            el(id + "Panel").hidden = id !== tab
        }
        el("overlay").toggleAttribute("hidden", tab !== "scene")
        el("panTools").hidden = tab !== "scene"
        document.body.classList.toggle("taking", player.live)
        el("liveTools").hidden = !player.live
        el("comparison").hidden = player.live
        el("liveTag").hidden = !player.live
        scene.configure(false)
        inspector.configure()
        if (!player.live) {
            tracks.plot()
            inspector.comparison()
        }
    }
    function changed(reason) {
        const {live, tick, run, playing, armed} = player
        if (reason === "load") configure()
        if (live) {
            const ended = player.ended()
            const status = ended ? ["Time limit", "Overboard", "Arrived"][run.at(tick)[6]] :
                armed ? "Ready" : playing ? "Recording" : "Paused"
            el("liveTitle").textContent = status + " · " + tick
            el("liveTag").textContent = status
            const control = el("livePause")
            control.disabled = ended
            control.title = armed ? "Start take" : playing ? "Pause take" : "Resume take"
            control.setAttribute("aria-label", control.title)
            control.querySelector("use").setAttribute("href", playing ? "#pauseIcon" : "#playIcon")
            // Reserve the hit areas after a fall. A delayed tap on Jump
            // must never move to Keep trial when the page gets shorter.
            for (const button of el("pad").querySelectorAll("button")) {
                button.disabled = !playing && !armed
                if (!playing) button.classList.remove("pressed")
            }
            el("keep").disabled = tick === returnTo.from
        }
        tracks.transport(reason)
        inspector.pose()
        // During a take the input tab is closed. On discard its selection
        // can be later than the last playable boundary. Keep it intact.
        if (tab === "input") inputs.render(returnTo === null)
        el("take").title = engine.ended(run, tick, true) ? "This run ended. Start from spawn." : "Play from boundary " + tick
        draw()
    }
    function select(which, at = player.tick) {
        if (player.live) return
        side = which
        const run = project[side]
        player.load(run, clamp(at, 0, run.end))
    }
    function seek(i) {
        if (player.live) return player.tick
        const tick = clamp(Number.isFinite(i) ? Math.round(i) : player.tick, 0, player.run.end)
        player.seek(tick)
        return tick
    }
    function toggle() {
        if (player.playing) return player.pause()
        if (!player.live && player.ended()) seek(0)
        player.resume()
    }
    function apply(fn, at = player.tick, target = "trial") {
        if (player.live) return false
        player.pause()
        try {
            if (!fn()) return false
            select(target, at)
            return true
        } catch (err) {
            failure(err)
            return false
        }
    }
    function edit(edits, at = player.tick) {
        if (!editor.editable) return false
        return apply(() => project.edit(edits), at)
    }
    function switchTab(id) {
        if (player.live) return
        player.pause()
        tab = id
        configure()
        if (tab === "scene") scene.configure(true)
        changed("tab")
    }
    function take() {
        if (player.live) return
        beginOpen()
        player.pause()
        const from = engine.ended(player.run, player.tick, true) ? 0 : player.tick
        const live = engine.live(player.run.doc, from)
        returnTo = {side, tab, tick: player.tick, from}
        tab = "inspect"
        player.setRate(1)
        player.load(live, from, "armed")
        // Take control may retain focus after it disappears. Send the
        // first Space to the game, leaving focused buttons usable via Tab.
        el("view").focus({preventScroll: true})
    }
    function finish(keep) {
        if (!player.live) return
        player.pause()
        const selection = engine.finish(returnTo, keep, player.tick)
        if (keep) {
            try { project.keep(player.run.doc) } catch (err) { return failure(err) }
        }
        side = selection.trial ? "trial" : "original"
        tab = keep ? "inspect" : returnTo.tab
        player.setRate(Number(el("speed").value))
        player.load(project[side], selection.boundary)
        returnTo = null
        notice(keep ? "Take saved to Trial. Original is unchanged." : "Take discarded.")
    }

    function closeMenus() {
        for (const [id, name] of [["projectMenu", "files"], ["exportMenu", "exports"]]) {
            el(id).setAttribute("aria-expanded", "false")
            el(name).hidden = true
        }
    }
    for (const [id, name] of [["projectMenu", "files"], ["exportMenu", "exports"]]) {
        on(id, event => {
            event.stopPropagation()
            const opening = el(name).hidden
            closeMenus()
            if (opening) {
                player.pause()
                el(id).setAttribute("aria-expanded", "true")
                el(name).hidden = false
            }
        })
    }
    document.addEventListener("click", closeMenus)
    const stem = () => project.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "crossing"
    function save() {
        if (player.live) return
        if (document.activeElement.matches("#rules input, #tick")) document.activeElement.blur()
        const bytes = project.save(side, player.tick)
        download(bytes, "application/json", stem() + ".fw.json")
        project.markSaved()
        el("unsaved").hidden = true
        notice("Project download started.")
    }
    function exportGame() {
        const template = new TextDecoder().decode(studioBytes(el("playerTemplate").textContent))
        const html = template.replace("@@ENGINE@@", moduleText).replace("@@DOCUMENT@@", base64(engine.save(player.run.doc)))
        download(html, "text/html", stem() + ".html")
    }
    function picture() {
        player.pause()
        download(engine.png(), "image/png", stem() + "-" + side + "-" + player.tick + ".png")
    }
    function open(asTrial) {
        if (player.live) return
        player.pause()
        const file = el("file")
        file.accept = asTrial ? ".json,application/json" : ".json,.fwrn,.fwtrial,.fwcase,.wasm,application/json"
        file.value = ""
        file.onchange = async () => {
            const item = file.files[0]
            if (!item) return
            const current = beginOpen()
            try {
                const gameFile = !asTrial && /\.(fwrn|fwtrial|fwcase|wasm)$/i.test(item.name)
                const limit = asTrial ? BYTES : /\.wasm$/i.test(item.name) ? GAME_MODULE_LIMIT : PROJECT_FILE_LIMIT
                if (item.size > limit) throw new Error("File exceeds the size limit.")
                const data = new Uint8Array(await item.arrayBuffer())
                if (!current()) return
                if (player.live) throw new Error("Finish the take before opening a file.")
                if (el("clipDialog").open) throw new Error("Close the clip before opening a file.")
                // The FWRN header only selects a reader. Scene playtests
                // must still reproduce every observation before opening.
                if (gameFile && /\.fwrn$/i.test(item.name) && data.length >= 12 &&
                    new TextDecoder().decode(data.subarray(0,4)) === "FWRN" &&
                    new DataView(data.buffer, data.byteOffset).getUint32(8,true) === 6)
                    return await levels(data, true)
                if (gameFile) return await gameProjects(data, item.name)
                if (!asTrial) {
                    // Route by document type so formatting, key order and
                    // duplicate download names cannot change the reader.
                    let parsed
                    try { parsed = JSON.parse(new TextDecoder().decode(data)) }
                    catch { /* The format reader reports malformed input. */ }
                    if (parsed?.kind === "framewake-suite") return await gameProjects(data, item.name)
                    const level = parsed != null && Object.hasOwn(parsed, "framewake_project")
                    if (data.length > (level ? LEVEL_FILE_LIMIT : PROJECT_BYTES))
                        throw new Error("File exceeds the size limit.")
                    if (level) return await levels(data)
                }
                if (asTrial) {
                    const doc = engine.open(data)
                    project.keep(doc)
                    select("trial", 0)
                } else {
                    const name = [...item.name.replace(/(\.fw)?\.json$/i, "").trim()].slice(0, 60).join("") || "Imported crossing"
                    const location = project.open(data, name)
                    tab = "inspect"
                    select(location.view, location.boundary)
                }
                notice(asTrial ? "Trial loaded. Original is unchanged." : "Opened " + project.name + ".")
            } catch (err) { if (current()) failure(err) }
        }
        file.click()
    }
    function restore(redo) { apply(redo ? project.redo : project.undo, player.tick, side) }
    on("undo", () => restore(false))
    on("redo", () => restore(true))
    on("new", () => { apply(() => { project.blank(); return true }, 0); switchTab("scene") })
    on("demo", () => { tab = "inspect"; apply(() => { project.demo(); return true }, 38) })
    on("reset", () => apply(project.reset))
    on("pin", () => apply(project.pin))
    on("rename", () => {
        beginOpen()
        el("nameInput").value = project.name
        el("nameDialog").showModal()
        el("nameInput").select()
    })
    on("cancelName", () => el("nameDialog").close())
    el("nameForm").onsubmit = event => {
        event.preventDefault()
        const value = el("nameInput").value.trim()
        if (!value) return el("nameInput").focus()
        apply(() => project.rename(value), player.tick, side)
        el("nameDialog").close()
    }
    on("open", () => open(false))
    on("import", () => open(true))
    on("save", save)
    on("game", exportGame)
    on("recording", () => download(engine.save(player.run.doc), "application/json", stem() + "-" + side + ".json"))
    on("timelineFile", () => download(engine.archive(player.run.doc), "application/octet-stream", stem() + "-" + side + ".fwtl"))
    on("picture", picture)
    on("capture", picture)
    setupProfiles(player, beginOpen)
    setupCauses(editor, beginOpen)
    el("clip").addEventListener("click", beginOpen)
    setupClip(editor, engine, stem, clip => apply(() => project.setClip(clip), player.tick, side))
    on("review", () => {
        try {
            // Keep both actions on the same selection even if a pending file finishes loading.
            const snapshot = JSON.parse(new TextDecoder().decode(project.save(side, player.tick)))
            const summary = inspector.review()
            const note = el("reviewNote"), status = el("reviewStatus")
            el("reviewSummary").textContent = summary
            note.value = status.textContent = ""
            note.oninput = () => { status.textContent = "" }
            el("downloadReview").onclick = () => {
                const review = {note: note.value, summary}
                download(JSON.stringify({...snapshot, review}), "application/json", "review.json")
                status.textContent = "Report download started."
            }
            el("copyReview").onclick = async () => {
                const text = ["Framewake Studio · Crossing", summary,
                    "Open review.json in Studio or run wake review review.json.",
                    "To export frames, use a new output path with wake review review.json --frames NEW_DIR",
                    "User note: " + JSON.stringify(note.value)].join("\n")
                try {
                    await navigator.clipboard.writeText(text)
                    status.textContent = "Summary copied. Attach review.json to reproduce the run."
                } catch {
                    status.textContent = "Clipboard unavailable. Download the report to share the summary and both runs."
                }
            }
            beginOpen()
            el("reviewDialog").showModal()
        } catch (error) { failure(error) }
    })
    function help() { player.pause(); beginOpen(); el("instructions").showModal() }
    on("help", help)
    on("mobileHelp", help)
    on("original", () => select("original"))
    on("trial", () => select("trial"))
    on("ghost", () => { showGhost = !showGhost; setPressed("ghost", showGhost); draw() })
    function preview(index) {
        if (player.playing || player.live) return
        updateSound(player.preview(index))
    }
    on("soundToggle", () => updateSound(player.toggleSound()))
    async function updateSound(request) {
        try {
            const enabled = await request
            if (enabled === undefined) return
            const button = el("soundToggle")
            button.title = enabled ? "Mute sound" : "Enable sound"
            button.setAttribute("aria-label", button.title)
            setPressed("soundToggle", enabled)
            button.querySelector("use").setAttribute("href", enabled ? "#sound" : "#mute")
        } catch { notice("Sound is unavailable. Playback can continue.", true) }
    }
    for (const name of ["inspect", "scene", "input", "audio"]) on(name + "Tab", () => switchTab(name))
    on("take", take)
    on("livePause", toggle)
    on("keep", () => finish(true))
    on("discard", () => finish(false))

    bindGameKeys(player, el("pad"), code => {
        if (el("projectDesk").open || el("levelDesk").open) return false
        if (code === "Escape") { closeMenus(); finish(false) }
        else if (code === "KeyP") toggle()
        else if (player.live) return false
        else if (code === "Space") toggle()
        else if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(code)) {
            el("scrub").focus({preventScroll: true})
            seek(code === "Home" ? 0 : code === "End" ? player.run.end :
                player.tick + (code === "ArrowLeft" ? -1 : 1))
        }
        else if (code === "Slash") help()
        else return false
        return true
    })
    window.addEventListener("keydown", event => {
        if (!(event.metaKey || event.ctrlKey) || player.live || el("projectDesk").open || el("levelDesk").open || event.target.closest("dialog")) return
        if (event.code === "KeyS") { event.preventDefault(); save() }
        if (event.code === "KeyZ" && !event.target.closest("input,textarea")) {
            event.preventDefault()
            restore(event.shiftKey)
        }
    })
    player.load(project.trial, 38)
}
startStudio().catch(failure)
