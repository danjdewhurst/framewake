let drag = null, point = {x:4,y:6}
const shortcuts = {KeyB:"Paint",KeyF:"Fill",KeyE:"Erase",KeyI:"Pick",KeyS:"Start"}
const tips = {
    Paint:"Drag to paint · Esc cancels", Fill:"Fill a connected region", Erase:"Drag to erase a stroke",
    Pick:"Pick a tile on the active layer", Start:"Set the runner’s start"
}
function updateTool() {
    for (const b of all("#brushes button")) pressed(b,b.dataset.tool === tool && !pan)
    pressed($("pan"),pan)
    $("world").dataset.pan = pan
    text("active",editing() ? layerNames[layer] : sample.mode)
    text("hint",!editing() ? "One tick per step" : pan ? "Drag to pan" : !(visible & (1 << layer)) ?
        "Layer hidden · Select it to paint" : tips[tool])
}
function setTool(next) {
    cancelStroke()
    pan = false
    tool = next
    updateTool()
}
function setZoom(value) {
    cancelStroke()
    zoom = value
    pan = false
    const factor = scene.clientWidth < 560 ? 3 : 2
    $("world").style.width = zoom ? factor*100 + "%" : "100%"
    $("zoom").querySelector("span").textContent = zoom ? "Fit" : "Zoom"
    pressed($("zoom"),zoom)
    $("pan").hidden = !zoom
    if (zoom) {
        const v = $("viewport")
        v.scrollTop = (point.y+.5)/12*scene.clientHeight-v.clientHeight/2
        v.scrollLeft = (point.x+.5)/24*scene.clientWidth-v.clientWidth/2
    }
    if (sample) updateTool()
}
function cellAt(e) {
    // A captured pointer can leave the viewport while still falling on a
    // clipped part of the zoomed canvas. Cancel the whole stroke there.
    if (zoom) {
        const view = $("viewport"), box = view.getBoundingClientRect()
        const x = e.clientX-box.left, y = e.clientY-box.top
        if (x < 0 || y < 0 || x >= view.clientWidth || y >= view.clientHeight) return null
    }
    const r = scene.getBoundingClientRect()
    const x = Math.floor((e.clientX-r.left)*report.columns/r.width)
    const y = Math.floor((e.clientY-r.top)*report.rows/r.height)
    return x >= 0 && x < report.columns && y >= 0 && y < report.rows ? {x,y} : null
}
function cursor(at) {
    const marker = $("cursor")
    marker.hidden = !at || !editing() || pan
    if (marker.hidden) { text("position","16 px"); return }
    point = at
    marker.style.left = (at.x/report.columns*100) + "%"
    marker.style.top = (at.y/report.rows*100) + "%"
    text("position","X " + at.x + "  Y " + at.y)
}
function cancelStroke() {
    const old = drag
    drag = null
    if (old) {
        if (scene.hasPointerCapture(old.pointer)) scene.releasePointerCapture(old.pointer)
        if (old.brush) draw()
    }
    cursor(null)
}
function actionAt(at, mode) {
    if (mode === "Start") return edit({Spawn:{at}})
    if (!(visible & (1 << layer))) { message("Select the hidden layer to show it first.",true); return }
    if (mode === "Pick") {
        const id = report.tiles[(layer*report.rows+at.y)*report.columns+at.x]
        if (id) choose(id)
        else message("No tile on " + layerNames[layer] + " here.")
        return
    }
    return {layer,tile:mode === "Erase" ? 0 : selected,fill:mode === "Fill",cells:[at]}
}
// Pointer delivery can skip whole cells. Interpolate in grid space, then
// send a single bounded, de-duplicated brush to Blood on pointer release.
function extend(at) {
    const {brush,last,seen} = drag
    if (brush.fill) return
    const dx = at.x-last.x, dy = at.y-last.y
    const distance = Math.max(Math.abs(dx),Math.abs(dy))
    for (let i = 1; i <= distance; ++i) {
        const x = last.x+Math.round(dx*i/distance)
        const y = last.y+Math.round(dy*i/distance)
        const key = y*report.columns+x
        if (!seen.has(key)) {
            seen.add(key)
            brush.cells.push({x,y})
        }
    }
    drag.last = at
}
function preview() {
    try { draw(drag.brush) }
    catch (err) { cancelStroke(); fail(err) }
}
function down(e) {
    if (!editing() || drag || !e.isPrimary || (e.button !== 0 && e.button !== 2)) return
    const at = cellAt(e)
    if (!at) return
    e.preventDefault()
    scene.focus({preventScroll:true})
    const pointer = e.pointerId
    if (pan) {
        drag = {pointer,x:e.clientX,y:e.clientY,left:$("viewport").scrollLeft,top:$("viewport").scrollTop}
    } else {
        cursor(at)
        const brush = actionAt(at,e.button === 2 ? "Erase" : tool)
        if (!brush?.cells) return
        drag = {pointer,brush,last:at,seen:new Set([at.y*report.columns+at.x])}
    }
    scene.setPointerCapture(pointer)
    if (drag.brush) preview()
}
function move(e) {
    if (!editing() || (drag && e.pointerId !== drag.pointer)) return
    if (drag && !drag.brush) {
        $("viewport").scrollLeft = drag.left+drag.x-e.clientX
        $("viewport").scrollTop = drag.top+drag.y-e.clientY
        return
    }
    const at = cellAt(e)
    cursor(at)
    if (!drag) return
    if (!at) { cancelStroke(); message("Stroke cancelled outside the map."); return }
    if (drag.last.x === at.x && drag.last.y === at.y) return
    extend(at)
    preview()
}
function up(e) {
    if (!drag || e.pointerId !== drag.pointer) return
    const at = cellAt(e)
    if (!at || !drag.brush) { cancelStroke(); return }
    extend(at)
    const brush = drag.brush
    drag = null
    if (!edit({Stroke:{brush}})) draw()
    if (e.pointerType !== "touch") cursor(at)
}
function showCell() {
    cursor(point)
    $("cursor").scrollIntoView({block:"nearest",inline:"nearest"})
}
function keydown(e) {
    if (document.querySelector("dialog[open]") || e.altKey) return
    const code = e.code
    if (e.ctrlKey || e.metaKey) {
        if (code === "KeyS" || code === "KeyZ" || code === "KeyY") {
            e.preventDefault()
            if (!editing()) return
            if (code === "KeyS") save()
            else $(e.shiftKey || code === "KeyY" ? "redo" : "undo").click()
        }
        return
    }
    if (e.key === "Escape") {
        if (!editing()) stop()
        else {
            cancelStroke()
            if (pan) setTool(tool)
            if (e.target === scene) showCell()
        }
        return
    }
    if (live() && e.target.closest("button[data-mask]") && (code === "Space" || e.key === "Enter")) {
        if (e.repeat) e.preventDefault()
        return
    }
    if (running && live() && directions[code]) {
        e.preventDefault()
        if (!e.repeat) press(code,directions[code],e)
        return
    }
    if (e.key === "?") { help(e); return }
    if (code === "KeyR" && !editing()) return
    if (code === "KeyP" || code === "KeyR" || code === "KeyC" || code === "KeyG") {
        e.preventDefault()
        if (e.repeat) return
        // Preserve the original keyboard timestamp, including resume.
        if (code === "KeyP" || code === "KeyR") {
            const replay = code === "KeyR"
            if (!$(replay ? "replay" : "play").disabled) play(replay,e)
        } else $(code === "KeyC" ? "collisions" : "grid").click()
        return
    }
    if (!editing()) return
    if (shortcuts[code]) { setTool(shortcuts[code]); scene.focus({preventScroll:true}); showCell(); return }
    if (e.target !== scene || drag) return
    if (code.startsWith("Arrow")) {
        e.preventDefault()
        if (pan) setTool(tool)
        point.x = Math.max(0,Math.min(report.columns-1,point.x+(code === "ArrowRight")-(code === "ArrowLeft")))
        point.y = Math.max(0,Math.min(report.rows-1,point.y+(code === "ArrowDown")-(code === "ArrowUp")))
        showCell()
    }
    if (code === "Enter" || code === "Delete") {
        e.preventDefault()
        if (pan) return
        if ($("cursor").hidden) { showCell(); return }
        const brush = actionAt(point,code === "Delete" ? "Erase" : tool)
        if (brush?.cells) edit({Stroke:{brush}})
        cursor(point)
    }
}
function bindBrush() {
    const narrow = matchMedia("(max-width: 760px)")
    function placeHistory() {
        for (const button of [$("undo"),$("redo")]) {
            if (narrow.matches) $("caption").insertBefore(button,$("pan"))
            else $("tools").append(button)
        }
    }
    placeHistory()
    narrow.addEventListener("change",placeHistory)
    scene.onpointerdown = down
    scene.onpointermove = move
    scene.onpointerup = up
    scene.onpointercancel = scene.onlostpointercapture = e => {
        if (drag?.pointer === e.pointerId) cancelStroke()
    }
    scene.onpointerleave = () => { if (!drag) cursor(null) }
    scene.oncontextmenu = e => e.preventDefault()
    scene.onfocus = () => { if (editing()) cursor(point) }
    scene.onblur = cancelStroke
    document.addEventListener("keydown",keydown)
    document.addEventListener("keyup", e => lift(e.code,e))
    for (const b of all("#brushes button")) b.onclick = () => setTool(b.dataset.tool)
    $("zoom").onclick = () => setZoom(!zoom)
    $("pan").onclick = () => { cancelStroke(); pan = !pan; updateTool() }
}
