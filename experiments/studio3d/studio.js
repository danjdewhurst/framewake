const fields=["rule","x","z","plateA","lift","dx","dy","dz","plateB"]
const defaults=new Int32Array([0x31535746,1,3,0,0,-200,0,0,0,-1800,200,0,0,0])
function seek(run,at) {
    if(!api.relay_seek(run.id,at)) throw Error("That boundary is outside this recording.")
    read(run)
}
function record(run) {
    const n=run.row[1], result=new Int32Array(run.level.length+n)
    result.set(run.level)
    result[12]=n
    result[13]=run.row[0]
    if(!api.studio_controls(run.id,data,n)) throw Error("Could not save the controls.")
    result.set(words(data,n),run.level.length)
    return result
}
function compare(a,b) {
    if(!api.studio_compare(a.id,b.id,info,5)) throw Error("Invalid project or trial controls.")
    return words(info,5).slice()
}
function authored(level,source) {
    const saved=source?record(source):null
    const commands=saved?saved.subarray(source.level.length):[]
    const bytes=new Int32Array(level.length+commands.length)
    bytes.set(level)
    bytes[12]=commands.length
    bytes[13]=saved?saved[13]:0
    bytes.set(commands,level.length)
    return prepare(bytes,true)
}

let base,trial,test,differences,held=0,dirty=false,pack=new Int32Array()
const panes=["left","right"].map(name=>{
    const element=$(name), canvas=element.querySelector("canvas")
    return {element,canvas,renderer:createRenderer(canvas,vert,frag),lost:false}
})
const lost=()=>panes.some(p=>p.lost)
const first=()=>test||base
const target=()=>test||trial||base
const limit=()=>test?test.row[1]:trial?differences[0]:base.row[1]
function updateTextures(a,b) {
    if(lost()) throw Error("Waiting for graphics recovery.")
    const uploads=[]
    try {
        uploads.push(panes[0].renderer.stageTexture(a.texture))
        if(b) uploads.push(panes[1].renderer.stageTexture(b.texture))
    } catch(e) {
        for(const finish of uploads) finish(false)
        throw e
    }
    for(const finish of uploads) finish(true)
}
function camera(aspect) {
    const row=first().row, other=test?row:trial?.row||row
    const mid=i=>(row[i]+other[i])/72000
    const [x,y,z,d]={
        follow:[mid(10)+.25,mid(11)+.8,mid(12)+.25,8+Math.hypot(row[10]-other[10],row[11]-other[11],row[12]-other[12])/36000],
        start:[0,0,0,13], bridge:[0,-1,-10,16], deck:[0,0,-18,14],
        gap:[0,.4,-23.5,12], all:[0,0,-15.5,46]
    }[$("focus").value]
    return [yaw,pitch,d*zoom,aspect,x,y,z,Number($("boxes").checked)]
}
function draw(pane,run) {
    drawWorld(pane,run)
    const {element}=pane
    const row=run.row
    const source=test?"Test run":run===trial?"Trial":"Original"
    element.querySelector("b").textContent=source+" · "+row[8]+" grace ticks"
    const status=["","Fell","Delivered","Time limit"][row[2]]
    const contact=row[4]?"Support "+row[4]:row[0]?"Airborne":"Spawn"
    const decision=row[5]?"Launched":row[9]&16?"Jump missed":contact
    element.querySelector("strong").textContent=status||decision
    const remaining="Grace left "+row[22]+" · Buffer "+row[23]
    element.querySelector("small").textContent="Y "+(row[11]/36000).toFixed(3)+" m · "+remaining
    const action=row[9]&16?"Jump pressed":row[9]?"Moving":"Idle"
    element.querySelector("output").textContent=(row[0]?"Input "+(row[0]-1)+" · "+action:"Initial state")+
        " · "+row[3]+"/2 relays"
}
function render() {
    if(!base||lost()) return
    const pair=!!trial&&!test
    panes[1].element.hidden=!pair
    $("panes").classList.toggle("single",!pair)
    draw(panes[0],first())
    if(pair) draw(panes[1],trial)
}
function fieldValues(run) {
    fields.forEach((id,i)=>$(id).value=run.level[2+i])
    pack=run.level.slice(HEADER)
    dirty=false
}
function sync() {
    const pair=!!trial&&!test, at=first().row[0], end=limit()
    $("scrub").max=end
    $("scrub").value=at
    $("cursor").textContent="Tick "+at+" / "+end
    $("prev").disabled=at===0
    $("next").disabled=at===end
    $("run").disabled=lost()||(!test&&!end)
    $("run").textContent=running?"Pause":test&&at===end&&!test.row[2]?"Resume":"Replay"
    $("changes").hidden=!pair
    $("touch").hidden=!test
    if(pair) $("changes").querySelectorAll("button").forEach((button,i)=>{
        const t=differences[i+1]
        button.disabled=t<0
        button.querySelector("span").textContent=t<0?"—":t
    })
    $("keep").disabled=running||(!trial&&!test)||dirty||lost()
    $("keep").textContent=test?"Inspect run":"Keep trial"
    $("discard").disabled=running||(!trial&&!test&&!dirty)||lost()
    $("discard").textContent=test?"Back":"Discard"
    $("play").disabled=running||!!test||dirty||lost()
    $("apply").disabled=running||!!test||lost()
    $("export").disabled=$("save").disabled=running||!!test||dirty
    $("sample").disabled=$("open").disabled=running||!!test||lost()
    $("editor").querySelectorAll("fieldset").forEach(el=>el.disabled=running||!!test||lost())
    $("attach").textContent=pack.length?"Imported deck · ID "+pack[2]:"Built-in deck · 8 × 8 m"
    $("notice").className=""
    const extra=pair?Math.abs(base.row[1]-trial.row[1]):0
    const shared="Compared through "+end+"."+(extra?" "+extra+" unpaired ticks remain unknown.":" Same controls in both runs.")
    const live=test?.row[2]?"Inspect this recording or go back to the project.":
        "WASD or arrows to move · Space to jump · P to pause. "+["Step on the first gold plate.","Cross the bridge to plate 2.","Jump the gap to the green exit."][test?.row[3]||0]
    $("notice").textContent=lost()?"Graphics paused. Waiting for recovery.":test?live:
        dirty?"Edits pending. Test them to update the recording.":pair?shared:"Edit the level, then test it with these controls."
    render()
}
function install(a,b,holdAt) {
    const changes=b?compare(a,b):null
    if(holdAt<0||holdAt>a.row[1]||(b&&(a.row[0]!==b.row[0]||b.row[1]>a.row[1]))) throw Error("Invalid project selection.")
    updateTextures(a,b)
    close(trial);close(base)
    base=a;trial=b;held=holdAt;differences=changes
    fieldValues(target())
}
function example() {
    const original={id:api.relay_open(2),level:defaults}
    let a,b
    try {
        read(original)
        seek(original,350)
        a=prepare(record(original))
        const level=defaults.slice()
        level[2]=5
        b=authored(level,a)
        install(a,b,350)
    } catch(e) { close(a);close(b);throw e }
    finally { close(original) }
    $("focus").value="follow"
    $("boxes").checked=false
    yaw=.56;pitch=.53;zoom=1
    sync()
}
function select(at) {
    const t=Math.min(limit(),Math.max(0,at))
    seek(first(),t)
    if(trial&&!test) seek(trial,t)
}
function apply() {
    const level=new Int32Array(HEADER+pack.length)
    level.set(defaults)
    fields.forEach((id,i)=>level[i+2]=$(id).valueAsNumber)
    level[11]=pack.length
    level.set(pack,HEADER)
    const result=authored(level,base)
    let changes
    try {
        changes=compare(base,result)
        updateTextures(base,result)
    } catch(e) { close(result);throw e }
    if(!trial) held=base.row[0]
    close(trial)
    trial=result
    differences=changes
    select(result.row[0])
    fieldValues(trial)
    sync()
}
function finish(keep) {
    if(test) {
        updateTextures(keep?test:base,keep?null:trial)
        if(keep) { close(base);close(trial);base=test;trial=null }
        if(!keep) close(test)
        test=null
    } else if(trial) {
        if(keep) { updateTextures(trial,null);close(base);base=trial }
        else { close(trial);seek(base,held) }
        trial=null
    }
    fieldValues(target())
    sync()
}

const SIGNATURE=0x31455746 // FWE1, followed by two lengths and the original selection.
function save() {
    const a=record(base),b=trial?record(trial):[]
    const project=new Int32Array(4+a.length+b.length)
    project.set([SIGNATURE,a.length,b.length,trial?held:a[13]])
    project.set(a,4);project.set(b,4+a.length)
    download("relay.fws",new Blob([project],{type:"application/octet-stream"}))
}
function download(name,blob) {
    const link=document.createElement("a")
    link.href=URL.createObjectURL(blob)
    link.download=name
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
// Package the applied level only. The static template contains no DOM
// state, input history, project names or code from the selected file.
$("export").onclick=safely(()=>{
    const level=target().level.slice()
    level[12]=level[13]=0
    const html=new TextDecoder().decode(Uint8Array.from(atob(gameTemplate),c=>c.charCodeAt(0)))
        .replace("__WASM__",wasm).replace("__LEVEL__",JSON.stringify(Array.from(level)))
    download("relay.html",new Blob([html],{type:"text/html;charset=utf-8"}))
})
function load(file) {
    const [magic,n,m,at]=file
    if(magic!==SIGNATURE||n<HEADER||n>MAX_RUN||m<0||m>MAX_RUN||n+m+4!==file.length)
        throw Error("Invalid project header. The current project is unchanged.")
    let a,b
    try {
        a=prepare(file.slice(4,4+n))
        if(m) b=prepare(file.slice(4+n))
        install(a,b,at)
    } catch(e) { close(a);close(b);throw e }
    sync()
}
function attach(bytes) {
    place(bytes)
    if(!api.studio_texels(data,bytes.length,info,1024)) throw Error("Choose a valid converted FWA1 pack.")
    pack=bytes
    dirty=true
    sync()
}
function picker(button,input,maxWords,accept) {
    $(button).onclick=()=>$(input).click()
    $(input).onchange=async e=>{
        const file=e.target.files[0]
        e.target.value=""
        if(!file||test||running||lost()) return
        document.querySelector("main").inert=true
        try {
            if(file.size%4||!file.size||file.size>4*maxWords) throw Error("Invalid file size.")
            const bytes=new Int32Array(await file.arrayBuffer())
            if(!lost()) accept(bytes)
        } catch(e) { error(e) }
        finally { document.querySelector("main").inert=false }
    }
}
picker("open","upload",4+2*MAX_RUN,load)
picker("import","pack",MAX_PACK,attach)
$("clear").onclick=()=>{
    pack=new Int32Array()
    $("dx").value=0;$("dy").value=0;$("dz").value=-1800
    $("plateB").value=200
    dirty=true
    sync()
}
$("sample").onclick=safely(example)
$("save").onclick=safely(save)
$("editor").onsubmit=safely(e=>{e.preventDefault();if(!$("apply").disabled) apply()})
$("editor").oninput=e=>{if(e.target.type==="number"){ dirty=true;sync() }}
$("keep").onclick=safely(()=>finish(true))
$("discard").onclick=safely(()=>finish(false))

// Only the shorter recording drives paired playback. This stops exactly at
// the shared tip. The longer tail is available again after keep or discard.
function driver() { return test||(!trial||base.row[1]<=trial.row[1]?base:trial) }
function pump(jump=false) {
    if(!running) return
    const active=driver()
    advance(active,previous,jump)
    if(!test&&trial) seek(active===base?trial:base,active.row[0])
}
function pause() {
    pump()
    running=false
    pressed.clear()
    if(test) {
        if(!api.studio_pause(test.id)) throw Error("Could not finish queued inputs.")
        read(test)
    } else api.relay_pump(driver().id,0n,-1)
}
function toggle() {
    if(running) pause()
    else if(!lost()) {
        if(first().row[0]===limit()&&(!test||test.row[2])) select(0)
        previous=Math.round(performance.now()*1e6)
        running=true
    }
    sync()
}
$("play").onclick=safely(()=>{
    const live=authored(target().level)
    try { updateTextures(live,null) } catch(e) { close(live);throw e }
    test=live
    $("focus").value="follow"
    yaw=Math.PI/2; pitch=.58;zoom=1
    toggle()
})
$("run").onclick=safely(toggle)
function scrub(at) { pause();select(at);sync() }
$("scrub").oninput=safely(e=>scrub(e.target.valueAsNumber))
$("prev").onclick=safely(()=>scrub(first().row[0]-1))
$("next").onclick=safely(()=>scrub(first().row[0]+1))
$("changes").querySelectorAll("button").forEach((button,i)=>button.onclick=safely(()=>scrub(differences[i+1])))
connectInput()
$("focus").onchange=safely(()=>{
    zoom=1
    yaw=$("focus").value==="all"?0.15:1.22
    pitch=$("focus").value==="all"?1.25:.65
    render()
})
$("boxes").onchange=safely(render)
for(const pane of panes) {
    const canvas=pane.canvas
    let drag
    canvas.onpointerdown=e=>{
        canvas.setPointerCapture(e.pointerId)
        drag=[e.clientX,e.clientY,yaw,pitch]
    }
    canvas.onpointermove=safely(e=>{
        if(!drag||!canvas.hasPointerCapture(e.pointerId)) return
        yaw=drag[2]+(e.clientX-drag[0])*.01
        pitch=Math.max(.08,Math.min(1.52,drag[3]+(e.clientY-drag[1])*.01))
        render()
    })
    canvas.onwheel=safely(e=>{
        e.preventDefault()
        zoom=Math.max(.45,Math.min(2,zoom*(e.deltaY>0?1.1:.9)))
        render()
    })
    canvas.addEventListener("webglcontextlost",safely(e=>{
        e.preventDefault()
        pane.lost=true
        pane.renderer.destroy()
        if(running) pause()
        sync()
    }))
    canvas.addEventListener("webglcontextrestored",safely(()=>{
        pane.renderer=createRenderer(canvas,vert,frag)
        pane.lost=false
        if(!lost()){ updateTextures(first(),test?null:trial);sync() }
    }))
}
new ResizeObserver(safely(render)).observe($("panes"))
example()
animate()
