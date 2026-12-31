const $ = id => document.getElementById(id)
const all = selector => [...document.querySelectorAll(selector)]
const pressed = (node, value) => node.setAttribute("aria-pressed", String(value))
const icon = (node, id) => node.querySelector("use").setAttribute("href", "#" + id)
const text = (id, value) => { $(id).textContent = value }
const layerNames = ["Back", "Ground", "Front"]
const frameNames = ["Footbridge", "Masonry", "Crate", "Lantern", "Bluebells", "Grass", "Pennant",
    "Vines", "Fir", "Bramble", "Signpost", "Sun gate", "Amber", "Poppies",
    "Vault", "Ivy", "Pendant", "Crystal", "Boulder"]
const kindNames = {Clear: "Passable", Solid: "Solid", OneWay: "One-way"}
const nameOf = frame => frame.id <= 16 ? "Meadow" : frameNames[frame.id - 17] || "Sprite " + frame.id
const scene = $("scene"), ctx = scene.getContext("2d", {alpha:false})
const image = ctx.createImageData(scene.width,scene.height)
const wasm = Uint8Array.from(atob($("terrainWasm").textContent), c => c.charCodeAt(0))
const engine = await createTerrain(wasm)
let editor, report, sample, manifest, packed, saved, selected = 1, layer = 1, visible = 7, tool = "Paint"
let grid = false, collisions = false, zoom = false, pan = false, dirty = false, openRequest = 0
let noticeTimer, running = false, lastTime = 0, raf = 0
const live = () => sample.mode === "Play"
const editing = () => sample.mode === "Edit"
const finished = () => sample.tick === sample.duration
const current = () => manifest.frames.find(f => f.id === selected)
const buttons = new Map()
const directions = {ArrowLeft:1,KeyA:1,ArrowRight:2,KeyD:2,Space:4,ArrowUp:4,KeyW:4}

function message(value, error = false) {
    const modal = $("sliceDialog").open ? $("sliceDialog") : $("atlas")
    const node = modal.open ? modal.querySelector(".notice") : $("message")
    node.textContent = value
    node.dataset.error = error
    if (node === $("message")) {
        node.hidden = false
        clearTimeout(noticeTimer)
        noticeTimer = setTimeout(() => { node.hidden = true }, error ? 5200 : 2600)
    }
}
function fail(err) { message(err.message, true) }
function download(data, name, type = "application/octet-stream") {
    const a = document.createElement("a")
    a.href = URL.createObjectURL(new Blob([data],{type}))
    a.download = name
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 30000)
    message("Download requested · " + name)
}
function mark(value) {
    dirty = value
    $("dirty").hidden = !dirty
}
function save() {
    try {
        const base = $("title").textContent.replace(/[^a-zA-Z0-9_-]+/g,"-").slice(0,64).toLowerCase()
        const bytes = editor.save()
        download(bytes, (base || "level") + ".fwterrain")
        // anchor.click cannot confirm a successful write. Keep the
        // original comparison bytes and the warning until a file opens.
    } catch (err) { fail(err) }
}
function replace(next, name) {
    cancelStroke()
    const previous = editor
    editor = next
    saved = next.save()
    previous?.close()
    text("title",name)
    selected = layer = 1
    visible = 7
    tool = "Paint"
    mark(false)
    setZoom(false)
    refresh(true)
}
async function openLevel() {
    const file = $("file").files[0]
    $("file").value = ""
    if (!file) return
    const request = ++openRequest
    try {
        if (file.size > TERRAIN_LIMIT) throw new Error("Use a level of at most 1 MiB.")
        const data = await file.arrayBuffer()
        if (request !== openRequest || !editing() || drag || document.querySelector("dialog[open]")) return
        const next = engine.open(new Uint8Array(data))
        if (dirty && !confirm("Replace the edited level? Check that your download finished first.")) {
            next.close()
            return
        }
        replace(next,file.name.replace(/\.fwterrain$/i,"") || "Untitled")
        message("Level opened. Replay uses the saved inputs.")
    } catch (err) { if (request === openRequest) fail(err) }
}

function draw(brush = null) {
    editor.paint(image.data, visible, collisions, brush)
    ctx.putImageData(image,0,0)
}
// Scroll only the swatches or sheet, keeping the canvas in view on touch.
function reveal(tray, target) {
    const item = target.getBoundingClientRect(), box = tray.getBoundingClientRect()
    if (item.top < box.top) tray.scrollTop -= box.top-item.top+2
    else if (item.bottom > box.bottom) tray.scrollTop += item.bottom-box.bottom+2
}
function choose(id, paint = true) {
    selected = id
    if (paint && tool !== "Fill") setTool("Paint")
    const f = current()
    text("spriteName",nameOf(f))
    text("spriteInfo", (f.family ? "Auto-tile · " : "") + kindNames[f.settings.kind] + ` · ${f.width} × ${f.height}`)
    for (const b of all("#tiles button")) {
        const active = +b.dataset.id === id
        pressed(b,active)
        if (active) reveal($("tiles"),b)
    }
    updateTool()
}
function palette() {
    manifest = JSON.parse(editor.manifest())
    packed = atlasImage(editor,manifest)
    $("tiles").replaceChildren()
    for (const f of manifest.frames) {
        if (f.family && f.id !== f.family) continue
        const b = document.createElement("button")
        b.dataset.id = f.id
        b.classList.toggle("auto", !!f.family)
        b.title = nameOf(f) + " · " + kindNames[f.settings.kind] + (f.family ? " · Auto-tile" : "")
        b.setAttribute("aria-label", nameOf(f))
        b.append(thumbnail(packed, f))
        b.onclick = () => choose(f.id)
        $("tiles").append(b)
    }
    if (!current()) selected = manifest.frames[0].id
}
function buildLayers() {
    for (const i of [2,1,0]) {
        const row = document.createElement("div")
        row.className = "layer"
        row.id = "layer" + i
        const pick = document.createElement("button")
        pick.className = "pickLayer"
        pick.setAttribute("aria-label", "Paint on " + layerNames[i])
        const thumb = document.createElement("canvas")
        thumb.width = 40
        thumb.height = 28
        pick.append(thumb,layerNames[i],document.createElement("span"))
        pick.onclick = () => { cancelStroke(); layer = i; visible |= 1 << i; layers(); updateTool(); draw() }
        const eye = $("undo").cloneNode(true)
        eye.removeAttribute("id")
        eye.title = "Toggle " + layerNames[i]
        eye.setAttribute("aria-label",eye.title)
        eye.onclick = () => { cancelStroke(); visible ^= 1 << i; layers(); updateTool(); draw() }
        row.append(pick,eye)
        $("layers").append(row)
    }
}
function layers() {
    const size = report.columns*report.rows
    for (let i = 0; i < 3; i++) {
        const row = $("layer" + i)
        row.classList.toggle("selected", i === layer)
        const pick = row.firstChild, eye = row.lastChild, show = !!(visible & (1 << i))
        pressed(pick,i === layer)
        pressed(eye,show)
        icon(eye,show ? "eye" : "hiddenEye")
        pick.disabled = !editing()
        const used = report.tiles.slice(i*size,(i+1)*size).filter(Boolean)
        pick.lastChild.textContent = used.length
        const canvas = pick.firstChild
        const c = canvas.getContext("2d")
        c.clearRect(0,0,40,28)
        c.imageSmoothingEnabled = false
        const icons = [...new Set(used)].slice(0,2)
        icons.forEach((id,j) => {
            const f = manifest.frames.find(frame => frame.id === id)
            const scale = Math.min(18/f.width,24/f.height)
            c.drawImage(packed,f.x,f.y,f.width,f.height,1+20*j,26-Math.round(f.height*scale),
                Math.round(f.width*scale),Math.round(f.height*scale))
        })
    }
}
function refresh(art = false) {
    // A delayed read cannot overwrite a new level or a more recent edit.
    ++openRequest
    report = editor.report()
    sample = report.status
    if (art) palette()
    choose(selected,false)
    layers()
    text("capacity", `${report.groups} steps · ${report.remaining.toLocaleString("en-US")} tile writes left`)
    $("capacity").classList.toggle("warn", !report.groups || !report.remaining)
    state()
    draw()
}
function edit(action) {
    cancelStroke()
    try {
        editor.command(action)
        const old = report.groups
        refresh(!action.Stroke && !action.Spawn)
        if (action === "Undo" || action === "Redo") {
            const bytes = editor.save()
            mark(bytes.length !== saved.length || !bytes.every((b,i) => b === saved[i]))
        } else if (old !== report.groups) mark(true)
        return true
    } catch (err) { fail(err); return false }
}

function state() {
    const lock = !editing()
    for (const node of all("#brushes button, #tiles button, #layers .pickLayer, #editSprite, #openAtlas, #import, #new, #open, #save"))
        node.disabled = lock
    $("undo").disabled = lock || !report.undo
    $("redo").disabled = lock || !report.redo
    $("world").dataset.play = lock
    $("play").querySelector("span").textContent = running ? "Pause" : lock ? "Resume" : "Play"
    icon($("play"),running ? "pauseIcon" : "playIcon")
    $("play").disabled = lock ? finished() : !report.groups
    $("replay").hidden = lock
    $("stop").hidden = !lock
    $("keep").hidden = !live() || running
    $("keep").disabled = !sample.tick
    $("pad").hidden = !live() || !running
    $("timeline").disabled = live()
    $("previous").disabled = running || live() || !sample.tick
    $("next").disabled = running || finished()
    $("zoom").disabled = lock
    updateTool()
    readout()
}
function readout() {
    const s = sample, t = $("timeline")
    t.max = s.duration
    t.value = s.tick
    t.style.setProperty("--played", (100*s.tick/s.duration) + "%")
    text("tick",s.tick + " / " + s.duration)
    const contact = s.blocked ? "Blocked" : s.grounded ? "Grounded" : s.jumped ? "Jump" : s.wall ? "Wall" :
        s.y >= scene.height || s.x < -10 || s.x >= scene.width ? "Off map" : "Airborne"
    text("pose",`${s.x}, ${s.y} · ${contact}`)
    const info = editing() ? (s.blocked ? "The runner starts inside a solid. Move Start or erase the tile." :
        !report.groups ? "Undo a change or save and reopen the level to record a new run." :
        "Play to record a run, or replay the saved path.") : live() ?
        (running ? "Move with ← → or A D. Press Space to jump." : "Keep these inputs or stop to discard.") :
        (finished() ? "Replay complete. Scrub to inspect a tick." : running ?
            "Replaying saved inputs · 60 ticks/s" : "Replay paused. Step or scrub to inspect a tick.")
    text("runText",info)
}
function release() {
    buttons.clear()
    for (const b of all("#pad button")) b.classList.remove("held")
    if (editor && !editing()) editor.command("Release")
}
function freeze() {
    cancelAnimationFrame(raf)
    running = false
    release()
    state()
}
// A queued event belongs to the time it was generated. Some hosts
// report Unix milliseconds instead of time since the page opened.
function eventTime(event) {
    const now = performance.now()
    let at = event?.timeStamp
    if (at >= performance.timeOrigin) at -= performance.timeOrigin
    return at >= 0 && at <= now ? at : now
}
// Sample the old held buttons through this event before changing them.
// A frame timestamp may precede Play, Resume or the latest input event.
function advanceTo(now) {
    if (!running) return false
    try {
        const time = Math.max(lastTime,Math.round(now*1e6))
        let mask = 0
        for (const bits of buttons.values()) mask |= bits
        editor.advance(time-lastTime,mask)
        lastTime = time
        const tick = sample.tick
        sample = editor.sample()
        if (sample.tick !== tick) { draw(); readout() }
        if (finished()) freeze()
    } catch (err) { freeze(); fail(err) }
    return running
}
function pause(event) {
    if (advanceTo(eventTime(event))) freeze()
}
function playFrame(now) {
    if (advanceTo(now)) raf = requestAnimationFrame(playFrame)
}
function play(replay,event) {
    cancelStroke()
    if (running) { pause(event); return }
    if (!editing() && finished()) return
    try {
        if (editing()) editor.command(replay ? "Replay" : "Play")
        setZoom(false)
        sample = editor.sample()
        $("cursor").hidden = true
        running = true
        state()
        draw()
        lastTime = Math.round(eventTime(event)*1e6)
        raf = requestAnimationFrame(playFrame)
    } catch (err) { fail(err) }
}
function stop(keep = false) {
    if (editing()) return
    if (running) pause()
    const groups = report.groups
    if (edit(keep ? "Keep" : "Stop") && keep)
        message(groups === report.groups ? "Inputs unchanged." : "Saved inputs replaced. Undo restores the previous run.")
}
function seek(tick) {
    cancelStroke()
    try {
        if (running) pause()
        if (live()) editor.command({Step:{input:0}})
        else editor.command({Seek:{tick}})
        setZoom(false)
        $("cursor").hidden = true
        sample = editor.sample()
        state()
        draw()
    } catch (err) { readout(); fail(err) }
}
function press(code,mask,event,pulse = false) {
    if (!live() || !advanceTo(eventTime(event))) return
    if (pulse || mask === 4) editor.command({Pulse:{input:mask}})
    else buttons.set(code,mask)
}
function lift(code,event) {
    if (buttons.has(code) && advanceTo(eventTime(event))) buttons.delete(code)
}
for (const btn of all("#pad button")) {
    btn.onclick = e => {
        // A keyboard or assistive click has no pointer press to release.
        if (e.detail === 0) press(btn, +btn.dataset.mask, e, true)
    }
    btn.onpointerdown = e => {
        if (e.button !== 0 || !running) return
        e.preventDefault()
        btn.setPointerCapture(e.pointerId)
        press(e.pointerId, +btn.dataset.mask, e)
        if (running) btn.classList.add("held")
    }
    btn.onpointerup = btn.onpointercancel = btn.onlostpointercapture = e => {
        lift(e.pointerId,e)
        btn.classList.remove("held")
    }
}

$("play").onclick = e => play(false,e)
$("replay").onclick = e => play(true,e)
$("stop").onclick = () => stop()
$("keep").onclick = () => stop(true)
$("timeline").oninput = () => seek(+$("timeline").value)
$("previous").onclick = () => seek(sample.tick-1)
$("next").onclick = () => seek(sample.tick+1)
$("new").onclick = () => $("newDialog").showModal()
$("clear").onclick = () => {
    $("newDialog").close()
    if (edit("Clear")) {
        setTool("Paint")
        message("Layers cleared. Your atlas, start and run are unchanged.")
    }
}
for (const id of ["blank","example"]) $(id).onclick = () => {
    replace(engine[id](),id === "blank" ? "Untitled" : "Sundown Pass")
    $("newDialog").close()
}
$("open").onclick = () => $("file").click()
$("file").onchange = openLevel
$("save").onclick = save
function help(event) {
    if (running) pause(event)
    cancelStroke()
    $("guide").showModal()
}
$("help").onclick = help
for (const b of all("[data-close]")) b.onclick = () => b.closest("dialog").close()
$("undo").onclick = () => edit("Undo")
$("redo").onclick = () => edit("Redo")
$("grid").onclick = () => { grid = !grid; pressed($("grid"),grid); $("lines").hidden = !grid }
$("collisions").onclick = () => {
    cancelStroke()
    collisions = !collisions
    pressed($("collisions"),collisions)
    $("legend").hidden = !collisions
    draw()
}
function blur(event) {
    cancelStroke()
    if (running) pause(event)
}
window.addEventListener("blur",blur)
document.addEventListener("visibilitychange",e => { if (document.hidden) blur(e) })
window.addEventListener("beforeunload",event => {
    if (dirty || live()) { event.preventDefault(); event.returnValue = true }
})

buildLayers()
bindBrush()
bindAtlas()
replace(engine.example(),"Sundown Pass")
