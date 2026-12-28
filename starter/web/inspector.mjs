// Compare both ends of the sweep at the same scale, anchored on the
// firefly's starting box. A pickup removes its light before world movement.
function drawSweep(canvas, step, target) {
    const ctx = canvas.getContext("2d")
    if (!ctx) {
        el("sweep").hidden = true
        return
    }
    const thorn = target.actor.kind === "thorn"
    const color = thorn ? "#ff8898" : "#ffdf76"
    const origin = step.before.position
    const name = thorn ? "Thorn" : "Light"
    canvas.setAttribute("aria-label", `Firefly and ${name.toLowerCase()} ${target.index} at the start and projected end of the sensor sweep. The same close-up is used for both.`)
    ctx.clearRect(0, 0, canvas.width, canvas.height)
    for (const end of [0, 1]) {
        ctx.save()
        ctx.translate(end * 310, 0)
        ctx.fillStyle = "#10122c"
        ctx.beginPath()
        if (ctx.roundRect) ctx.roundRect(0, 0, 290, 168, 14)
        else ctx.rect(0, 0, 290, 168)
        ctx.fill()
        ctx.clip()
        ctx.fillStyle = "#282847"
        for (let x = 0; x < 290; x += 10) ctx.fillRect(x, 0, 1, 168)
        for (let y = 4; y < 168; y += 10) ctx.fillRect(0, y, 290, 1)
        function box(actor, motion, ink) {
            const x = 40 + (actor.position.x - origin.x + end * motion.x) * 10
            const y = 44 + (actor.position.y - origin.y + end * motion.y) * 10
            const w = actor.size.x * 10, h = actor.size.y * 10
            ctx.fillStyle = ink + "40"
            ctx.fillRect(x, y, w, h)
            ctx.lineWidth = 4
            ctx.strokeStyle = ink
            ctx.strokeRect(x + 2, y + 2, w - 4, h - 4)
        }
        box(target.actor, target.motion, color)
        box(step.before, step.requested, "#88fbe2")
        ctx.restore()
    }
}

function eventLabel(event) {
    const labels = {contact: "Contact", pickup: "Pickup", loss: "Loss", win: "Win"}
    return labels[event.kind] + (event.kind === "contact" ?
        ` · ${event.target.actor.kind} ${event.target.index}` : "")
}

function inputLabel({up, down}) {
    return up ? (down ? "Up + Down" : "Up") : down ? "Down" : "None"
}

function describeTick(report) {
    const events = report.events
    const target = events.find(e => e.kind === "contact")?.target
    const outcome = report.status === "lost" ? "Thorn hit" : report.status === "won" ? "Daybreak" :
        events.some(e => e.kind === "pickup") ? "Light caught" : target ? "Contact" : "Free flight"
    const color = report.status === "lost" ? "loss" : events.length ? "reward" : "quiet"
    el("eventDetails").dataset.tone = color
    el("outcome").textContent = outcome
    el("stepNumber").textContent = `Tick ${report.tick} → ${report.boundary}`

    const sequence = el("sequence")
    sequence.replaceChildren()
    for (const event of events) {
        const item = document.createElement("li")
        item.textContent = eventLabel(event)
        sequence.append(item)
    }
    sequence.hidden = !events.length
    el("sweep").hidden = !target
    if (target) drawSweep(el("boxesDiagram"), report, target)

    const facts = el("facts")
    facts.replaceChildren()
    function fact(name, text, actor = "") {
        const label = document.createElement("dt"), value = document.createElement("dd")
        label.textContent = name
        if (actor) label.className = actor
        value.textContent = text
        facts.append(label, value)
    }
    const pos = ({x, y}) => `(${x}, ${y})`
    const from = report.before.position, to = report.after.position
    fact("Input", inputLabel(report.input))
    fact("Firefly", `${pos(from)} → ${pos(to)}`, "fly")
    if (target) {
        const name = target.actor.kind === "thorn" ? "Thorn" : "Light"
        const {x, y} = target.actor.position
        const end = pos({x: x + target.motion.x, y: y + target.motion.y})
        const removed = events.some(e => e.kind === "pickup" && e.target.index === target.index)
        el("projection").textContent = removed ? "Projected " + end : "Projected end"
        fact(`${name} ${target.index}`, removed ? "Removed at " + pos({x, y}) : `${pos({x, y})} → ${end}`, target.actor.kind)
    }
    fact("Lights", `${report.score} / 12`)
}
