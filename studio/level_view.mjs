function setupLevels(player, beginOpen, projectsEngine) {
    const desk = el("levelDesk"), picker = el("lvPicker"), prompt = el("lvPrompt")
    const frame = el("lvFrame"), context = frame.getContext("2d", {alpha: false})
    const form = el("lvInspect"), store = levelStore()
    const coords = ["X", "Y", "Width", "Height"]
    const folded = new Set(), icons = new Map()
    let editor, engine, image, previousTitle, timer, saving = false, draft = false
    const state = () => editor.state
    const node = id => state().nodes.find(n => n.id === id)
    const label = (item, list) => list.some(other => other !== item && other.name === item.name) ?
        "#" + item.id + " · " + item.name : item.name
    const selected = () => node(state().selected)
    const editing = () => state().status.mode === "Editing"
    const scene = () => state().files.find(f => f.id === state().active)
    const input = levelInput({get: () => editor, selected, send, edit, flush, render, warn, save, close, frameUpdate,
        blocked: () => saving})
    const templates = levelTemplates({get: () => editor, selected, send, edit, flush, ask, beginOpen, tell, pending: () => draft})
    const takes = levelTakes({get: () => editor, engine: () => engine, beginOpen, warn, tell})
    const checks = levelChecks({get: () => editor, takes, beginOpen, flush, tell, warn,
        // A recording is not an edit. Leave the inspector and its draft alone.
        edited: () => {
            beginOpen()
            savedBadge()
            checks.render()
        },
        accept: async (items, failing, uncovered) => {
            beginOpen()
            if ((failing || uncovered) && await ask(failing ? "Accept with failing playtests?" : "Accept without a playtest?",
                "Studio saves the edits." + (failing ? " It keeps " + (failing === 1 ? "the failing recording" :
                    "the " + failing + " failing recordings") + " unchanged." : "") +
                (uncovered ? " No playtest covers " + uncovered + "." : ""), "Accept & save") === null) return
            await save(false, items)
        },
        revert: () => { if (send("Revert")) tell("Back to the saved project. Undo restores your edits.") }})
    const unsaved = () => state().dirty || checks.dirty
    function tell(text, error = false) {
        const box = el("lvNotice")
        clearTimeout(timer)
        box.textContent = text
        box.classList.toggle("error", error)
        box.hidden = false
        timer = setTimeout(() => { box.hidden = true }, error ? 6000 : 2400)
    }
    function warn(error) {
        if (!desk.open) return failure(error)
        tell(error.message, true)
    }
    function dispatch(operation) {
        if (saving) return false
        beginOpen()
        try {
            operation()
            el("lvNotice").hidden = true
            input.cancel()
            render()
            return true
        } catch (error) { warn(error); return false }
    }
    // Only these commands change the project that a check answered for.
    const rewrites = action => ["Undo", "Redo", "Revert"].includes(action) || Boolean(action.Apply)
    function send(action) {
        return dispatch(() => {
            editor.send(action)
            if (rewrites(action)) checks.clear()
        })
    }
    function edit(op, at) {
        return dispatch(() => {
            editor.edit(op, at)
            if (editing()) checks.clear()
        })
    }
    function symbol(name) {
        const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg")
        const use = document.createElementNS(svg.namespaceURI, "use")
        use.setAttribute("href", "#" + name)
        svg.setAttribute("aria-hidden", "true")
        svg.append(use)
        return svg
    }
    function icon(kind) {
        const canvas = make("canvas")
        canvas.width = canvas.height = 48
        canvas.setAttribute("aria-hidden", "true")
        canvas.getContext("2d").putImageData(icons.get(kind), 0, 0)
        return canvas
    }
    function buildPalette() {
        const {width, height, tools} = editor.catalogue
        frame.width = width
        frame.height = height
        image = context.createImageData(width, height)
        const atlas = make("canvas")
        atlas.width = width
        atlas.height = height
        const art = atlas.getContext("2d", {willReadFrequently: true})
        editor.paint(image.data, true)
        art.putImageData(image, 0, 0)
        const tray = el("lvPalette")
        tray.replaceChildren()
        tools.forEach((item, index) => {
            icons.set(item.kind, art.getImageData(index*64+8, 8, 48, 48))
            const button = make("button")
            button.append(icon(item.kind), make("span", item.kind))
            button.dataset.kind = item.kind
            button.title = item.hint
            button.onclick = () => input.arm(item)
            tray.append(button)
        })
    }
    function revealSelection(list, scroll) {
        list.scrollTop = scroll
        const current = list.querySelector('[aria-pressed="true"]')
        if (current && list.scrollHeight > list.clientHeight) {
            const r = current.getBoundingClientRect(), b = list.getBoundingClientRect()
            if (r.bottom > b.bottom) list.scrollTop += r.bottom-b.bottom
            if (r.top < b.top) list.scrollTop -= b.top-r.top
        }
    }
    function files() {
        const list = el("lvScenes")
        const scroll = list.scrollTop
        list.replaceChildren()
        for (const file of state().files) {
            const button = make("button")
            button.className = "lvEntry flat"
            button.title = file.name + " · " + file.count + " objects · Scene #" + file.id
            button.setAttribute("aria-pressed", String(file.id === state().active))
            button.append(symbol("levelIcon"), make("span", label(file, state().files)))
            if (file.id === state().start) button.append(make("small", "Start"))
            button.disabled = !editing()
            button.onclick = () => {
                if (flush() && send({Scene: {id: file.id}})) el("lvFileActions").open = false
            }
            list.append(button)
        }
        revealSelection(list, scroll)
        el("lvDeleteScene").disabled = state().files.length < 2
        el("lvSetStart").disabled = state().active === state().start
        el("lvFileActions").hidden = !editing()
    }
    function tree() {
        const list = el("lvNodes"), {nodes, selected: id} = state()
        const scroll = list.scrollTop
        const active = document.activeElement
        const restore = list.contains(active) ? active.dataset.focus : null
        list.replaceChildren()
        el("lvCount").textContent = nodes.length
        el("lvOrderHint").hidden = nodes.length < 2
        if (!nodes.length) list.append(make("p", "Place a player to start building this scene."))
        let hiddenBelow = Infinity
        for (const n of nodes) {
            if (n.depth > hiddenBelow) continue
            hiddenBelow = Infinity
            const row = make("div")
            row.className = "lvRow"
            row.style.setProperty("--depth", n.depth)
            const group = n.kind === "Group"
            const button = make("button")
            button.className = "flat lvEntry"
            button.dataset.focus = "node" + n.id
            button.dataset.group = group
            button.setAttribute("aria-pressed", String(n.id === id))
            button.title = n.name + " · " + n.kind + " #" + n.id
            button.append(group ? symbol("folder") : icon(n.kind), make("span", label(n, nodes)))
            if (group) {
                const fold = make("button")
                fold.dataset.focus = "fold" + n.id
                fold.className = "flat lvFold"
                fold.setAttribute("aria-label", (folded.has(n.id) ? "Expand " : "Collapse ") + n.name)
                fold.setAttribute("aria-expanded", String(!folded.has(n.id)))
                fold.append(symbol("down"))
                if (folded.has(n.id)) hiddenBelow = n.depth
                fold.onclick = () => {
                    if (folded.has(n.id)) folded.delete(n.id)
                    else folded.add(n.id)
                    tree()
                }
                row.append(fold)
            }
            if (n.taken) button.append(make("small", "Taken"))
            if (n.locked) button.append(make("small", "Locked"))
            button.onclick = () => {
                input.pause()
                if (flush()) send({Select: {id: n.id}})
            }
            row.append(button)
            list.append(row)
        }
        if (restore) list.querySelector('[data-focus="' + restore + '"]')?.focus({preventScroll: true})
        revealSelection(list, scroll)
    }
    function fields(rect) {
        for (const key of coords) el("lv" + key).value = rect[key.toLowerCase()]
    }
    function pending(value) {
        draft = value
        el("lvReset").disabled = el("lvUpdate").disabled = !draft
    }
    function inspect() {
        pending(false)
        const n = selected(), author = editing(), paused = state().status.mode === "Paused"
        el("lvActions").hidden = !n || !author
        el("lvDuplicate").disabled = el("lvDelete").disabled = !n || !author
        el("lvId").textContent = n ? "#" + n.id : ""
        el("lvInspectorHint").textContent = ""
        form.hidden = Boolean(!n)
        el("lvEmpty").hidden = Boolean(n)
        if (!n) {
            el("lvEmpty").textContent = state().nodes.length ? "Select an object in the scene or the object list." :
                "Start with a player. Add walls, crystals and a gate to make a playable level."
            return
        }
        const group = n.kind === "Group"
        el("lvIcon").hidden = group
        if (!group) el("lvIcon").getContext("2d").putImageData(icons.get(n.kind), 0, 0)
        el("lvKind").textContent = n.locked ? "Locked gate" : n.kind
        el("lvLive").textContent = author ? "" : n.taken ? "Collected" : "Live"
        el("lvLabel").value = n.name
        el("lvLabel").readOnly = !author
        const parent = el("lvParent")
        el("lvParentField").hidden = !author
        parent.replaceChildren(new Option("Scene root", 0))
        for (const id of state().parents) parent.append(new Option(node(id).name + " · #" + id, id))
        parent.value = n.parent
        el("lvTransform").hidden = el("lvTransform").disabled = !n.rect
        if (n.rect) {
            fields(n.rect)
            for (const key of coords)
                el("lv"+key).readOnly = !(author || paused) || (key.length > 1 && !n.sizable)
        }
        form.querySelector(".lvSubmit").hidden = !author && (!paused || !n.rect)
        el("lvUpdate").textContent = author ? "Update object" : "Try transform"
        el("lvUp").disabled = !n.up
        el("lvDown").disabled = !n.down
        el("lvInspectorHint").textContent = group ?
            "Choose this group in an object’s Group field. Move a group to move all of its children." :
            editor.catalogue.tools.find(t => t.kind === n.kind).hint
    }
    function flush() {
        if (!draft) return true
        if (!form.reportValidity()) return false
        const n = selected()
        const rect = n.rect && Object.fromEntries(coords.map(k => [k.toLowerCase(), el("lv"+k).valueAsNumber]))
        const name = el("lvLabel").value.trim(), parent = Number(el("lvParent").value)
        if (name === n.name && parent === n.parent) {
            // Let Blood apply the current grid before deciding whether the
            // draft needs a command. An invalid preview still needs refusal.
            let target
            try { target = rect && editor.preview({Transform: {id: n.id, rect}}) }
            catch (error) { warn(error); return false }
            if (!rect || (target && Object.keys(rect).every(k => target[k] === n.rect[k]))) {
                el("lvNotice").hidden = true
                inspect()
                return true
            }
        }
        return edit(editing() ? {Inspect: {id: n.id, name, rect, parent}} : {Transform: {id: n.id, rect}})
    }
    form.oninput = () => { pending(true); beginOpen() }
    form.onsubmit = event => { event.preventDefault(); flush() }
    form.onreset = event => { event.preventDefault(); inspect() }
    function checkedFields() {
        const rows = el("lvChoices").children
        return state().changes.filter((_,i) => rows[i].firstChild.checked).map(c => c.key)
    }
    function keep() {
        const {changes, status} = state()
        const choices = el("lvChoices")
        choices.replaceChildren()
        el("lvKeep").hidden = editing()
        el("lvApply").disabled = true
        const hint = el("lvKeepHint")
        const instruction = state().linked ? "Check fields to preview changes to linked copies." :
            "Only checked fields will enter the project. All other live changes will be discarded."
        hint.textContent = status.mode === "Playing" ? "Pause to compare positions and sizes." :
            changes.length ? instruction : "No transform changes yet. Move or resize an object while paused."
        function preview() {
            const fields = checkedFields()
            el("lvApply").disabled = !fields.length
            if (!state().linked) return
            hint.textContent = instruction
            if (!fields.length) return
            el("lvApply").disabled = true
            try {
                const effects = editor.effects(fields)
                if (!effects) {
                    hint.textContent = "Cannot keep this combination. Check bounds and player starts in linked scenes."
                    return
                }
                const {changes: extra, pins} = effects
                hint.textContent = extra.length ? "Other fields that will change in linked copies · " +
                    extra.map(item => label(state().files.find(f => f.id === item.scene), state().files) +
                        " × " + item.fields).join(", ") : "No other fields will change."
                if (pins.length) {
                    hint.textContent += " New local fields · " +
                        pins.map(pin => "#" + pin.id + " " + pin.key).join(", ") + "."
                }
                el("lvApply").disabled = false
            } catch (error) { warn(error) }
        }
        for (const change of changes) {
            const row = make("label"), check = make("input")
            check.type = "checkbox"
            check.onchange = preview
            row.append(check, make("span", label(node(change.key.id), state().nodes) + " · " + change.key.field),
                make("b", change.before + " → " + change.after))
            choices.append(row)
        }
    }
    on("lvApply", () => {
        if (draft) { tell("Try the transform first, then choose the fields to keep.", true); return }
        const fields = checkedFields()
        if (send({Apply: {fields}})) tell("Selected fields applied. Undo restores the project.")
    })
    function frameUpdate(previous) {
        editor.paint(image.data)
        context.putImageData(image, 0, 0)
        const s = state().status
        if (s.mode === "Editing") return
        el("lvTick").textContent = "Tick " + s.tick
        const n = selected()
        if (n?.rect && (n.id === s.player || n.kind === "Group")) fields(n.rect)
        if (previous && previous.status.collected !== s.collected) {
            if (n?.taken) el("lvLive").textContent = "Collected"
            // Play keeps the same rows. Leave focus, folds and scroll alone.
            // A folded row gets its badge from tree() when opened.
            state().nodes.forEach((item, i) => {
                if (item.taken && !previous.nodes[i].taken)
                    el("lvNodes").querySelector('[data-focus="node' + item.id + '"]')?.append(make("small", "Taken"))
            })
        }
        const crystals = s.total === 1 ? " crystal" : " crystals"
        el("lvScore").textContent = s.collected + " / " + s.total + crystals
        el("lvFalls").textContent = "Resets " + s.falls
        el("lvGate").textContent = s.gate === "Absent" ? "No gate" : "Gate " + s.gate.toLowerCase()
        if (s.mode === "Won") el("lvTime").textContent =
            s.tick + (s.tick === 1 ? " tick · " : " ticks · ") + s.collected + crystals
    }
    function savedBadge() {
        el("lvSaved").textContent = unsaved() ? "Unsaved" : state().stored ? "Saved here" : "In memory"
        el("lvSaved").dataset.dirty = unsaved()
    }
    function render() {
        const s = state(), mode = s.status.mode, author = editing(), playing = mode === "Playing"
        desk.dataset.live = !author
        document.title = s.name + " · Scene builder · Framewake Studio"
        el("lvName").textContent = el("lvName").title = s.name
        savedBadge()
        el("lvScene").textContent = el("lvScene").title = label(scene(), s.files)
        el("lvMode").textContent = mode
        el("lvGrid").value = s.grid
        el("lvUndo").disabled = !s.undo
        el("lvRedo").disabled = !s.redo
        for (const id of ["New","Open","Copy","Download","Save","Group","Import","AddScene","Source"])
            el("lv"+id).disabled = !author
        desk.querySelector(".history").hidden = !author
        el("lvGrid").hidden = desk.querySelector("[for=lvGrid]").hidden = playing || mode === "Won"
        el("lvPlay").querySelector("span").textContent = playing ? "Pause" : author ? "Play" : mode === "Won" ? "Replay" : "Resume"
        el("lvPlay").querySelector("use").setAttribute("href", playing ? "#pauseIcon" : "#playIcon")
        el("lvTray").hidden = !author
        el("lvRun").hidden = el("lvStop").hidden = author
        el("lvPad").hidden = !playing
        el("lvStep").hidden = mode !== "Paused"
        el("lvWin").hidden = mode !== "Won"
        el("lvJump").lastElementChild.setAttribute("aria-controls", author ? "lvTray" : "lvKeep")
        el("lvJump").lastElementChild.textContent = author ? "Tools" : "Changes"
        for (let n = selected(); n?.parent; n = node(n.parent)) folded.delete(n.parent)
        files()
        tree()
        inspect()
        templates.render()
        takes.render()
        checks.render()
        keep()
        frameUpdate()
        input.show()
        input.syncLoop()
        if (desk.open && !desk.contains(document.activeElement) && !prompt.open && !picker.open)
            frame.focus({preventScroll: true})
    }
    function ask(title, note, confirm, value) {
        return new Promise(resolve => {
            const field = el("lvPromptText")
            el("lvPromptTitle").textContent = title
            el("lvPromptNote").textContent = note
            el("lvConfirm").textContent = confirm
            el("lvPromptLabel").hidden = field.disabled = value === undefined
            field.value = value ?? ""
            prompt.returnValue = ""
            prompt.onclose = () => resolve(prompt.returnValue === "accept" ? field.value.trim() : null)
            el("lvPromptForm").onsubmit = event => {
                event.preventDefault()
                if (!field.disabled && !field.value.trim()) return field.focus()
                prompt.close("accept")
            }
            prompt.showModal()
            if (!field.disabled) field.select()
            else el("lvPromptCancel").focus()
        })
    }
    on("lvPromptCancel", () => prompt.close())
    function install(candidate, kept) {
        const old = editor
        editor = candidate
        checks.reset(kept)
        folded.clear()
        for (const n of state().nodes) if (n.kind === "Group") folded.add(n.id)
        buildPalette()
        input.cancel()
        el("lvNotice").hidden = true
        el("lvFileActions").open = false
        el("lvTemplates").open = false
        el("lvFrom").replaceChildren()
        el("lvInto").replaceChildren()
        render()
        old?.close()
        desk.scrollTop = 0
        frame.focus({preventScroll: true})
    }
    async function replace(candidate, current, kept) {
        try {
            if (!current() || !desk.open) return
            if ((unsaved() || draft) && await ask("Replace this project?",
                "Unsaved edits to “" + state().name + "” will be lost. The saved files will stay unchanged.", "Replace") === null) return
            if (!current() || !desk.open) return
            install(candidate, kept)
        } finally {
            if (candidate !== editor) candidate.close()
        }
    }
    async function show(data, playtest = false) {
        if (player.live) return
        const current = beginOpen()
        player.pause()
        try {
            engine = (await projectsEngine()).levels
            if (!current() || player.live || document.querySelector("dialog[open]")) return
            player.pause()
            if (playtest) return takes.open(data)
            const candidate = data ? engine.open(data) : null
            previousTitle = document.title
            desk.showModal()
            if (!editor) install(candidate || engine.example())
            else {
                render()
                if (candidate) await replace(candidate, current)
            }
            frame.focus({preventScroll: true})
        } catch (error) { if (current()) warn(error) }
    }
    function close() {
        if (saving || (editing() && !flush())) return
        if (!editing()) input.stop()
        input.cancel()
        beginOpen()
        desk.close()
    }
    desk.onclose = () => {
        if (desk.open) return
        document.title = previousTitle
        if (document.activeElement === document.body) el("projectMenu").focus()
    }
    on("browseLevels", () => show())
    on("menuLevels", () => show())
    on("lvBack", close)
    window.addEventListener("beforeunload", event => {
        if (!editor || (!unsaved() && !draft)) return
        event.preventDefault()
        event.returnValue = true
    })
    on("lvNew", async () => {
        const current = beginOpen()
        const name = await ask("New project", "Start with one empty scene. Save here to reopen it in this browser.",
            "Create project", "Untitled")
        if (!name) return
        try { await replace(engine.create(name), current) } catch (error) { warn(error) }
    })
    async function save(copy = false, accepted) {
        if (saving || !editing() || !flush()) return
        beginOpen()
        let candidate = editor
        if (copy) {
            const name = await ask("Save a copy", "Save under a new name in this browser. The current file stays unchanged.",
                "Save copy", state().name.slice(0,34) + " copy")
            if (!name) return
            try { candidate = editor.fork(name) } catch (error) { warn(error); return }
        }
        // Do not let input or a late open replace the observed version
        // between the IndexedDB read and its completion notification.
        saving = true
        for (const part of desk.querySelectorAll("header, #lvLayout")) part.inert = true
        try {
            const record = checks.record()
            const items = accepted ?? record.items
            const version = await store.save(candidate, {items, version: copy ? 0 : record.version}, copy)
            if (candidate !== editor) install(candidate, {items, version})
            else {
                checks.saved(items, version)
                render()
            }
            tell("Saved in this browser. Download a copy for source control.")
        } catch (error) {
            if (candidate !== editor) candidate.close()
            warn(error)
        } finally {
            saving = false
            for (const part of desk.querySelectorAll("header, #lvLayout")) part.inert = false
            frame.focus({preventScroll: true})
        }
    }
    on("lvSave", () => save())
    on("lvCopy", () => save(true))
    function filename(id) {
        if (id) return "scene-" + id + ".fwscene.json"
        const stem = state().name.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"")
        return (stem || "framewake") + ".fwproject.json"
    }
    const sourceFile = id => id ? editor.sceneFile(id) : editor.projectFile()
    function exportFile(id) {
        if (!flush() || !editing()) return
        try {
            download(sourceFile(id), "application/json", filename(id))
            tell("Download started. Your local save is unchanged.")
        } catch (error) { warn(error) }
    }
    on("lvDownload", () => exportFile(0))
    on("lvGetScene", () => exportFile(state().active))
    const source = el("lvSourceDialog"), paths = el("lvPaths")
    function viewFile() {
        const data = sourceFile(Number(paths.value))
        el("lvText").textContent = new TextDecoder().decode(data)
        el("lvText").scrollTop = el("lvText").scrollLeft = 0
        el("lvSize").textContent = data.length + " bytes"
    }
    paths.onchange = viewFile
    on("lvSource", () => {
        if (!flush()) return
        beginOpen()
        paths.replaceChildren(new Option(filename(0), 0))
        for (const f of state().files) paths.append(new Option(filename(f.id) + " · " + f.name, f.id))
        viewFile()
        source.showModal()
    })
    on("lvSourceClose", () => source.close())
    on("lvSourceDownload", () => exportFile(Number(paths.value)))
    function browse(single) {
        beginOpen()
        const inputFile = el("lvFile")
        inputFile.value = ""
        inputFile.onchange = async () => {
            const file = inputFile.files[0]
            if (!file) return
            const current = beginOpen()
            try {
                if (file.size > LEVEL_FILE_LIMIT) throw new Error("Choose a file up to 1 MiB.")
                const bytes = new Uint8Array(await file.arrayBuffer())
                if (!current() || !desk.open) return
                if (single) {
                    const text = new TextDecoder("utf-8", {fatal: true}).decode(bytes)
                    if (!edit({Import: {file: text}})) tell("Cannot import this scene. Check its format, IDs and groups.", true)
                } else await replace(engine.open(bytes), current)
            } catch (error) { if (current()) warn(error) }
        }
        inputFile.click()
    }
    on("lvImport", () => { if (flush()) browse(true) })
    on("lvBrowse", () => { picker.close(); browse(false) })
    on("lvPickerClose", () => picker.close())
    on("lvExample", async () => {
        picker.close()
        try { await replace(engine.example(), beginOpen()) } catch (error) { warn(error) }
    })
    async function local(name) {
        picker.close()
        const current = beginOpen()
        try {
            const {file, kept} = await store.read(name)
            if (!current() || !desk.open) return
            if (typeof file !== "string") throw new Error("That save is no longer available.")
            const candidate = engine.open(file, true)
            if (candidate.state.name !== name) {
                candidate.close()
                throw new Error("The project name does not match this save.")
            }
            await replace(candidate, current, kept)
        } catch (error) { if (current()) warn(error) }
    }
    on("lvOpen", async () => {
        const current = beginOpen(), list = el("lvLocal")
        list.replaceChildren(make("p", "Reading local saves…"))
        picker.showModal()
        try {
            const names = await store.list()
            if (!picker.open || !current()) return
            list.replaceChildren()
            if (!names.length) list.append(make("p", "No local projects yet. Choose Save here to keep a project on this device."))
            for (const name of names) {
                const button = make("button", name)
                button.onclick = () => local(name)
                list.append(button)
            }
        } catch (error) { if (current()) list.replaceChildren(make("p", error.message)) }
    })
    on("lvAddScene", async () => {
        if (!flush()) return
        beginOpen()
        const name = await ask("Add scene", "The new scene will be empty.", "Add scene", "Scene " + (state().files.length+1))
        if (name) edit({AddScene: {name}})
    })
    on("lvRenameScene", async () => {
        if (!flush()) return
        beginOpen()
        const name = await ask("Rename scene", "References keep the same scene ID.", "Rename", scene().name)
        if (name && name !== scene().name) edit({RenameScene: {name}})
    })
    on("lvDeleteScene", async () => {
        if (!flush()) return
        beginOpen()
        if (await ask("Delete “" + scene().name + "”?", "This removes the scene and its objects. Undo restores them.", "Delete scene") !== null)
            edit("DeleteScene")
    })
    on("lvSetStart", () => { if (flush()) edit("StartScene") })
    on("lvGroup", () => {
        if (flush() && edit({Add: {kind: "Group", x: 0, y: 0, parent: 0}}))
            tell("Group added. Choose it in another object’s Group field.")
    })
    for (const [id,down] of [["lvUp",false],["lvDown",true]])
        on(id, () => { if (flush()) edit({Order: {id: state().selected, down}}) })
    on("lvDuplicate", () => { if (flush()) edit({Duplicate: {id: state().selected}}) })
    on("lvDelete", () => {
        if (edit({Delete: {id: state().selected}})) tell("Deleted. Undo restores the whole branch.")
    })
    on("lvUndo", () => send("Undo"))
    on("lvRedo", () => send("Redo"))
    el("lvGrid").onchange = event => {
        const size = Number(event.target.value)
        if (!flush() || !send({Grid: {size}})) el("lvGrid").value = state().grid
    }
    for (const button of el("lvJump").children) {
        button.onclick = () => {
            const panel = el(button.getAttribute("aria-controls"))
            panel.focus({preventScroll: true})
            panel.scrollIntoView({block: "start"})
        }
    }
    new ResizeObserver(() => {
        desk.style.setProperty("--lv-monitor", el("lvMonitor").offsetHeight + 8 + "px")
    }).observe(el("lvMonitor"))
    return show
}
