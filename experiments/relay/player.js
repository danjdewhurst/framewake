const $ = id=>document.getElementById(id)
function error(e) { $("hint").textContent=e.message }
try {
    const {instance:{exports:api}} = await WebAssembly.instantiate(Uint8Array.from(atob(wasm),c=>c.charCodeAt(0)))
    api.__wasm_call_ctors()
    const ptr=api.blood_alloc(72*4,16)
    let draw=harbour($("view"))
    let live=api.relay_open(0), sample=0n, trial=0n
    let branch=false, running=false, previous=0, state, lost=false
    const pressed=new Map()
    const id=()=>trial||sample||live
    const seek=$("seek"), run=$("run"), grace=$("grace")
    for(let i=0;i<=8;i++) grace.add(new Option(i,i,false,i===5))

    function map() {
        const ctx=$("map").getContext("2d")
        ctx.clearRect(0,0,190,432)
        for(let i=0;i<8;i++) {
            const [l,b,f,r,t,k]=Array.from(state.subarray(24+i*6,30+i*6),v=>v/36000)
            ctx.fillStyle=i===1&&t<0?"#40555e":i===4?(b===0?"#fe673e":"#5fead0"):
                i>=5?(state[3]>=i-4||i===7?"#5fead0":"#ffc55b"):"#67829a"
            ctx.fillRect(95+l*16,390+f*11,(r-l)*16,(k-f)*11)
        }
        ctx.beginPath()
        ctx.arc(95+(state[10]/36000+.25)*16,390+(state[12]/36000+.25)*11,9,0,2*Math.PI)
        ctx.fillStyle="#fff"
        ctx.fill()
        ctx.lineWidth=3
        ctx.strokeStyle="#112638"
        ctx.stroke()
    }
    function read() {
        if (!api.relay_read(id(),ptr,72)) throw Error("Could not read this run.")
        state=new Int32Array(api.memory.buffer,ptr,72).slice()
        const [tick,end,result,count,floor,jump,departure,press,rule]=state
        const replay=tick<end
        const source=branch?"Retry":trial?"Trial":sample?"Sample":"Live"
        $("label").textContent=source+"  /  "+count+" of 2 relays"
        let hint=["Step on the gold plate to the left.","Cross the bridge to the right plate.","Jump from the striped edge. Reach the beacon."][count]
        if(count===1 && state[34]<0) hint="Bridge rising. Line up with the centre."
        if(jump) hint="Jump launched on input "+(tick-1)+"."
        if(result===1) hint="Lost at sea. Rewind or test a longer jump grace."
        if(result===2) hint="Signal restored. Both relays are online."
        if(result===3) hint="Five minutes recorded. Start a new run."
        if(!result && !replay && !branch && (trial||sample)) hint="End of recorded input. No further observations."
        $("hint").textContent=lost?"Graphics interrupted. Waiting to reconnect.":hint
        $("tick").textContent="Tick "+tick+" / "+end
        $("trace").textContent="Grace "+rule+" · "+(!tick?"Start":jump?"Launched":floor?"Floor "+floor:"Airborne")+
            (departure<0?"":" · Left "+departure)+(press<0?"":" · Press "+press)
        seek.max=end
        seek.value=tick
        run.textContent=running?"Pause":replay?"Replay":result||(!branch&&(trial||sample))?"Rewind":tick?"Resume":"Play"
        run.disabled=lost
        $("fork").disabled=lost
        $("trace").classList.toggle("playing",running)
        $("fork").hidden=running||!!trial||!replay||!!result
        $("change").hidden=!trial||branch
        const first=trial&&!branch?api.relay_first_position(trial):-1
        $("change").disabled=first<0
        $("change").textContent=first<0?"Position matches through "+end:"First position change · "+first
        $("test").disabled=running||!!trial||!end||Number(grace.value)===rule
        $("discard").hidden=!trial&&!sample
        $("discard").textContent=trial?"Discard":"Back to run"
        grace.disabled=!!trial||running
        map()
        if(!lost) draw(state)
    }
    function stop(account=true) {
        if(account && running) pump()
        running=false
        pressed.clear()
        api.relay_pump(id(),0n,-1)
    }
    function pump() {
        if(!running) return
        const now=Math.round(performance.now()*1e6)
        let mask=0
        for(const bit of pressed.values()) mask|=bit
        const result=api.relay_pump(id(),BigInt(now-previous),mask)
        previous=now
        if(result!==0) { stop(false); read() }
        if(result<0) throw Error("Stopped at the last valid tick.")
    }
    function toggle() {
        if(lost) return
        if(running) stop()
        else {
            if(state[0]===state[1] && (state[2]||(!branch&&(trial||sample)))) {
                if(!api.relay_seek(id(),0)) throw Error("Rewind failed.")
            }
            previous=Math.round(performance.now()*1e6)
            running=true
        }
        read()
    }
    function replace(mode) {
        stop()
        const next=api.relay_open(mode)
        if(!next) throw Error("Could not prepare the next run.")
        if(trial) api.relay_drop(trial)
        if(sample) api.relay_drop(sample)
        trial=sample=0n
        branch=false
        if(mode) sample=next
        else { api.relay_drop(live); live=next }
        read()
        if(mode===1) toggle()
    }
    run.onclick=toggle
    $("reset").onclick=()=>replace(0)
    $("demo").onclick=()=>replace(1)
    $("miss").onclick=()=>replace(2)
    $("fork").onclick=()=>{
        if(lost||running||trial) return
        stop()
        trial=api.relay_fork(id())
        if(!trial) throw Error("Cannot take control here.")
        branch=true
        toggle()
    }
    $("test").onclick=()=>{
        stop()
        trial=api.relay_trial(id(),Number(grace.value))
        if(!trial) throw Error("Trial refused. Your recording is unchanged.")
        read()
    }
    $("discard").onclick=()=>{
        stop()
        api.relay_drop(id())
        if(trial) { trial=0n; branch=false }
        else sample=0n
        read()
    }
    $("change").onclick=()=>{
        stop()
        if(!api.relay_seek(trial,api.relay_first_position(trial))) throw Error("Cannot seek to the difference.")
        read()
    }
    grace.onchange=read
    seek.oninput=()=>{
        // Stopping can reach the replay tip and refresh the slider.
        const selected=Number(seek.value)
        stop()
        if(!api.relay_seek(id(),selected)) throw Error("Cannot find this tick.")
        read()
    }
    function hold(key,bit) {
        pump()
        if(!running) return
        if(bit===16) {
            let mask=16
            for(const held of pressed.values()) mask|=held
            if(api.relay_pump(id(),0n,mask)!==0) { stop(); read() }
        }
        else pressed.set(key,bit)
    }
    function release(key) {
        if(!pressed.has(key)) return
        pump()
        pressed.delete(key)
    }
    const keys={KeyA:1,ArrowLeft:1,KeyD:2,ArrowRight:2,KeyW:4,ArrowUp:4,KeyS:8,ArrowDown:8,Space:16}
    document.addEventListener("keydown",e=>{
        if(e.ctrlKey||e.altKey||e.metaKey) return
        if(e.code==="KeyP"&&!e.repeat) toggle()
        if(!running || !keys[e.code]) return
        e.preventDefault()
        if(!e.repeat) hold(e.code,keys[e.code])
    })
    document.addEventListener("keyup",e=>release(e.code))
    for(const button of document.querySelectorAll("[data-mask]")) {
        button.onpointerdown=e=>{
            button.setPointerCapture(e.pointerId)
            hold(e.pointerId,Number(button.dataset.mask))
        }
        button.onlostpointercapture=e=>release(e.pointerId)
    }
    function pause() { stop(); read() }
    window.addEventListener("blur",pause)
    document.addEventListener("visibilitychange",()=>{ if(document.hidden) pause() })
    $("view").addEventListener("webglcontextlost",e=>{ e.preventDefault(); lost=true; pause() })
    $("view").addEventListener("webglcontextrestored",()=>{ draw=harbour($("view")); lost=false; read() })
    window.addEventListener("resize",read)
    function frame() {
        try { if(running) { pump(); read() } }
        catch(e) { stop(false); error(e); return }
        requestAnimationFrame(frame)
    }
    read()
    frame()
} catch(e) { error(e); throw e }
