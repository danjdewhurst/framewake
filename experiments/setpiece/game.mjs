const el = id => document.getElementById(id)
const canvas = el("view")
async function start() {
    const {game,text} = JSON.parse(el("data").textContent)
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:true,preserveDrawingBuffer:true})
    if (!gl) throw Error("This game needs WebGL 2. Turn on hardware acceleration in this browser.")
    const size = () => [Math.max(64,Math.round(canvas.clientWidth*devicePixelRatio)),Math.max(64,Math.round(canvas.clientHeight*devicePixelRatio))]
    ;[canvas.width,canvas.height] = size()
    const view = (await load(gl)).open(game,text,canvas.width,canvas.height), pads = controls(document)
    let score, clock = ticker(), lost = false, drag
    function begin() {
        view.stop()
        const wrong = view.play()
        if (wrong.length) throw Error(wrong.map(w => w.text).join(" "))
        score = view.score()
        // A new try owes nothing to the last one.
        clock = ticker()
        pads.clear()
        canvas.focus({preventScroll:true})
    }
    function turn(at) {
        requestAnimationFrame(turn)
        if (lost) return
        const n = clock(at)
        for (let i = 0; i < n && !score.won; i++) { view.tick(...pads.read()); score = view.score() }
        const [w,h] = size()
        if (w !== canvas.width || h !== canvas.height) { canvas.width = w; canvas.height = h; view.resize(w,h) }
        view.draw()
        el("score").textContent = report(game,score)
        document.body.dataset.tick = score.tick
        document.body.dataset.won = score.won
    }
    view.install(canvas.width,canvas.height)
    el("help").textContent = GAMES[game].help
    begin()
    el("again").onclick = begin
    addEventListener("keydown",event => { if (event.target.tagName !== "BUTTON") pads.key(event,true) })
    addEventListener("keyup",event => pads.key(event,false))
    addEventListener("blur",() => { pads.clear(); drag = null })
    // The game waits while nobody can see it.
    document.addEventListener("visibilitychange",() => { clock = ticker() })
    canvas.onpointerdown = event => { drag = [event.clientX,event.clientY]; canvas.setPointerCapture(event.pointerId) }
    canvas.onpointermove = event => { if (drag) { view.camera((event.clientX-drag[0])*.007,(event.clientY-drag[1])*.006); drag = [event.clientX,event.clientY] } }
    canvas.onpointerup = canvas.onpointercancel = canvas.onlostpointercapture = () => drag = null
    canvas.addEventListener("webglcontextlost",event => { event.preventDefault(); lost = true; view.lost() })
    function recover() {
        try { view.install(canvas.width,canvas.height); clock = ticker(); lost = false }
        catch (error) { el("score").textContent = error.message+" Load the page again." }
    }
    canvas.addEventListener("webglcontextrestored",recover)
    requestAnimationFrame(turn)
    document.body.dataset.ready = "true"
}
start().catch(error => el("score").textContent = error.message)
