const el = id => document.getElementById(id)
const canvas = el("view"), notice = el("notice")
const SHAPES = ["","","","","Pine","Rock","Grass","Hut","Lamp","Planks","Post","Boat","Crate"]
function tell(text="",again=null) {
    notice.hidden = !text
    notice.querySelector("span").textContent = text
    el("retry").hidden = !again
    el("retry").onclick = again
}

async function start() {
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:false,preserveDrawingBuffer:true})
    if (!gl) throw Error("Longshore needs WebGL 2. Turn on hardware acceleration in this browser.")
    const wasm = await player(gl)
    const view = wasm.open(await unpack(FILES.map),await unpack(FILES.take),canvas.width,canvas.height)
    let route = 0, yaw = 0, pitch = 0, playing = false, due = 0, last = 0, loop = 0, lost = false, drag, now = view.read(), cost = 0
    const end = now[2], arrived = []
    el("tape").max = end
    el("end").textContent = end

    const options = () => +el("batch").checked | 2*el("cull").checked | 4*el("levels").checked
    const look = () => view.look(route,yaw,pitch,options(),Number(el("pixels").value))
    // Read one pack as a server would give it. A failure is an empty one.
    function fetchRegion(tile) {
        const wait = Number(el("disk").value)
        const ready = wait ? new Promise(done => setTimeout(done,wait*(.6+.8*Math.random()))) : Promise.resolve()
        ready.then(() => unpack(FILES.packs[tile])).catch(() => new Uint8Array(0)).then(bytes => { arrived.push([tile,bytes]); wake() })
    }
    function guard(work) {
        return event => {
            if (lost) return
            try { work(event) }
            catch (error) { stop(); if (!gl.isContextLost()) tell(error.message,recover) }
        }
    }
    function stop() {
        playing = false
        el("play").setAttribute("aria-label","Play")
    }
    function wake() { if (!loop && !lost) { last = performance.now(); loop = requestAnimationFrame(turn); document.body.dataset.still = "false" } }
    const turn = guard(() => {
        loop = 0
        const at = performance.now()
        look()
        view.plan()
        for (let i; (i = view.ask()) >= 0;) fetchRegion(i)
        // A frame takes one region at most.
        const tick = now[0], came = arrived.length
        if (came) view.give(...arrived.shift())
        if (playing && !now[3] && now[4] < 0) {
            due = Math.min(12,due+(at-last)*60/1000)
            const to = Math.min(end,now[0]+Math.floor(due))
            due -= Math.floor(due)
            if (to > now[1]) view.play(to)
            if (to === end) stop()
        }
        last = at
        view.run(300)
        const t = performance.now()
        view.draw()
        cost += .1*(performance.now()-t-cost)
        now = view.read()
        show()
        // Rest when nothing changes. An arrival starts it again. After a step or an
        // arrival the next plan can want something else.
        if (playing || came || now[0] !== tick || (now[0] !== now[1] && !now[3] && now[4] < 0)) wake()
        document.body.dataset.still = String(!loop && !now[8])
    })

    function show() {
        el("tape").value = now[1]
        el("tick").textContent = now[0]
        el("draws").textContent = now[11].toLocaleString("en")
        el("triangles").textContent = now[12].toLocaleString("en")
        el("cost").textContent = cost.toFixed(2)+" ms"
        el("memory").textContent = now[6]+" regions, "+(now[7]/1048576).toFixed(2)+" MB"
        el("moves").textContent = now[9]+" / "+now[10]
        el("holes").textContent = now[15]
        el("holes").classList.toggle("some",now[15]>0)
        el("weight").value = now[7]
        el("prev").disabled = now[1] === 0
        el("next").disabled = now[1] === end
        const wrong = now[4] >= 0
        el("record").textContent = wrong ? "Not as recorded at tick "+now[4]+"." : "As recorded. "+now[5]+" parcels, "+now[38]+" regions woke or slept."
        el("record").classList.toggle("wrong",wrong)
        const list = el("awake")
        while (list.children.length > now[18]) list.lastChild.remove()
        for (let i=0;i<now[18];i++) {
            const item = list.children[i] ?? list.appendChild(document.createElement("li"))
            item.innerHTML = now[19+i]+"<small>"+now[23+i]+"</small>"
            item.title = "Region "+now[19+i]+" woke at tick "+now[23+i]
        }
        const states = view.regions()
        const waits = now[3] && !wrong
        el("wait").hidden = !waits
        if (waits) el("wait").querySelector("b").textContent = nearest(states)
        if (now[37] && notice.hidden) tell(now[37]+" regions cannot be read.",guard(() => { view.retry(); tell(); wake() }))
        el("chosen").textContent = now[33] < 0 ? "Click a thing to choose it." :
            (now[35] ? SHAPES[now[36]]+" "+now[33]+"·"+now[34] : "Thing "+now[33]+"·"+now[34]+" is away with its region. It keeps its number.")
        for (const b of document.querySelectorAll("[data-route]")) b.setAttribute("aria-pressed",String(Number(b.dataset.route) === route))
        canvas.dataset.tick = now[0]
        chart(states)
    }
    // The region that the next tick needs: near to the courier and not here.
    function nearest(states) {
        let best = -1, least = 1e9
        states.forEach((s,i) => {
            if (s&1) return
            const x = -576+48*(i%24), z = -96+48*Math.floor(i/24), fx = now[27]/100, fz = now[29]/100
            const d = Math.hypot(Math.max(x-fx,0,fx-x-48),Math.max(z-fz,0,fz-z-48))
            if (d < least) { least = d; best = i }
        })
        return best
    }
    function chart(states) {
        const map = el("map"), scale = devicePixelRatio, w = Math.round(map.clientWidth*scale), h = Math.round(w*4.3/24)
        if (map.width !== w || map.height !== h) { map.width = w; map.height = h }
        const c = map.getContext("2d"), s = w/24, top = .15*s
        c.clearRect(0,0,w,h)
        c.lineWidth = Math.max(1,scale)
        c.textAlign = "center"
        c.textBaseline = "middle"
        states.forEach((state,i) => {
            const x = s*(i%24), y = top+s*Math.floor(i/24), g = scale
            const order = now.subarray(19,19+now[18]).indexOf(i)
            c.fillStyle = state&8 ? "#e9a99e" : order >= 0 ? "#f0b64c" : state&1 ? "#a9cfd0" : "#e6ebe8"
            c.fillRect(x+g,y+g,s-2*g,s-2*g)
            if (state&2) {
                c.save()
                c.beginPath(); c.rect(x+g,y+g,s-2*g,s-2*g); c.clip()
                c.strokeStyle = order >= 0 ? "#8a5f10" : "#5fa0a3"
                c.beginPath()
                for (let k=-s;k<s;k+=s/5) { c.moveTo(x+k,y+s); c.lineTo(x+k+s,y) }
                c.stroke()
                c.restore()
            }
            if (order >= 0) { c.fillStyle = "#3c2a05"; c.font = "600 "+Math.round(Math.max(10*scale,s*.36))+"px system-ui"; c.fillText(order+1,x+s*.22,y+s*.27) }
        })
        const place = (x,z) => [(x/100+576)/48*s,top+(z/100+96)/48*s]
        const [fx,fy] = place(now[27],now[29]), [ex,ey] = place(now[30],now[32])
        c.fillStyle = "#c8442f"
        c.strokeStyle = "#fff"
        c.beginPath(); c.arc(fx,fy,Math.max(4*scale,s*.13),0,7); c.fill(); c.stroke()
        c.strokeStyle = "#1b2b2e"
        c.lineWidth = 2*scale
        c.beginPath(); c.arc(Math.max(4,Math.min(w-4,ex)),Math.max(4,Math.min(h-4,ey)),Math.max(4*scale,s*.15),0,7); c.stroke()
    }

    function seek(to) { view.seek(Math.max(0,Math.min(end,to))); now = view.read(); wake() }
    function size() {
        const w = Math.max(160,Math.min(1600,Math.round(canvas.clientWidth*devicePixelRatio))), h = Math.round(w*9/16)
        if (canvas.width === w && canvas.height === h) return
        view.resize(w,h)
        canvas.width = w
        canvas.height = h
        wake()
    }
    function recover() {
        try { if (lost) { view.install(canvas.width,canvas.height); lost = false } tell(); size(); wake() }
        catch (error) { tell(error.message,recover) }
    }
    canvas.addEventListener("webglcontextlost",event => { event.preventDefault(); stop(); cancelAnimationFrame(loop); loop = 0; lost = true; view.lost(); tell("The browser lost the graphics device. It plays on when the device is back.") })
    canvas.addEventListener("webglcontextrestored",recover)

    view.install(canvas.width,canvas.height)
    size()
    const info = gl.getExtension("WEBGL_debug_renderer_info")
    el("device").textContent = String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER))
    new ResizeObserver(guard(size)).observe(canvas)
    function choose(next) { route = next; yaw = pitch = 0; wake() }
    for (const b of document.querySelectorAll("[data-route]")) b.onclick = guard(() => choose(Number(b.dataset.route)))
    for (const id of ["batch","cull","levels","pixels"]) el(id).onchange = guard(wake)
    el("levels").addEventListener("change",() => { el("pixels").disabled = !el("levels").checked })
    el("play").onclick = guard(() => {
        if (playing) return stop()
        if (now[0] === end) view.seek(0)
        now = view.read()
        playing = true
        due = 0
        el("play").setAttribute("aria-label","Pause")
        wake()
    })
    el("prev").onclick = guard(() => { stop(); seek(now[1]-1) })
    el("next").onclick = guard(() => { stop(); seek(now[1]+1) })
    el("tape").oninput = guard(() => { stop(); seek(el("tape").valueAsNumber) })
    canvas.onpointerdown = event => { if (!event.button) { drag = {x:event.clientX,y:event.clientY,yaw,pitch,far:0}; canvas.setPointerCapture(event.pointerId) } }
    canvas.onpointermove = guard(event => {
        if (!drag) return
        const dx = event.clientX-drag.x, dy = event.clientY-drag.y
        drag.far = Math.max(drag.far,Math.hypot(dx,dy))
        if (drag.far < 5) return
        yaw = drag.yaw+dx*.006
        pitch = Math.max(-1.2,Math.min(1.4,drag.pitch+dy*.004))
        wake()
    })
    canvas.onpointerup = guard(event => {
        if (drag && drag.far < 5) {
            const box = canvas.getBoundingClientRect()
            look()
            view.pick((event.clientX-box.left)*canvas.width/box.width,(event.clientY-box.top)*canvas.height/box.height)
            wake()
        }
        drag = null
    })
    canvas.onpointercancel = canvas.onlostpointercapture = () => { drag = null }
    addEventListener("keydown",guard(event => {
        if (event.ctrlKey || event.metaKey || event.altKey || event.target.closest?.("input,select")) return
        if (event.code === "Space" && !event.target.closest?.("button")) { if (!event.repeat) el("play").click() }
        else if (event.code === "ArrowLeft") el("prev").click()
        else if (event.code === "ArrowRight") el("next").click()
        else if (/^Digit[1-4]$/.test(event.code)) choose(Number(event.code[5])-1)
        else return
        event.preventDefault()
    }))
    document.addEventListener("visibilitychange",() => { if (document.hidden) stop() })
    addEventListener("pagehide",event => { if (!event.persisted) { lost = true; view.close() } })
    wake()
    document.body.dataset.ready = "true"
}
start().catch(error => tell(error.message))
