// A player goes through these steps on a device, and the page writes down what happened. The game
// is Crossing with the same module, clock, sound, buttons and keys as in crossing.html, and the
// slots are those of saves/web. So a step that fails here is one that fails in a game.
const el = id => document.getElementById(id)
const wait = ms => new Promise(done => setTimeout(done,ms))
const late = (work, ms) => Promise.race([work,wait(ms).then(() => { throw Error("There was no answer in "+ms/1000+" seconds.") })])

// Where the page came from. A page that a service worker kept can start without a network.
async function origin() {
    const installed = navigator.standalone === true || matchMedia("(display-mode: standalone)").matches
    // Android opens a local file with an address that starts with content:.
    if (!location.protocol.startsWith("http")) return {delivery:"file",installed}
    const network = await late(fetch("./?probe="+Date.now(),{cache:"no-store"}),3000).then(r => r.ok,() => false)
    return {delivery:network ? "hosted" : navigator.serviceWorker?.controller ? "kept" : "hosted",network,installed}
}
async function facts() {
    const gl = document.createElement("canvas").getContext("webgl2")
    const has = {
        subtle:!!globalThis.crypto?.subtle, serviceWorker:!!navigator.serviceWorker, persist:!!navigator.storage?.persist,
        fullscreen:!!document.fullscreenEnabled, orientationLock:!!screen.orientation?.lock, gamepad:!!navigator.getGamepads,
        vibrate:!!navigator.vibrate, wakeLock:!!navigator.wakeLock, webgl2:!!gl, webgpu:!!navigator.gpu, webxr:!!navigator.xr
    }
    gl?.getExtension("WEBGL_lose_context")?.loseContext()
    // Chromium no longer puts the true version and the device in its user agent.
    const more = await navigator.userAgentData?.getHighEntropyValues?.(["fullVersionList","platformVersion","model"]).catch(() => null)
    return {agent:navigator.userAgent, full:more ?? null, script:!!navigator.webdriver, secure:isSecureContext,
        screen:[innerWidth,innerHeight,devicePixelRatio], touch:navigator.maxTouchPoints, has}
}

async function check() {
    const build = "@@BUILD@@", begin = performance.now()
    const engine = await createEngine(unpack64(el("engine").textContent)), started = performance.now()-begin
    const {instance:{exports:slot}} = await WebAssembly.instantiate(unpack64(el("saves").textContent))
    slot.__wasm_call_ctors()
    const doc = engine.open(unpack64(el("recording").textContent)), native = JSON.parse(el("native").textContent), W = native.width
    const place = await origin(), about = await facts()
    const KEY = "framewake.check."+build+"."+place.delivery
    let state = {steps:{},device:""}, keeps = true
    try { state = {...state,...JSON.parse(localStorage.getItem(KEY))} } catch { keeps = false }

    const names = {pass:"Works",fail:"Fails",part:"In part",none:"Not possible here"}
    // The step that waits for the player, and what it listens to: the events of the page, and what the game does.
    let active, hooks = {}, cues = []
    const player = createPlayback(engine,el("view"),why => { player.draw(); hooks[why]?.(); if (why === "end") hooks.frame?.() },
        error => news(error.message),(run,tick,status) => { cues.push(status) })
    const at = () => player.run.at(player.tick)
    function live() {
        player.load(engine.live(doc),0,"live")
        player.resume()
    }
    const news = text => { el("news").textContent = text }
    function keep() {
        try { localStorage.setItem(KEY,JSON.stringify(state)) } catch { keeps = false }
        render()
    }
    function done(result, note = "", more = {}) {
        const id = active
        state.steps[id] = {result,...(note && {note}),...more}
        leave()
        keep()
        const after = next()
        answers(after ? [["Next: "+after.name,() => open(after)]] : [])
        news(names[result]+". "+note+(after ? "" : " All steps have a result. Save the report."))
    }
    function leave() {
        hooks = {}
        player.pause()
        for (const b of el("answers").children) b.disabled = true
    }
    function answers(list) {
        el("answers").replaceChildren(...list.map(([text,act],i) => {
            const b = document.createElement("button")
            b.textContent = text
            b.onclick = act
            if (!i && act !== no[0][1]) b.className = "main"
            return b
        }))
    }
    const no = [["It does not work",() => done("fail","The player said so.")],["Not possible here",() => done("none")]]

    // Hold one button, press the other, let go. `source` is a finger or a key.
    function controls(source) {
        const downs = new Map()
        let from, hold = false, both = false
        hooks.down = (id, mask, kind) => { if (kind !== source) return; downs.set(id,mask); if (mask === 2) from = at()[0]; if (mask === 4) both ||= hold && [...downs.values()].includes(2) }
        hooks.up = id => downs.delete(id)
        hooks.end = () => { from = undefined; live() }
        hooks.frame = () => {
            const held = [...downs.values()].includes(2), [x] = at()
            if (held && from !== undefined && x-from > 20) { if (!hold) news("It runs. Hold on and jump."); hold = true }
            if (both && !downs.size && at()[2] === 0 && at()[4]) done("pass",source === "touch" ? "Two fingers at the same time." : "Two keys at the same time.")
        }
        live()
    }
    const wasm = {
        id:"start", name:"The game starts", how:"This step needs nothing from you.",
        go() { done("pass",`WebAssembly started in ${started.toFixed(0)} ms.`,{ms:Math.round(started)}) }
    }
    const same = {
        id:"same", name:"Each tick comes out as on Linux", how:"The page plays a recording, and then the same buttons live. It compares each tick with native Blood.",
        go() {
            const rows = native.rows, count = rows.length/W
            for (const run of [engine.run(doc),engine.live({...doc,inputs:[]})]) {
                if (!run.end) for (const mask of doc.inputs) run.append(mask)
                for (let i = 0; i < count; i++) {
                    if (i > run.end || run.at(i).some((v,k) => v !== rows[i*W+k])) { done("fail",`Tick ${i} is another one.`,{boundaries:i,differs:i}); return }
                }
                if (run.end !== count-1) { done("fail","The run is longer.",{boundaries:count,differs:count}); return }
            }
            done("pass",`Ticks 0 to ${count-1} are the same.`,{boundaries:count})
        }
    }
    const touch = {id:"touch", name:"Touch", how:"Hold → with one finger. When it runs, press Jump with another finger. Then let go of both.", go() { controls("touch"); answers(no) }}
    const keyboard = {id:"keys", name:"Keyboard", how:"Hold the right arrow key. When it runs, press Space. Then let go of both.", go() { controls("key"); answers(no); document.activeElement?.blur() }}
    const sound = {
        id:"sound", name:"Sound", how:"Turn the volume up. Then press the button.",
        go() {
            let before = "unknown"
            try { const probe = new AudioContext(); before = probe.state; probe.close() } catch { before = "missing" }
            answers([["Turn the sound on",async () => {
                el("answers").firstChild.disabled = true
                try {
                    if (!await late(player.preview(0),3000)) throw Error("The sound stayed off.")
                    for (const i of [1,2,3]) { await wait(500); await player.preview(i) }
                    if (active !== "sound") return
                    news("Did you hear four sounds?")
                    answers([["Yes",() => done("pass","Heard.",{before})],["No",() => done("fail","It started, but nobody heard it.",{before})],["I cannot listen",() => done("part","It started. Nobody listened.",{before})]])
                } catch (error) { if (active === "sound") done("fail",error.message,{before}) }
            }],no[1]])
        }
    }
    const turn = {
        id:"turn", name:"Turn the screen", how:"Turn the device to its side. On a computer, make the window higher than it is wide, or the other way.",
        go() {
            const wide = innerWidth > innerHeight, run = (live(),player.run)
            let timer
            hooks.end = live
            hooks.resize = () => {
                clearTimeout(timer)
                if (innerWidth > innerHeight === wide) return
                timer = setTimeout(() => {
                    if (active !== "turn" || !hooks.resize) return
                    const box = el("view").getBoundingClientRect(), over = document.documentElement.scrollWidth-innerWidth
                    if (over > 0 || box.width > innerWidth || box.height > innerHeight) done("fail",`The game does not fit in ${innerWidth} × ${innerHeight}.`)
                    else if (player.run !== run && !player.tick) done("fail","The run started again.")
                    else done("pass",`From ${wide ? "wide to high" : "high to wide"}, and the run went on.`)
                },400)
            }
            answers(no)
        }
    }
    const focus = {
        id:"focus", name:"Another window in front", how:"Hold → or the right arrow key. While it runs, go to another window, or pull down the notifications. The page has to stay on the screen. Come back after two seconds.",
        go() {
            let tick, when, real
            hooks.end = () => { if (tick === undefined) live() }
            hooks.blur = e => { if (!document.hidden && tick === undefined) { tick = player.tick; when = performance.now(); real = e.isTrusted } }
            hooks.hidden = () => { if (tick !== undefined) { tick = undefined; live(); news("The page was hidden. That is the next step.") } }
            hooks.focus = async () => {
                if (tick === undefined) return
                if (performance.now()-when < 1000) { tick = undefined; if (!player.playing) player.resume(); news("That was too short."); return }
                if (player.playing || player.tick !== tick) { done("fail","The game went on."); return }
                // Nothing is held any more, so it stands still or falls down.
                player.resume()
                await wait(700)
                if (active !== "focus" || !hooks.focus) return
                const x = player.run.at(tick)[0], now = at()
                if (now[2] === 0 && now[0]-x < 12) done("pass","It stopped, and nothing stayed pressed.",real ? {} : {simulated:true})
                else done("fail","A button stayed pressed.")
            }
            live()
            answers(no)
        }
    }
    const suspend = {
        id:"suspend", name:"Lock the device or go to another app", how:"Do the sound step first. Then lock the device, or go to another app or tab, for ten seconds. Come back.",
        go() {
            let tick, when
            hooks.end = () => { if (tick === undefined) live() }
            hooks.hidden = () => { tick = player.tick; when = performance.now() }
            hooks.visible = async e => {
                if (tick === undefined) return
                const away = Math.round((performance.now()-when)/1000), real = e.isTrusted
                if (away < 3) { tick = undefined; player.resume(); news("That was too short."); return }
                if (player.playing || player.tick !== tick) { done("fail","The game went on."); return }
                const more = {seconds:away,...(!real && {simulated:true})}
                if (!["pass","part"].includes(state.steps.sound?.result)) { done("part","The game stood still. The sound was not on.",more); return }
                // The recording has a jump at once, and that says if the device plays.
                cues = []
                hooks = {end() {}}
                player.load(engine.run(doc),Math.max(0,doc.inputs.findIndex(m => m & 4)-5))
                player.resume()
                await wait(1200)
                if (active !== "suspend") return
                if (!cues.length || cues.includes("Muted")) { done("part","The game stood still. Do the sound step again before this one.",more); return }
                const back = cues.some(c => c.startsWith("Scheduled"))
                done(back ? "pass" : "part",back ? "The game stood still, and the sound is back." : "The game stood still, but the sound stayed off.",{...more,sound:back})
            }
            live()
            answers(no)
        }
    }
    const slots_ = {
        id:"saves", name:"Progress stays", how:"The page saves progress. Then close the browser and open this page again, or press the button.",
        go() {
            const game = slot.slot_reset(), progress = slots(slot,game)
            try { for (const i of [0,1]) localStorage.removeItem("framewake.progress.check."+i) } catch {}
            slot.slot_play(game)
            const good = progress.create("check")
            slot.slot_drop_session(game)
            if (!good) { done("fail","The browser did not take it."); return }
            state.saving = true
            try { sessionStorage.setItem("framewake.check","here") } catch {}
            keep()
            answers([["Load the page again",() => { location.hash = "saves"; location.reload() }],...no])
        }
    }
    function loaded() {
        const game = slot.slot_reset()
        active = "saves"
        const good = slots(slot,game).load("check") === "loaded" && slot.slot_status(game) === 1
        slot.slot_drop_session(game)
        let tab = false
        try { tab = sessionStorage.getItem("framewake.check") === "here" } catch {}
        state.saving = false
        history.replaceState(null,"",location.pathname+location.search)
        done(good ? "pass" : "fail",good ? tab ? "It was there after loading the page again." : "It was there after closing the page." : "It was gone.",{after:tab ? "reload" : "close"})
    }
    const recording = {
        id:"file", name:"Save and open a recording", how:"Save the recording to a file. Then open that file.",
        go() {
            const text = new TextDecoder().decode(engine.save(doc))
            answers([["Save the recording",() => { download(text,"application/json","framewake-check-run.json"); news("Now open it.") }],["Open the file",() => el("file").click()],...no])
            hooks.file = async file => {
                try {
                    const bytes = new Uint8Array(await file.arrayBuffer())
                    if (new TextDecoder().decode(bytes) !== text) throw Error("This is another file, or it changed.")
                    const run = engine.run(engine.open(bytes)), rows = native.rows
                    for (let i = 0; i <= run.end; i++) if (run.at(i).some((v,k) => v !== rows[i*W+k])) throw Error(`Tick ${i} is another one.`)
                    done("pass",`${bytes.length} bytes, out and in again.`)
                } catch (error) { news(error.message) }
            }
        }
    }
    const steps = [wasm,same,sound,touch,keyboard,turn,focus,suspend,recording,slots_]

    function report() {
        return {version:1,build,...place,device:state.device,...about,storage:keeps,steps:state.steps}
    }
    function render() {
        el("steps").replaceChildren(...steps.map(s => {
            const li = document.createElement("li"), b = document.createElement("button"), r = state.steps[s.id]
            const name = document.createElement("span"), word = document.createElement("b"), note = document.createElement("small")
            name.textContent = s.name
            word.textContent = r ? names[r.result] : "Not tried"
            note.textContent = r?.note ?? ""
            b.dataset.step = s.id
            b.dataset.result = r?.result ?? ""
            if (s.id === active) b.setAttribute("aria-current","step")
            b.append(name,word,note)
            b.onclick = () => { open(s); el("game").scrollIntoView() }
            li.append(b)
            return li
        }))
        el("report").textContent = JSON.stringify(report(),null,2)
        const where = {file:"from a file",hosted:"from a server",kept:"kept on this device, without a network"}[place.delivery]
        el("where").textContent = `${where}${place.installed ? ", as an app" : ""} · build ${build}`
    }
    function open(step) {
        if (active) leave()
        active = step.id
        el("title").textContent = step.name
        el("how").textContent = step.how
        news("")
        answers([])
        render()
        step.go()
    }
    function next() { return steps.find(s => !state.steps[s.id]) }

    // The player code listens too. These only watch.
    for (const b of el("pad").children) if (b.dataset.mask) {
        b.addEventListener("pointerdown",e => hooks.down?.(e.pointerId,Number(b.dataset.mask),e.pointerType))
        for (const type of ["pointerup","pointercancel"]) b.addEventListener(type,e => hooks.up?.(e.pointerId))
    }
    const codes = {ArrowRight:2,KeyD:2,Space:4,ArrowUp:4,KeyW:4}
    bindGameKeys(player,el("pad"),() => false)
    window.addEventListener("keydown",e => { if (codes[e.code] && !e.repeat) hooks.down?.(e.code,codes[e.code],"key") })
    window.addEventListener("keyup",e => hooks.up?.(e.code))
    window.addEventListener("resize",() => hooks.resize?.())
    window.addEventListener("blur",e => hooks.blur?.(e))
    window.addEventListener("focus",() => hooks.focus?.())
    document.addEventListener("visibilitychange",e => { if (document.hidden) hooks.hidden?.(e); else hooks.visible?.(e) })
    el("file").onchange = e => { const [file] = e.target.files; e.target.value = ""; if (file) hooks.file?.(file) }
    el("device").value = state.device
    el("device").oninput = e => { state.device = e.target.value; keep() }
    el("save").onclick = () => download(JSON.stringify(report(),null,2)+"\n","application/json",`framewake-check-${place.delivery}.json`)
    el("copy").onclick = () => navigator.clipboard.writeText(JSON.stringify(report(),null,2)).then(() => news("Copied."),() => news("This browser does not copy. Save the report."))
    el("again").onclick = () => { state = {steps:{},device:state.device}; keep(); open(wasm); open(same); open(next()) }

    player.load(engine.run(doc))
    if (state.saving || location.hash === "#saves") { loaded(); render() }
    if (!state.steps.start) open(wasm)
    if (!state.steps.same) open(same)
    const first = next()
    if (first && !state.saving && active !== "saves") open(first)
    else { el("title").textContent = first ? "Choose the next step" : "All steps have a result"; el("how").textContent = first ? "" : "Save the report." }
    render()
    document.documentElement.dataset.ready = ""
}
check().catch(error => { el("title").textContent = "The game did not start"; el("news").textContent = error.message; document.documentElement.dataset.ready = "failed" })
