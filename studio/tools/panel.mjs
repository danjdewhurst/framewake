// The list of tools in Game projects, the part of the inspector that an editor tool fills,
// and the result of an importer. A tool only puts values into the form. To apply them is
// up to a person, and the game checks them as it checks what somebody types.
function setupTools({pause, tell, sound, playing}) {
    const shelf = [], list = el("deskToolList"), slot = el("deskTool"), SVG = "http://www.w3.org/2000/svg"
    // Everything off is the way back into a page whose tools do harm.
    const safe = () => location.hash === "#safe"
    // `shown` is the question of now, and `drag` the map that somebody holds.
    let form = null, shown = "", drag = null

    // --- What a tool is doing ------------------------------------------------------------
    // A tool is on for as long as nobody ends its control. `adding` has those that are on
    // their way in, so that the newest one counts, and none comes in after all were turned off.
    const adding = new Map()
    // Files come in at different speeds. Each choice of a person has a turn, and what comes from
    // an older turn than the last choice about its tool, or about all of them, is too late.
    const chosen = new Map()
    let turn = 0, cleared = 0
    function put(tool) {
        const entry = {tool, state: "off", reason: "", host: null, control: null, file: null, result: null}
        shelf.push(entry)
        return entry
    }
    function halted(entry, control, reason) {
        if (control.signal.aborted || entry.control !== control) return
        Object.assign(entry, {state: "stopped", reason, host: null, file: null})
        draw()
        refreshPanel(true)
    }
    async function turnOn(entry) {
        const control = entry.control = new AbortController()
        entry.state = "starting"
        entry.reason = ""
        draw()
        try {
            const host = await startTool(entry.tool, reason => halted(entry, control, reason), control.signal)
            if (control.signal.aborted || entry.state !== "starting") return
            entry.host = host
            entry.state = "on"
        } catch (error) { return halted(entry, control, error.message) }
        draw()
        refreshPanel(true)
    }
    function turnOff(entry) {
        chosen.set(entry.tool.about.name, ++turn)
        adding.get(entry.tool.about.name)?.abort()
        entry.control?.abort()
        Object.assign(entry, {state: "off", host: null, file: null, result: null})
        draw()
        refreshPanel(true)
    }
    // A newer version takes the place of the old one only after it has started. "read" gives
    // the bytes of the file, or nothing if nobody waits for them any more.
    async function add(read) {
        const mine = ++turn, data = await read()
        if (!data) return
        const tool = readTool(data), {name, version} = tool.about, control = new AbortController()
        const here = () => shelf.findIndex(entry => entry.tool.about.name === name)
        const room = () => { if (here() < 0 && shelf.length >= 16) { control.abort(); throw new Error("Sixteen tools are here. Remove one first.") } }
        const kept = why => { const old = shelf[here()]?.tool.about.version; return new Error(name + " " + version + why + (old ? " " + old + " stays." : "")) }
        const late = " did not come in, because the tools changed before it was ready."
        if (mine < cleared || mine < (chosen.get(name) ?? 0)) throw kept(late)
        room()
        chosen.set(name, mine)
        adding.get(name)?.abort()
        adding.set(name, control)
        const fresh = {tool, state: "starting", reason: "", host: null, control, file: null, result: null}
        try {
            fresh.host = await startTool(tool, reason => { if (shelf.includes(fresh)) halted(fresh, control, reason); else fresh.reason = reason }, control.signal)
            if (fresh.reason) throw new Error(fresh.reason)
        } catch (error) {
            throw kept(control.signal.aborted ? late : " does not work. " + error.message)
        } finally { if (adding.get(name) === control) adding.delete(name) }
        room()
        const at = here()
        fresh.state = "on"
        if (at >= 0) { const [gone] = shelf.splice(at, 1, fresh); gone.control?.abort(); gone.host = gone.file = null } else shelf.push(fresh)
        draw()
        refreshPanel(true)
        tell(name + " " + version + (at >= 0 ? " took the place of the one before." : " is here until you close this page."))
    }
    function remove(entry) {
        turnOff(entry)
        shelf.splice(shelf.indexOf(entry), 1)
        draw()
        tell(entry.tool.about.name + " is gone from this page.")
        el("deskAddTool").focus()
    }

    // --- The list --------------------------------------------------------------------------
    function draw() {
        const focus = document.activeElement?.dataset?.tool
        list.replaceChildren(...shelf.map(entry => {
            const {about, licence} = entry.tool, row = make("li"), head = make("div"), words = make("div"), controls = make("div")
            row.dataset.state = entry.state
            head.className = "toolHead"
            head.append(make("strong", about.name), make("span", about.version))
            const states = {on: "On", off: "Off", starting: "Starting", stopped: "Stopped"}
            const pill = make("span", states[entry.state])
            pill.className = "pill"
            head.append(pill)
            words.append(make("p", about.about + "."))
            if (entry.reason) { const why = make("p", entry.reason + " The rest of Studio goes on without it."); why.className = "toolWhy"; words.append(why) }
            const terms = make("details"), full = make("pre", licence)
            terms.append(make("summary", (about.kind === "editor" ? "Property editor" : "Importer") + " · " + about.licence), full)
            words.append(terms)
            controls.className = "bar"
            const button = (label, action, name) => {
                const node = make("button", label)
                node.dataset.tool = about.name + ":" + name
                node.setAttribute("aria-label", label + " · " + about.name)
                node.onclick = action
                controls.append(node)
            }
            if (about.kind === "importer" && entry.state === "on") button("Choose a file", () => choose(entry), "choose")
            if (entry.state === "off") button("Turn on", () => turnOn(entry), "turn")
            if (entry.state === "stopped") button("Start again", () => turnOn(entry), "turn")
            if (entry.state === "on" || entry.state === "starting") button("Turn off", () => turnOff(entry), "turn")
            button("Remove", () => remove(entry), "remove")
            row.append(head, words, controls)
            if (entry.result) row.append(entry.result)
            return row
        }))
        if (focus) list.querySelector("[data-tool=\"" + focus + "\"]")?.focus()
        el("deskNoTools").hidden = shelf.length > 0
    }

    // --- An importer -------------------------------------------------------------------------
    let choosing = null
    function choose(entry) {
        pause()
        choosing = entry
        const input = el("deskImport")
        input.value = ""
        input.accept = entry.host.reads.join()
        input.click()
    }
    el("deskImport").onchange = event => {
        const item = event.target.files[0]
        if (!item || !choosing?.host) return
        choosing.file = item
        convert(choosing)
    }
    // One file at a time, so the time of one is not part of the time of the next. Only the
    // newest one waits, and only its result stays.
    async function convert(entry) {
        if (entry.reading) return
        entry.reading = true
        const say = text => { const line = make("p", text); line.setAttribute("role", "status"); return line }
        while (entry.file && entry.host) {
            const {file, host} = entry
            let answer
            entry.file = null
            entry.result = say("Reading " + file.name + "…")
            draw()
            try {
                if (file.size > TOOL_INPUT_LIMIT) throw new Error("Choose a file up to 8 MiB.")
                const made = await host.convert(file.name, new Uint8Array(await file.arrayBuffer()))
                answer = made.file ? result(made) : say(file.name + ": " + made.text)
            } catch (error) { answer = say(error.message) }
            if (!entry.file) entry.result = entry.host === host ? answer : null
        }
        entry.reading = false
        draw()
    }
    function result(made) {
        const box = make("div"), picture = make("canvas"), bar = make("div"), save = make("button", "Save " + made.name)
        box.className = "toolResult"
        box.append(make("p", made.text))
        bar.className = "bar"
        if (made.kind === "sound") {
            const {pcm} = made
            picture.width = 560
            picture.height = 96
            picture.setAttribute("role", "img")
            picture.setAttribute("aria-label", "The sound of " + made.name + ", " + (pcm.length / 48000).toFixed(2) + " seconds")
            const pen = picture.getContext("2d")
            pen.fillStyle = "#69dbbd"
            for (let x = 0; x < picture.width; ++x) {
                let low = 0, high = 0
                const from = Math.floor(x * pcm.length / picture.width), to = Math.max(from + 1, Math.floor((x + 1) * pcm.length / picture.width))
                for (let i = from; i < to && i < pcm.length; ++i) { low = Math.min(low, pcm[i]); high = Math.max(high, pcm[i]) }
                pen.fillRect(x, 48 - high / 32768 * 46, 1, Math.max(1, (high - low) / 32768 * 46))
            }
            const play = make("button", "Play")
            play.onclick = () => sound(Float32Array.from(pcm, n => n / 32768)).catch(error => tell(error.message, true))
            box.append(picture)
            bar.append(play)
        }
        save.onclick = () => download(made.file, made.kind === "sound" ? "audio/wav" : "image/png", made.name)
        bar.append(save)
        box.append(bar, make("p", "Put the file into the sources of your asset project, and import it there."))
        return box
    }

    // --- The part of the inspector ------------------------------------------------------------
    // Ask each time the form has other values. A tool has one question at a time and then gets
    // the newest one, so a slow tool falls behind alone. An answer to an older question is not shown.
    const partOf = entry => [...slot.children].find(part => part.dataset.tool === entry.tool.about.name)
    function refreshPanel(again = false) {
        const editors = shelf.filter(entry => entry.tool.about.kind === "editor" && entry.host)
        const question = editors.length && !playing() ? form?.question() : null
        if (!question) {
            // What waits for a slow tool is not asked any more. The next good values are.
            for (const entry of shelf) entry.want = null
            shown = ""
            if (!playing()) slot.replaceChildren()
            return
        }
        const key = JSON.stringify(question), who = question.game + entityKey(question.entity)
        if (!again && key === shown) return
        // The part for another thing would fill in the wrong fields.
        if (who !== slot.dataset.entity) slot.replaceChildren()
        slot.dataset.entity = who
        shown = key
        const subject = question.subjects.find(item => entityKey(item.id) === entityKey(question.entity))
        const parts = editors.map(entry => partOf(entry) ?? Object.assign(make("div"), {hidden: true}))
        for (const part of [...slot.children]) if (!parts.includes(part)) part.remove()
        parts.forEach((part, i) => {
            part.dataset.tool = editors[i].tool.about.name
            part.toggleAttribute("data-waiting", part.question !== key || part.host !== editors[i].host)
            if (slot.children[i] !== part) slot.insertBefore(part, slot.children[i] ?? null)
            ask(editors[i], {question, subject, key})
        })
    }
    async function ask(entry, want) {
        entry.want = want
        if (entry.busy) return
        entry.busy = true
        while (entry.want && entry.host) {
            const {question, subject, key} = entry.want, {host} = entry
            entry.want = null
            let panel
            try { panel = await host.panel(question, subject) } catch { break }
            const part = partOf(entry)
            // A map that somebody holds stays until they let go, and then it asks again.
            if (key !== shown || !part || entry.host !== host || part.contains(drag)) continue
            const again = part.host === host
            Object.assign(part, {question: key, host})
            part.removeAttribute("data-waiting")
            // The same answer keeps its buttons, so a press that has begun still counts.
            const looks = JSON.stringify([entry.tool.about.version, panel, panel?.map && form.values([panel.map.x, panel.map.y])])
            if (again && part.looks === looks) continue
            part.looks = looks
            const focus = part.contains(document.activeElement) ? document.activeElement.dataset.part : null
            part.replaceChildren(...panel ? [box(entry, panel, subject, part)] : [])
            part.hidden = !panel
            if (focus) part.querySelector("[data-part=\"" + CSS.escape(focus) + "\"]")?.focus({preventScroll: true})
        }
        entry.busy = false
    }
    function box(entry, panel, subject, home) {
        const {name} = entry.tool.about, part = make("section"), head = make("div")
        part.setAttribute("aria-label", panel.title)
        head.className = "toolHead"
        head.append(make("h4", panel.title), make("span", name))
        part.append(head)
        if (panel.map) part.append(chart(name, panel.map, subject))
        if (panel.text) part.append(make("p", panel.text))
        const bar = make("div")
        bar.className = "bar"
        for (const choice of panel.choices) {
            const button = make("button", choice.name)
            button.type = "button"
            button.dataset.part = name + ":" + choice.name
            button.onclick = () => {
                pause()
                // Its values are for the form as it was when the tool looked at it, and from the
                // version that was here then.
                if (home.question !== shown || home.host !== entry.host) return tell(name + " still has to look at the new values. Try again.")
                form.fill(choice.rows.map(row => [row.field, Object.values(row.value)[0][0]]))
            }
            bar.append(button)
        }
        if (bar.childElementCount) part.append(bar)
        return part
    }
    slot.onpointerdown = () => pause()
    function chart(name, map, subject) {
        const view = document.createElementNS(SVG, "svg"), grip = make("button"), frame = make("div"), here = map.marks.find(mark => mark.here)
        const shape = (tag, values) => { const node = document.createElementNS(SVG, tag); for (const [key, value] of Object.entries(values)) node.setAttribute(key, value); view.append(node); return node }
        const limits = [map.x, map.y].map(id => Object.values(subject.fields.find(field => field.id === id).kind)[0])
        // The form can have newer values than the answer that this map is from.
        const now = () => form.values([map.x, map.y])
        let at = now()
        frame.className = "toolMap"
        frame.style.aspectRatio = map.width + " / " + map.height
        view.setAttribute("viewBox", [map.left, map.top, map.width, map.height].join(" "))
        view.setAttribute("aria-hidden", "true")
        const dot = map.width / 90
        for (const mark of map.marks) {
            if (mark.here) continue
            if (mark.width && mark.height) shape("rect", {x: mark.x, y: mark.y, width: mark.width, height: mark.height})
            else shape("circle", {cx: mark.x, cy: mark.y, r: dot})
        }
        const own = here?.width && here.height ? shape("rect", {class: "own", width: here.width, height: here.height}) : null
        grip.type = "button"
        grip.dataset.part = name + ":map"
        frame.append(view, grip)
        function place() {
            grip.style.left = clamp((at[0] - map.left) / map.width, 0, 1) * 100 + "%"
            grip.style.top = clamp((at[1] - map.top) / map.height, 0, 1) * 100 + "%"
            grip.setAttribute("aria-label", map.name + ": X " + at[0] + ", Y " + at[1] + ". Move it with the arrow keys.")
            own?.setAttribute("x", at[0])
            own?.setAttribute("y", at[1])
        }
        function move(x, y) {
            pause()
            at = [x, y].map((value, i) => clamp(Math.round(value), limits[i].min, limits[i].max))
            place()
            form.fill([[map.x, at[0]], [map.y, at[1]]])
        }
        let grab
        const spot = event => {
            const size = frame.getBoundingClientRect()
            return [map.left + (event.clientX - size.left) / size.width * map.width, map.top + (event.clientY - size.top) / size.height * map.height]
        }
        frame.onpointerdown = event => {
            if (event.button) return
            event.preventDefault()
            grip.focus({preventScroll: true})
            at = now()
            frame.setPointerCapture(event.pointerId)
            const [x, y] = spot(event)
            // To take the point by its edge does not move it. Anywhere else, it comes to you.
            grab = event.target === grip ? [at[0] - x, at[1] - y] : [0, 0]
            drag = frame
            if (event.target !== grip) move(x, y)
        }
        frame.onpointermove = event => { if (grab) { const [x, y] = spot(event); move(x + grab[0], y + grab[1]) } }
        frame.onpointerup = frame.onpointercancel = frame.onlostpointercapture = () => {
            if (!grab) return
            grab = null
            drag = null
            refreshPanel(true)
        }
        grip.onkeydown = event => {
            const step = event.shiftKey ? 8 : 1, by = {ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step]}[event.code]
            if (!by || event.ctrlKey || event.metaKey || event.altKey) return
            event.preventDefault()
            event.stopPropagation()
            at = now()
            move(at[0] + by[0], at[1] + by[1])
        }
        place()
        return frame
    }

    // The tools that the page came with, as "extend studio" put them there.
    let begun = false
    function begin() {
        if (begun) return
        begun = true
        el("deskSafe").hidden = !safe()
        const bad = []
        try {
            for (const file of JSON.parse(el("studioTools").textContent)) {
                try { const entry = put(readTool(file)); if (!safe()) turnOn(entry) }
                catch (error) { bad.push(error.message) }
            }
        } catch { bad.push("The tools of this page are damaged.") }
        draw()
        if (bad.length) tell(bad.join(" ") + " Everything else works.", true)
    }
    addEventListener("hashchange", () => {
        el("deskSafe").hidden = !safe()
        if (!safe()) return
        cleared = ++turn
        for (const control of adding.values()) control.abort()
        for (const entry of shelf) turnOff(entry)
    })
    return {add, begin, changed: refreshPanel, attach(next) { form = next }}
}
