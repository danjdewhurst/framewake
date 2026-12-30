const $=id=>document.getElementById(id)
const {instance:{exports:api}}=await WebAssembly.instantiate(Uint8Array.from(atob(wasm),c=>c.charCodeAt(0)))
api.__wasm_call_ctors()

// The host only sees snapshots. Wasm memory can grow during any operation
// that constructs a player, so never retain a view across those calls.
const HEADER=14, MAX_PACK=47037, MAX_RUN=HEADER+MAX_PACK+18000, FRAME=655392
function reserve(words) {
    const address=api.blood_alloc(words*4,16)
    if(!address) throw Error("Cannot reserve player memory.")
    return address
}
const data=reserve(MAX_RUN), info=reserve(1024), lens=reserve(8), stream=reserve(FRAME)
const words=(address,count)=>new Int32Array(api.memory.buffer,address,count)
const place=values=>words(data,values.length).set(values)
const close=run=>{ if(run) api.relay_drop(run.id) }
function read(run) {
    if(!api.relay_read(run.id,info,72)) throw Error("Could not read the player.")
    run.row=words(info,72).slice()
}
function prepare(bytes,edit=false) {
    if(bytes.length>MAX_RUN) throw Error("Recording too large.")
    place(bytes)
    const id=api.studio_open(data,bytes.length,edit)
    if(!id) throw Error(edit?"Check the deck. Its box must fit between Z −2500 and −1400 cm, support plate 2 and have a top within ±100 cm.":"Invalid project, recording or deck. The current project is unchanged.")
    try {
        const level=bytes.slice(0,HEADER+bytes[11])
        const texture=new Uint8Array(4096)
        if(level[11]) {
            place(level)
            if(!api.studio_texels(data+HEADER*4,level[11],info,1024)) throw Error("Invalid deck texture.")
            texture.set(new Uint8Array(api.memory.buffer,info,4096))
        }
        const run={id,level,texture}
        read(run)
        return run
    } catch(e) { api.relay_drop(id); throw e }
}
let running=false,previous=0,zoom=1,yaw=.56,pitch=.53
const pressed=new Map()
function error(e) {
    $("notice").className="error"
    $("notice").textContent=e.message
}
function safely(fn) {
    return (...args)=>{
        try { fn(...args) } catch(e) { error(e) }
    }
}
function drawWorld(pane,run) {
    const {canvas,renderer}=pane
    const ratio=Math.min(1.5,devicePixelRatio)
    const w=Math.max(1,Math.round(canvas.clientWidth*ratio)),h=Math.max(1,Math.round(canvas.clientHeight*ratio))
    if(canvas.width!==w||canvas.height!==h){ canvas.width=w;canvas.height=h }
    new Float32Array(api.memory.buffer,lens,8).set(camera(w/h))
    place(run.level)
    const n=api.studio_frame(run.id,data,run.level.length,lens,8,stream,FRAME)
    if(!n) throw Error("Cannot draw the selected boundary.")
    renderer.draw(new Float32Array(api.memory.buffer,stream,FRAME),n)
}

function advance(run,previousTime,jump) {
    const now=Math.round(performance.now()*1e6)
    let mask=0
    for(const bit of pressed.values()) mask|=bit
    let result=api.relay_pump(run.id,BigInt(Math.max(0,now-previousTime)),mask)
    if(jump&&!result) result=api.relay_pump(run.id,0n,mask|16)
    previous=now
    read(run)
    if(result) { running=false;pressed.clear() }
    if(result<0) throw Error("Stopped at the last valid tick.")
}

function connectInput() {
    const codes={KeyA:1,ArrowLeft:1,KeyD:2,ArrowRight:2,KeyW:4,ArrowUp:4,KeyS:8,ArrowDown:8,Space:16}
    function press(key,mask) {
        if(!test||!running) return
        pump(mask===16)
        if(mask!==16&&running) pressed.set(key,mask)
        if(!running) sync()
    }
    function release(key) {
        if(!pressed.has(key)) return
        pump()
        pressed.delete(key)
        if(!running) sync()
    }
    document.addEventListener("keydown",safely(e=>{
        if(e.ctrlKey||e.altKey||e.metaKey||document.querySelector("main").inert) return
        if(!e.repeat&&e.code==="KeyP"&&!$("run").disabled) toggle()
        if(!test||!running||!codes[e.code]) return
        e.preventDefault()
        if(!e.repeat) press(e.code,codes[e.code])
    }))
    document.addEventListener("keyup",safely(e=>release(e.code)))
    for(const button of document.querySelectorAll("[data-key]")) {
        button.onpointerdown=safely(e=>{
            button.setPointerCapture(e.pointerId)
            press(e.pointerId,Number(button.dataset.key))
        })
        button.onlostpointercapture=safely(e=>release(e.pointerId))
    }
    function suspend(){ if(running){ pause();sync() } }
    window.addEventListener("blur",safely(suspend))
    document.addEventListener("visibilitychange",safely(()=>{if(document.hidden) suspend()}))
}
function animate() {
    if(running) {
        try { pump();sync() }
        catch(e) { running=false;pressed.clear();error(e) }
    }
    requestAnimationFrame(animate)
}
