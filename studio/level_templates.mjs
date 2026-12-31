// The engine reports the source and all effects, including deeper copies.
// Only the choice of fields in the pending operation belongs to the view.
function levelTemplates({get, selected, send, edit, flush, ask, beginOpen, tell, pending}) {
    const panel = el("lvTemplates"), fields = el("lvFields")
    const from = el("lvFrom"), into = el("lvInto")
    let view, published, checks = []
    const describe = item => item.name + " #" + item.id + " · " + item.title
    const choices = () => checks.filter(item => item.check.checked).map(item => item.row)
    function impact() {
        const rows = choices()
        const local = rows.length > 0 && rows.every(row => row.local)
        const inherited = rows.length > 0 && rows.every(row => !row.local)
        el("lvPin").disabled = !inherited
        el("lvPush").disabled = el("lvRevert").disabled = !local
        const affected = count => count + (count === 1 ? " object" : " objects")
        el("lvImpact").textContent = !rows.length ?
            "Choose inherited fields to keep local, or local fields to apply or revert." :
            inherited ? "Keep these values even when the source changes." :
            !local ? "Choose only local fields or only inherited fields." :
            rows.map(row => row.key + " · Apply affects " + affected(row.apply_count) +
                ". Revert affects " + affected(row.revert_count) + ".").join(" ") +
                " Both restore inheritance here."
    }
    function populate(select, options) {
        const previous = select.value
        select.replaceChildren(...options)
        if (options.some(option => option.value === previous)) select.value = previous
    }
    function render() {
        const state = get().state, current = selected()
        panel.hidden = state.status.mode !== "Editing"
        el("lvLock").hidden = panel.hidden || current?.kind !== "Gate"
        if (panel.hidden) return
        el("lvLock").setAttribute("aria-pressed", String(Boolean(current?.locked)))
        el("lvLock").textContent = current?.locked ? "Gate locked · Unlock" : "Lock gate"
        view = get().inheritance()
        published = view.sources.some(item => item.id === current?.id)
        const linked = Boolean(view.source)
        const count = view.rows.filter(row => row.local).length
        el("lvLinkState").textContent = linked ? count ? count + " local" : "Inherited" :
            published ? "Source" : view.sources.length || ""
        el("lvPublishNote").textContent = published ?
            view.copies + (view.copies === 1 ? " linked placement." : " linked placements.") +
            " Edits update inherited fields." : current ?
                "Reuse this object and its children in any scene." : "Select an object or group to reuse it."
        el("lvPublishNote").hidden = linked
        el("lvPublish").hidden = !current || linked
        el("lvPublish").disabled = Boolean(view.copies)
        el("lvPublish").textContent = published ? "Stop using as template" : "Use as template"
        el("lvPlacement").hidden = !view.sources.length
        populate(from, view.sources.map(item => new Option(describe(item), item.id)))
        populate(into, [new Option("Scene root", 0), ...state.nodes.filter(item => item.kind === "Group")
            .map(item => new Option(item.name + " #" + item.id, item.id))])
        el("lvLinked").hidden = !linked
        fields.replaceChildren()
        checks = []
        if (!linked) return
        el("lvGoTo").textContent = "Source · " + describe(view.source)
        el("lvGoTo").title = "Select this source in its scene"
        for (const row of view.rows) {
            const label = make("label"), check = make("input")
            check.type = "checkbox"
            check.value = row.key
            check.onchange = impact
            const text = make("span", row.key + " · " + row.value)
            if (row.local) text.append(make("small", "Source · " + row.inherited))
            label.dataset.local = row.local
            label.append(check, text, make("strong", row.local ? "Local" : "Inherited"))
            fields.append(label)
            checks.push({row, check})
        }
        impact()
    }
    on("lvLock", () => {
        if (flush()) edit({Lock: {id: selected().id, locked: !selected().locked}})
    })
    on("lvPublish", () => {
        if (!flush()) return
        const id = selected().id, enabled = !published
        if (edit({Publish: {id, enabled}}) && enabled) {
            from.value = id
            tell("Template ready. Choose where to place it.")
        }
    })
    on("lvMakeCopy", () => {
        if (!flush()) return
        if (edit({Instantiate: {source: Number(from.value), parent: Number(into.value)}})) {
            into.value = 0
            tell("Linked copy placed. Changes to its fields stay local.")
        }
    })
    on("lvGoTo", () => {
        if (!flush()) return
        const {source} = view
        if (send({Scene: {id: source.scene}})) send({Select: {id: source.id}})
    })
    for (const [button, how] of [["lvPin", "Pin"], ["lvPush", "Apply"], ["lvRevert", "Revert"]]) {
        on(button, async () => {
            if (pending()) return tell("Update or reset the object first, then check the effects.", true)
            const rows = choices(), id = selected().id, at = get().state.at
            if (how === "Apply") {
                beginOpen()
                const overrides = rows.filter(row => row.apply_pins).map(row => row.key)
                const note = overrides.length ? " New local fields on this source · " + overrides.join(", ") + "." : ""
                if (await ask("Apply to source?", describe(view.source) + "." + note + " " +
                    el("lvImpact").textContent + " Undo restores this batch.", "Apply") === null) return
            }
            if (edit({Transfer: {id, how, fields: rows.map(row => row.key)}}, at))
                tell("Updated " + rows.map(row => row.key).join(", ") + ". Undo restores this batch.")
        })
    }
    on("lvDetach", async () => {
        if (!flush()) return
        const at = get().state.at, id = selected().id
        beginOpen()
        if (await ask("Detach placement #" + view.root + "?",
            "Keep the entire branch as independent objects with their current values. Undo restores the links.",
            "Detach") !== null) edit({Detach: {id}}, at)
    })
    return {render}
}
