const find = selector => document.querySelector(selector)
const examples = [
    ["crossing","Crossing","2D · Pier jump",30],
    ["gantry","Gantry","3D · Freight lift",455],
    ["mote","Mote","2D · Pond lanterns",72],
    ["blood-rush","Blood Rush","3D · Foundry drone",144]
]
const left = slot("a"), right = slot("b")
const match = find("#match")
const difference = find("#difference")
const failure = find("#failure")
const details = find("details")

function slot(id) {
    const section = find("#"+id)
    section.append(find("#slot").content.cloneNode(true))
    const letter = id.toUpperCase()
    section.querySelector(".letter").textContent = letter
    const file = section.querySelector("input")
    const open = section.querySelector("button")
    open.setAttribute("aria-label","Open file in "+letter)
    const target = {section,letter,screen:section.querySelector(".screen")}
    open.onclick = () => file.click()
    file.onchange = () => {
        const [selected] = file.files
        file.value = ""
        if (!selected) return
        load([{target,file:selected}])
    }
    return target
}

function report() {
    details.hidden = true
    const a = left.player, b = right.player
    if (!a || !b) {
        match.disabled = true
        difference.textContent = "Load a recording in both players to compare."
        return
    }
    if (a.state.playing || b.state.playing) {
        match.disabled = true
        const message = "Pause both players to compare."
        if (difference.textContent !== message) difference.textContent = message
        return
    }
    const {equal,reason,tick,differences} = a.compare(b)
    match.disabled = reason !== "Different ticks"
    let text
    if (reason === "Different games or versions") text = "Choose the same game in both players to compare a tick."
    else if (reason) text = "Match ticks to compare. Both will pause at the earlier tick."
    else if (equal) text = "The compared values match at tick "+tick+"."
    else {
        const field = differences[0]
        const values = typeof field.left === "object" || typeof field.right === "object" ? "" :
            "  ·  A "+(field.left ?? "absent")+"  /  B "+(field.right ?? "absent")
        text = "Tick "+tick+"  ·  "+field.name+values
        find("summary").textContent = "Show all changes ("+differences.length+")"
        const rows = differences.map(change => {
            const row = document.createElement("tr")
            const label = document.createElement("th")
            label.scope = "row"
            label.textContent = change.name
            row.append(label)
            for (const value of [change.left,change.right]) {
                const cell = document.createElement("td")
                cell.textContent = value === undefined ? "Absent" : JSON.stringify(value)
                row.append(cell)
            }
            return row
        })
        find("tbody").replaceChildren(...rows)
        details.hidden = false
    }
    if (difference.textContent !== text) difference.textContent = text
}

async function prepare({target,file,source,trial = false,tick = 0}, signal) {
    if (file) {
        if (!file.size || file.size > PROJECT_FILE_LIMIT) throw Error("Choose a recording of up to 4 MiB.")
        source = new Uint8Array(await file.arrayBuffer())
        trial = /\.fwtrial$/i.test(file.name)
        signal.throwIfAborted()
    }
    const node = document.createElement("div")
    node.className = "pending"
    node.inert = true
    target.screen.append(node)
    try {
        const player = await mount(node,{source,tick,trial,signal})
        signal.throwIfAborted()
        return {target,node,player}
    } catch (error) { node.remove(); throw error }
}

function unavailable(target,error) {
    target.section.querySelector("h2").textContent = "Unavailable"
    const note = document.createElement("div")
    note.className = "unavailable"
    note.textContent = error.message
    const button = document.createElement("button")
    button.type = "button"
    button.textContent = "Load Mote in 2D"
    button.onclick = () => load([{target,source:"mote",tick:72,reveal:true}])
    note.append(button)
    target.node?.remove()
    target.node = note
    target.screen.append(note)
}

// A later interaction takes priority over revealing a slow card load.
let intent = 0
for (const type of ["focusin","pointerdown","keydown","wheel"]) {
    document.addEventListener(type,() => { intent++ },{capture:true,passive:true})
}

// Keep both current players live until all replacements have drawn. A
// newer choice for either side cancels the whole pending comparison.
async function load(entries) {
    const request = ++intent
    const batch = new AbortController()
    const {signal} = batch
    failure.hidden = true
    for (const {target} of entries) {
        target.pending?.abort()
        target.pending = batch
        target.section.setAttribute("aria-busy","true")
    }
    try {
        const ready = await Promise.all(entries.map(entry => prepare(entry,signal)))
        signal.throwIfAborted()
        for (const {target,node,player} of ready) {
            target.player?.dispose()
            target.node?.remove()
            target.node = node
            node.className = ""
            node.inert = false
            target.player = player
            target.section.querySelector("h2").textContent = player.state.game+(player.state.trial ? " · Trial" : "")
            node.addEventListener("framewakechange",report)
            if (entries[0].reveal && request === intent) {
                target.section.scrollIntoView({block:"nearest"})
                player.focus()
            }
        }
        report()
    } catch (error) {
        if (!signal.aborted) {
            batch.abort()
            for (const {target} of entries) {
                if (!target.player) unavailable(target,error)
                else {
                    failure.textContent = error.message
                    failure.hidden = false
                }
            }
        }
    } finally {
        for (const {target} of entries) {
            if (target.pending !== batch) continue
            target.pending = null
            target.section.removeAttribute("aria-busy")
            for (const node of target.screen.querySelectorAll(".pending")) node.remove()
        }
    }
}

match.onclick = () => {
    const at = Math.min(left.player.state.tick,right.player.state.tick)
    left.player.seek(at)
    right.player.seek(at)
}
find("#jump").onclick = () => load([
    {target:left,source:"crossing",tick:30},
    {target:right,source:decode64(jump),trial:true,tick:30}
])

function card([source,title,description,tick]) {
    const article = find("#card").content.firstElementChild.cloneNode(true)
    article.querySelector("h3").textContent = title
    article.querySelector("p").textContent = description
    const link = article.querySelector("a")
    link.href = "source/"+source+".blood.txt"
    link.setAttribute("aria-label","Source for "+title)
    const buttons = article.querySelectorAll("button")
    for (const [i,target] of [left,right].entries()) {
        buttons[i].setAttribute("aria-label","Load "+title+" in "+target.letter)
        buttons[i].onclick = () => load([{target,source,tick,reveal:true}])
    }
    find("#games").append(article)
    return {article,source,tick,terms:[source,title,description].join(" ").toLowerCase()}
}
const cards = examples.map(card)
const search = find("input[type=search]")
search.oninput = () => {
    const words = search.value.toLowerCase().trim().split(/\s+/)
    let count = 0
    for (const {article,terms} of cards) {
        article.hidden = !words.every(word => terms.includes(word))
        if (!article.hidden) ++count
    }
    find("#count").textContent = count
    find("#empty").hidden = count > 0
}
search.oninput()

await Promise.all([load([{target:left,source:"crossing",tick:30}]),
                   load([{target:right,source:"gantry",tick:455}])])
// Make each thumbnail from the game itself. Only one temporary scene at
// a time, with a fixed backing size even if search has hidden a card.
for (const {article,source,tick} of cards) {
    const poster = article.querySelector(".poster")
    const canvas = document.createElement("canvas")
    const scene = source === "gantry" || source === "blood-rush"
    let model
    try {
        model = await (scene ? sceneViewer : projectViewer)(canvas,source,false)
        if (scene) {
            canvas.style.cssText = "width:400px;height:225px;position:fixed;visibility:hidden"
            document.body.append(canvas)
        }
        model.seek(tick)
        model.draw(.96)
        const image = new Image()
        image.src = canvas.toDataURL()
        image.alt = ""
        image.className = canvas.className
        poster.replaceChildren(image)
    } catch (error) { poster.textContent = error.message }
    finally {
        model?.close()
        canvas.remove()
    }
}
