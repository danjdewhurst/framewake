function setupGameProjects(player, beginOpen, projectsEngine) {
    const desk = el("projectDesk"), picker = el("deskGames"), watch = el("deskWatch")
    const frame = el("deskFrame")
    const explain = el("deskExplain"), explanation = el("deskExplanation")
    const sessions = new Map(), subjects = new Map(), nodes = new Map()
    const failures = new WeakMap()
    let speaker
    // One clip at a time. It is for the ear only and is no part of a run.
    async function sound(samples) {
        speaker ??= {device: new AudioContext()}
        const {device} = speaker, clip = device.createBuffer(1, samples.length, 48000), voice = device.createBufferSource()
        speaker.voice?.stop()
        clip.copyToChannel(samples, 0)
        voice.buffer = clip
        voice.connect(device.destination)
        speaker.voice = voice
        await device.resume()
        if (speaker.voice === voice) voice.start()
    }
    const tools = setupTools({pause, tell, sound, playing: () => playing})
    const inspector = projectInspector(send, pause, tools)
    const loop = createFrameLoop(animate, pause)
    let engine, project, context, image, playing = false, opening, timer, fileCount = 0
    function tell(text, error = false) {
        clearTimeout(timer)
        const notice = el("deskNotice")
        notice.hidden = false
        notice.classList.toggle("error", error)
        notice.textContent = text
        timer = setTimeout(() => { notice.hidden = true }, error ? 5500 : 2300)
    }
    function failed(error) {
        if (desk.open) tell(error.message, true)
        else failure(error)
    }
    function pause() {
        if (!playing) return
        playing = false
        loop.stop()
        playButton()
        tools.changed()
    }
    function playButton() {
        const play = el("deskPlay")
        play.setAttribute("aria-label", playing ? "Pause" : "Play")
        play.querySelector("use").setAttribute("href", playing ? "#pauseIcon" : "#playIcon")
    }
    function animate(nanos) {
        try {
            const ticks = engine.ticks(nanos)
            if (!ticks) return
            const state = project.send({Advance: {ticks}})
            if (state.hit || state.at.boundary === state.end) pause()
            refresh(false)
        } catch (error) { pause(); failed(error) }
    }
    function toggle() {
        if (playing) return pause()
        const {state} = project
        if (!state.end) return
        if (state.at.boundary === state.end) seek(0)
        beginOpen()
        showExplanation(false)
        playing = true
        playButton()
        tools.changed()
        loop.start()
    }
    function send(action) {
        pause()
        try {
            const kind = typeof action === "string" ? action : Object.keys(action)[0]
            const state = project.send(action)
            // A delayed file read must not replace a newer selection or edit.
            beginOpen()
            el("deskNotice").hidden = true
            if (kind !== "Stage" && kind !== "Clear" && kind !== "Watch") engine.resetClock()
            refresh(["Undo", "Redo", "Discard", "Edit", "ApplyInput", "View"].includes(kind))
            if (kind === "Advance" && !state.hit) tell("No later breakpoint in this recording.")
            if (kind === "Discard") tell("Original recording and selection restored.")
            return true
        } catch (error) { failed(error); return false }
    }
    function seek(at) {
        const {state} = project
        const n = Number.isSafeInteger(at) ? clamp(at, 0, state.end) : state.at.boundary
        send({Seek: {boundary: n}})
    }
    function go(at, entity) {
        if (entity) send({Select: {entity}})
        seek(at)
        el("deskScrub").focus({preventScroll: true})
        el("deskMonitor").scrollIntoView({block: "nearest"})
    }
    function showFailure() {
        const saved = failures.get(project)
        el("deskFailure").hidden = !saved
        if (!saved) return
        const {suite, index} = saved, {report, failed: cases} = suite
        const {tick, boundary, difference} = cases[index].first
        const choices = el("deskCase")
        choices.replaceChildren(...cases.map((c, i) => new Option(c.name, i)))
        choices.value = String(index)
        choices.disabled = cases.length === 1
        el("deskCounts").textContent = report.pass + " passed · " + report.failure + " failed · " + report.missing + " missing"
        const message = el("deskMismatch")
        function describe(label, expected, actual) {
            message.replaceChildren(make("strong", label + " at boundary " + boundary),
                "Expected ", make("b", expected), " · Observed ", make("b", actual))
        }
        if (difference.Field) {
            const {expected, actual} = difference.Field
            const subject = subjects.get(entityKey(expected.entity))
            const field = subject.fields.find(f => f.id === expected.field)
            const unit = field.unit ? " " + field.unit : ""
            describe(subject.name + " · " + field.name, valueLabel(expected.value) + unit, valueLabel(actual) + unit)
        } else {
            const events = list => list.map(({Event: {kind, entity}}) => {
                const who = entity ? " (" + subjects.get(entityKey(entity)).name + ")" : ""
                return project.scene.events[kind - 1] + who
            }).join(", ") || "no events"
            describe("Events", events(difference.Events.expected), events(difference.Events.actual))
        }
        if (cases[index].first_unknown !== null)
            message.append(make("span", "Missing evidence from boundary " + cases[index].first_unknown))
        el("deskFailedTick").hidden = tick === null
        el("deskFailedTick").textContent = tick === null ? "" : "Tick " + tick
        el("deskFailedResult").textContent = "Boundary " + boundary
    }
    function returnToFailure(result) {
        const {suite, index, entity} = failures.get(project)
        const first = suite.failed[index].first
        if (project.state.selection.trial && !send({View: {trial: false}})) return
        go(result ? first.boundary : first.tick, entity)
    }
    on("deskFailedTick", () => returnToFailure(false))
    on("deskFailedResult", () => returnToFailure(true))
    el("deskCase").onchange = event => {
        pause()
        beginOpen()
        const {suite, index} = failures.get(project)
        try { addProject({suite, index: Number(event.target.value)}) }
        catch (error) { event.target.value = String(index); failed(error) }
    }
    function stage(bit) {
        const {selection, input} = project.state
        const mask = (selection.pending ?? input) ^ bit
        send(mask === input ? "Clear" : {Stage: {mask}})
    }
    function buildScene(scene) {
        subjects.clear()
        nodes.clear()
        el("deskName").textContent = scene.name
        frame.width = scene.width
        frame.height = scene.height
        frame.setAttribute("aria-label", scene.game + " frame. Pick an entity here or in Scene.")
        el("deskScreen").style.aspectRatio = scene.width + " / " + scene.height
        context ??= frame.getContext("2d", {alpha: false})
        image = context.createImageData(scene.width, scene.height)
        const tree = el("deskNodes")
        tree.replaceChildren()
        watch.replaceChildren(new Option("Off", JSON.stringify("Off")))
        const events = make("optgroup")
        events.label = "Events"
        scene.events.forEach((name, index) => events.append(new Option(name, JSON.stringify({Event: {kind: index+1}}))))
        watch.append(events)
        for (const group of scene.groups) {
            const branch = make("details")
            branch.open = true
            branch.append(make("summary", group.name))
            for (const item of group.subjects) {
                const button = make("button", item.name)
                button.className = "flat"
                button.onclick = () => send({Select: {entity: item.id}})
                branch.append(button)
                const key = entityKey(item.id)
                subjects.set(key, item)
                nodes.set(key, button)
                const fields = make("optgroup")
                fields.label = item.name + " · field changes"
                for (const field of item.fields) {
                    if (field.editable) continue
                    const stop = {Change: {entity: item.id, field: field.id}}
                    fields.append(new Option(item.name + " · " + field.name, JSON.stringify(stop)))
                }
                if (fields.childElementCount) watch.append(fields)
            }
            tree.append(branch)
        }
        const controls = el("deskButtons")
        controls.replaceChildren()
        scene.buttons.forEach((name, i) => {
            const button = make("button", name)
            button.onclick = () => stage(1 << i)
            controls.append(button)
        })
    }
    function showInput(state) {
        const {input, selection} = state
        const locked = state.summary && !selection.trial
        const disabled = locked || input === null
        const staged = selection.pending !== null
        el("deskInputTick").textContent = input === null ? "End" : "Tick " + selection.boundary
        const buttons = el("deskButtons").children
        for (let i = 0; i < buttons.length; ++i) {
            buttons[i].setAttribute("aria-pressed", String(Boolean((selection.pending ?? input) & (1 << i))))
            buttons[i].disabled = disabled
        }
        const pending = el("deskPending")
        pending.dataset.pending = staged
        pending.textContent = input === null ? "No next tick. " + (state.inputs - state.end) + " unused inputs." :
            locked ? "Choose Trial to edit." : staged ? "Staged for this tick. Seeking clears it." :
            "Toggle buttons to try a different input."
        el("deskApplyInput").disabled = el("deskClear").disabled = !staged || disabled
    }
    function showStop(state) {
        watch.value = JSON.stringify(state.selection.stop)
        el("deskRun").disabled = state.selection.stop === "Off" || state.at.boundary === state.end
        const event = el("deskEvent")
        const labels = state.events.map(({Event: {kind, entity}}) => {
            const name = project.scene.events[kind-1]
            return entity ? name + " · " + subjects.get(entityKey(entity)).name : name
        })
        event.dataset.hit = state.hit
        const hit = state.hit ? "Breakpoint at " + state.at.boundary : ""
        const text = [hit, ...labels].filter(Boolean).join(" · ")
        const note = text || (state.selection.stop === "Off" ?
            "Pause on an event or when a field changes." : "Playback pauses at the next match.")
        if (event.textContent !== note) event.textContent = note
    }
    function stem() {
        return project.scene.game.toLowerCase().replace(/[^a-z0-9]+/g, "-")
    }
    function showExplanation(open) {
        const {state} = project
        explain.disabled = state.input === null
        open &&= !explain.disabled
        if (open) {
            try {
                explanation.replaceChildren(projectExplanation(project.evidence(), subjects))
            } catch (error) { open = false; failed(error) }
        }
        if (!open && !explanation.hidden) explanation.replaceChildren()
        explain.querySelector("span").textContent = explain.disabled ? "No outgoing tick" :
            (open ? "Hide tick " : "Explain tick ") + state.selection.boundary
        explain.setAttribute("aria-expanded", String(open))
        explanation.hidden = !open
    }
    on("deskExplain", () => {
        pause()
        beginOpen()
        el("deskNotice").hidden = true
        showExplanation(explanation.hidden)
        if (!explanation.hidden) el("deskCompare").scrollIntoView({block: "start"})
    })
    on("deskExport", () => {
        pause()
        beginOpen()
        try {
            const data = project.evidence()
            const report = {version: 1, ok: true, code: "ok", message: "", data}
            download(JSON.stringify(report) + "\n", "application/json", stem() + "-evidence-" + data.boundary + ".json")
            tell("Evidence download started. " + (project.state.summary ?
                "Choose Save trial for replay." : "Download Original for replay."))
        } catch (error) { failed(error) }
    })
    function paint(state, key) {
        project.paint(image.data)
        context.putImageData(image, 0, 0)
        const rect = state.bounds.find(b => entityKey(b.entity) === key)?.rect
        const outline = el("deskOutline")
        const outside = rect && (rect.x >= frame.width || rect.y >= frame.height ||
            rect.x + rect.width <= 0 || rect.y + rect.height <= 0)
        el("deskOutside").hidden = !outside
        outline.hidden = !rect || outside
        if (!outline.hidden) {
            const x = 100/frame.width, y = 100/frame.height
            Object.assign(outline.style, {
                left: (rect.x-2)*x + "%", top: (rect.y-2)*y + "%",
                width: (rect.width+4)*x + "%", height: (rect.height+4)*y + "%"
            })
        }
    }
    function refresh(rebuild) {
        const {scene, state} = project, {selection, end} = state, at = selection.boundary
        const key = entityKey(selection.entity)
        if (nodes.get(key).getAttribute("aria-pressed") !== "true") {
            for (const [id, button] of nodes) button.setAttribute("aria-pressed", String(id === key))
            nodes.get(key).parentElement.open = true
        }
        setPressed("deskOriginal", !selection.trial)
        setPressed("deskTrial", selection.trial)
        el("deskUndo").disabled = !state.undo
        el("deskRedo").disabled = !state.redo
        for (const id of ["deskTrial", "deskDownloadTrial", "deskSave", "deskDiscard"]) el(id).disabled = !state.summary
        el("deskFirst").disabled = el("deskPrev").disabled = at === 0
        el("deskEnd").disabled = el("deskNext").disabled = at === end
        el("deskPlay").disabled = !end
        el("deskAt").max = el("deskScrub").max = end
        el("deskAt").value = el("deskScrub").value = at
        el("deskLength").textContent = "/ " + end
        el("deskOutcome").textContent = state.status
        inspector.update(subjects.get(key), state, scene, rebuild)
        // A tool looks at the scene where it stands still.
        if (!playing) tools.changed()
        showInput(state)
        showStop(state)
        showExplanation(!explanation.hidden)
        if (rebuild) {
            projectComparison(state, scene, subjects, go)
            el("deskJump").lastElementChild.dataset.trial = Boolean(state.summary)
        }
        paint(state, key)
        // Rebuilding the form or disabling a button can drop focus to body.
        // Keep shortcuts in this dialog and away from the paused editor.
        if (desk.open && !desk.contains(document.activeElement)) el("deskScrub").focus({preventScroll: true})
    }

    function display(key) {
        pause()
        const previous = project, title = document.title, known = sessions.get(key)
        const candidate = known ?? engine.open(Number(key))
        const restore = inspector.keep(), explained = !explanation.hidden, top = desk.scrollTop
        try { present(candidate, key) }
        catch (error) {
            if (!known) candidate.close()
            project = previous
            if (previous) {
                present(previous, [...sessions].find(([, item]) => item === previous)[0])
                restore()
                showExplanation(explained)
                desk.scrollTop = top
            }
            document.title = title
            throw error
        }
        sessions.set(key, candidate)
    }
    function present(candidate, key) {
        project = candidate
        explanation.hidden = true
        explanation.replaceChildren()
        picker.value = key
        engine.resetClock()
        buildScene(project.scene)
        showFailure()
        refresh(true)
        el("deskNotice").hidden = true
        desk.scrollTop = 0
        document.title = project.scene.game + " · Framewake Studio"
    }
    function importFile(data, name) {
        if (/\.(fwcase|json)$/i.test(name) || data[0] === "{".charCodeAt(0)) {
            const suite = {...engine.failureList(data, name), opened: new Map()}
            return addProject({suite, index: 0})
        }
        addProject({data})
    }
    function addProject({data, suite, index}) {
        // Each opened file is an independent project. Never replace a
        // paused session (or its unsaved future) while a file is loading.
        if (suite?.opened.has(index)) return display(suite.opened.get(index))
        if (fileCount >= 8) throw new Error("Eight files are open. Save your trials before reloading Studio.")
        const candidate = suite ? engine.openFailure(suite.failed[index]) : engine.open(data)
        const key = "file" + ++fileCount
        if (suite) {
            suite.opened.set(index, key)
            failures.set(candidate, {suite, index, entity: candidate.state.selection.entity})
        }
        const choice = new Option(candidate.scene.game + " · File " + fileCount, key)
        sessions.set(key, candidate)
        picker.append(choice)
        try { display(key) }
        catch (error) {
            suite?.opened.delete(index)
            sessions.delete(key)
            choice.remove()
            --fileCount
            candidate.close()
            throw error
        }
        if (suite) el("deskScrub").focus({preventScroll: true})
    }
    let previousTitle
    async function loadEngine() {
        const instance = await projectsEngine()
        for (const item of instance.games) picker.append(new Option(item.game + " · " + item.name, item.id))
        engine = instance
    }
    // A module is a program. Run one only when the person chose a .wasm file.
    // A recording or report is always read as data, whatever bytes it holds.
    const isModule = name => /\.wasm$/i.test(name)
    const isTool = name => /\.fwtool$/i.test(name)
    async function importGame(data, ready) {
        const install = await engine.install(data)
        // A newer file, a live take or another view wins over this check.
        if (!ready()) return false
        const {games, remove} = install()
        const choices = games.map(item => new Option(item.game + " · " + item.name, item.id))
        picker.append(...choices)
        try { display(String(games[0].id)) }
        catch {
            remove()
            for (const choice of choices) choice.remove()
            throw new Error("Studio cannot show " + games[0].game + ". The open project is unchanged.")
        }
        tell(games.map(item => item.game).join(", ") + " opened from your module.")
        return true
    }
    async function show(data, name) {
        if (player.live) return
        const current = beginOpen()
        const ready = () => current() && !player.live && !document.querySelector("dialog[open]")
        player.pause()
        try {
            if (!engine) await (opening ??= loadEngine().finally(() => { opening = null }))
            if (!ready()) return
            // Replay may have resumed while the lazy module was loading.
            player.pause()
            const title = document.title
            if (data && isModule(name)) {
                if (!await importGame(data, ready)) return
                player.pause()
            } else if (data) importFile(data, name)
            else display(picker.value)
            previousTitle = title
            desk.showModal()
            tools.begin()
            el("deskScrub").focus({preventScroll: true})
        } catch (error) { if (current()) failed(error) }
    }
    picker.onchange = () => {
        beginOpen()
        try { display(picker.value) }
        catch (error) { failed(error) }
    }
    on("browseProjects", () => show())
    on("menuProjects", () => show())
    on("deskBack", () => desk.close())
    for (const button of el("deskJump").children) {
        button.onclick = () => {
            const panel = el(button.getAttribute("aria-controls"))
            panel.tabIndex = -1
            panel.focus({preventScroll: true})
            panel.scrollIntoView({block: "start"})
        }
    }
    desk.onclose = () => {
        if (desk.open) return
        pause()
        speaker?.voice?.stop()
        document.title = previousTitle
        if (document.activeElement === document.body) el("projectMenu").focus()
    }
    const ask = accept => {
        pause()
        el("deskFile").value = ""
        el("deskFile").accept = accept
        el("deskFile").click()
    }
    const everything = el("deskFile").accept
    on("deskOpen", () => ask(everything))
    on("deskAddTool", () => ask(".fwtool"))
    el("deskFile").onchange = async event => {
        const item = event.target.files[0]
        if (!item) return
        // A later file selection, project switch or close supersedes
        // this read. A stale result must not open a tab or raise an error.
        // A tool changes none of these, so it does not take part.
        const current = isTool(item.name) ? () => true : beginOpen()
        try {
            const limit = isModule(item.name) ? GAME_MODULE_LIMIT : isTool(item.name) ? TOOL_FILE_LIMIT : PROJECT_FILE_LIMIT
            if (item.size > limit) throw new Error("Choose a file up to " + limit / 1048576 + " MiB.")
            const read = async () => { const data = new Uint8Array(await item.arrayBuffer()); return desk.open && current() ? data : null }
            if (isTool(item.name)) return await tools.add(read)
            const data = await read()
            if (!data) return
            if (isModule(item.name)) await importGame(data, () => desk.open && current())
            else importFile(data, item.name)
        } catch (error) {
            if (desk.open && current()) failed(error)
        }
    }
    function save(pair, trial = false) {
        pause()
        beginOpen()
        try {
            const suffix = pair ? ".fwtrial" : trial ? "-trial.fwrn" : "-original.fwrn"
            const data = pair ? project.save() : project.recording(trial)
            download(data, "application/octet-stream", stem() + suffix)
            tell(pair ? "Trial and original download started." : "Recording download started.")
        } catch (error) { failed(error) }
    }
    on("deskSave", () => save(true))
    on("deskDownloadOriginal", () => save(false))
    on("deskDownloadTrial", () => save(false, true))
    for (const action of ["Undo", "Redo", "Discard", "Clear", "ApplyInput"]) on("desk" + action, () => send(action))
    on("deskOriginal", () => send({View: {trial: false}}))
    on("deskTrial", () => send({View: {trial: true}}))
    on("deskPlay", toggle)
    on("deskFirst", () => seek(0))
    on("deskPrev", () => seek(project.state.at.boundary-1))
    on("deskNext", () => seek(project.state.at.boundary+1))
    on("deskEnd", () => seek(project.state.end))
    on("deskRun", () => send({Advance: {ticks: project.state.end}}))
    watch.onchange = () => send({Watch: {stop: JSON.parse(watch.value)}})
    el("deskAt").onfocus = pause
    el("deskAt").onchange = event => seek(event.target.valueAsNumber)
    el("deskScrub").oninput = event => seek(event.target.valueAsNumber)
    frame.onclick = event => {
        pause()
        const box = frame.getBoundingClientRect()
        const x = (event.clientX-box.left)*frame.width/box.width
        const y = (event.clientY-box.top)*frame.height/box.height
        const targets = project.state.bounds.filter(({rect: r}) =>
            x >= r.x && x < r.x+r.width && y >= r.y && y < r.y+r.height)
        if (targets.length) send({Select: {entity: targets[0].entity}})
    }
    window.addEventListener("keydown", event => {
        if (!desk.open) return
        const {code, target} = event
        if (event.altKey || event.repeat || code === "Escape") return
        if (event.metaKey || event.ctrlKey) {
            if (code === "KeyS") {
                event.preventDefault()
                if (project.state.summary) save(true)
            } else if (code === "KeyZ" && !target.closest("input[type=number]")) {
                event.preventDefault()
                el(event.shiftKey ? "deskRedo" : "deskUndo").click()
            }
            return
        }
        if (target.closest("select,input:not([type=range])")) return
        if (code === "KeyP" || (code === "Space" && !target.closest("button,summary"))) toggle()
        else if (["Home", "End", "ArrowLeft", "ArrowRight"].includes(code)) {
            const at = project.state.at.boundary
            seek(code === "Home" ? 0 : code === "End" ? project.state.end : at + (code === "ArrowLeft" ? -1 : 1))
            el("deskScrub").focus({preventScroll: true})
        } else return
        event.preventDefault()
    })
    return show
}
