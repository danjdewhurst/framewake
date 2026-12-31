const byId = id => document.getElementById(id)
const canvas = document.querySelector("canvas"), ctx = canvas.getContext("2d")
const form = document.querySelector("form")
const identity = entity => entity.birth_run + "/" + entity.serial
const address = (entity, field) => identity(entity) + "/" + field
const element = (tag, text) => {
    const node = document.createElement(tag)
    if (text !== undefined) node.textContent = text
    return node
}
let active

function notice(message, error = false) {
    byId("notice").textContent = message
    byId("notice").classList.toggle("error", error)
}

const kindOf = field => typeof field.kind === "string" ? field.kind : Object.keys(field.kind)[0]
// A project catalogue must resolve an asset before a game can accept it.
// These two fixtures have no catalogue, so show the complete key read-only.
const editable = field => field.editable && kindOf(field) !== "Asset"
const display = (type, v) => type === "Asset"
    ? "Project " + v.project + " · Asset " + v.id + " · Revision " + v.revision : String(v)

function controls() {
    const {report, pending, selected} = active
    const count = pending.size
    byId("apply").textContent = count ? "Apply " + count + (count === 1 ? " edit" : " edits") : "Apply edits"
    byId("apply").disabled = byId("cancel").disabled = !count
    byId("save").disabled = Boolean(count)
    byId("step").disabled = byId("ten").disabled = report.ended || Boolean(count)
    byId("seek").disabled = report.trial || Boolean(count)
    byId("discard").hidden = !report.trial
    for (const button of byId("subjects").children) {
        button.setAttribute("aria-pressed", String(button.value === selected))
        button.classList.toggle("dirty", [...pending.values()].some(d => identity(d.entity) === button.value))
    }
    const item = report.subjects.find(s => identity(s.id) === selected)
    byId("commit").hidden = !count && (report.ended || !item.fields.some(editable))
}

function highlight() {
    const {report, selected} = active
    const box = report.bounds.find(b => identity(b.entity) === selected)
    const ring = byId("selection")
    ring.hidden = !box || box.x + box.width <= 0 || box.y + box.height <= 0 ||
        box.x >= report.width || box.y >= report.height
    if (ring.hidden) return
    const dx = 100 / report.width, dy = 100 / report.height
    ring.style.left = (box.x - 3) * dx + "%"
    ring.style.top = (box.y - 3) * dy + "%"
    ring.style.width = (box.width + 6) * dx + "%"
    ring.style.height = (box.height + 6) * dy + "%"
}

function property(subject, field) {
    const {report, pending} = active
    const entity = subject.id, key = address(entity, field.id)
    const row = report.rows.find(r => address(r.entity, r.field) === key)
    const type = kindOf(field)
    // Blood encodes the payload of a single-value enum at key "0".
    const initial = row.value[type][0]
    const original = report.original.find(r => address(r.entity, r.field) === key)
    const canEdit = editable(field) && !report.ended
    const label = element("label"), description = element("span"), value = element("span")
    label.className = type === "Asset" ? "row asset" : "row"
    value.className = "value"
    const interval = field.kind[type]
    const range = canEdit && interval ? " · " + interval.min + "–" + interval.max : ""
    const detail = element("small", type.toLowerCase() + (canEdit ? range : " · Read only"))
    detail.id = "detail-" + field.id
    description.append(element("strong", field.name), detail)
    label.append(description, value)
    if (original) {
        const old = display(type, original.value[type][0])
        const mark = element("span", old + " →")
        mark.className = "original"
        mark.setAttribute("aria-label", "Original " + old)
        mark.title = "Original at boundary " + report.at.boundary
        value.append(mark)
    }
    if (!canEdit) {
        const output = element("output", display(type, initial))
        output.setAttribute("aria-label", field.name)
        value.append(output)
    } else {
        const input = element("input"), flag = type === "Bool"
        input.setAttribute("aria-label", field.name)
        input.setAttribute("aria-describedby", detail.id)
        input.id = "field-" + field.id
        const draft = pending.get(key)
        if (flag) {
            input.type = "checkbox"
            input.checked = draft ? draft.raw : initial
        } else {
            input.type = "number"
            input.min = interval.min
            input.max = interval.max
            input.step = 1
            input.required = true
            input.value = draft ? draft.raw : initial
        }
        input.setAttribute("aria-invalid", String(Boolean(draft?.error)))
        input.addEventListener("input", () => {
            const raw = flag ? input.checked : input.value
            const n = flag ? raw : input.valueAsNumber
            const error = !flag && (!Number.isSafeInteger(n) || !input.validity.valid)
                ? field.name + " needs a whole number from " + interval.min + " to " + interval.max + " " + field.unit + "."
                : ""
            input.setAttribute("aria-invalid", String(Boolean(error)))
            if (n === initial && !error) pending.delete(key)
            else pending.set(key, {entity, field: field.id, value: {[type]: {0: n}}, raw, error})
            controls()
            notice(error || (pending.size ? "Apply or clear the pending edits before stepping." : "No pending edits."), Boolean(error))
        })
        value.append(input)
    }
    if (field.unit) value.append(element("span", field.unit))
    return label
}

function select(key) {
    const subject = active.report.subjects.find(s => identity(s.id) === key)
    active.selected = key
    byId("name").textContent = subject.name
    byId("identity").textContent = "Birth " + subject.id.birth_run + " · Serial " + subject.id.serial
    const fields = byId("fields")
    fields.replaceChildren()
    let previous
    for (const field of subject.fields) {
        if (field.component !== previous) fields.append(element("h3", field.component))
        fields.append(property(subject, field))
        previous = field.component
    }
    controls()
    highlight()
    const {pending, report} = active
    if (pending.size) notice("Apply or clear the pending edits before stepping.")
    else if (report.ended) notice(report.trial ? "Trial finished. Discard it to return." : "Run finished. Select an earlier boundary.")
    else if (byId("selection").hidden) notice("This entity is outside the current camera view.")
    else if (report.trial) {
        const n = report.original.length
        if (report.comparison === "Unknown") notice("No original observation at this boundary.")
        else if (!n) notice("All observed values match the original at this boundary.")
        else notice(n + (n === 1 ? " field differs" : " fields differ") + " from the original at this boundary.")
    }
    else if (!subject.fields.some(editable)) notice("This entity has no editable fields.")
    else notice("Edits start a trial at this boundary. You can discard it at any time.")
}

function render() {
    const {engine} = active
    const report = active.report = engine.query()
    const {at, width, height} = report
    byId("branch").textContent = report.game + (report.trial ? " · Trial" : " · Original")
    byId("branch").classList.toggle("trial", report.trial)
    byId("outcome").textContent = report.outcome
    byId("seek").max = report.limit
    byId("seek").value = at.boundary
    byId("at").textContent = at.boundary
    byId("limit").textContent = "/ " + report.limit
    byId("versions").textContent = "Build " + at.version.build + " · Schema " + at.version.schema + " · Content " + at.version.content
    canvas.width = width
    canvas.height = height
    canvas.setAttribute("aria-label", report.game + " at boundary " + at.boundary)
    ctx.putImageData(new ImageData(engine.paint(width, height), width, height), 0, 0)
    select(active.selected)
}

function show(session) {
    active = session
    for (const button of byId("games").children)
        button.setAttribute("aria-pressed", String(button === active.button))
    byId("subjects").replaceChildren(...active.report.subjects.map(subject => {
        const button = element("button", subject.name)
        button.value = identity(subject.id)
        button.onclick = () => select(button.value)
        return button
    }))
    render()
}

canvas.onclick = event => {
    const box = canvas.getBoundingClientRect()
    const scale = box.width / canvas.width
    const x = (event.clientX - box.left) / scale, y = (event.clientY - box.top) / scale
    // Prefer a hit inside the object. Pad small touch targets in screen pixels.
    let best, distance = Infinity
    for (const b of active.report.bounds) {
        const dx = Math.max(0, Math.abs(x - b.x - b.width / 2) - b.width / 2)
        const dy = Math.max(0, Math.abs(y - b.y - b.height / 2) - b.height / 2)
        if (dx > Math.max(0, 22 / scale - b.width / 2) || dy > Math.max(0, 22 / scale - b.height / 2)) continue
        if (dx * dx + dy * dy < distance) {
            distance = dx * dx + dy * dy
            best = b
        }
    }
    if (best) select(identity(best.entity))
}

form.onsubmit = event => {
    event.preventDefault()
    const {pending, engine, report} = active
    if (!pending.size) return
    const edits = []
    for (const {entity, field, value, error} of pending.values()) {
        if (error) {
            select(identity(entity))
            byId("field-" + field).focus()
            notice(error, true)
            return
        }
        edits.push({entity, field, value})
    }
    if (!engine.edit({format: report.format, at: report.at, edits})) {
        notice("The game rejected this batch. All values are unchanged.", true)
        return
    }
    pending.clear()
    render()
    notice("Applied " + edits.length + (edits.length === 1 ? " edit" : " edits") + " at boundary " + report.at.boundary + ".")
}

byId("cancel").onclick = () => {
    active.pending.clear()
    select(active.selected)
}
byId("discard").onclick = () => {
    if (!active.engine.discard()) return notice("Could not restore the original.", true)
    active.pending.clear()
    render()
    notice("Restored the original at boundary " + active.report.at.boundary + ".")
}
byId("seek").oninput = event => {
    if (!active.engine.seek(event.target.valueAsNumber)) {
        event.target.value = active.report.at.boundary
        return notice("This boundary is unavailable.", true)
    }
    render()
}
function advance(count) {
    for (let i = 0; i < count; i++) if (!active.engine.step()) break
    render()
}
byId("step").onclick = () => advance(1)
byId("ten").onclick = () => advance(10)
byId("save").onclick = () => {
    const report = active.report
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2) + "\n"], {type: "application/json"}))
    const link = element("a")
    link.href = url
    link.download = report.game.toLowerCase() + "-boundary-" + report.at.boundary + ".json"
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 30000)
}

try {
    const bytes = Uint8Array.from(atob(byId("module").textContent), c => c.charCodeAt(0))
    const open = await createInspector(bytes)
    for (const [id, boundary] of [[1, 18], [2, 27]]) {
        const engine = open(id)
        window.addEventListener("pagehide", event => { if (!event.persisted) engine.close() })
        if (!engine.seek(boundary)) throw new Error("Missing example boundary.")
        const report = engine.query(), button = element("button", report.game)
        const session = {engine, report, button, selected: identity(report.subjects[0].id), pending: new Map()}
        button.onclick = () => show(session)
        byId("games").append(button)
        if (!active) active = session
    }
    show(active)
    byId("boot").hidden = true
    document.querySelector("main").hidden = false
} catch (error) {
    byId("boot").textContent = "Could not open the inspector. " + error.message
    console.error(error)
}
