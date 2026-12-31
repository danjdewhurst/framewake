function atlasImage(source, meta) {
    const node = document.createElement("canvas")
    node.width = meta.width
    node.height = meta.height
    const c = node.getContext("2d")
    const pixels = c.createImageData(meta.width,meta.height)
    source.paint(pixels.data,8)
    c.putImageData(pixels,0,0)
    return node
}
function thumbnail(source, frame) {
    const node = document.createElement("canvas")
    const size = Math.max(16,frame.width,frame.height)
    node.width = node.height = size
    node.getContext("2d").drawImage(source,frame.x,frame.y,frame.width,frame.height,
        Math.floor((size-frame.width)/2),Math.floor((size-frame.height)/2),frame.width,frame.height)
    return node
}
let activeFrame, movePivot = true, shapeDrag, sheet, sheetSerial = 0
const propertiesOf = () => {
    const settings = {kind:$("kind").value}
    for (const input of all("#properties input")) settings[input.name] = input.valueAsNumber
    // One-way movement uses only the top edge. Preserve the stored depth
    // on Apply, shrinking it only if the new top would put it out of bounds.
    if (settings.kind === "OneWay") settings.height = Math.min(settings.height, activeFrame.height - settings.y)
    if (settings.kind === "Clear") {
        const {x,y,width,height} = activeFrame.settings
        Object.assign(settings,{x,y,width,height})
    }
    return settings
}
function positionBox(node, rect, area) {
    node.style.left = rect.x/area.width*100 + "%"
    node.style.top = rect.y/area.height*100 + "%"
    node.style.width = rect.width/area.width*100 + "%"
    node.style.height = rect.height/area.height*100 + "%"
}
function showSettings() {
    const s = propertiesOf(), f = activeFrame
    $("bounds").hidden = $("boxFields").hidden = s.kind === "Clear"
    $("bounds").dataset.ledge = s.kind === "OneWay"
    const height = $("properties").elements.namedItem("height")
    height.parentElement.hidden = s.kind === "OneWay"
    for (const input of all("#boxFields input")) input.disabled = s.kind === "Clear" || input.parentElement.hidden
    $("anchor").style.left = s.pivot_x/f.width*100 + "%"
    $("anchor").style.top = s.pivot_y/f.height*100 + "%"
    positionBox($("bounds"),s,f)
    pressed($("pivot"),movePivot)
    pressed($("shape"),!movePivot)
    text("propertyHelp", movePivot ? "Tap to place the pivot on a pixel edge." :
        s.kind === "OneWay" ? "Drag across the top of the platform." : "Drag on the sprite to draw a solid box.")
}
function inspectFrame(id) {
    const f = manifest.frames.find(item => item.id === id)
    activeFrame = f
    $("frame").value = f.id
    $("sheetPng").querySelector("span").textContent = f.family ? "Set PNG" : "Sprite PNG"
    $("sheetPng").title = f.family ? "Download all 16 variants in a 4 × 4 grid" : "Download just this sprite"
    const canvas = $("sprite")
    canvas.width = f.width
    canvas.height = f.height
    const scale = Math.min(164/f.height,202/f.width)
    $("spriteWrap").style.width = f.width*scale + "px"
    $("spriteWrap").style.height = f.height*scale + "px"
    canvas.getContext("2d").drawImage(packed,f.x,f.y,f.width,f.height,0,0,f.width,f.height)
    positionBox($("packedCursor"),f,manifest)
    reveal($("packedView"),$("packedCursor"))
    shapeDrag = null
    if (f.settings.kind === "Clear") movePivot = true
    $("kind").value = f.settings.kind
    for (const input of all("#properties input")) {
        const axis = input.name.endsWith("x") || input.name === "width" ? f.width : f.height
        input.max = axis - Number(input.name === "x" || input.name === "y")
        input.value = f.settings[input.name]
    }
    $("familyNote").hidden = !f.family
    showSettings()
}
function updateAtlas(id, keepDraft = false) {
    const canvas = $("packed")
    canvas.width = packed.width
    canvas.height = packed.height
    canvas.getContext("2d").drawImage(packed,0,0)
    $("width").value = manifest.width
    text("atlasSize", `${manifest.width} × ${manifest.height} px`)
    text("packingNote",`${manifest.frames.length} sprites · ${128-report.issued} slots free. Repack changes the layout and keeps every tile ID. Download the PNG and JSON together.`)
    $("frame").replaceChildren()
    for (const f of manifest.frames) {
        const suffix = f.family ? " · mask " + (f.id-f.family) : ""
        $("frame").add(new Option(`#${f.id}  ${nameOf(f)}${suffix}`,String(f.id)))
    }
    if (keepDraft) {
        $("frame").value = id
        activeFrame = manifest.frames.find(f => f.id === id)
        positionBox($("packedCursor"),activeFrame,manifest)
        reveal($("packedView"),$("packedCursor"))
    } else inspectFrame(id)
}
function openAtlas() {
    cancelStroke()
    $("message").hidden = true
    movePivot = true
    $("atlas").querySelector(".notice").textContent = ""
    $("atlas").showModal()
    updateAtlas(selected)
    $("atlas").scrollTop = 0
}
function setMode(pivot) {
    movePivot = pivot
    if (!pivot && $("kind").value === "Clear") $("kind").value = "Solid"
    showSettings()
}
function spritePoint(e) {
    const f = activeFrame
    const r = $("spriteWrap").getBoundingClientRect()
    const at = (position,span,size) => Math.max(0,Math.min(size,position/span*size))
    return {x:at(e.clientX-r.left,r.width,f.width),y:at(e.clientY-r.top,r.height,f.height)}
}
function shiftShape(e) {
    if (!shapeDrag || shapeDrag.pointer !== e.pointerId) return
    const set = (name,n) => { $("properties").elements.namedItem(name).value = n }
    const end = spritePoint(e)
    if (movePivot) {
        set("pivot_x",Math.round(end.x))
        set("pivot_y",Math.round(end.y))
    } else {
        const start = shapeDrag.at
        const x = Math.min(activeFrame.width-1,Math.floor(Math.min(start.x,end.x)))
        const y = Math.min(activeFrame.height-1,Math.floor($("kind").value === "OneWay" ? start.y : Math.min(start.y,end.y)))
        set("x",x)
        set("y",y)
        set("width",Math.max(1,Math.ceil(Math.max(start.x,end.x))-x))
        set("height",$("kind").value === "OneWay" ? 1 : Math.max(1,Math.ceil(Math.max(start.y,end.y))-y))
    }
    showSettings()
}
function openSlice() {
    $("message").hidden = true
    sheet = null
    sheetSerial++
    $("sliceDialog").querySelector(".notice").textContent = ""
    $("sheetFile").value = ""
    $("cuts").replaceChildren()
    $("slice").disabled = true
    text("slice","Add sprites")
    $("sliceDialog").showModal()
}
// Validate with a disposable Blood editor. This avoids a second PNG decoder
// in the browser and leaves both undo and redo unchanged on cancellation.
function cutPreview() {
    const auto = $("auto").checked
    $("maskNote").hidden = !auto
    $("cuts").classList.toggle("masks",auto)
    $("slice").disabled = true
    $("cuts").replaceChildren()
    text("slice","Add sprites")
    if (!sheet) return
    let candidate
    try {
        candidate = engine.open(editor.save())
        candidate.slice(sheet,+$("sw").value,+$("sh").value,auto)
        const meta = JSON.parse(candidate.manifest())
        const pixels = atlasImage(candidate,meta)
        const fresh = meta.frames.filter(f => f.id > report.issued)
        for (const f of fresh) {
            const image = thumbnail(pixels,f)
            if (auto) {
                const item = document.createElement("span")
                item.append(image,String(f.id-f.family))
                $("cuts").append(item)
            } else $("cuts").append(image)
        }
        $("slice").disabled = false
        text("slice","Add " + fresh.length + (fresh.length === 1 ? " sprite" : " sprites"))
        message("Frames run left to right, then down.")
    } catch (err) { fail(err) }
    finally { candidate?.close() }
}
function bindAtlas() {
    $("openAtlas").onclick = $("editSprite").onclick = openAtlas
    $("frame").onchange = () => inspectFrame(+$("frame").value)
    $("packed").onclick = e => {
        const rect = e.currentTarget.getBoundingClientRect()
        const x = (e.clientX-rect.left)/rect.width*manifest.width
        const y = (e.clientY-rect.top)/rect.height*manifest.height
        const f = manifest.frames.find(f => x >= f.x && x < f.x+f.width && y >= f.y && y < f.y+f.height)
        if (f) inspectFrame(f.id)
    }
    $("pivot").onclick = () => setMode(true)
    $("shape").onclick = () => setMode(false)
    $("properties").oninput = e => {
        if (e.target === $("kind")) {
            movePivot = $("kind").value === "Clear"
            if ($("kind").value === "OneWay") $("properties").elements.namedItem("height").value = 1
        }
        if (e.target !== $("frame")) showSettings()
    }
    const target = $("spriteWrap")
    target.onpointerdown = e => {
        if (!e.isPrimary || e.button !== 0) return
        target.setPointerCapture(e.pointerId)
        shapeDrag = {pointer:e.pointerId,at:spritePoint(e)}
        shiftShape(e)
    }
    target.onpointermove = target.onpointerup = shiftShape
    target.onlostpointercapture = () => { shapeDrag = null }
    $("properties").onsubmit = e => {
        e.preventDefault()
        const id = activeFrame.id, groups = report.groups
        if (!edit({Sprite:{id,settings:propertiesOf()}})) return
        choose(activeFrame.family || id)
        $("atlas").close()
        message(report.groups === groups ? "Tile selected." : "Sprite updated everywhere. Undo reverses the edit.")
    }
    $("pack").onclick = () => {
        if (!$("width").reportValidity()) return
        const id = activeFrame.id
        if (!edit({Pack:{width:+$("width").value}})) return
        updateAtlas(id,true)
        message("Atlas repacked. Tile references kept.")
    }
    $("sheetPng").onclick = () => {
        const f = activeFrame
        const name = f.family ? "set-" + f.family : "sprite-" + f.id
        download(editor.sheet(f.id),name + "-" + f.width + "x" + f.height + ".png","image/png")
    }
    $("png").onclick = () => download(editor.atlas(),"terrain.png","image/png")
    $("json").onclick = () => download(editor.manifest(),"terrain.json","application/json")
    $("import").onclick = $("addSheet").onclick = openSlice
    $("sheetFile").onchange = async () => {
        const file = $("sheetFile").files[0]
        const serial = ++sheetSerial
        sheet = null
        cutPreview()
        if (!file) return
        try {
            if (file.size > TERRAIN_LIMIT) throw new Error("Use a PNG of at most 1 MiB.")
            const bytes = new Uint8Array(await file.arrayBuffer())
            if (serial !== sheetSerial || !$("sliceDialog").open) return
            sheet = bytes
            cutPreview()
        } catch (err) { fail(err) }
    }
    for (const id of ["sw","sh","auto"]) $(id).oninput = cutPreview
    $("slice").onclick = () => {
        try {
            const id = report.issued+1
            editor.slice(sheet,+$("sw").value,+$("sh").value,$("auto").checked)
            refresh(true)
            mark(true)
            choose(id)
            $("sliceDialog").close()
            sheet = null
            if ($("atlas").open) updateAtlas(id)
            message("Sheet added. Undo removes these sprites.")
        } catch (err) { fail(err) }
    }
}
