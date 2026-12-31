const byId = id => document.getElementById(id)
const create = (tag, text, cls) => {
    const node = document.createElement(tag)
    if (text !== undefined) node.textContent = text
    if (cls) node.className = cls
    return node
}
const press = (node, value) => node.setAttribute("aria-pressed", String(value))
const signals = ["Completion","Walk","Attack","Hit","Rest"]
const events = ["None","Step","Strike","Damage"]
const bones = ["Hips","Chest","Helmet","Arm","Wrist","Back leg","Front leg","Scarf","Scarf tip"]
const tones = ["#73dcc1","#8cbeff","#ffcd81","#ff927c","#c4aafa"]
const tone = i => tones[i%tones.length]

function button(text, action, cls) {
    const node = create("button",text,cls)
    node.type = "button"
    node.onclick = action
    return node
}
function select(items, value) {
    const node = create("select")
    items.forEach((item,i)=>node.add(new Option(item,String(i))))
    node.value = String(value)
    return node
}
function number(value, min, max) {
    const input = create("input")
    Object.assign(input,{type:"number",value,min,max,step:1,required:true})
    return input
}
function field(parent,label,node) {
    const group = create("label",label)
    group.append(node)
    parent.append(group)
    return node
}
function note(text="",error=false) {
    byId("status").textContent = text
    byId("status").classList.toggle("error",error)
}

async function startAnimation() {
    const wasm = Uint8Array.from(atob(byId("module").textContent.trim()),c=>c.charCodeAt(0))
    const engine = await animationEngine(wasm)
    const paint = animatorArt(byId("stage"),byId("sheet"))
    const dialog = byId("editor")
    const takes = [engine.preview(engine.demo())]
    let index = 0, serial = takes[0].project.take, original = true
    let at = 41, sequenceAt = 41, solo = -1, bone = 3, rig = false
    let originalAt = at
    let preview, clock, frameRequest, activeEdge, pending = 0
    const take = () => takes[original ? 0 : index]
    const project = () => take().project
    const states = () => project().graph.states
    const shots = () => (preview ?? take()).shots
    const frame = () => shots()[at]
    const clip = () => states()[solo]
    const end = () => solo < 0 ? shots().length-1 : clip().time.ticks-1
    const locked = () => original && index > 0
    const mode = () => solo < 0 ? "Sequence" : clip().name

    function pause() {
        cancelAnimationFrame(frameRequest)
        clock = null
        byId("toggle").setAttribute("aria-label","Play")
        byId("toggle").querySelector("use").setAttribute("href","#play")
    }
    function schedule(now) {
        if (!clock) return
        // Only the cursor follows the display. Never advance gameplay or
        // redeliver a marker when painting, skipping frames or seeking.
        // Convert to millionths of a tick before rounding. Rounding to
        // microseconds first would skip boundaries 2, 5, 8… at 60 Hz.
        const units = Math.round(Math.max(0,now-clock.time)*60000)
        const ticks = Math.floor(units/1000000)
        const next = Math.min(end(),clock.start+ticks)
        if (next !== at) { at=next; renderFrame() }
        if (next === end()) { pause(); return }
        frameRequest = requestAnimationFrame(schedule)
    }
    function toggle() {
        if (clock) return pause()
        if (at === end()) { at=0; renderFrame() }
        clock = {time:performance.now(), start:at}
        byId("toggle").setAttribute("aria-label","Pause")
        byId("toggle").querySelector("use").setAttribute("href","#pause")
        frameRequest = requestAnimationFrame(schedule)
    }
    function seek(to) {
        pause()
        if (!Number.isInteger(to)) { byId("at").value = at; return }
        at = Math.max(0,Math.min(to,end()))
        renderFrame()
    }
    function switchView(target, position, prepared) {
        pause()
        if (solo < 0) sequenceAt=at
        // An older take may predate this clip. Its local tick has no
        // meaning on the sequence we are returning to.
        if (target >= states().length) {
            target = -1
            position = sequenceAt
        }
        solo = target
        preview = solo < 0 ? undefined : prepared ?? engine.preview(project(),solo)
        at = Math.min(position ?? (solo < 0 ? sequenceAt : 0),end())
        render()
    }
    function history(to) {
        if (to < 0 || to >= takes.length) return
        pending++
        index = to
        original = !index
        note()
        switchView(solo,at)
    }
    function change(edit, after = solo, position = at) {
        pause()
        if (locked()) throw Error("Select Trial or discard edits to edit this take.")
        const data = structuredClone(project())
        edit(data)
        if (JSON.stringify(data) === JSON.stringify(project())) throw Error("No values changed.")
        if (serial === 0xffffffff) throw Error("No take numbers left in this project.")
        data.take = serial+1
        // Both sequence and clip must validate before publishing the edit.
        const next = engine.preview(data)
        const prepared = after < 0 ? undefined : engine.preview(data,after)
        if (!index) originalAt = solo < 0 ? at : sequenceAt
        takes.splice(index+1)
        takes.push(next)
        if (takes.length > 26) takes.splice(1,1)
        serial = data.take
        index = takes.length-1
        original = false
        pending++
        note()
        switchView(after,position,prepared)
    }
    function difference() {
        if (!index) return "Original saved in memory"
        const trial = takes[index].shots
        const first = takes[0].shots.findIndex((s,i) => JSON.stringify(s) !== JSON.stringify(trial[i]))
        return first < 0 ? "No change over boundaries 0–180" : "First change at boundary " + first
    }

    function renderLibrary() {
        const list = byId("clips"), edges = byId("edges")
        list.replaceChildren()
        for (const [i,c] of states().entries()) {
            const row=button("",()=>switchView(i))
            row.style.setProperty("--tone",tone(i))
            row.title=c.name
            row.append(create("span",c.name,"clipName"),create("small",c.time.ticks+" t"))
            press(row,i===solo)
            list.append(row)
        }
        activeEdge=undefined
        edges.replaceChildren()
        for (const [i,e] of project().graph.edges.entries()) {
            const row=button("",()=>editEdge(i))
            const title = states()[e.source].name+" → "+states()[e.target].name
            row.title = title
            row.append(create("strong",title),create("span",signals[e.signal]),create("small",e.blend+" t"))
            row.disabled=locked()
            edges.append(row)
        }
        byId("new").disabled=locked() || states().length===32
        byId("addEdge").disabled=locked()
        press(byId("sequence"),solo<0)
        byId("sequence").lastChild.textContent=solo<0 ? "Restart sequence" : "Back to sequence"
    }

    function renderDecision() {
        const s=frame(), d=s.decision
        const destination=states()[d.state].name
        const entry=d.age===at
        byId("statePair").textContent=entry ? destination : states()[d.source].name+" → "+destination
        byId("reason").textContent=entry ? (solo<0 ? "Initial pose" : "Playing clip alone") :
            (d.interrupted ? "Interrupted blend · " : "Triggered by ") + signals[d.reason]
        byId("weight").textContent=(d.weight/10)+"%"
        byId("blend").value=d.weight
        byId("sample").textContent="Local tick "+d.sample.tick+" · Cell "+s.cell
        byId("boundary").textContent=(solo<0?"At ":"Tick ")+at
        byId("sceneState").textContent=destination
        byId("sceneEffect").textContent=d.event ? events[d.event] : ""
        for (const name of ["health","steps","strikes"]) byId(name).textContent=s.score[name]
        let i=at
        while(i>=0 && !shots()[i].decision.event)i--
        byId("lastEvent").textContent=i<0 ? "No markers yet" : "Last marker · "+events[shots()[i].decision.event]+" at "+i
        const id=entry ? -1 : project().graph.edges.findIndex(e=>e.source===d.source && e.signal===d.reason)
        if(id!==activeEdge) {
            const edges=byId("edges")
            edges.children[activeEdge]?.removeAttribute("aria-current")
            activeEdge=id
            const current=edges.children[id]
            if(current) {
                current.setAttribute("aria-current","true")
                // Keep the cause visible without scrolling the page during playback.
                if(!edges.contains(document.activeElement)) {
                    const row=current.getBoundingClientRect(), list=edges.getBoundingClientRect()
                    if(row.top<list.top || row.bottom>list.bottom)
                        edges.scrollTop+=row.top-list.top-(list.height-row.height)/2
                }
            }
        }
    }

    // Keep the exact tick on the horizontal axis and Tab through the
    // buttons in time order. Only the ruler width determines packing,
    // so a taller track cannot retrigger the resize observer.
    const tracks = byId("tracks")
    const packPoints = new ResizeObserver(([{contentRect}])=>{
        const point = tracks.querySelector(".point")
        if (!point) return
        const spacing = point.offsetWidth + 1
        for (const rail of tracks.querySelectorAll(".rail")) {
            const next = []
            for (const key of rail.querySelectorAll(".point")) {
                const x = parseFloat(key.style.left) * contentRect.width / 100
                let row = next.findIndex(free=>free<=x)
                if (row < 0) row = next.length
                next[row] = x + spacing
                key.style.setProperty("--row",row)
            }
            if (next.length) rail.style.setProperty("--rows",next.length)
        }
    })

    function renderTimeline() {
        const span=Math.max(1,end())
        packPoints.disconnect()
        tracks.replaceChildren()
        byId("timelineTitle").textContent=mode()
        byId("hint").textContent=solo<0 ?
            "Select a clip to edit keys. Select a diamond to inspect a cue or marker." :
            "Choose a tick, then edit a key. The pose track follows the selected bone."
        function lane(label,ruler=false) {
            const row=create("div",undefined,"lane")
            const rail=create("div",undefined,ruler?"rail ruler":"rail")
            row.append(create("span",label),rail)
            rail.onclick=e=>{
                if(e.target.closest("button"))return
                const area=rail.getBoundingClientRect()
                seek(Math.round((e.clientX-area.left)*span/area.width))
            }
            tracks.append(row)
            return rail
        }
        const ruler=lane(solo<0?"Tick":"Local",true)
        packPoints.observe(ruler)
        const count=Math.min(end(),6)
        for(let i=0; i<=count; i++) {
            const tick=Math.round(i*end()/Math.max(1,count))
            const label=create("span",tick)
            label.style.left=tick*100/span+"%"
            ruler.append(label)
        }
        function mark(row,tick,label,color,until) {
            const bar=until!==undefined
            const key=button(bar ? label : "",()=>seek(tick),bar?"bar":"point")
            key.title=label+" · "+tick
            key.setAttribute("aria-label",label+" at "+tick)
            key.style.left=100*tick/span+"%"
            if(bar) {
                key.style.width=100*(until-tick)/span+"%"
                if(until-tick < 14)key.classList.add("short")
            }
            key.style.setProperty("--tone",color)
            row.append(key)
        }
        if(solo<0) {
            const state=lane("State"), cues=lane("Cues"), markers=lane("Markers")
            for(let i=0;i<=end();i++) {
                const d=shots()[i].decision
                if(d.age===0) {
                    let j=i+1
                    while(j<end() && shots()[j].decision.age!==0)j++
                    mark(state,i,states()[d.state].name,tone(d.state),j)
                }
                if(d.event) mark(markers,i,events[d.event],tone(d.event))
            }
            for(const q of project().cues)mark(cues,q.at,signals[q.signal],tone(q.signal))
        } else {
            const pose=lane("Pose"), cells=lane("Sprite"), markers=lane("Markers")
            for(const k of clip().keys)if(k.bone===bone) mark(pose,k.tick,bones[bone],tone(solo))
            for(const k of clip().sprites)mark(cells,k.tick,"Cell "+k.cell,tone(1))
            for(const k of clip().marks)mark(markers,k.tick,events[k.event],tone(k.event))
        }
    }

    function edit(title,build,remove) {
        pause()
        const options=byId("options"), error=byId("failure")
        options.replaceChildren()
        error.textContent=""
        byId("editorTitle").textContent=title
        const apply=build((label,node)=>field(options,label,node))
        function attempt(action) {
            try { action(); dialog.close() }
            catch(e) { error.textContent=e.message }
        }
        byId("fields").onsubmit=e=>{e.preventDefault();attempt(apply)}
        byId("remove").hidden=!remove
        byId("remove").onclick=()=>attempt(remove)
        dialog.showModal()
    }

    function editClip(add) {
        const id=add?states().length:solo
        const c=add ? {name:"Clip "+(id+1),time:{ticks:24,looping:false}} : clip()
        edit(add?"Create a clip":"Clip settings",addField=>{
            const name=addField("Name",create("input"))
            Object.assign(name,{required:true,value:c.name,maxLength:32})
            const length=addField("Length in ticks",number(c.time.ticks,1,180))
            const repeat=addField("At the end",select(["Hold last pose","Loop"],+c.time.looping))
            return ()=>change(p=>{
                const text=name.value.trim(), ticks=length.valueAsNumber
                if(!text || new TextEncoder().encode(text).length>32)throw Error("Use 1–32 UTF-8 bytes for the name.")
                if(p.graph.states.some((s,i)=>i!==id && s.name===text))throw Error("Choose a different clip name.")
                const value=add ? {keys:[],sprites:[{tick:0,cell:0}],marks:[]} : p.graph.states[id]
                if([value.keys,value.sprites,value.marks].some(keys=>keys.some(k=>k.tick>=ticks)))
                    throw Error("Move or remove the keys beyond the new end first.")
                value.name=text
                value.time={ticks,looping:repeat.value==="1"}
                if(value.time.looping && p.graph.edges.some(e=>e.source===id && !e.signal))
                    throw Error("Remove the completion transition before enabling a loop.")
                p.graph.states[id]=value
            },id,add?0:at)
        })
    }

    function editEdge(id) {
        const names=states().map(s=>s.name)
        const edge=project().graph.edges[id] ?? {source:Math.max(0,solo),signal:1,target:0,blend:4}
        edit(id===undefined?"Create a transition":"Edit transition",addField=>{
            const source=addField("From",select(names,edge.source))
            const reason=addField("Trigger",select(signals,edge.signal))
            const target=addField("To",select(names,edge.target))
            const blend=addField("Blend ticks",number(edge.blend,0,180))
            return ()=>change(p=>{
                const next={source:+source.value,signal:+reason.value,target:+target.value,blend:blend.valueAsNumber}
                if(next.signal===0 && states()[next.source].time.looping)
                    throw Error("A loop never completes. Choose a signal or turn off looping.")
                const edges=p.graph.edges
                if(edges.some((e,i)=>i!==id && e.source===next.source && e.signal===next.signal))
                    throw Error("That clip already has a transition for this trigger.")
                edges[id ?? edges.length]=next
            })
        },id===undefined ? undefined : ()=>change(p=>p.graph.edges.splice(id,1)))
    }

    function editKey(track) {
        const pose=track==="keys", cell=track==="sprites"
        const keys=clip()[track], title=pose?bones[bone]+" pose":cell?"Sprite cell":"Event marker"
        const match=k=>k.tick===at && (!pose || k.bone===bone)
        const i=keys.findIndex(match)
        const canRemove=i>=0 && (at>0 || track==="marks" || (pose && !keys.some(k=>k.bone===bone && k.tick>0)))
        edit(title+" · "+at,addField=>{
            let read
            if(pose) {
                const joint=frame().local[bone]
                const x=addField("Offset X (px)",number(joint.x,-2048,2048))
                const y=addField("Offset Y (px)",number(joint.y,-2048,2048))
                const turn=addField("Rotation (degrees)",number(joint.turn,-360,360))
                read=()=>({bone,tick:at,delta:{x:x.valueAsNumber,y:y.valueAsNumber,turn:turn.valueAsNumber}})
            } else if(cell) {
                const value=addField("Helmet cell",select(["0 · Open","1 · Blink","2 · Strike","3 · Hit"],frame().cell))
                read=()=>({tick:at,cell:+value.value})
            } else {
                const value=addField("Gameplay event",select(events.slice(1),(keys[i]?.event ?? 1)-1))
                read=()=>({tick:at,event:+value.value+1})
            }
            return ()=>change(p=>{
                const list=p.graph.states[solo][track]
                if(pose && at && !list.some(k=>k.bone===bone))
                    list.push({bone,tick:0,delta:{x:0,y:0,turn:0}})
                list[i<0 ? list.length : i]=read()
                list.sort((a,b)=>(pose ? a.bone-b.bone : 0) || a.tick-b.tick)
            })
        },canRemove ? ()=>change(p=>p.graph.states[solo][track].splice(i,1)) : undefined)
    }

    function renderControls() {
        const controls=byId("controls")
        controls.replaceChildren(create("h2",solo<0?"Sequence cue":"Clip keys"))
        if(solo<0) {
            const signal=field(controls,"Input",select(["No cue",...signals.slice(1)],0))
            signal.id="signal"
            const commit=button("Set cue",()=>{
                try {
                    change(p=>{
                        p.cues=p.cues.filter(c=>c.at!==at)
                        if(+signal.value)p.cues.push({at,signal:+signal.value})
                        p.cues.sort((a,b)=>a.at-b.at)
                    })
                } catch(error) { note(error.message,true) }
            })
            commit.id="cue"
            controls.append(commit,create("p",locked()?"Select Trial to keep editing.":"Edit a cue to branch. The original stays available."))
            signal.onchange=()=>{ pause(); updateCue(false) }
            signal.onfocus=pause
        } else {
            const choose=field(controls,"Bone",select(bones,bone))
            choose.id="bone"
            choose.onchange=()=>{
                pause()
                bone=+choose.value
                rig=true
                renderTimeline()
                renderFrame()
            }
            for(const [label,key] of [["Pose key","keys"],["Sprite key","sprites"],["Event marker","marks"],["Clip settings","settings"]]) {
                const node=button(label,()=>key==="settings" ? editClip(false) : editKey(key))
                node.id="edit-"+key
                node.disabled=locked()
                controls.append(node)
            }
        }
    }
    function updateCue(reset) {
        const signal=byId("signal")
        const saved=frame().signal
        if(reset) signal.value=String(saved)
        signal.disabled=locked() || !at
        byId("cue").disabled=signal.disabled || +signal.value===saved
        byId("cue").textContent=+signal.value===0 && saved ? "Remove cue" : "Set cue"
    }
    function renderFrame() {
        press(byId("rig"),rig)
        paint(frame(),project().graph.bones,rig,bone)
        byId("tracks").style.setProperty("--progress",at/Math.max(1,end()))
        byId("at").value=byId("scrub").value=at
        byId("previous").disabled=byId("rewind").disabled=!at
        byId("next").disabled=at===end()
        renderDecision()
        if(solo<0)updateCue(true)
    }
    function render() {
        renderLibrary()
        renderTimeline()
        renderControls()
        byId("scrub").max=byId("at").max=end()
        byId("unit").textContent=solo<0?"Boundary":"Tick"
        byId("context").textContent=solo<0 ? "Take "+project().take : mode()+" · Solo"
        byId("decisionTitle").textContent=solo<0?"Transition":"Pose"
        byId("end").textContent="/ "+end()
        byId("difference").textContent=difference()
        byId("reset").disabled=takes.length===1
        byId("trial").disabled=!index
        byId("back").disabled=!index || locked()
        byId("redo").disabled=index>=takes.length-1 || locked()
        press(byId("original"),original)
        press(byId("trial"),!original)
        renderFrame()
    }

    function download(json) {
        pause()
        try {
            // Pretty-print while it still fits the Blood project reader.
            let data=json ? JSON.stringify(project(),null,2)+"\n" : engine.save(project())
            if(json && new TextEncoder().encode(data).length>65536)data=JSON.stringify(project())
            const file=new Blob([data],{type:json?"application/json":"application/octet-stream"})
            const url=URL.createObjectURL(file)
            const link=create("a")
            link.href=url
            link.download="tern-"+project().take+(json?".json":".fwrn")
            link.click()
            setTimeout(()=>URL.revokeObjectURL(url),60000)
            note("Requested "+link.download+". Check your downloads before closing.")
        } catch(e) { note(e.message,true) }
    }
    function replace(next, position = 41) {
        takes.splice(0,takes.length,next)
        original=true
        index=0
        serial=next.project.take
        pending++
        note()
        switchView(-1,position)
    }
    const upload=byId("upload")
    upload.onchange=async()=>{
        const file=upload.files[0]
        upload.value=""
        if(!file)return
        pause()
        const request=++pending
        try {
            if(file.size>512*1024)throw Error("Select a file up to 512 KiB.")
            const data=new Uint8Array(await file.arrayBuffer())
            if(request!==pending || dialog.open)return
            const next=engine.preview(data)
            if(takes.length>1 && !confirm("Replace this project and its edit history?"))return
            replace(next)
        } catch(e) { if(request===pending)note(e.message,true) }
    }
    function compare(showOriginal) {
        if(showOriginal===original)return
        original=showOriginal
        note()
        switchView(solo,at)
    }
    byId("open").onclick=()=>{pause();upload.click()}
    byId("save").onclick=()=>download(false)
    byId("export").onclick=()=>download(true)
    byId("cancel").onclick=()=>dialog.close()
    byId("reset").onclick=()=>{
        pause()
        if(confirm("Discard all edits and return to the original take?")) {
            const last=serial
            replace(takes[0], originalAt)
            serial=last
        }
    }
    byId("back").onclick=()=>history(index-1)
    byId("redo").onclick=()=>history(index+1)
    byId("original").onclick=()=>compare(true)
    byId("trial").onclick=()=>compare(false)
    byId("new").onclick=()=>editClip(true)
    byId("addEdge").onclick=()=>editEdge()
    byId("sequence").onclick=()=>solo<0 ? seek(0) : switchView(-1)
    byId("rig").onclick=()=>{
        rig=!rig
        press(byId("rig"),rig)
        paint(frame(),project().graph.bones,rig,bone)
    }
    byId("at").onchange=e=>seek(e.target.valueAsNumber)
    byId("at").onfocus=pause
    byId("scrub").oninput=e=>seek(e.target.valueAsNumber)
    byId("rewind").onclick=()=>seek(0)
    byId("previous").onclick=()=>seek(at-1)
    byId("next").onclick=()=>seek(at+1)
    byId("toggle").onclick=toggle
    document.addEventListener("visibilitychange",()=>{if(document.hidden)pause()})
    document.addEventListener("keydown",e=>{
        if(dialog.open || e.altKey || e.ctrlKey || e.metaKey || e.target.closest("input,select"))return
        if(e.key==="ArrowRight")seek(at+1)
        else if(e.key==="ArrowLeft")seek(at-1)
        else if(e.key===" " && !e.target.closest("button")) { if(!e.repeat)toggle() }
        else return
        e.preventDefault()
    })
    note()
    document.querySelector("main").hidden=false
    switchView(-1,41)
}

startAnimation().catch(e=>note("Animation could not open. "+e.message,true))
