// The same Blood code validates the project and assembles the archive or
// HTML in both interfaces. A kit contains data, never a plug-in for Studio.
function setupProfiles(player, beginOpen) {
    const dialog = el("profileDialog"), file = el("profileFile"), picker = el("profileSelect")
    const target = el("profileTarget"), name = el("profileName"), budget = el("profileBudget")
    const first = el("profileStart"), preferred = new WeakMap()
    const output = el("profileExport"), save = el("profileSave"), status = el("profileStatus")
    const encoder = new TextEncoder(), decoder = new TextDecoder("utf-8", {fatal: true})
    const empty = new Uint8Array(), projectLimit = 65536, kitLimit = 32 * 1024 * 1024
    let module, project, index = 0, kit = empty, serial = 0, busy = false, keepProject = false

    // Each invocation owns its memory. Loading or exporting a kit cannot
    // grow the engine memory or invalidate a paused project's pixel views.
    async function run(json, inputs = empty, preset = "") {
        if (!module) module = await WebAssembly.compile(studioBytes(el("profileWasm").textContent))
        const api = (await WebAssembly.instantiate(module)).exports
        api.__wasm_call_ctors()
        const key = encoder.encode(preset)
        const capacity = preset ? 24 * 1024 * 1024 : projectLimit * 2
        const size = json.length + inputs.length + key.length
        const ptr = api.blood_alloc(size + capacity, 16) >>> 0
        if (!ptr) throw new Error("Cannot allocate the export buffer.")
        const src = new Uint8Array(api.memory.buffer, ptr, size)
        src.set(json)
        src.set(inputs, json.length)
        src.set(key, json.length + inputs.length)
        const n = api.fw_profile_pack(ptr, json.length, ptr + json.length, inputs.length,
            ptr + size - key.length, key.length, ptr + size, capacity)
        if (!n || Math.abs(n) > capacity) throw new Error("Check the project or export size.")
        const result = new Uint8Array(api.memory.buffer, ptr + size, Math.abs(n))
        if (n < 0) throw new Error(decoder.decode(result))
        return result.slice()
    }
    function report(text, error = false) {
        status.textContent = text
        status.classList.toggle("error", error)
    }
    function controls() {
        output.disabled = busy || !kit.length || !project
        save.disabled = busy || !project
        el("profileFields").inert = busy || !project
        el("profileCopy").disabled = !project || project.presets.length >= 16
        el("profileHelp").hidden = !!kit.length
        el("profileDebug").hidden = target.value === "html" || !el("profileSymbols").checked
        el("profileKit").textContent = kit.length ? "Local build kit · " + (kit.length / 1048576).toFixed(1) + " MiB" : "Project settings only"
        output.textContent = target.value === "html" ? "Export HTML" : "Export TAR"
    }
    function showFirst(p) {
        // Remember the choice per preset while its level set is unchecked.
        // Only included games belong in the saved project, in play order.
        if (p.assets.length && !preferred.has(p)) preferred.set(p, p.assets[0])
        first.value = p.assets[0] ?? ""
        first.disabled = p.assets.length < 2
    }
    // The project format has no list of games. Offer the built-in pair when
    // a preset uses either one, and every other game that a preset names.
    const labels = {mote: "Mote", crossing: "Crossing"}
    function showGames() {
        const names = new Set(project.presets.flatMap(p => p.assets))
        if (!names.size || names.has("mote") || names.has("crossing")) for (const name in labels) names.add(name)
        const ordered = [...names].sort((a, b) => Object.hasOwn(labels, b) - Object.hasOwn(labels, a))
        const title = name => Object.hasOwn(labels, name) ? labels[name] : name
        el("profileGames").replaceChildren(...ordered.map(name => {
            const label = make("label"), box = make("input")
            box.type = "checkbox"
            box.name = "assets"
            box.value = name
            label.append(box, title(name))
            return label
        }))
        const none = new Option("None", "")
        none.disabled = none.hidden = true
        first.replaceChildren(none, ...ordered.map(name => new Option(title(name), name)))
    }
    function render() {
        const p = project.presets[index]
        el("profileTitle").textContent = project.title
        picker.replaceChildren(...project.presets.map((item, i) => new Option(item.name, i)))
        picker.selectedIndex = index
        name.value = p.name
        target.value = p.target
        budget.value = p.budget
        showFirst(p)
        el("profileSymbols").checked = p.symbols
        const notices = el("profileNotices")
        notices.replaceChildren()
        for (const credit of project.credits) {
            const label = make("label"), box = make("input")
            box.type = "checkbox"
            box.name = "notices"
            box.value = credit.name
            label.title = credit.text
            label.append(box, credit.name)
            notices.append(label)
        }
        if (!project.credits.length) notices.append(make("p", "No extra notices"))
        for (const box of dialog.querySelectorAll("input[name]")) {
            box.checked = p[box.name].includes(box.value)
            box.disabled = box.value === "controls" && box.name === "features" && p.target === "headless"
        }
        controls()
    }
    function change() {
        ++serial
        report(kit.length ? "Ready to export with this kit." : "Open a kit to enable export.")
        controls()
    }
    function edit(event) {
        const input = event.target
        if (!project || input === picker) return
        const p = project.presets[index]
        keepProject = true
        if (input === target) {
            p.target = target.value
            if (p.target === "headless") p.features = p.features.filter(value => value !== "controls")
            render()
        } else if (input === name) {
            p.name = name.value
            picker.options[index].textContent = p.name
        } else if (input === first) {
            preferred.set(p, first.value)
            p.assets = [first.value, ...p.assets.filter(game => game !== first.value)]
        } else if (input === budget) p.budget = budget.valueAsNumber
        else if (input === el("profileSymbols")) p.symbols = input.checked
        else if (input.name) {
            const items = p[input.name]
            if (!input.checked) p[input.name] = items.filter(value => value !== input.value)
            else if (input.name === "assets" && preferred.get(p) === input.value) items.unshift(input.value)
            else items.push(input.value)
            if (input.name === "assets") showFirst(p)
        }
        change()
    }
    el("profileFields").addEventListener("input", edit)
    picker.onchange = () => { index = picker.selectedIndex; render(); change() }
    on("profileCopy", () => {
        keepProject = true
        const p = structuredClone(project.presets[index])
        let n = 1
        while (project.presets.some(item => item.name === "copy-" + n)) ++n
        p.name = "copy-" + n
        index = project.presets.push(p) - 1
        render()
        change()
        name.select()
    })

    async function action(message, operation) {
        const request = ++serial
        const current = () => dialog.open && request === serial
        report(message)
        busy = true
        controls()
        try { await operation(current) }
        catch (error) { if (current()) report(error.message, true) }
        finally { if (current()) { busy = false; controls() } }
    }
    async function install(data, source, current) {
        const isKit = source === "kit"
        if (!data.length) throw new Error("Choose a nonempty file.")
        const bytes = isKit ? await run(empty, data) : await run(data)
        if (!current()) return
        // Opening compiler products must never discard a project the user
        // opened or edited before picking the kit.
        const loaded = JSON.parse(decoder.decode(bytes))
        if (isKit) {
            kit = data
            if (keepProject) {
                report("Build kit loaded. Kept the current project and edits.")
                return
            }
        }
        project = loaded
        keepProject = source === "project"
        index = 0
        showGames()
        render()
        report(kit.length ? "Choose a preset to export." : "Open a kit to enable export.")
    }
    function choose(isKit) {
        file.value = ""
        file.accept = isKit ? ".fwkit" : ".json,application/json"
        file.onchange = () => {
            const item = file.files[0]
            if (!item) return
            action("Reading locally…", async current => {
                if (item.size > (isKit ? kitLimit : projectLimit))
                    throw new Error(isKit ? "Kit exceeds 32 MiB." : "Project exceeds 64 KiB.")
                await install(new Uint8Array(await item.arrayBuffer()), isKit ? "kit" : "project", current)
            })
        }
        file.click()
    }
    on("profileLoad", () => choose(false))
    on("profileImport", () => choose(true))
    on("profileOpen", () => {
        player.pause()
        beginOpen()
        dialog.showModal()
        if (!project) action("Opening presets…", current => install(studioBytes(el("profileSample").textContent), "sample", current))
        else { render(); change() }
    })
    dialog.onclose = () => { ++serial; busy = false; el("exportMenu").focus() }
    on("profileSave", () => action("Validating project…", async current => {
        const json = await run(encoder.encode(JSON.stringify(project)))
        if (!current()) return
        download(json, "application/json", "project.json")
        report("Project download started.")
    }))
    on("profileExport", () => action("Packing locally…", async current => {
        const p = project.presets[index]
        if (!p.name) throw new Error("Enter a preset name.")
        const bytes = await run(encoder.encode(JSON.stringify(project)), kit, p.name)
        if (!current()) return
        const html = p.target === "html"
        const fileName = p.name + (html ? ".html" : ".tar")
        download(bytes, html ? "text/html" : "application/x-tar", fileName)
        report(fileName + " · " + bytes.length.toLocaleString("en-US") + " bytes")
    }))
}
