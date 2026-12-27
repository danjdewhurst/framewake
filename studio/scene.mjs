function setupScene(editor) {
    const {player} = editor
    const overlay = el("overlay"), pan = el("pan")
    let camera = 0, selection = 0, drag = null
    const doc = () => player.run.doc
    const isPier = key => Number.isInteger(key)
    function title(key) {
        if (isPier(key)) return "Pier " + String(key + 1).padStart(2, "0")
        return {spawn: "Spawn", beacon: "Beacon", fall: "Fall height"}[key]
    }
    function bounds(key) {
        const d = doc()
        if (key === "spawn") return {...d.spawn, width: d.size.x, height: d.size.y}
        if (key === "beacon") return {...d.beacon}
        if (key === "fall") return {y: d.fall_y}
        return {...d.solids[key]}
    }
    function shape(key, rect) {
        if (key === "beacon") return {x: rect.x - 6, y: rect.y - 52, width: 12, height: 52}
        if (key === "fall") return {x: camera, y: rect.y - 1, width: WIDTH, height: 1}
        return rect
    }
    function command(key, {x, y, width, height}) {
        if (isPier(key)) return [1, key, x, y, width, height]
        if (key === "spawn") return [4, x, y, width, height]
        if (key === "beacon") return [5, x, y]
        return [6, y]
    }
    function guide(tag, attrs) {
        const item = document.createElementNS("http://www.w3.org/2000/svg", tag)
        for (const [key, value] of Object.entries(attrs)) item.setAttribute(key, value)
        overlay.append(item)
    }
    function rect(key, geometry, css) {
        const {x, y, width, height} = shape(key, geometry)
        if (x + width < camera || x > camera + WIDTH) return
        guide("rect", {class: css, x: x - camera, y, width, height})
        if (css === "chosen" && isPier(key) && editor.editable) {
            guide("rect", {class: "handle", x: x - camera + width - 3, y: y + height - 3, width: 6, height: 6})
        }
    }
    function draw() {
        if (editor.tab !== "scene") return
        overlay.replaceChildren()
        const d = doc()
        guide("line", {class: "floor", x1: 0, y1: d.fall_y, x2: WIDTH, y2: d.fall_y})
        for (const key of [...d.solids.keys(), "spawn", "beacon"]) {
            if (key !== selection) rect(key, bounds(key), "object")
        }
        rect(selection, bounds(selection), "chosen")
        if (drag && drag.changed) rect(drag.key, drag.candidate, "pending")
    }
    function follow(x) {
        drag = null
        camera = clamp(Math.round(x), 0, +pan.max)
        pan.value = camera
        el("panValue").textContent = camera
        editor.draw()
    }
    function choose(key, center = false) {
        // Another pointer can select a different object while the first
        // pointer still has capture. Abandon its preview in that case.
        drag = null
        selection = key
        objects()
        form()
        const box = shape(key, bounds(key))
        if (center && (box.x < camera || box.x + box.width > camera + WIDTH))
            follow(box.x + box.width / 2 - WIDTH / 2)
        else draw()
    }
    function objects() {
        const list = el("objects"), scroll = list.scrollTop
        list.replaceChildren()
        for (const key of ["spawn", "beacon", ...doc().solids.keys(), "fall"]) {
            const button = make("button", title(key)), box = bounds(key)
            button.className = "flat"
            button.setAttribute("aria-pressed", key === selection)
            button.append(make("small", key === "fall" ? "Y " + box.y : box.x + ", " + box.y))
            button.onclick = () => { player.pause(); choose(key, true) }
            list.append(button)
        }
        list.scrollTop = scroll
        const active = list.querySelector('[aria-pressed="true"]')
        if (active && active.getBoundingClientRect().top < list.getBoundingClientRect().top)
            list.scrollTop += active.getBoundingClientRect().top - list.getBoundingClientRect().top
        if (active && active.getBoundingClientRect().bottom > list.getBoundingClientRect().bottom)
            list.scrollTop += active.getBoundingClientRect().bottom - list.getBoundingClientRect().bottom
        el("add").disabled = !editor.editable || doc().solids.length >= 128
    }
    function form() {
        const editable = editor.editable
        el("selected").textContent = title(selection)
        el("coords").replaceChildren()
        for (const [axis, number] of Object.entries(bounds(selection))) {
            const label = make("label", axis[0].toUpperCase() + axis.slice(1))
            const field = make("input")
            field.type = "number"
            field.step = 1
            field.name = axis
            field.min = axis === "width" || axis === "height" || selection === "fall" ? 1 : 0
            field.max = axis === "width" ? selection === "spawn" ? WIDTH : 16384 :
                axis === "x" ? 16383 : axis === "y" && selection !== "fall" ? 260 : HEIGHT
            field.value = number
            field.disabled = !editable
            label.append(field)
            el("coords").append(label)
        }
        el("applyShape").disabled = !editable
        el("remove").hidden = !isPier(selection) || !editable
        el("shapeHint").textContent = !editable ? "Select Trial to change the scene." :
            selection === "fall" ? "A run ends when the top of the actor reaches this height." :
            isPier(selection) ? "Drag a pier to move it, or pull its lower-right corner to resize. Supported markers move with it." :
            "Drag to a pier to snap to its top. Keep the marker supported and clear of obstacles."
    }
    function configure(recenter) {
        drag = null
        if (editor.tab !== "scene") return
        if (isPier(selection) && !doc().solids[selection]) selection = 0
        const far = Math.max(WIDTH, ...doc().solids.map(s => s.x + s.width))
        pan.max = Math.min(16384 - WIDTH, far - WIDTH + 240)
        camera = clamp(recenter ? player.run.at(player.tick)[7] : camera, 0, +pan.max)
        pan.value = camera
        el("panValue").textContent = camera
        objects()
        form()
        draw()
    }
    function position(event) {
        const box = overlay.getBoundingClientRect()
        return {
            x: camera + Math.round((event.clientX - box.left) / box.width * WIDTH),
            y: Math.round((event.clientY - box.top) / box.height * HEIGHT)
        }
    }
    function hit({x, y}) {
        const keys = ["spawn", "beacon", ...[...doc().solids.keys()].reverse(), "fall"]
        const box = bounds(selection)
        if (isPier(selection) && Math.abs(x - box.x - box.width) <= 6 && Math.abs(y - box.y - box.height) <= 6)
            return {key: selection, resize: true}
        for (const key of keys) {
            const s = shape(key, bounds(key))
            if (x >= s.x - 1 && x < s.x + s.width + 1 && y >= s.y - 2 && y < s.y + s.height + 2)
                return {key, resize: false}
        }
        return null
    }
    function snap(key, box) {
        if (key !== "spawn" && key !== "beacon") return
        const bottom = box.y + (box.height ?? 0)
        let distance = Infinity
        for (const pier of doc().solids) {
            const gap = Math.abs(pier.y - bottom)
            if (gap < distance && box.x < pier.x + pier.width && box.x + (box.width ?? 1) > pier.x) {
                distance = gap
                box.y = pier.y - (box.height ?? 0)
            }
        }
    }
    overlay.onpointerdown = event => {
        if (drag || event.button !== 0) return
        const from = position(event), target = hit(from)
        if (!target) return
        player.pause()
        choose(target.key)
        if (!editor.editable) return
        overlay.setPointerCapture(event.pointerId)
        drag = {...target, pointer: event.pointerId, from, box: bounds(target.key), changed: false}
    }
    overlay.onpointermove = event => {
        if (!drag || event.pointerId !== drag.pointer) return
        const point = position(event), dx = point.x - drag.from.x, dy = point.y - drag.from.y
        const box = {...drag.box}
        if (drag.resize) {
            box.width += dx
            box.height += dy
        } else {
            if (drag.key !== "fall") box.x += dx
            box.y += dy
            snap(drag.key, box)
        }
        drag.changed = dx !== 0 || dy !== 0
        drag.candidate = box
        if (box.width <= 0 || box.height <= 0) return
        draw()
    }
    overlay.onpointerup = event => {
        if (drag?.pointer !== event.pointerId) return
        const operation = drag
        drag = null
        if (editor.tab === "scene" && operation.changed) editor.edit([command(operation.key, operation.candidate)])
        draw()
    }
    overlay.onlostpointercapture = event => {
        if (drag?.pointer === event.pointerId) { drag = null; draw() }
    }
    el("shapeForm").onsubmit = event => {
        event.preventDefault()
        const box = Object.fromEntries([...el("coords").querySelectorAll("input")].map(f => [f.name, f.valueAsNumber]))
        editor.edit([command(selection, box)])
    }
    pan.oninput = () => { player.pause(); follow(pan.valueAsNumber) }
    on("centerView", () => follow(player.run.at(player.tick)[7]))
    on("add", () => {
        const y = doc().spawn.y < 140 ? 164 : 110
        if (editor.edit([[2, camera + 200, y, 80, 20]])) choose(doc().solids.length - 1, true)
    })
    on("remove", () => { if (isPier(selection)) editor.edit([[3, selection]]) })
    return {configure, draw, get camera() { return camera }}
}
