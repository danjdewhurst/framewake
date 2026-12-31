// Only the example picker knows Watchpost. Everything below the picker
// uses the declarations, typed values and explicit edges in the report.
function setupCauses(editor, beginOpen) {
    const dialog = el("causeDialog"), picker = el("causeExample"), file = el("causeFile")
    const status = el("causeStatus"), records = el("causeRecords"), steps = el("causeSteps")
    const filter = el("causeFilter")
    const examples = {hit: ["hit"], duck: ["duck"], short: ["hit", 7], late: ["hit", 64, 6]}
    let reader, current, selected, changesOnly, request = 0
    const history = []
    const value = typed => {
        const raw = Object.values(typed)[0][0]
        if (typed.Asset) return raw.project + "/" + raw.id + " rev " + raw.revision
        return String(raw)
    }
    function describe(entry) {
        const {output, before} = entry
        const id = output.entity
        const subject = current.report.subjects.find(s => s.id.birth_run === id.birth_run && s.id.serial === id.serial)
        const field = subject.fields.find(f => f.id === output.field)
        const system = current.systems.get(entry.system)
        const result = (before ? value(before) + " → " : "") + value(output.value) + (field.unit ? " " + field.unit : "")
        return {subject, field, system, result}
    }
    function choice(entry, related = false) {
        const {subject, field, result, system} = describe(entry)
        const button = make("button")
        button.dataset.sequence = entry.sequence
        button.dataset.evidence = entry.evidence
        button.append(make("small", "#" + entry.sequence + " · Tick " + entry.tick + " · " + system.name),
            make("span", subject.name + " · " + field.name), make("strong", result))
        if (entry.evidence === "Inferred") button.append(make("em", "Inferred"))
        button.onclick = () => {
            if (related) follow(entry)
            else {
                history.length = 0
                select(entry)
                if (matchMedia("(max-width: 720px)").matches) focusChain()
            }
        }
        return button
    }
    function list(changes) {
        changesOnly = changes
        setPressed("causeChanges", changes)
        setPressed("causeAll", !changes)
        const rows = changes ? current.changes : current.report.entries
        const query = filter.value.trim().toLowerCase()
        const entries = query ? rows.filter(entry => {
            const {subject, field, system} = describe(entry)
            if (query.startsWith("#")) return query === "#" + entry.sequence
            if (query === subject.id.birth_run + "/" + subject.id.serial) return true
            return [subject.name, field.component, field.name, system.name].some(name => name.toLowerCase().includes(query))
        }) : rows
        records.replaceChildren(...entries.map(entry => choice(entry)))
        return entries
    }
    function select(entry) {
        selected = entry
        for (const button of records.children)
            button.setAttribute("aria-pressed", String(Number(button.dataset.sequence) === entry?.sequence))
        const back = el("causeBack")
        back.hidden = !history.length
        if (!back.hidden) back.textContent = "← Back to #" + history.at(-1).entry.sequence
        const notes = el("causeInference")
        notes.replaceChildren()
        steps.replaceChildren()
        el("causeTitle").textContent = entry ? "Trace back from #" + entry.sequence : "Cause chain"
        if (!entry) {
            const query = filter.value.trim()
            const gone = /^#[1-9]\d*$/.test(query) && Number(query.slice(1)) <= current.report.evicted
            steps.append(make("li", gone ? "Cause " + query + " was evicted."
                : query ? "No matching decisions in this view."
                : "No decisions were recorded in this interval."))
            return
        }
        for (const item of current.report.entries) {
            if (item.evidence !== "Inferred" || item.parent.Recorded?.[0] !== entry.sequence) continue
            if (!notes.childElementCount) notes.append(make("h3", "Inference linked to #" + entry.sequence))
            notes.append(choice(item, true))
        }
        // Blood checks that each edge points backward inside this report.
        // Never substitute the previous event for a missing parent.
        let item = entry
        for (;;) {
            const {subject, field, system, result} = describe(item)
            const step = make("li"), heading = make("div"), line = make("div"), inputs = make("dl")
            step.dataset.sequence = item.sequence
            step.dataset.evidence = item.evidence
            heading.className = "causeStepTitle"
            const name = "#" + item.sequence + " " + system.name
            const start = make(item === entry ? "strong" : "button", name)
            if (item !== entry) {
                const target = item
                start.title = "Trace back from #" + item.sequence
                start.onclick = () => follow(target)
            }
            heading.append(start, make("small", "Tick " + item.tick), make("em", item.evidence))
            const key = subject.id.birth_run + "/" + subject.id.serial
            line.className = "causeOutput"
            line.append(make("span", subject.name + " (" + key + ") · " + field.component + " / " + field.name),
                make("strong", result))
            step.append(heading, line)
            for (const [index, input] of item.inputs.entries()) {
                const pair = make("div")
                pair.append(make("dt", system.inputs[index].name), make("dd", value(input)))
                inputs.append(pair)
            }
            if (inputs.childElementCount) step.append(inputs)
            if (system.rule) step.append(make("p", "Rule · " + system.rule))
            steps.append(step)
            const {parent} = item
            if (parent.Recorded) {
                item = current.report.entries[parent.Recorded[0] - current.report.evicted - 1]
                continue
            }
            const end = make("li")
            end.className = "causeEnd"
            if (parent === "Root") end.textContent = "Origin of this chain"
            else {
                end.classList.add("gap")
                end.textContent = parent.Evicted ? "Cause #" + parent.Evicted[0] + " was evicted."
                    : "Cause missing. The earlier decision was not recorded."
            }
            steps.append(end)
            break
        }
        steps.scrollTop = 0
    }
    function focusChain() {
        const title = el("causeTitle")
        title.focus({preventScroll: true})
        title.scrollIntoView({block: "start"})
    }
    function navigate(entry, changes, query = "") {
        if (changes !== changesOnly || query !== filter.value) {
            filter.value = query
            list(changes)
        }
        select(entry)
        const active = records.querySelector('[aria-pressed="true"]')
        active?.scrollIntoView({block: "nearest"})
        focusChain()
    }
    function follow(entry) {
        // Visiting an inference and its supporting write can form a loop.
        const prior = history.findIndex(item => item.entry === entry)
        if (prior >= 0) {
            const [back] = history.splice(prior)
            return navigate(entry, back.changesOnly, back.query)
        }
        history.push({entry: selected, changesOnly, query: filter.value})
        navigate(entry, false)
    }
    on("causeBack", () => {
        const prior = history.pop()
        if (prior) navigate(prior.entry, prior.changesOnly, prior.query)
    })
    function refresh(changes) {
        history.length = 0
        const entries = list(changes)
        select(entries.includes(selected) ? selected : entries[0])
        records.querySelector('[aria-pressed="true"]')?.scrollIntoView({block: "nearest"})
    }
    on("causeChanges", () => refresh(true))
    on("causeAll", () => refresh(false))
    filter.oninput = () => refresh(changesOnly)
    function show(read, source) {
        const {report, replayed} = read
        const {entries, origin, end, evicted} = report
        const changes = entries.filter(e => e.evidence === "Observed" && e.before && value(e.before) !== value(e.output.value))
        // The ID identifies a producer. Imported labels can repeat.
        const systems = new Map()
        for (const system of report.systems) {
            const duplicate = report.systems.some(s => s.id !== system.id && s.name === system.name)
            const name = duplicate ? system.name + " (" + system.id + ")" : system.name
            systems.set(system.id, {...system, name})
        }
        current = {...read, changes, source, systems}
        history.length = 0
        picker.value = source
        filter.value = ""
        const range = end > origin.boundary ? "Ticks " + origin.boundary + "–" + (end - 1) : "Empty interval"
        const provenance = replayed ? "Replayed here" : "Imported " + report.capture.toLowerCase() + " trace · unverified"
        const info = el("causeInfo")
        info.textContent = [report.name, provenance, "Run " + origin.run, range].join(" · ")
        if (evicted) info.append(make("strong", " · " + evicted + " evicted"))
        el("causeChanges").textContent = "Changes · " + changes.length
        el("causeChanges").disabled = !changes.length
        el("causeAll").textContent = "All · " + entries.length
        el("causeContents").hidden = false
        el("causeSave").disabled = false
        const items = list(changes.length > 0)
        select(changes.length ? items[0] : items.at(-1))
        records.scrollTop = changes.length ? 0 : records.scrollHeight
        dialog.scrollTop = 0
        status.textContent = ""
    }
    async function load(source, item) {
        const attempt = ++request
        status.textContent = "Reading trace…"
        try {
            if (item && item.size > 262144) throw new Error("Trace files can be at most 262,144 bytes.")
            reader ??= createCauseReader(studioBytes(el("causeEngine").textContent)).catch(error => {
                reader = null
                throw error
            })
            const read = await reader
            const args = item ? [new Uint8Array(await item.arrayBuffer())] : examples[source]
            if (request === attempt && dialog.open) show(read(...args), source)
        } catch (error) {
            if (request !== attempt) return
            picker.value = current?.source ?? "hit"
            status.textContent = error.message
        }
    }
    on("causeOpen", () => {
        if (editor.player.live) return
        beginOpen()
        editor.player.pause()
        dialog.showModal()
        if (!current) load("hit")
    })
    dialog.onclose = () => {
        request++
        status.textContent = ""
        picker.value = current?.source ?? "hit"
        el("projectMenu").focus({preventScroll: true})
    }
    picker.onchange = () => load(picker.value)
    on("causeLoad", () => { file.value = ""; file.click() })
    file.onchange = () => { if (file.files[0]) load("file", file.files[0]) }
    on("causeSave", () => download(current.text, "application/json", "causes.json"))
}
