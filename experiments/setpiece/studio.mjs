const el = id => document.getElementById(id)
const canvas = el("view")
const STEPS = [[["None",0],["0.1 m",.1],["0.25 m",.25],["0.5 m",.5],["1 m",1]],[["None",0],["5°",5],["15°",15],["45°",45],["90°",90]],[["None",0],["0.1",.1],["0.25",.25],["0.5",.5]]]
const FIELDS = {At:"Place",Turn:"Turn",Size:"Size",Name:"Name",Shape:"Shape",Hidden:"Hidden"}

async function start() {
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:true,preserveDrawingBuffer:true})
    if (!gl) throw Error("The studio needs WebGL 2. Turn on hardware acceleration in this browser.")
    const wasm = await load(gl), pads = controls(document)
    let game = 0, view = wasm.open(0,"",canvas.width,canvas.height), now = view.panel()
    let tool = 0, world = true, steps = [.5,15,.25], loop = 0, lost = false, mode = "edit", paused = false, clock, score, press
    const pointers = new Map()

    function tell(text="",again=null,label="Try again") {
        el("notice").hidden = !text
        el("notice").querySelector("span").textContent = text
        el("again").hidden = !again
        el("again").textContent = label
        el("again").onclick = again
    }
    el("dismiss").onclick = () => tell()
    const guard = work => (...all) => {
        if (lost) return
        try { return work(...all) } catch (error) { if (!gl.isContextLost()) tell(error.message); refresh() }
    }
    function wake() { if (!loop && !lost) { document.body.dataset.still = "false"; loop = requestAnimationFrame(turn) } }
    const turn = at => {
        loop = 0
        guard(() => {
            if (mode === "play" && !paused && !score.won) {
                for (let n = clock(at); n > 0 && !score.won; n--) { view.tick(...pads.read()); score = view.score() }
                if (score.won) paused = true
                showScore()
                wake()
            }
            view.draw()
        })()
        document.body.dataset.still = String(!loop)
    }

    // --- Edits -------------------------------------------------------------------
    function act(action) { view.act(now.revision,action); tell(); refresh() }
    // Members without a name have a number in the texts of the engine.
    const edit = what => act({Edit:{0:what}})
    const chosen = () => now.chosen
    const change = (more,path=chosen().path) => edit({Set:{0:{path,...more}}})
    function refresh() { now = view.panel(); show(); wake() }

    function option(value,text,selected) { const o = new Option(text,value,false,selected); return o }
    function item(list,i) { return list.children[i] ?? list.appendChild(document.createElement("li")).appendChild(document.createElement("button")).parentNode }
    // Only the list scrolls. The page stays where it is, also under a finger.
    function reveal(list,b) {
        const box = list.getBoundingClientRect(), at = b.getBoundingClientRect()
        list.scrollTop += Math.min(0,at.top-box.top)+Math.max(0,at.bottom-box.bottom)
    }
    function row(list,i,{text,side,pressed,indent=0,mark,click,twice,kind=""}) {
        const b = item(list,i).firstChild
        b.replaceChildren(...[mark && document.createElement("i"),Object.assign(document.createElement("span"),{textContent:text}),side && Object.assign(document.createElement("small"),{textContent:side})].filter(Boolean))
        b.style.paddingLeft = 7+indent*13+"px"
        b.className = kind
        b.setAttribute("aria-pressed",String(pressed))
        b.onclick = guard(click)
        b.ondblclick = twice ? guard(twice) : null
        return b
    }
    function trim(list,n) { while (list.children.length > n) list.lastChild.remove() }
    const same = (a,b) => Boolean(a && b && a.length === b.length && a.every((x,i) => x === b[i]))

    function show() {
        const c = chosen(), editing = mode === "edit", typing = document.activeElement
        const put = (id,value) => { if (el(id) !== typing || !el(id).dataset.dirty) { el(id).value = value; delete el(id).dataset.dirty } }
        el("game").value = game
        for (const id of ["game","project","example","open","save","export"]) el(id).disabled = !editing
        put("project",now.name)
        el("saved").textContent = now.dirty ? "Not saved" : "Saved"
        el("undo").disabled = !now.undo
        el("redo").disabled = !now.redo
        for (const b of document.querySelectorAll("[data-tool]")) b.setAttribute("aria-pressed",String(+b.dataset.tool === tool))
        for (const b of document.querySelectorAll("[data-world]")) b.setAttribute("aria-pressed",String((b.dataset.world === "1") === world))
        el("step").replaceChildren(...STEPS[tool].map(([text,value]) => option(value,text,value === steps[tool])))
        now.scenes.forEach((s,i) => row(el("scenes"),i,{text:s.name,side:[s.start && "start",s.copies && s.copies+"×"].filter(Boolean).join(" · "),pressed:s.open,click:() => act({Open:{scene:s.id}})}))
        trim(el("scenes"),now.scenes.length)
        const open = now.scenes.find(s => s.open)
        put("sceneName",open.name)
        el("startScene").disabled = open.start
        el("deleteScene").disabled = open.start || open.copies > 0
        now.rows.forEach((r,i) => {
            const b = row(el("tree"),i,{text:r.name,side:r.kind === r.name ? "" : r.kind,pressed:same(r.path,c?.path),indent:r.depth,mark:r.changed,click:() => act({Select:{path:r.path}}),
                twice:() => { act({Select:{path:r.path}}); view.frame(false); wake() },kind:(r.shown ? "" : "off ")+(r.own ? "" : "part")})
            if (same(r.path,c?.path) && b.parentNode.dataset.at !== String(c.path)) reveal(el("tree"),b)
            b.parentNode.dataset.at = same(r.path,c?.path) ? String(c.path) : ""
        })
        trim(el("tree"),now.rows.length)
        el("chosen").hidden = !c
        el("nothing").hidden = Boolean(c)
        if (c) {
            const part = c.path.length > 1, own = new Set(c.own)
            el("kind").textContent = c.scene ? "Copy of "+c.kind : c.kind
            el("number").textContent = c.path.join(" / ")
            el("note").textContent = part ? "A part of a copy. What you change here stays in this copy." : ""
            put("name",c.name)
            const places = {at:c.at,turn:c.angles,size:c.size}
            for (const [key,v] of Object.entries(places)) ["x","y","z"].forEach((a,i) => put(key+i,String(+v[a].toFixed(4))))
            for (const b of document.querySelectorAll("[data-revert]")) b.classList.toggle("on",own.has(b.dataset.revert))
            el("shapeLine").hidden = !c.shape
            el("shape").replaceChildren(...now.shapes.map(s => option(s.key,s.label,s.key === c.shape)))
            el("parentLine").hidden = el("stayLine").hidden = part
            const inside = (r,top) => { for (let i = now.rows.indexOf(r); i >= 0; i--) { if (same(now.rows[i].path,top)) return true; if (now.rows[i].depth === 0) return false; const d = now.rows[i].depth; let j = i-1; while (now.rows[j].depth >= d) j--; i = j+1 } return false }
            if (!part) el("parent").replaceChildren(option(0,"The scene",!c.parent),...now.rows.filter(r => r.own && !inside(r,c.path)).map(r => option(r.path[0],r.name,r.path[0] === c.parent)))
            el("hidden").checked = c.hidden
            el("own").replaceChildren(...[...own].filter(f => !["At","Turn","Size"].includes(f)).map(f => {
                const b = document.createElement("button")
                b.textContent = FIELDS[f]+" ↺"
                b.title = "Follow the source again"
                b.dataset.own = f
                b.onclick = guard(() => edit({Revert:{path:c.path,fields:[f]}}))
                return b
            }))
            for (const id of ["duplicate","share","delete"]) el(id).hidden = part
            el("enter").hidden = !c.scene && !part
            el("enter").textContent = c.scene ? "Open its scene" : "Open the source"
        }
        el("shapes").replaceChildren(...[...now.shapes.map(s => tile(s.label,{Shape:{key:s.key}})),tile("Group","Group")])
        const copies = now.scenes.filter(s => !s.open).map(s => tile(s.name,{Scene:{id:s.id}}))
        el("copies").replaceChildren(...(copies.length ? copies : [Object.assign(document.createElement("p"),{textContent:"Select a thing and choose Make a scene."})]))
        el("hint").hidden = !editing
        el("hint").textContent = editing ? now.rows.length+" things"+(c ? " · "+["Shift drags without steps","Arrows turn by steps","Arrows change all three sizes"][tool] : " · Drag to look, two fingers or right button to move, wheel to zoom") : ""
        document.body.dataset.mode = mode
        document.body.dataset.revision = now.revision
    }
    function tile(text,what) {
        const b = document.createElement("button")
        b.textContent = text
        b.onclick = guard(() => {
            const c = chosen(), parent = c && c.path.length === 1 && c.kind === "Group" ? c.path[0] : 0
            // A new thing goes where the camera looks.
            const at = parent ? {x:0,y:0,z:0} : view.panel().spot
            edit({Add:{what,name:text,parent,place:{at,turn:{x:0,y:0,z:0,w:1},size:{x:1,y:1,z:1}}}})
        })
        return b
    }

    // --- Fields ------------------------------------------------------------------
    let undone = null
    for (const input of document.querySelectorAll("input:not([type=checkbox]):not([type=file])")) {
        input.addEventListener("input",() => input.dataset.dirty = "1")
        input.addEventListener("keydown",event => {
            if (event.key === "Enter") input.blur()
            // The field still says that it changed when it loses the keys. Do not listen.
            if (event.key === "Escape") { delete input.dataset.dirty; undone = input; input.blur(); undone = null; refresh() }
        })
    }
    // A field gives its value once. After a refusal it shows the old one again.
    const field = (id,work) => el(id).addEventListener("change",guard(() => { if (el(id) === undone) return; const text = el(id).value.trim(); delete el(id).dataset.dirty; work(text) }))
    field("project",name => edit({Rename:{name}}))
    field("sceneName",name => edit({RenameScene:{name}}))
    field("name",name => change({name}))
    function number(text) { const n = Number(text.replace(",",".")); if (!text || !Number.isFinite(n)) throw Error("Use a number."); return n }
    // A field shows four digits. So take the other two from the thing itself.
    for (const i of [0,1,2]) {
        const one = (v,text) => ({...v,["xyz"[i]]:number(text)})
        field("at"+i,text => change({at:one(chosen().at,text)}))
        field("size"+i,text => change({size:one(chosen().size,text)}))
        field("turn"+i,text => { const {x,y,z} = one(chosen().angles,text); change({turn:turnOf(x,y,z)}) })
    }
    // The same order as Turn.angles: about Z, then X, then Y.
    function turnOf(tilt,heading,roll) {
        const [a,b,c] = [tilt,heading,roll].map(d => [Math.sin(d*Math.PI/360),Math.cos(d*Math.PI/360)])
        const q = [a[0]*b[1]*c[1]+a[1]*b[0]*c[0],a[1]*b[0]*c[1]-a[0]*b[1]*c[0],a[1]*b[1]*c[0]-a[0]*b[0]*c[1],a[1]*b[1]*c[1]+a[0]*b[0]*c[0]].map(x => +x.toFixed(9)+0)
        return {x:q[0],y:q[1],z:q[2],w:q[3]}
    }
    el("shape").onchange = guard(() => change({shape:el("shape").value}))
    el("hidden").onchange = guard(() => change({hidden:el("hidden").checked}))
    el("parent").onchange = guard(() => edit({Parent:{id:chosen().path[0],parent:Number(el("parent").value),stay:el("stay").checked}}))
    for (const b of document.querySelectorAll("[data-revert]")) b.onclick = guard(() => edit({Revert:{path:chosen().path,fields:[b.dataset.revert]}}))
    const fresh = base => { let n = 1, name = base; while (now.scenes.some(s => s.name === name)) name = base+" "+(++n); return name }
    el("addScene").onclick = guard(() => edit({AddScene:{name:fresh("Scene")}}))
    el("startScene").onclick = guard(() => edit("StartScene"))
    el("deleteScene").onclick = guard(() => edit("DeleteScene"))
    const one = () => { const c = chosen(); if (!c || c.path.length !== 1) throw Error("Select a whole thing of this scene first."); return c.path[0] }
    el("duplicate").onclick = guard(() => edit({Duplicate:{id:one()}}))
    el("delete").onclick = guard(() => edit({Delete:{id:one()}}))
    el("share").onclick = guard(() => edit({Share:{id:one(),name:fresh(chosen().name)}}))
    el("enter").onclick = guard(() => {
        const c = chosen()
        if (c.scene) return act({Open:{scene:c.scene}})
        const holder = now.rows.find(r => same(r.path,c.path.slice(0,-1)))
        act({Select:{path:holder.path}})
        act({Open:{scene:now.chosen.scene}})
        act({Select:{path:[c.path.at(-1)]}})
    })
    el("undo").onclick = guard(() => act("Undo"))
    el("redo").onclick = guard(() => act("Redo"))
    function pickTool(n) { tool = n; view.tool(tool,world,steps); show(); wake() }
    function pickWorld(on) { world = on; pickTool(tool) }
    for (const b of document.querySelectorAll("[data-tool]")) b.onclick = guard(() => pickTool(+b.dataset.tool))
    for (const b of document.querySelectorAll("[data-world]")) b.onclick = guard(() => pickWorld(b.dataset.world === "1"))
    el("step").onchange = guard(() => { steps[tool] = Number(el("step").value); pickTool(tool) })
    el("frame").onclick = guard(() => { view.frame(false); wake() })

    // --- The picture -------------------------------------------------------------
    const place = event => { const box = canvas.getBoundingClientRect(); return [(event.clientX-box.left)*canvas.width/box.width,(event.clientY-box.top)*canvas.height/box.height] }
    const reach = event => (event.pointerType === "touch" ? 24 : 9)*canvas.width/canvas.clientWidth
    canvas.onpointerdown = guard(event => {
        canvas.setPointerCapture(event.pointerId)
        pointers.set(event.pointerId,place(event))
        if (pointers.size > 1) { if (press?.handle) { view.release(false); refresh() } press = {many:true}; return }
        const handle = mode === "edit" && !event.button && view.press(...place(event),reach(event))
        // Shift moves the camera, but on a handle it means no steps.
        press = {handle,pan:!handle && (event.button > 0 || event.shiftKey),far:0,why:""}
        wake()
    })
    function move(event) {
        const at = place(event), was = pointers.get(event.pointerId)
        if (!was) {
            const over = mode === "edit" ? String(view.hover(...at,reach(event))) : "0"
            if (canvas.dataset.over !== over) { canvas.dataset.over = over; wake() }
            return
        }
        const [dx,dy] = [at[0]-was[0],at[1]-was[1]], scale = canvas.clientWidth/canvas.width
        pointers.set(event.pointerId,at)
        if (!press) return
        if (press.many) {
            // Both fingers move the scene, and their distance is the size.
            const other = [...pointers].find(([id]) => id !== event.pointerId)?.[1]
            if (other) view.camera(0,0,dx/2,dy/2,Math.hypot(was[0]-other[0],was[1]-other[1])/Math.max(1,Math.hypot(at[0]-other[0],at[1]-other[1])))
            return wake()
        }
        press.far += Math.hypot(dx,dy)*scale
        if (press.handle) pull(at,event.shiftKey)
        else if (press.far > 4) { if (press.pan) view.camera(0,0,dx,dy); else view.camera(dx*scale*.007,dy*scale*.006) }
        wake()
    }
    function pull(at,free) { press.why = view.pull(...at,free); tell(press.why); now = view.panel(); show(); wake() }
    canvas.onpointermove = guard(move)
    function up(event,keep) {
        // The pointer can come up at another place than its last move.
        if (keep && pointers.has(event.pointerId)) move(event)
        if (!pointers.delete(event.pointerId) || !press) return
        const was = press
        if (!was.many || !pointers.size) press = null
        if (was.handle) { const why = was.why; view.release(keep); refresh(); if (keep && why) tell(why) }
        else if (keep && !was.many && !was.pan && was.far <= 4 && mode === "edit") { if (!view.choose(...place(event))) throw Error("This thing is no longer there."); tell(); refresh() }
        wake()
    }
    canvas.onpointerup = guard(event => up(event,true))
    canvas.onpointercancel = canvas.onlostpointercapture = guard(event => up(event,false))
    // Nobody says when a button comes up outside of a window without focus.
    const letGo = guard(() => { const was = press; press = null; pointers.clear(); if (was?.handle) { view.release(false); refresh() } })
    canvas.oncontextmenu = event => event.preventDefault()
    canvas.ondblclick = guard(() => { if (mode === "edit" && chosen()) { view.frame(false); wake() } })
    canvas.addEventListener("wheel",guard(event => { event.preventDefault(); view.camera(0,0,0,0,Math.exp(Math.max(-100,Math.min(100,event.deltaY))*.0016)); wake() }),{passive:false})

    // Shift alone also changes what a drag would do.
    const free = on => { const at = [...pointers.values()][0]; if (press?.handle && at) pull(at,on) }
    addEventListener("keydown",guard(event => {
        const typing = event.target.matches?.("input:not([type=checkbox]),select")
        if (mode === "play") {
            if (event.key === "Escape") return stop()
            if (!typing && !event.target.matches?.("button")) pads.key(event,true)
            return
        }
        const mod = event.ctrlKey || event.metaKey, key = event.key.toLowerCase()
        if (key === "shift") return event.repeat || free(true)
        if (typing || (press?.handle && key !== "escape")) return
        if (mod && key === "z") { event.preventDefault(); return act(event.shiftKey ? "Redo" : "Undo") }
        if (mod && key === "y") { event.preventDefault(); return act("Redo") }
        if (mod && key === "s") { event.preventDefault(); return save() }
        if (mod && key === "d") { event.preventDefault(); return edit({Duplicate:{id:one()}}) }
        if (mod || event.altKey) return
        if (key === "escape") { if (press?.handle) { view.release(false); press = null; pointers.clear(); return refresh() } return act({Select:{path:[]}}) }
        if (key === "delete" || key === "backspace") { event.preventDefault(); return edit({Delete:{id:one()}}) }
        if (key === "w" || key === "e" || key === "r") return pickTool("wer".indexOf(key))
        if (key === "q") return pickWorld(!world)
        if (key === "f") { view.frame(false); return wake() }
        const way = {arrowleft:[-1,0,0],arrowright:[1,0,0],arrowup:[0,1,0],arrowdown:[0,-1,0],pageup:[0,0,1],pagedown:[0,0,-1]}[key]
        if (way && document.activeElement === canvas && chosen()) { event.preventDefault(); view.nudge(...way); tell(); refresh() }
    }))
    addEventListener("keyup",guard(event => { if (mode === "play") pads.key(event,false); else if (event.key === "Shift") free(false) }))
    const away = () => { letGo(); pads.clear(); if (mode === "play") pause(true) }
    addEventListener("blur",away)
    document.addEventListener("visibilitychange",() => { if (document.hidden) away() })

    // --- Play --------------------------------------------------------------------
    function showScore() { el("score").textContent = report(game,score); el("pause").textContent = score.won ? "Again" : paused ? "Go on" : "Pause"; document.body.dataset.at = [score.x,score.y,score.z]; document.body.dataset.tick = score.tick }
    function pause(on) { paused = on; clock = ticker(); showScore(); wake() }
    function play() {
        const wrong = view.play()
        if (wrong.length) {
            const first = wrong.find(w => w.path.length) ?? wrong[0], start = now.scenes.find(s => s.start)
            if (!start.open) act({Open:{scene:start.id}})
            if (first.path.length) { act({Select:{path:first.path}}); view.frame(false) }
            tell(wrong.map(w => w.text).join(" "))
            return wake()
        }
        mode = "play"
        score = view.score()
        view.show(2)
        pads.clear()
        el("help").textContent = GAMES[game].help
        tell()
        show()
        pause(false)
        canvas.focus({preventScroll:true})
    }
    function stop() { view.stop(); mode = "edit"; pads.clear(); delete document.body.dataset.tick; refresh(); el("play").focus({preventScroll:true}) }
    el("play").onclick = guard(play)
    el("stop").onclick = guard(stop)
    el("pause").onclick = guard(() => { if (score.won) { view.stop(); mode = "edit"; return play() } pause(!paused); canvas.focus({preventScroll:true}) })

    // --- Files -------------------------------------------------------------------
    const clean = name => name.replace(/[^\p{L}\p{N} _-]/gu,"").trim() || "scene"
    function give(name,type,parts) {
        const a = Object.assign(document.createElement("a"),{download:name,href:URL.createObjectURL(new Blob(parts,{type}))})
        a.click()
        setTimeout(() => URL.revokeObjectURL(a.href),60000)
    }
    // The project counts as saved once its file is safe. A browser that can write
    // a file says so. A download says nothing, so the person has to.
    async function save() {
        const it = view, name = clean(now.name)+".scene3d.json"
        try {
            const text = view.text()
            // Somebody can edit on while the file is written. This text is what is safe.
            const done = () => { if (view === it) { view.saved(text); tell(); refresh() } }
            if (!window.showSaveFilePicker) {
                give(name,"application/json",[text])
                return tell("Look for "+name+" in your downloads. Is it there?",done,"It is saved")
            }
            const file = await window.showSaveFilePicker({suggestedName:name,types:[{description:"Scene project",accept:{"application/json":[".json"]}}]})
            const out = await file.createWritable()
            await out.write(text)
            await out.close()
            done()
        } catch (error) { tell(error.name === "AbortError" ? "The project is not saved." : "The project is not saved. "+error.message) }
    }
    // The old project stays open until the new one has its picture.
    function swap(next,text) {
        const fresh = wasm.open(next,text,canvas.width,canvas.height)
        try { fresh.install(canvas.width,canvas.height); fresh.draw() } catch (error) { fresh.close(); throw error }
        view.close()
        view = fresh
        game = next
        pickTool(tool)
        tell()
        refresh()
    }
    const leave = () => !now.dirty || confirm("The changes to “"+now.name+"” are not saved. Leave them?")
    el("game").onchange = guard(() => { const next = Number(el("game").value); if (leave()) swap(next,""); else show() })
    el("example").onclick = guard(() => { if (leave()) swap(game,"") })
    el("save").onclick = guard(save)
    el("open").onclick = () => el("file").click()
    el("file").onchange = async () => {
        const file = el("file").files[0]
        el("file").value = ""
        if (!file) return
        try {
            if (file.size > 1048576) throw Error("This file is too large for a scene project.")
            let key, text
            // A byte that is no text must not turn into another name.
            try { text = new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer()); key = JSON.parse(text).game } catch { throw Error("This is not a scene project, or the file is damaged.") }
            const next = GAMES.findIndex(g => g.key === key)
            if (next < 0) throw Error("This project is for a game that is not here.")
            if (leave()) swap(next,text)
        } catch (error) { tell(error.message) }
    }
    el("export").onclick = async () => {
        try {
            const wrong = view.play()
            if (wrong.length) throw Error("The game cannot start yet. "+wrong.map(w => w.text).join(" "))
            view.stop()
            const page = new TextDecoder().decode(await unpack(PLAYER)), data = JSON.stringify({game,text:view.text()}).replaceAll("<","\\u003c")
            const title = now.name.replace(/[<&]/g,"")
            give(clean(now.name)+".html","text/html",[page.replace("/* PROJECT */",() => data).replace("<title>",() => "<title>"+title+" · ")])
        } catch (error) { tell(error.message) }
    }
    addEventListener("beforeunload",event => { if (now.dirty) event.preventDefault() })

    // --- Device ------------------------------------------------------------------
    function size() {
        const w = Math.max(64,Math.min(2400,Math.round(canvas.clientWidth*devicePixelRatio))), h = Math.max(64,Math.min(2400,Math.round(canvas.clientHeight*devicePixelRatio)))
        if (canvas.width === w && canvas.height === h) return
        canvas.width = w
        canvas.height = h
        view.resize(w,h)
        wake()
    }
    canvas.addEventListener("webglcontextlost",event => { event.preventDefault(); cancelAnimationFrame(loop); loop = 0; lost = true; if (press?.handle) view.release(false); press = null; pointers.clear(); view.lost(); tell("The browser lost the graphics device. Your project is safe. It comes back with the device.") })
    function recover() {
        try { view.install(canvas.width,canvas.height); lost = false; tell(); size(); refresh(); if (mode === "play") pause(true) }
        catch (error) { tell(error.message,recover) }
    }
    canvas.addEventListener("webglcontextrestored",recover)
    view.install(canvas.width,canvas.height)
    size()
    new ResizeObserver(guard(size)).observe(canvas)
    pickTool(0)
    view.frame(true)
    refresh()
    document.body.dataset.ready = "true"
}
start().catch(error => { el("notice").hidden = false; el("notice").querySelector("span").textContent = error.message })
