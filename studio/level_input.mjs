// DOM coordinates and physical controls only. The Blood editor picks, snaps,
// validates, ticks and decides which live values can enter the project.
function levelInput({get, selected, send, edit, flush, render, warn, save, close, frameUpdate, blocked}) {
    const desk = el("levelDesk"), frame = el("lvFrame"), pad = el("lvPad")
    const pressed = new Map()
    const arrows = new Set()
    let arrowMode
    const directions = {ArrowLeft: 1, KeyA: 1, ArrowRight: 2, KeyD: 2, ArrowUp: 4, KeyW: 4, ArrowDown: 8, KeyS: 8}
    let tool, gesture, cursor, pending = 0
    const state = () => get().state
    const mode = () => state().status.mode
    const active = () => desk.open && !blocked() && !document.querySelector("dialog[open]:not(#levelDesk)")
    const focus = () => frame.focus({preventScroll: true})
    const mask = () => {
        let value = 0
        for (const bits of pressed.values()) value |= bits
        return value
    }
    function clearKeys() {
        pressed.clear()
        pending = 0
        for (const button of pad.children) button.classList.remove("pressed")
    }
    const loop = createFrameLoop(ns => {
        try {
            const previous = state()
            const next = get().advance(ns, mask(), pending)
            pending = 0
            if (next.status.mode === "Playing") frameUpdate(previous)
            else render()
        } catch (error) {
            pause()
            warn(error)
        }
    }, () => {
        // Studio can lose focus before the lazy project module has loaded.
        if (!desk.open || !get()) return
        arrows.clear()
        cancelGesture()
        pause()
    })
    function pause() {
        clearKeys()
        if (desk.open && mode() === "Playing") send("Pause")
    }
    function toggle() {
        if (mode() === "Playing") return pause()
        if (mode() === "Won" && !send("Stop")) return
        if (!flush()) return
        cancel()
        if (send(mode() === "Editing" ? "Play" : "Resume")) {
            focus()
            el("lvMonitor").scrollIntoView({block: "nearest"})
        }
    }
    function stop() {
        clearKeys()
        cancel()
        if (send("Stop")) focus()
    }
    function syncLoop() {
        // Repeats belong to the mode where the physical press began.
        // A held movement key must never step or edit after Pause or Stop.
        if (arrowMode !== mode()) {
            arrows.clear()
            arrowMode = mode()
        }
        if (mode() === "Playing") loop.start()
        else { loop.stop(); clearKeys() }
    }
    for (const button of pad.children) {
        function release(event) {
            pressed.delete(event.pointerId)
            button.classList.remove("pressed")
        }
        button.onpointerdown = event => {
            if (mode() !== "Playing") return
            event.preventDefault()
            button.setPointerCapture(event.pointerId)
            const bit = directions[button.dataset.key]
            pressed.set(event.pointerId, bit)
            pending |= bit
            button.classList.add("pressed")
        }
        button.onpointerup = button.onpointercancel = button.onlostpointercapture = release
        button.oncontextmenu = event => event.preventDefault()
        button.onclick = event => {
            if (!event.detail && mode() === "Playing") pending |= directions[button.dataset.key]
        }
    }
    on("lvPlay", toggle)
    on("lvStop", stop)
    function step(input) {
        if (flush()) send({Step: {input}})
    }
    on("lvStep", () => step(0))
    function outline(id, r) {
        const box = el(id)
        box.hidden = !r
        if (r) Object.assign(box.style, {
            left: 100*r.x/frame.width + "%", top: 100*r.y/frame.height + "%",
            width: 100*r.width/frame.width + "%", height: 100*r.height/frame.height + "%"
        })
    }
    function guide(show) {
        const grid = state().grid
        el("lvGuide").hidden = !show || grid === 1
        el("lvGuide").style.backgroundSize = (grid*100/frame.width) + "% " + (grid*100/frame.height) + "%"
    }
    function hints() {
        const parent = selected()
        const placing = Boolean(tool)
        for (const button of el("lvPalette").children)
            button.setAttribute("aria-pressed", String(button.dataset.kind === tool?.kind))
        el("lvPlace").hidden = el("lvCancel").hidden = !placing
        el("lvTarget").textContent = placing ? "" : parent?.kind === "Group" ? "Into " + parent.name : "Scene root"
        el("lvHelp").textContent = placing ? tool.hint + " Click the scene or press Enter to place." :
            "Choose a tool, then click the scene. Drag an object to move it."
        const editing = mode() === "Editing"
        const status = state().status
        el("lvHint").textContent = placing ? "Place " + tool.kind + (parent?.kind === "Group" ? " in " + parent.name : "") :
            editing ? (parent ? "Drag to move · Arrows to nudge" : "Select an object or choose a tool below.") :
            status.mode === "Playing" ? "Arrows or WASD to move · P to pause" :
            status.mode === "Won" ? "Play again or stop to return." : "Try a transform or choose changes to keep."
    }
    function preview(r) {
        cursor = r
        outline("lvGhost", r)
        guide(true)
        if (r) el("lvPointer").textContent = r.x + ", " + r.y + " px"
    }
    function moveTool(x, y) {
        preview(get().preview({Place: {kind: tool.kind, x, y}}))
    }
    function cancelGesture() {
        gesture = null
        if (!tool) {
            cursor = null
            outline("lvGhost", null)
            guide(false)
        }
    }
    function cancel() {
        tool = null
        cancelGesture()
        if (get()) hints()
    }
    function arm(item) {
        if (!flush()) return
        const again = tool === item
        cancel()
        if (again) return
        tool = item
        hints()
        moveTool(Math.floor((frame.width-item.size.width)/2), Math.floor((frame.height-item.size.height)/2))
        focus()
        el("lvMonitor").scrollIntoView({block: "nearest"})
    }
    function flushForCanvas() {
        // Submitting an inspector edit redraws the scene and cancels the
        // current tool. Keep the placement the user is about to confirm.
        const item = tool, position = cursor
        if (!flush()) return false
        if (item && !tool) {
            tool = item
            hints()
            preview(position)
        }
        return true
    }
    function place() {
        if (!tool || !cursor || !flushForCanvas()) return
        const parent = selected()?.kind === "Group" ? selected().id : 0
        if (edit({Add: {kind: tool.kind, parent, x: cursor.x, y: cursor.y}})) {
            cancel()
            focus()
        }
    }
    on("lvPlace", place)
    on("lvCancel", cancel)
    function point(event) {
        const box = frame.getBoundingClientRect()
        return {
            x: Math.floor((event.clientX-box.left)*frame.width/box.width),
            y: Math.floor((event.clientY-box.top)*frame.height/box.height)
        }
    }
    function nearHandle(r, pt) {
        const hit = 11*frame.width/frame.getBoundingClientRect().width
        return Math.abs(r.x+r.width-pt.x) <= hit && Math.abs(r.y+r.height-pt.y) <= hit
    }
    frame.onpointerdown = event => {
        if (event.button !== 0 || gesture || !flushForCanvas()) return
        const at = point(event)
        focus()
        if (mode() === "Playing") pause()
        if (mode() === "Won") { send({Pick: at}); return }
        const node = selected(), area = node?.rect
        const resize = node?.sizable && nearHandle(area, at)
        const group = node?.kind === "Group" && area && at.x >= area.x && at.y >= area.y &&
            at.x < area.x+area.width && at.y < area.y+area.height
        if (!tool && !resize && !group && !send({Pick: at})) return
        if (!tool && !selected()?.rect) return
        frame.setPointerCapture(event.pointerId)
        gesture = {pointer: event.pointerId, at, resize, group, node: selected(), stamp: state().at, moved: false}
        if (tool) moveTool(at.x-Math.floor(tool.size.width/2), at.y-Math.floor(tool.size.height/2))
    }
    frame.onpointermove = event => {
        if (gesture && event.pointerId !== gesture.pointer) return
        const pt = point(event)
        if (tool) return moveTool(pt.x-Math.floor(tool.size.width/2), pt.y-Math.floor(tool.size.height/2))
        if (!gesture) {
            const node = selected()
            frame.style.cursor = node?.sizable && nearHandle(node.rect,pt) ? "nwse-resize" : "crosshair"
            el("lvPointer").textContent = pt.x + ", " + pt.y + " px"
            return
        }
        const {node, at, resize} = gesture
        const dx = pt.x-at.x, dy = pt.y-at.y
        if (!dx && !dy && !gesture.moved) return
        gesture.moved = true
        const rect = {...node.rect}
        if (resize) { rect.width += dx; rect.height += dy }
        else { rect.x += dx; rect.y += dy }
        preview(get().preview({Transform: {id: node.id, rect}}))
    }
    frame.onpointerup = event => {
        if (event.pointerId !== gesture?.pointer) return
        const {node, at, group, moved, stamp} = gesture
        const rect = cursor
        cancelGesture()
        if (tool) return place()
        if (group && !moved) return send({Pick: at})
        if (moved && rect && Object.keys(rect).some(k => rect[k] !== node.rect[k]))
            edit({Transform: {id: node.id, rect}}, stamp)
    }
    frame.onpointercancel = frame.onlostpointercapture = event => {
        if (event.pointerId === gesture?.pointer) cancelGesture()
    }
    frame.oncontextmenu = event => event.preventDefault()
    function nudge(bit) {
        if (!flushForCanvas()) return
        const n = state().grid, dx = bit === 1 ? -n : bit === 2 ? n : 0, dy = bit === 4 ? -n : bit === 8 ? n : 0
        if (tool) {
            if (cursor) moveTool(cursor.x+dx, cursor.y+dy)
            return
        }
        const node = selected()
        if (!node?.rect) return
        const rect = {...node.rect, x: node.rect.x+dx, y: node.rect.y+dy}
        edit({Transform: {id: node.id, rect}})
    }
    desk.oncancel = event => {
        event.preventDefault()
        if (blocked()) return
        if (tool || gesture) cancel()
        else if (mode() !== "Editing") stop()
        else close()
    }
    window.addEventListener("keydown", event => {
        if (!active() || event.altKey) return
        const {code, target} = event, typing = target.closest("input,select,textarea")
        if (event.metaKey || event.ctrlKey) {
            if (code === "KeyS") {
                event.preventDefault()
                if (!event.repeat && mode() === "Editing") save(event.shiftKey)
            } else if (!typing && (code === "KeyZ" || code === "KeyD" || code === "KeyY")) {
                event.preventDefault()
                if (!event.repeat) el(code === "KeyD" ? "lvDuplicate" : code === "KeyY" || event.shiftKey ? "lvRedo" : "lvUndo").click()
            }
            return
        }
        if (typing || gesture) return
        const bit = directions[code]
        if (bit && mode() === "Playing") {
            event.preventDefault()
            if (!event.repeat) { pressed.set(code, bit); pending |= bit }
        } else if (code === "KeyP" || (code === "Space" && !target.closest("button,summary"))) {
            event.preventDefault()
            if (!event.repeat) toggle()
        } else if (code === "Enter" && tool && target === frame) {
            event.preventDefault()
            if (!event.repeat) place()
        } else if (bit && code.startsWith("Arrow") && (target === frame || target.closest("#lvNodes"))) {
            event.preventDefault()
            if (event.repeat && !arrows.has(code)) return
            arrows.add(code)
            if (mode() === "Paused") step(bit)
            else if (mode() === "Editing") nudge(bit)
        } else if (code === "Delete" && !event.repeat && mode() === "Editing") {
            event.preventDefault()
            el("lvDelete").click()
        }
    })
    window.addEventListener("keyup", event => {
        pressed.delete(event.code)
        arrows.delete(event.code)
    })
    return {
        arm, cancel, pause, stop, syncLoop,
        show() {
            const node = selected()
            outline("lvOutline", mode() === "Playing" || node?.taken ? null : node?.rect)
            el("lvOutline").dataset.resize = Boolean(node?.sizable && mode() !== "Won")
            el("lvPointer").textContent = frame.width + " × " + frame.height
            hints()
        }
    }
}
