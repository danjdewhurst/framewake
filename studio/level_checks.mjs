// Keep playtests with the open project and compare them with its edits.
// Blood decides what changed and what fails. This view owns the list and the
// last answer. An edit discards the answer, never the recordings.
function levelChecks({get, takes, beginOpen, flush, edited, accept, revert, tell, warn}) {
    const limit = 32, panel = el("lvChecks"), list = el("lvCheckList"), file = el("lvCheckFile")
    let items = [], version = 0, changed = false, answer = null
    const names = new Map()
    const plural = (n, word) => n + " " + word + (n === 1 ? "" : "s")
    const same = (a, b) => a.length === b.length && a.every((byte, i) => byte === b[i])
    const object = id => names.has(id) ? names.get(id) + " #" + id : "#" + id
    const objects = ids => ids.map(object).join(", ") || "none"
    const place = o => o.won ? "won at tick " + o.tick : "tick " + o.tick + " at X " + o.x + " Y " + o.y
    function clear() {
        answer?.review.close()
        answer = null
    }
    function reset(record = {items: [], version: 0}) {
        clear()
        items = record.items
        version = record.version
        changed = false
        el("lvCheckAll").checked = false
    }
    function add(name, data) {
        if (items.length === limit) throw new Error("A project can keep 32 playtests. Remove one first.")
        const stem = name.slice(0, 40).trim() || "Playtest"
        let title = stem
        for (let n = 2; items.some(item => item.name === title); n++) title = stem + " " + n
        clear()
        items = [...items, {name: title, data}]
        changed = true
        return title
    }
    function describe(c) {
        const lines = []
        if (c.reason === "Scene") lines.push("The saved or the edited project has no scene #" + c.scene + " of this recording.")
        else if (c.reason === "Player") lines.push("The recorded player is not in this scene.")
        else if (c.reason === "File") lines.push("This recording cannot be read.")
        else if (c.reason === "Start") lines.push("The player cannot start here. Move the wall or thorns.")
        else if (c.verdict === "Unaffected") lines.push("Recorded on this version of the scene.")
        else if (c.verdict === "Same") lines.push((c.collision ? "" : "No collision edits. ") +
            "All " + c.compared + " boundaries match.")
        else {
            const {contact} = c
            if (c.first !== null && c.first !== contact?.boundary) lines.push("First change at boundary " + c.first + ".")
            if (contact) lines.push("Contact changes at boundary " + contact.boundary + ". " +
                [["x", "X stop"], ["y", "Y stop"], ["thorns", "Thorns"], ["crystal", "Crystal"], ["gate", "Gate"]]
                    .filter(([key]) => String(contact.before[key]) !== String(contact.after[key]))
                    .map(([key, title]) => title + " · " + objects(contact.before[key]) + " → " + objects(contact.after[key]))
                    .join(". ") + ".")
            lines.push("Before · " + place(c.before) + ". After · " + place(c.after) + ".")
        }
        if (c.outdated) lines.push("Recorded before the last save.")
        return lines.join(" ")
    }
    function row(item, check) {
        const box = make("div"), head = make("div"), tools = make("div")
        box.className = "lvCheck"
        head.className = tools.className = "bar"
        head.append(make("strong", item.name))
        if (check) {
            const label = {Unaffected: "Not affected", Same: "Pass", Changed: "Pass · changed", Failed: "Fails", Unknown: "Unknown"}
            const badge = make("span", label[check.verdict])
            badge.dataset.verdict = check.verdict
            head.append(badge)
        }
        // Start each name with the visible text, so speech input can use it.
        function button(text, label, run) {
            const node = make("button", text)
            node.className = "small"
            node.setAttribute("aria-label", text + label + " " + item.name)
            node.onclick = () => { try { run() } catch (error) { warn(error) } }
            tools.append(node)
        }
        const at = check?.contact?.boundary ?? check?.first ?? 0
        button("Before", ": replay the recording of", () => takes.open(item.data, at, "Recorded revision "))
        if (check?.after) button("After", ": replay the edited scene with", () => {
            const trial = answer.review.trial(item.name)
            if (!trial) throw new Error("This playtest cannot start on the edited scene.")
            takes.open(trial, at, "Edited revision ")
        })
        if (item.earlier) button("Earlier", ": replay the previous recording of",
            () => takes.open(item.earlier, 0, "Earlier revision "))
        button("Download", "", () => download(item.data, "application/octet-stream",
            (item.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "playtest") + ".fwrn"))
        button("Remove", "", () => {
            clear()
            items = items.filter(other => other !== item)
            changed = true
            edited()
            panel.querySelector("summary").focus()
            tell("Removed " + item.name + ". Save here to keep this change.")
        })
        box.append(head)
        if (check) box.append(make("p", describe(check)))
        box.append(tools)
        return box
    }
    function scene(id) {
        return get().state.files.find(f => f.id === id)?.name ?? "Scene #" + id
    }
    const uncovered = report => report.uncovered.map(scene).join(", ")
    function summary() {
        const box = el("lvImpactReport"), {report} = answer
        const {failed, unknown} = report.totals, count = items.length
        box.replaceChildren(make("h3", failed ? plural(failed, "playtest") + (failed === 1 ? " fails" : " fail") :
            unknown ? plural(unknown, "playtest") + " without an answer" : "All " + plural(count, "playtest") + (count === 1 ? " passes" : " pass")))
        const lines = []
        if (report.uncovered.length) lines.push("No playtest covers " + uncovered(report) + ".")
        if (report.untouched.length) lines.push("No playtest touches " + report.untouched.map(object).join(", ") + ".")
        if (!report.based) lines.push("Save this project to list its edits.")
        for (const line of lines) {
            const note = make("p", line)
            note.className = "lvWarning"
            box.append(note)
        }
        if (!report.changes.length) return
        const details = make("details"), solid = report.changes.filter(c => c.collision).length
        details.append(make("summary", plural(report.changes.length, "edited object") + " · " +
            (solid ? solid + " can change play" : "scenery and names only")))
        const entries = make("ul")
        for (const c of report.changes) {
            const what = c.presence !== "Edited" ? c.presence : c.fields.length ? c.fields.join(", ") : "Group"
            entries.append(make("li", scene(c.scene) + " · " + object(c.id) + " · " + what +
                (c.source ? " · linked to #" + c.source : "") + (c.collision ? " · collision" : "")))
        }
        details.append(entries)
        box.append(details)
    }
    function render() {
        const state = get().state
        panel.hidden = state.status.mode !== "Editing"
        el("lvKeepTake").disabled = !state.can_save_take
        if (panel.hidden) return
        el("lvCheckCount").textContent = items.length || ""
        el("lvCheckNote").hidden = items.length > 0
        el("lvReview").disabled = !items.length
        el("lvCheckAll").parentElement.hidden = !items.length
        const checks = new Map(answer?.report.checks.map(c => [c.name, c]))
        list.replaceChildren(...items.map(item => row(item, checks.get(item.name))))
        el("lvImpactReport").hidden = !answer
        if (answer) summary()
        // The same rule as the command line. Missing coverage is no pass.
        const risky = answer && answer.report.totals.failed + answer.report.totals.unknown + answer.report.uncovered.length > 0
        el("lvAccept").hidden = !answer || !state.dirty
        el("lvAccept").classList.toggle("mintButton", !risky)
        el("lvAccept").textContent = risky ? "Accept anyway & save" : "Accept & save"
        el("lvDiscardEdits").hidden = !state.can_revert
    }
    on("lvReview", () => {
        if (!flush()) return
        clear()
        try {
            const source = get().projectFile()
            names.clear()
            for (const scene of JSON.parse(new TextDecoder().decode(source)).scenes)
                for (const entity of scene.entities) names.set(entity.id, entity.name)
            const review = get().review(items, el("lvCheckAll").checked)
            answer = {review, report: review.report, source}
            for (const c of answer.report.changes) if (!names.has(c.id)) names.set(c.id, c.name)
        } catch (error) { warn(error) }
        render()
    })
    on("lvAccept", async () => {
        if (!flush() || !answer) return
        const {review, report, source} = answer
        if (!same(source, get().projectFile())) { clear(); render(); return }
        try {
            // A passing playtest moves to the new scene and keeps its previous
            // recording. A failing one stays as evidence.
            const next = items.map(item => {
                const data = review.accepted(item.name)
                return data && !same(data, item.data) ? {name: item.name, data, earlier: item.data} : item
            })
            await accept(next, report.totals.failed + report.totals.unknown, uncovered(report))
        } catch (error) { warn(error) }
    })
    on("lvDiscardEdits", () => {
        if (flush()) revert()
    })
    on("lvKeepTake", () => {
        try {
            const {files, active} = get().state
            const title = add(files.find(f => f.id === active).name, get().recording())
            edited()
            tell("Kept as " + title + ". Save here to store it with the project.")
        } catch (error) { warn(error) }
    })
    on("lvAddCheck", () => {
        file.value = ""
        file.click()
    })
    file.onchange = async () => {
        const current = beginOpen(), chosen = [...file.files]
        try {
            // Refuse the whole batch before reading any of it.
            if (items.length + chosen.length > limit) throw new Error("A project can keep 32 playtests.")
            if (chosen.some(one => one.size > LEVEL_FILE_LIMIT)) throw new Error("Choose playtests up to 1 MiB each.")
            const loaded = []
            for (const one of chosen) {
                loaded.push({name: one.name.replace(/\.fwrn$/, ""), data: new Uint8Array(await one.arrayBuffer())})
            }
            if (!current() || !el("levelDesk").open) return
            if (items.length + loaded.length > limit) throw new Error("A project can keep 32 playtests.")
            // Check them all before adding any.
            for (const {name, data} of loaded) if (!takes.valid(data)) throw new Error(name + " is not a complete scene playtest.")
            for (const {name, data} of loaded) add(name, data)
            edited()
        } catch (error) { if (current()) warn(error) }
    }
    return {
        render, reset, clear,
        get dirty() { return changed },
        record: () => ({items, version}),
        saved(next, number) {
            reset({items: next, version: number})
        }
    }
}
