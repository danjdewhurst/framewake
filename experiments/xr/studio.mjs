const byId = id => document.getElementById(id)
const WORDS = 60000, CORNER = 10
const VERT = `#version 300 es
layout(location=0) in vec3 place; layout(location=1) in vec3 side; layout(location=2) in vec3 colour; layout(location=3) in float glow;
uniform mat4 eye; out vec3 at; out vec3 normal; out vec3 paint; flat out int kind;
void main() { at = place; normal = side; paint = colour; kind = int(glow); gl_Position = eye*vec4(place,1.0); }`
const FRAG = `#version 300 es
precision highp float;
in vec3 at; in vec3 normal; in vec3 paint; flat in int kind; out vec4 pixel;
void main() {
    vec3 n = normalize(normal), lit = paint;
    if (kind != 1) {
        lit *= 0.42+0.14*n.y+0.62*max(dot(n,normalize(vec3(0.35,0.7,0.62))),0.0);
        lit = mix(lit,vec3(0.04,0.095,0.135),0.9*smoothstep(4.0,24.0,-at.z));
    }
    pixel = vec4(lit,1.0);
}`

// One picture of the room in one or two views. It knows nothing of the game.
function painter(gl) {
    const part = (kind, text) => {
        const s = gl.createShader(kind)
        gl.shaderSource(s,text)
        gl.compileShader(s)
        return s
    }
    const program = gl.createProgram(), vertex = part(gl.VERTEX_SHADER,VERT), fragment = part(gl.FRAGMENT_SHADER,FRAG)
    gl.attachShader(program,vertex)
    gl.attachShader(program,fragment)
    gl.linkProgram(program)
    if (!gl.getProgramParameter(program,gl.LINK_STATUS) && !gl.isContextLost()) throw Error(gl.getShaderInfoLog(vertex) || gl.getShaderInfoLog(fragment) || gl.getProgramInfoLog(program))
    const eye = gl.getUniformLocation(program,"eye"), vao = gl.createVertexArray()
    gl.bindVertexArray(vao)
    gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER,4*WORDS,gl.DYNAMIC_DRAW)
    for (const [i,size,from] of [[0,3,0],[1,3,3],[2,3,6],[3,1,9]]) {
        gl.enableVertexAttribArray(i)
        gl.vertexAttribPointer(i,size,gl.FLOAT,false,4*CORNER,4*from)
    }
    return (target, words, corners, views) => {
        gl.bindFramebuffer(gl.FRAMEBUFFER,target)
        gl.clearColor(.04,.095,.135,1)
        gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
        gl.enable(gl.DEPTH_TEST)
        gl.useProgram(program)
        gl.bindVertexArray(vao)
        gl.bufferSubData(gl.ARRAY_BUFFER,0,words)
        for (const v of views) {
            gl.viewport(v.x,v.y,v.width,v.height)
            gl.uniformMatrix4fv(eye,false,v.matrix)
            gl.drawArrays(gl.TRIANGLES,0,corners)
        }
    }
}

// How long it was between two pictures, and how long the page worked for one. Each picture counts,
// in steps of a tenth of a millisecond, and the report has the upper end of a step. So an hour takes
// as much memory as a second. A late one took more than half a picture longer than the device says,
// or longer than most of them. A device can change its rate, and then a picture counts at the rate
// that it had.
function watch() {
    const STEPS = 20000
    const list = () => ({steps:new Uint32Array(STEPS),count:0,all:0})
    const put = (l, ms) => { l.steps[Math.min(STEPS-1,Math.max(0,Math.floor(10*ms)))]++; l.count++; l.all = Math.max(l.all,ms) }
    const at = (l, part) => {
        let left = Math.floor(part*l.count)
        for (let i = 0; i < STEPS; i++) { left -= l.steps[i]; if (left < 0) return i < STEPS-1 ? (i+1)/10 : l.all }
        return l.all
    }
    const sum = l => ({half:at(l,.5),most:at(l,.95),all:l.all})
    let rates = new Map(), last, newest
    return {
        // A pause is no late picture.
        rest() { last = undefined },
        clear() { rates = new Map(); last = newest = undefined },
        add(time, work, rate) {
            newest = rate || 0
            if (!rates.has(newest)) rates.set(newest,{gaps:list(),works:list(),late:0})
            const r = rates.get(newest)
            if (last !== undefined) { put(r.gaps,time-last); if (rate && time-last > 1500/rate) r.late++ }
            last = time
            put(r.works,work)
        },
        /// All pictures, and the same for each rate. The newest rate comes first.
        report() {
            const each = [...rates].sort(([a],[b]) => (b === newest)-(a === newest)).map(([rate,r]) => {
                const usual = rate ? 1000/rate : at(r.gaps,.5)
                return {rate:rate || null, pictures:r.works.count, usual, late:rate ? r.late : r.gaps.steps.slice(Math.ceil(15*usual)).reduce((a,b) => a+b,0), gap:sum(r.gaps), work:sum(r.works)}
            })
            return {pictures:each.reduce((n,r) => n+r.pictures,0), late:each.reduce((n,r) => n+r.late,0), rates:each}
        }
    }
}

async function start() {
    const binary = Uint8Array.from(atob(wasmData),c => c.charCodeAt(0))
    const {instance} = await WebAssembly.instantiate(binary,{})
    const api = instance.exports
    api.__wasm_call_ctors()
    const data = api.blood_alloc(1024,16)>>>0, far = api.blood_alloc(4*WORDS,16)>>>0
    const id = api.xr_open()
    if (!data || !far || !id) throw Error("There is not enough memory for the game.")
    // The memory can grow and move, so each use makes its own view of it.
    // What Blood reads and what it writes have to be apart.
    const numbers = (n, at = data) => new Float64Array(api.memory.buffer,at,n), OUT = data+256, LOG = data+512
    const facts = () => {
        api.xr_state(id,data,12)
        const f = new Int32Array(api.memory.buffer,data,12)
        return {tick:f[0],hung:f[1],done:f[2],digest:((f[11]<<16|f[3])>>>0).toString(16).padStart(8,"0"),hands:[f[4],f[5]],mode:["play","record","show"][f[6]],length:f[7],differs:f[8],skipped:f[9],full:!!f[10]}
    }
    const matrix = () => new Float32Array(api.memory.buffer,OUT,16).slice()

    const canvas = byId("view"), gl = canvas.getContext("webgl2",{antialias:true,alpha:false})
    if (!gl) throw Error("This browser has no WebGL 2, and the game needs it.")
    let paint = painter(gl)
    canvas.addEventListener("webglcontextlost",e => { e.preventDefault(); paint = undefined; session?.end().catch(() => {}) })
    canvas.addEventListener("webglcontextrestored",() => { paint = painter(gl) })

    const times = watch()
    // After a headset, its times stay until the game starts again.
    let running = true, fresh = true, last, session, loop, worn = false, shown = "", told = 0
    const pointer = {x:.2,y:-.1,down:false}, keys = new Set()
    const say = text => { byId("notice").textContent = text }

    // Time in the game stands still until the next picture that plays.
    function rest() { last = undefined; fresh = true; times.rest() }
    // One picture is due. `hands` moves the game with what the player holds now.
    function step(time, hands) {
        // In whole microseconds since the page opened, so nothing is lost between two pictures.
        const now = Math.round(1000*time), elapsed = last === undefined ? 0 : Math.max(0,now-last)
        last = now
        if (hands(elapsed,fresh) < 0) throw Error("The game did not take the hands.")
        fresh = false
    }
    function draw(target, views) {
        const corners = api.xr_draw(id)
        if (corners < 0 || !api.xr_words(id,corners,far,WORDS)) throw Error("The room has no picture.")
        paint?.(target,new Float32Array(api.memory.buffer,far,corners*CORNER),corners,views)
    }

    // The screen: a mouse, a finger or the keys hold the rod.
    function onScreen(time) {
        loop = requestAnimationFrame(onScreen)
        const begin = performance.now(), scale = Math.min(devicePixelRatio,2)
        const width = Math.max(1,Math.round(canvas.clientWidth*scale)), height = Math.max(1,Math.round(canvas.clientHeight*scale))
        if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height }
        const aspect = width/height, sideways = keys.has("ArrowRight")-keys.has("ArrowLeft"), up = keys.has("ArrowUp")-keys.has("ArrowDown")
        if (running) {
            step(time,(elapsed,after) => {
                const way = .0009*Math.min(elapsed/1000,100)
                pointer.x = Math.max(-1,Math.min(1,pointer.x+way*sideways))
                pointer.y = Math.max(-1,Math.min(1,pointer.y+way*up*aspect))
                return api.xr_touch(id,elapsed,pointer.x,pointer.y,aspect,(pointer.down || keys.has(" ") ? 1 : 0)|(after ? 2 : 0))
            })
        }
        if (!api.xr_screen(aspect,OUT,16)) return
        draw(null,[{x:0,y:0,width,height,matrix:matrix()}])
        if (!worn) times.add(time,performance.now()-begin)
        show(time)
    }

    // The headset: two pictures, and the hands as the device sees them.
    async function enter() {
        byId("enter").disabled = true
        let mine
        try {
            await gl.makeXRCompatible()
            mine = await navigator.xr.requestSession("immersive-vr",{optionalFeatures:["local-floor"]})
            const layer = new XRWebGLLayer(mine,gl)
            mine.updateRenderState({baseLayer:layer,depthNear:.05,depthFar:60})
            await play(mine,layer)
        } catch (error) {
            await mine?.end().catch(() => {})
            say(`The headset did not start. ${error.message}`)
        }
        byId("enter").disabled = false
    }
    async function play(mine, layer) {
        // Without the height of the floor, it is where it would be for somebody who stands.
        let room = await mine.requestReferenceSpace("local-floor").catch(() => null), home = room
        if (!room) { room = await mine.requestReferenceSpace("local"); home = room.getOffsetReferenceSpace(new XRRigidTransform({y:-1.6})) }
        let space = home, press = false
        // The player asked the headset for a new middle. What we moved before does not count any more.
        room.addEventListener("reset",() => { space = home; fresh = true })
        // A headset that shows nothing asks for no pictures, so the pause has to be known from here.
        mine.addEventListener("visibilitychange",() => { rest(); byId("stage").dataset.visible = mine.visibilityState })
        session = mine
        // A browser can keep this one until the headset is done. Then there would be two.
        cancelAnimationFrame(loop)
        worn = true
        rest()
        times.clear()
        byId("stage").dataset.visible = mine.visibilityState
        byId("headset").textContent = "The game is in the headset."
        // A controller says itself which buttons are down, also after the menu of the headset. Bare
        // hands would need a yes to each joint of the fingers, and the game has no use for those.
        function hands(frame) {
            const out = new Float64Array(18)
            for (const source of mine.inputSources) {
                if (source.targetRayMode !== "tracked-pointer" || !source.gamepad || !source.gripSpace) continue
                const row = source.handedness === "left" || source.handedness === "none" && !out[0] ? 0 : 9
                const pose = frame.getPose(source.gripSpace,space)
                // A device that lost the place of a controller can go on with the last one, or a guess.
                if (!pose || pose.emulatedPosition) continue
                const {position:p,orientation:q} = pose.transform
                out.set([1,[0,1].some(i => source.gamepad.buttons[i]?.pressed) ? 1 : 0,p.x,p.y,p.z,q.x,q.y,q.z,q.w],row)
            }
            return out
        }
        function recentre(head) {
            numbers(7).set([head.position.x,head.position.y,head.position.z,head.orientation.x,head.orientation.y,head.orientation.z,head.orientation.w])
            if (!api.xr_centre(data,7,OUT,3)) return
            const [x,z,yaw] = numbers(3,OUT)
            space = space.getOffsetReferenceSpace(new XRRigidTransform({x,y:0,z},{x:0,y:Math.sin(yaw/2),z:0,w:Math.cos(yaw/2)}))
            fresh = true
        }
        const onFrame = (time, frame) => {
            mine.requestAnimationFrame(onFrame)
            try { picture(time,frame) } catch (error) { say(`The headset stopped. ${error.message}`); mine.end().catch(() => {}) }
        }
        function picture(time, frame) {
            const begin = performance.now()
            let viewer = frame.getViewerPose(space)
            const stick = [...mine.inputSources].some(s => s.gamepad?.buttons[3]?.pressed)
            if (stick && !press && viewer) { recentre(viewer.transform); viewer = frame.getViewerPose(space) }
            press = stick
            // Nothing moves while the player cannot see the game or does not have the hands.
            const playing = running && !!viewer && mine.visibilityState === "visible"
            const now = playing ? hands(frame) : new Float64Array(18)
            if (!playing) rest()
            step(time,(elapsed,after) => { numbers(18).set(now); return api.xr_frame(id,elapsed,data,18,after) })
            if (!playing) rest()
            if (viewer) {
                const views = viewer.views.map(view => {
                    const {position:p,orientation:q} = view.transform
                    numbers(23).set([...view.projectionMatrix,p.x,p.y,p.z,q.x,q.y,q.z,q.w])
                    if (!api.xr_eye(data,23,OUT,16)) throw Error("The headset gave no good view.")
                    const {x,y,width,height} = layer.getViewport(view)
                    return {x,y,width,height,matrix:matrix()}
                })
                draw(layer.framebuffer,views)
            }
            if (playing) times.add(time,performance.now()-begin,mine.frameRate)
            show(time)
        }
        mine.requestAnimationFrame(onFrame)
        mine.addEventListener("end",() => {
            session = undefined
            rest()
            look()
            loop = requestAnimationFrame(onScreen)
        })
    }
    async function look() {
        const button = byId("enter"), text = byId("headset")
        button.hidden = true
        if (!isSecureContext) { text.textContent = "A headset needs a page from HTTPS or from localhost. Play on the screen."; return }
        if (!navigator.xr) { text.textContent = "This browser has no WebXR. Play on the screen."; return }
        const there = await navigator.xr.isSessionSupported("immersive-vr").catch(() => false)
        button.hidden = !there
        text.textContent = there ? "A headset is ready. In it, hold the trigger or the grip to take a lamp. Press the thumbstick to put the middle where you stand." : "There is no headset. Play on the screen."
    }

    function show(time, soon = false) {
        // Words change a few times in a second, and not with each picture.
        if (!soon && time-told < 200) return
        told = time
        const f = facts(), t = times.report(), now = t.rates[0], ms = n => (Math.ceil(10*n-1e-6)/10).toFixed(1)+" ms"
        byId("stage").dataset.mode = f.mode
        byId("stage").dataset.state = [f.tick,f.hung,f.done,f.digest].join(" ")
        const score = f.done ? `All 4 lamps hang after ${(f.done/60).toFixed(1)} seconds` : `${f.hung} of 4 lamps hang`
        if (score !== byId("score").textContent) byId("score").textContent = score
        byId("run").textContent = running ? "Pause" : "Play"
        byId("save").disabled = f.mode === "play" || !f.length
        byId("reel").hidden = f.mode !== "show"
        byId("how").hidden = f.mode === "show"
        byId("seek").max = f.length
        byId("seek").value = byId("now").textContent = f.mode === "show" ? f.tick : 0
        const tape = f.mode === "play" ? "Nothing is recorded."
            : f.mode === "record" ? f.full ? "The recording is full after ten minutes. Save it or start again." : `Recording: ${Math.floor(f.length/60)} seconds.`
            : f.differs ? `Tick ${f.differs} came out in another way than in the recording.`
            : f.tick === f.length ? `All ${f.length} ticks came out the same as in the recording.` : `A recording of ${f.length} ticks.`
        if (tape !== shown) byId("tape").textContent = shown = tape
        byId("count").textContent = worn ? `${t.pictures} in the headset` : t.pictures
        byId("pace").textContent = now ? `Half in ${ms(now.gap.half)}, 95% in ${ms(now.gap.most)}` : ""
        byId("late").textContent = t.late
        byId("work").textContent = now ? `Half in ${ms(now.work.half)}, 95% in ${ms(now.work.most)}` : ""
        byId("ticks").textContent = `${f.tick}${f.skipped ? `, and ${f.skipped} that a stop skipped` : ""}`
    }
    const update = () => show(performance.now(),true)

    const place = e => {
        const box = canvas.getBoundingClientRect()
        pointer.x = Math.max(-1,Math.min(1,2*(e.clientX-box.left)/box.width-1))
        pointer.y = Math.max(-1,Math.min(1,1-2*(e.clientY-box.top)/box.height))
    }
    let finger
    canvas.addEventListener("pointermove",e => { if (finger === undefined || finger === e.pointerId) place(e) })
    canvas.addEventListener("pointerdown",e => { if (finger !== undefined || e.button) return; finger = e.pointerId; canvas.setPointerCapture(finger); place(e); pointer.down = true })
    for (const name of ["pointerup","pointercancel","lostpointercapture"]) canvas.addEventListener(name,e => { if (e.pointerId === finger) { finger = undefined; pointer.down = false } })
    canvas.addEventListener("keydown",e => { if (e.key === " " || e.key.startsWith("Arrow")) { keys.add(e.key); e.preventDefault() } })
    canvas.addEventListener("keyup",e => keys.delete(e.key))
    canvas.addEventListener("blur",() => keys.clear())
    document.addEventListener("visibilitychange",() => { if (document.hidden && !session) rest() })

    byId("run").onclick = () => { running = !running; rest(); update() }
    const restart = record => {
        if (worn && !session) { worn = false; times.clear() }
        api.xr_restart(id,record)
        byId("record").checked = record
        running = true
        rest()
        say("")
        update()
    }
    byId("restart").onclick = () => {
        if (facts().mode === "show") { api.xr_seek(id,0); running = true; rest(); update() } else restart(byId("record").checked)
    }
    byId("leave").onclick = () => restart(false)
    byId("record").onchange = e => restart(e.target.checked)
    byId("seek").oninput = e => { running = false; rest(); api.xr_seek(id,Number(e.target.value)); update() }
    const give = (parts, name, type) => {
        const url = URL.createObjectURL(new Blob(parts,{type})), a = document.createElement("a")
        a.href = url
        a.download = name
        a.click()
        setTimeout(() => URL.revokeObjectURL(url),10000)
    }
    byId("save").onclick = () => {
        const size = api.xr_tape(id,data,0), at = size > 0 && api.blood_alloc(size,16)>>>0
        if (!at) { say("There is not enough memory to save this."); return }
        api.xr_tape(id,at,size)
        give([new Uint8Array(api.memory.buffer,at,size).slice()],"moorings.fwxr","application/octet-stream")
        api.blood_free(at,size)
    }
    byId("open").onchange = async e => {
        const [file] = e.target.files
        e.target.value = ""
        if (!file) return
        try {
            if (file.size > 2000000) throw Error("This is no recording of this game.")
            const bytes = new Uint8Array(await file.arrayBuffer()), at = api.blood_alloc(bytes.length+1,16)>>>0
            if (!at) throw Error("There is not enough memory to open this.")
            new Uint8Array(api.memory.buffer,at,bytes.length).set(bytes)
            const good = api.xr_show(id,at,bytes.length,LOG,512)
            api.blood_free(at,bytes.length+1)
            const log = new Uint8Array(api.memory.buffer,LOG,512)
            if (!good) throw Error(new TextDecoder().decode(log.slice(0,log.indexOf(0))))
            byId("record").checked = false
            running = true
            rest()
            say("")
            update()
        } catch (error) { say(`${file.name}: ${error.message}`) }
    }
    byId("times").onclick = () => give([JSON.stringify({device:navigator.userAgent,...times.report()},null,2)+"\n"],"moorings-times.json","application/json")
    byId("enter").onclick = enter
    navigator.xr?.addEventListener("devicechange",() => { if (!session) look() })
    globalThis.moorings = {facts,watch,times:times.report}
    await look()
    loop = requestAnimationFrame(onScreen)
}
start().catch(error => { byId("notice").textContent = error.message; byId("stage").dataset.mode = "failed" })
