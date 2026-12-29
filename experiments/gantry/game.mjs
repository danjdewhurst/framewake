import {timeline} from "./timeline.mjs"
import {comparisonPanel} from "./comparison.mjs"
import {createRenderer} from "../gantryart/viewer.mjs"
import {createCourse, createScene, Op, MAX_BYTES, statuses} from "./engine.mjs"

// The packer supplies the local Wasm binaries and shaders once.
const $ = id => document.getElementById(id)
const set = (id, text) => {
    const node = $(id)
    if (node.textContent !== String(text)) node.textContent = text
}
const limit = (v, low, high) => Math.max(low, Math.min(high, v))

export async function startGantry(data) {
    const sky = $("sky"), app = $("app"), manual = $("manual")
    const course = await createCourse(data.simulation)
    const scene = await createScene(data.art)
    const v = course.info
    let clock = timeline(course), spare = timeline(course)
    const rendererFor = () => createRenderer(sky, data.vertex, data.fragment)
    let renderer = rendererFor()
    let live = false, wasLive = false, sample = true, wasSample = true
    let pending = null, inspector = false, lost = false, closed = false
    let activeHold = null, activeJump = null, activeDeck = null
    let paired = false
    const differences = comparisonPanel($, at => {
        inspector = true
        seek(at)
    })
    let pressedButton = null, pressedPointer = null, spaceButton = null
    const progress = $("progress")
    let noticeHandle, nextFrame, dirty = true, priorEnd = -1
    const pose = new Float32Array([.28,.4,7.5,1])
    const held = new Set(), directions = {KeyW:1,KeyS:2,KeyA:4,KeyD:8,ShiftLeft:32,ShiftRight:32}
    let orbit, stick, thumb = 0, sprint = false
    const touch = navigator.maxTouchPoints > 0
    const atTail = () => v[0] === v[24]
    const canDrive = () => live && atTail() && !v[2] && v[0] < 36000
    // An edit trial retains the baseline miss. An independent recording
    // has its own route, so its controls must seek its own markers.
    const eventAt = i => v[27] && !paired ? v[i+22] : v[i]
    const percentage = t => (v[24] ? t * 100 / v[24] : 0) + "%"
    const face = $("play").querySelector("use")

    function inform(message, problem=false) {
        clearTimeout(noticeHandle)
        set("notice", message)
        $("notice").classList.toggle("problem",problem)
        $("notice").hidden = !message
        if (message) noticeHandle = setTimeout(() => { $("notice").hidden = true }, 3900)
    }
    function numbers(id, offset, speed=false) {
        const cells = $(id).cells
        for (let i=0; i<3; i++) {
            const n = v[offset+i]
            const text = !v[0] && !speed ? "–" : speed ? (n / 36000).toFixed(2) : String(n)
            if (cells[i+1].textContent !== text) cells[i+1].textContent = text
        }
    }
    const deck = id => id ? "Deck " + id : "Air"
    const label = (result, end) => (result ? statuses[result] : "Ends") + " · " + end
    function jumpTargets() {
        // A paused recorder can seek into its own history. Only its
        // appendable tail still owns the next live input.
        if (!inspector || canDrive() || pending || lost || manual.open || clock.running ||
            paired || v[61] || activeJump || !(v[31]&16)) return 0
        return course.jumpTargets()
    }
    function trace() {
        const step = v[0] > 0
        set("incoming", step ? "Input " + (v[0]-1) + "  →  Boundary " + v[0] : "Boundary 0")
        const [title, body] = !step ? ["Starting position", "There is no incoming step yet."] :
            v[33] === 3 ? ["Jump rejected", "No support and no grace left. The press enters the buffer."] :
            v[33] === 1 ? ["Jump accepted", v[34] ? "Launched from deck " + v[34] + "." : "Grace still covered this press."] :
            v[33] === 2 ? ["Buffered jump", "A pending press launched on contact."] :
            v[48] ? ["Walked off", "Support ended. The grace counter starts here."] :
            v[38] ? ["Jump buffered", "Waiting for support. No new press."] :
            v[37] ? ["Buffer expired", "No support arrived in time."] :
            v[15] ? ["Supported", "Standing on deck " + v[15] + "."] :
            ["Airborne", v[36] ? "A jump is still possible." : "No support or grace remains."]
        set("verdict",title)
        set("reason",body)
        $("diagnosis").classList.toggle("miss",v[33]===3)
        const support = !pending && !lost && !clock.running && !v[27] && course.movingSupport()
        $("hold").hidden = !support
        if (support) set("holdText","Hold deck "+support)
        $("moveDeck").hidden = !!pending || lost || clock.running || !!v[27] || !course.fixedDecks()
        $("deckChange").hidden = !activeDeck
        if (activeDeck) {
            const {deck,at,x,y,z} = activeDeck
            set("shiftedName","Deck "+deck+" moved at "+at)
            set("offsets","X "+x+"  Y "+y+"  Z "+z+" cm")
        }
        $("heldDeck").hidden = !activeHold
        if (activeHold) {
            set("heldName",deck(activeHold.deck))
            set("heldAt","Hold at "+activeHold.at)
        }
        const targets = jumpTargets()
        $("timing").hidden = !targets
        $("earlier").disabled = !(targets&1)
        $("later").disabled = !(targets&2)
        $("movedJump").hidden = !activeJump
        if (activeJump) set("movedPress","Press "+activeJump.source+" → "+activeJump.target)
        set("rule",v[26])
        const locked = paired || !!pending || !!v[61] || !!activeJump
        $("less").disabled = locked || v[26]===0
        $("more").disabled = locked || v[26]===8
        set("baseLine","Original · grace "+v[50])
        set("baseResult",label(v[59],v[49]))
        $("trialLine").hidden = $("ghost").hidden = !v[27]
        set("trialLabel","Trial · grace "+v[26])
        set("trialResult",label(v[60],v[24]))
        set("ghost",v[28] > v[24] ? unpaired() : v[61] ? "Keep or discard this branch before editing grace." :
            v[10] ? "Cyan ghost · original" : "Original ends at " + v[49] + ". No ghost here.")
        if (paired) {
            differences.highlight(v[0])
            set("pairGhost",v[10] ? "A · Cyan ghost" : "A ended at "+v[49]+" · No ghost here")
        }
        const path = (a,b) => step ? a + " → " + b : b
        set("support",path(deck(v[34]),deck(v[15])))
        set("grace",path(v[35],v[36]))
        set("buffer",path(v[37],v[38]))
        set("jumpKey", step ? v[31]&16 ? "Pressed" : "No" : "–")
        set("keys",step ? ["W","S","A","D","Jump","Run"].filter((_,i)=>v[31]&(1<<i)).join(" ") || "None" : "–")
        numbers("requested",39)
        numbers("resolved",42)
        numbers("speed",45,true)
        numbers("normal",16)
        const hits = []
        for (let i=0;i<6;i++) if (v[53+i]) hits.push((i%2?"−":"+")+"XYZ"[i>>1]+" · "+v[53+i])
        set("hits",!step ? "No step yet" : hits.length ? "Contacts  " + hits.join("   ") : "No contacts")
    }
    function unpaired() {
        return "First change at " + v[28] + ". This trial ends at " + v[24] + "."
    }
    function mark(id, dot, tick) {
        const button = $(id)
        const show = tick >= 0 && tick <= v[24]
        button.hidden = $(dot).hidden = !show
        if (show) {
            button.lastElementChild.textContent = tick
            $(dot).style.left = percentage(tick)
        }
    }
    function prompt() {
        const first = sample && !v[27] && !v[0]
        const show = !inspector && !clock.running && (first || v[2] !== 0 || canDrive() || v[0] === 36000)
        $("callout").hidden = !show
        if (!show) return
        const miss = v[2] === 1 && v[29] >= 0
        const title = first ? "The missed jump" : v[2] === 3 ? "Delivery complete" :
            v[2] === 2 ? "Vent hit" : v[2] ? "Off the edge" :
            canDrive() ? "Ready to run" : "Recording full"
        set("eyebrow",first ? "Replay   /   Freight lift" : "Boundary "+v[0])
        set("headline",title)
        set("subhead",first ? "Watch the courier fall, then change one rule and retry the same jump." :
            miss ? "The jump at "+v[29]+" had no support or grace. Inspect the press to test a fix." :
            v[2] === 3 ? "All five cells delivered. The gate is online." :
            v[2] ? "Rewind to pick up the route before the mistake." :
            canDrive() ? (touch ? "Use the stick to steer. Run toggles sprint." : "WASD to move. Shift to run. Space to jump.") :
            "Save this run before starting another.")
        set("action",miss ? "Inspect jump" : first ? "Watch replay" : canDrive() ? "Resume" : "Replay")
    }
    function update() {
        // A seek or replacement can leave the same button under the pointer.
        pressedButton = pressedPointer = spaceButton = null
        app.classList.toggle("trial",!!v[27])
        set("mode",paired ? "Comparing" : v[62] ? v[27] ? "Scene trial" : "Scene" :
            v[27] ? v[61] ? "Branch" : "Trial" : live ? "Live" : "Original")
        set("inspectTitle",paired ? "Compare runs" : v[62] ? "Scene inspector" : "Step inspector")
        $("bodies").hidden = !v[62]
        if (v[62]) set("bodies",v[63]+" "+(v[63]===1?"body":"bodies"))
        let count = 0
        for (let i=0;i<5;i++) {
            const lit = !!(v[1] & (1<<i))
            $("power").children[i].classList.toggle("live",lit)
            count += Number(lit)
        }
        set("total",count+" / 5")
        set("tick",v[0])
        set("end","/ "+v[24])
        const playName = clock.running ? "Pause" : canDrive() ? "Resume live run" : atTail() ? "Replay" : "Play recording"
        $("play").setAttribute("aria-label",playName)
        face.setAttribute("href",clock.running ? "#i-pause":"#i-play")
        $("seek").max = v[24]
        $("seek").value = v[0]
        $("elapsed").style.width = percentage(v[0])
        if (priorEnd!==v[24] || !clock.running) {
            mark("last","foot",eventAt(30))
            mark("jump","press",eventAt(29))
            mark("first","split",v[28])
            priorEnd = v[24]
        }
        $("seek").disabled = !!pending || !v[24]
        $("prev").disabled = !!pending || !v[0]
        $("next").disabled = !!pending || atTail()
        $("play").disabled = !!pending || lost || (!v[24] && !canDrive())
        $("fresh").disabled = $("load").disabled = $("compare").disabled = !!pending || lost || !!v[27]
        $("demo").hidden = !!v[27] || sample
        $("branch").hidden = !!v[27]
        $("branch").disabled = !!pending || lost || !!v[2] || v[0] >= 36000
        $("discard").hidden = !v[27]
        $("keep").hidden = paired || !v[27]
        $("touch").hidden = !touch || !clock.recording
        $("inspect").hidden = !inspector
        $("scan").setAttribute("aria-expanded",inspector)
        $("action").disabled = !!pending || lost
        if (inspector) trace()
        prompt()
        dirty = true
    }

    function clearInput() {
        held.clear()
        stick = undefined
        thumb = 0
        sprint = false
        $("sprint").setAttribute("aria-pressed",false)
        $("pad").firstElementChild.style.transform = ""
    }
    function stamp(event) {
        const now = performance.now()
        // Event creation and requestAnimationFrame share the performance
        // time origin. A busy renderer can defer dispatch by several ticks.
        return event?.timeStamp > 0 ? Math.min(event.timeStamp,now) : now
    }
    function pause(event) {
        clock.pause(stamp(event))
        clearInput()
        update()
    }
    function seek(i) {
        if (pending || i < 0 || i > v[24]) return
        pause()
        if (course.command(Op.seek,i)) clock.stop()
        else inform("Cannot seek to this boundary.",true)
        update()
    }
    function moveTo(i) {
        if (pending || i < 0 || i > v[24]) return
        inspector = true
        seek(i)
        $("inspect").scrollTop = 0
    }
    function toggle(event) {
        if (pending || lost) return
        if (clock.running) return pause(event)
        if (!canDrive() && atTail()) {
            if (!v[24]) return
            seek(0)
        }
        clock.start(stamp(event),canDrive())
        update()
    }
    function edit(op, value=0, event) {
        if (pending || lost) return
        if (paired && op!==Op.discard) return editingLocked()
        if (activeJump && (op===Op.edit || op===Op.branch)) return editingLocked()
        if (op===Op.edit) {
            if (v[61]) return inform("Keep or discard this branch before editing grace.",true)
            begin("retry",event)
            prepare(() => course.retry(value))
            return
        }
        pause(event)
        const trial = v[27]
        if (!course.command(op,value)) {
            inform(trial ? "Keep or discard the trial before that change." : "This change is unavailable here.",true)
            return
        }
        applied(op,trial,event)
    }
    function showComparison(report) {
        paired = !!report
        app.classList.toggle("paired",paired)
        $("fresh").hidden = $("load").hidden = $("compare").hidden = paired
        $("saveSource").hidden = $("pair").hidden = !paired
        $("save").setAttribute("aria-label",paired ? "Save B" : "Save recording")
        set("saveLabel",paired ? "Save B" : "Save")
        set("discard",paired ? "Back to A" : "Discard")
        set("firstLabel",paired ? "Courier" : "First change")
        if (!paired) return
        set("graceA",v[50])
        set("graceB",v[26])
        set("resultA",label(v[59],v[49]))
        set("resultB",label(v[60],v[24]))
        differences.show(report,v[49],v[24])
    }
    function swapClocks() {
        const previous = clock
        clock = spare
        spare = previous
    }
    function applied(op,trial,event) {
        inform("")
        if (op===Op.discard) {
            clock.stop()
            swapClocks()
            // Touch input can keep dragging a range even after disabling it.
            // Detach that gesture before the restored recording takes over.
            const slider = $("seek"), focused = document.activeElement === slider
            slider.replaceWith(slider.cloneNode())
            if (focused) $("seek").focus({preventScroll:true})
            if (paired) showComparison(null)
            live = wasLive
            sample = wasSample
        } else if (op===Op.keep) {
            spare.stop()
            // A kept scene becomes playback. A live GTRY branch can
            // still resume with its own queued input.
            if (v[62]) live = false
            if (!live) clock.stop()
        } else {
            // Only the first successful edit takes ownership of a fresh
            // clock. Seeks and subsequent edits may reset that clock.
            if (!trial && (op===Op.edit || op===Op.branch)) {
                wasLive = live
                wasSample = sample
                swapClocks()
            }
            clock.stop()
            live = op===Op.restart || op===Op.branch
            sample = op===Op.demo
        }
        if (!v[27]) activeHold = activeJump = activeDeck = null
        if (op===Op.edit) {
            inspector = true
            const report = course.comparison()
            if (report) showComparison(report)
            activeHold = course.trialHold()
            activeJump = course.trialJump()
            activeDeck = course.trialDeck()
        }
        if (op===Op.branch || op===Op.restart || op===Op.demo) {
            inspector = false
            resetCamera()
            if (live) clock.start(stamp(event),true)
        }
        update()
    }
    function changeRule(delta,event) {
        const value = v[26]+delta
        if (value>=0 && value<=8) edit(Op.edit,value,event)
    }
    function editingLocked() {
        inform(paired ? "Go back to A before editing." : "Keep or discard this trial before editing again.")
    }
    function moveJump(direction) {
        if (activeJump) return editingLocked()
        if (!(jumpTargets() & direction)) return
        const at = v[0]
        begin("jump")
        prepare(() => course.moveJump(at,direction))
    }
    function holdDeck() {
        if (pending || lost || manual.open) return
        if (paired) return editingLocked()
        if (clock.running) return inform("Pause to hold a moving deck.")
        if (v[27]) return inform("Keep or discard the trial before holding a deck.")
        const at = v[0], support = course.movingSupport()
        if (!support) return inform("No moving deck can be held at this boundary.")
        begin("hold")
        prepare(() => course.hold(at,support))
    }
    const editor = $("deckEditor"), selector = $("deckId")
    const axes = [$("deckX"),$("deckY"),$("deckZ")]
    let deckAt
    function moveDeck() {
        if (paired) return editingLocked()
        if (pending || lost || manual.open || editor.open) return
        if (clock.running) return inform("Pause to move a deck.")
        if (v[27]) return editingLocked()
        const mask = course.fixedDecks()
        if (!mask) return inform("No fixed deck can be moved at this boundary.")
        deckAt = v[0]
        set("deckAt","Before input "+deckAt)
        selector.replaceChildren()
        for (let n=1;n<=23;n++) if (mask & (1<<n)) selector.add(new Option(deck(n),n))
        const suggested = [-150,-50,0]
        axes.forEach((field,i) => { field.value = suggested[i] })
        $("deckError").hidden = true
        editor.showModal()
    }
    // Numeric phone keyboards do not always provide a minus key.
    $("deckForm").oninput = () => { $("deckError").hidden = true }
    for (const field of axes) field.nextElementSibling.onclick = () => {
        const value = field.value.trim()
        field.value = value.startsWith("-") ? value.slice(1) : "-" + value.replace(/^\+/,"")
        $("deckError").hidden = true
        field.focus()
        field.setSelectionRange(field.value.startsWith("-") ? 1 : 0,field.value.length)
    }
    $("cancelDeck").onclick = () => editor.close()
    $("deckForm").onsubmit = event => {
        event.preventDefault()
        if (!editor.open || lost || pending) return
        function invalid(field,message) {
            set("deckError",message)
            $("deckError").hidden = false
            field.focus()
            field.select()
        }
        for (const field of axes) {
            if (!/^[+-]?\d{1,7}$/.test(field.value.trim()) || Math.abs(Number(field.value))>5965232)
                return invalid(field,"Use whole centimetres from −5965232 to 5965232.")
        }
        const offset = axes.map(field => Number(field.value))
        if (!offset.some(Boolean)) return invalid(axes[0],"Move the deck by at least 1 cm.")
        const id = Number(selector.value)
        editor.close()
        begin("deck")
        prepare(() => course.shiftDeck(deckAt,id,...offset))
    }
    function openInspector() {
        if (pending) return
        inspector = !inspector
        pause()
        if (inspector) $("inspect").scrollTop = 0
    }
    $("play").onclick = toggle
    $("action").onclick = e => v[2]===1 && v[29]>=0 ? moveTo(v[29]) : toggle(e)
    $("prev").onclick = () => seek(v[0]-1)
    $("next").onclick = () => seek(v[0]+1)
    $("rail").addEventListener("input", event => seek(event.target.valueAsNumber), true)
    $("rail").onpointerdown = pause
    $("last").onclick = () => moveTo(eventAt(30))
    $("jump").onclick = () => moveTo(eventAt(29))
    $("first").onclick = e => {
        if (v[28] <= v[24]) return moveTo(v[28])
        // A prefix can agree at every selectable boundary.
        inspector = true
        pause(e)
        $("inspect").scrollTop = 0
        inform(unpaired())
    }
    $("fresh").onclick = e => edit(Op.restart, v[26], e)
    $("demo").onclick = () => edit(Op.demo,3)
    $("branch").onclick = e => edit(Op.branch, 0, e)
    $("discard").onclick = () => edit(Op.discard)
    $("keep").onclick = e => edit(Op.keep,0,e)
    $("more").onclick = e => changeRule(1,e)
    $("less").onclick = e => changeRule(-1,e)
    function bindSelection(id, action) {
        const button = $(id)
        const changed = () => inform("Selection changed. Choose the action again.")
        button.onpointerdown = event => {
            pressedButton = button
            pressedPointer = event.pointerId
        }
        button.onpointercancel = event => {
            if (pressedPointer === event.pointerId) pressedButton = pressedPointer = null
        }
        button.onkeydown = event => {
            if (event.repeat && (event.code==="Enter" || event.code==="Space")) event.preventDefault()
            else if (event.code==="Space") spaceButton = button
        }
        button.onkeyup = event => {
            if (event.code!=="Space") return
            if (spaceButton !== button) {
                event.preventDefault()
                changed()
            }
            spaceButton = null
        }
        button.onclick = event => {
            if (event.detail && (button !== pressedButton || event.pointerId !== pressedPointer)) return changed()
            pressedButton = pressedPointer = null
            action()
        }
    }
    bindSelection("hold",holdDeck)
    bindSelection("moveDeck",moveDeck)
    bindSelection("earlier",() => moveJump(1))
    bindSelection("later",() => moveJump(2))
    $("scan").onclick = $("dismiss").onclick = openInspector
    $("boxes").onchange = () => { dirty = true }
    $("help").onclick = () => { manual.showModal(); pause() }
    manual.onclose = update
    $("done").onclick = () => manual.close()

    $("save").onclick = () => save(false)
    $("saveSource").onclick = () => save(true)
    function save(original) {
        if (pending) return
        pause()
        try {
            const bytes = course.save(original)
            const url = URL.createObjectURL(new Blob([bytes],{type:"application/octet-stream"}))
            const a = document.createElement("a")
            a.href = url
            // Pair playback uses scenes for both formats. Name each file by its own magic.
            const format = String.fromCharCode(...bytes.subarray(0,4)).toLowerCase()
            const name = paired ? original ? "a" : "b" : v[27] ? "trial" : "run"
            a.download = "gantry-" + name + "-grace-" + (original ? v[50] : v[26]) + "." + format
            a.click()
            setTimeout(()=> URL.revokeObjectURL(url),60000)
        } catch { inform("The recording could not be saved.",true) }
    }
    // Keep the previous clock paused until Blood publishes a replacement.
    // Each file read owns one ticket. A cancelled read may resolve much later.
    function begin(action,event) {
        const ticket = {action, trial:v[27], started:false}
        pending = ticket
        app.inert = true
        inform("")
        pause(event)
        if (action==="open" || action==="compare") {
            // A file picker can return a slow, remote-backed file. Offer
            // touch cancellation even before there are bytes to replay.
            ticket.timer = setTimeout(() => {
                set("job",action==="compare" ? "Comparing recordings" : "Opening recording")
                set("replayed","Reading file…")
                progress.showModal()
            },350)
        }
        return ticket
    }
    function unlock() {
        clearTimeout(pending.timer)
        pending = null
        app.inert = false
        if (progress.open) progress.close()
    }
    function abandon(message, problem) {
        const started = pending.started
        unlock()
        if (started) {
            // Do not let a second exception prevent rendering or teardown.
            try { course.cancel() }
            catch {
                message = "Replay interrupted. Save your run and reopen Gantry."
                problem = true
            }
        }
        update()
        inform(message,problem)
    }
    function cancel() {
        if (pending) abandon("Cancelled. Current run unchanged.")
    }
    function prepare(start) {
        pending.started = true
        let status
        try { status = start() }
        catch { return abandon("Cannot prepare this recording.",true) }
        finish(status)
    }
    function finish(status) {
        const {action,trial} = pending
        if (status>1) {
            const done = status-2
            // Avoid flashing a dialog for short recordings.
            if (done>=1440 || progress.open) {
                set("job",action==="compare" ? "Comparing recordings" :
                    action==="deck" ? "Moving deck" : action==="jump" ? "Moving jump press" :
                    action==="hold" ? "Holding deck" : action==="retry" ? "Trying a new rule" : "Opening scene")
                set("replayed",done+" controls replayed")
                if (!progress.open) progress.showModal()
            }
            return
        }
        unlock()
        if (!status) {
            inform(action==="deck" ? "Cannot move this deck. Current run unchanged." :
                action==="jump" ? "Cannot move this press. Current run unchanged." :
                action==="hold" ? "Cannot hold this deck. Current run unchanged." :
                action==="retry" ? "Cannot apply this rule. Current run unchanged." :
                "Invalid or unsupported recording. Current run unchanged.",true)
        } else if (action!=="open") {
            if (action!=="retry") $("inspect").scrollTop = 0
            return applied(Op.edit,trial)
        } else {
            clock.stop()
            sample = live = false
            resetCamera()
            if (v[62]) {
                inspector = true
                $("inspect").scrollTop = 0
            }
            inform("Opened " + v[25] + " inputs · grace " + v[26])
        }
        update()
    }
    $("cancelLoad").onclick = progress.oncancel = cancel
    function picker(button,id,action) {
        $(button).onclick = () => { if (!pending && !lost && !v[27]) { pause(); $(id).click() } }
        $(id).onchange = event => readFile(event,action)
    }
    picker("load","file","open")
    picker("compare","pairFile","compare")
    async function readFile(event,action) {
        const file = event.target.files[0]
        event.target.value = ""
        if (!file || pending || lost || v[27]) return
        const ticket = begin(action)
        if (file.size < 28 || file.size > MAX_BYTES) return finish(0)
        let data
        try { data = await file.arrayBuffer() }
        catch {
            if (pending===ticket) abandon("Cannot read this recording. Current run unchanged.",true)
            return
        }
        if (pending===ticket) {
            clearTimeout(ticket.timer)
            const bytes = new Uint8Array(data)
            prepare(() => action==="compare" ? course.compare(bytes) : course.prepare(bytes))
        }
    }

    function resetCamera() {
        pose.set([.28,.40,7.5])
        dirty = true
    }
    $("reset").onclick = sky.ondblclick = resetCamera
    $("below").onclick = () => {
        const at = eventAt(30)
        if (at>=0) seek(at)
        pose.set([2,-.46,8])
        dirty = true
    }
    sky.onpointerdown = e => {
        if (orbit || e.button!==0) return
        orbit = {id:e.pointerId,x:e.clientX,y:e.clientY}
        sky.setPointerCapture(e.pointerId)
    }
    sky.onpointermove = e => {
        if (e.pointerId!==orbit?.id) return
        pose[0] = (pose[0]-(e.clientX-orbit.x)*.008) % (2*Math.PI)
        pose[1] = limit(pose[1]+(e.clientY-orbit.y)*.008,-1.25,1.3)
        orbit.x=e.clientX
        orbit.y=e.clientY
        dirty=true
    }
    sky.onlostpointercapture = () => { orbit=undefined }
    sky.onwheel = e => {
        if (e.ctrlKey) return
        e.preventDefault()
        pose[2]=limit(pose[2]+e.deltaY*(e.deltaMode ? .25 : .012),3.5,20)
        dirty=true
    }
    function buttons(event,press=false) {
        let bits = thumb | (sprint ? 32 : 0)
        for (const key of held) bits |= directions[key]
        clock.buttons(stamp(event),bits,press)
    }
    function steer(e) {
        if (e.pointerId!==stick) return
        const r = $("pad").getBoundingClientRect()
        const x = 2*(e.clientX-r.left)/r.width-1, y = 2*(e.clientY-r.top)/r.height-1
        const scale = .29*r.width / Math.max(1,Math.hypot(x,y))
        $("pad").firstElementChild.style.transform = "translate("+(x*scale)+"px,"+(y*scale)+"px)"
        thumb = (x>.28 ? 8 : x<-.28 ? 4 : 0) | (y>.28 ? 2 : y<-.28 ? 1 : 0)
        buttons(e)
    }
    $("pad").onpointerdown = e => {
        if (stick!==undefined) return
        stick=e.pointerId
        $("pad").setPointerCapture(stick)
        steer(e)
    }
    $("pad").onpointermove = steer
    $("pad").onlostpointercapture = e => {
        if (e.pointerId!==stick) return
        stick=undefined
        thumb=0
        $("pad").firstElementChild.style.transform=""
        buttons(e)
    }
    $("sprint").onclick = e => {
        sprint = !sprint
        $("sprint").setAttribute("aria-pressed",sprint)
        buttons(e)
    }
    $("leap").onpointerdown = e => { e.preventDefault(); buttons(e,true) }
    $("leap").onclick = e => { if (!e.detail) buttons(e,true) }
    const shortcuts = {
        KeyP:toggle, KeyL:$("last").onclick, KeyJ:$("jump").onclick, KeyF:$("first").onclick,
        ArrowLeft:$("prev").onclick, ArrowRight:$("next").onclick, Home:()=>seek(0), End:()=>seek(v[24]),
        KeyI:openInspector, KeyC:$("branch").onclick, KeyG:$("demo").onclick, KeyR:$("fresh").onclick,
        KeyK:$("keep").onclick, Backspace:$("discard").onclick, KeyH:holdDeck, KeyM:moveDeck,
        KeyQ:() => moveJump(1), KeyE:() => moveJump(2),
        BracketLeft:$("less").onclick, BracketRight:$("more").onclick,
    }
    document.addEventListener("keydown", e => {
        if (pending && e.code==="Escape") {
            e.preventDefault()
            cancel()
            return
        }
        if (manual.open || editor.open || pending || e.metaKey || e.altKey || e.ctrlKey || e.isComposing) return
        if (e.target===$("seek") && ["ArrowLeft","ArrowRight","Home","End"].includes(e.code)) return
        if (paired && /^Digit[1-4]$/.test(e.code)) {
            e.preventDefault()
            if (!e.repeat) differences.select(Number(e.code.at(-1)))
        } else if (clock.recording && (e.code in directions || e.code==="Space")) {
            e.preventDefault()
            if (e.repeat) return
            if (e.code!=="Space") held.add(e.code)
            buttons(e,e.code==="Space")
        } else if (e.code in shortcuts) {
            e.preventDefault()
            if (!e.repeat || e.code.startsWith("Arrow")) shortcuts[e.code](e)
        }
    })
    document.addEventListener("keyup", e => { if (held.delete(e.code)) buttons(e) })
    addEventListener("blur",pause)
    document.addEventListener("visibilitychange",()=>{ if (document.hidden) pause() })

    function draw() {
        const ratio = Math.min(devicePixelRatio||1, 2, 1920/sky.clientWidth, 1080/sky.clientHeight)
        const width = Math.max(1,Math.round(sky.clientWidth*ratio))
        const height = Math.max(1,Math.round(sky.clientHeight*ratio))
        if (sky.width!==width || sky.height!==height) { sky.width=width; sky.height=height }
        pose[3] = width/height
        scene.draw(renderer,course,pose,inspector && $("boxes").checked)
        dirty = false
    }
    const observer = new ResizeObserver(()=>{ dirty=true })
    observer.observe(sky)
    sky.addEventListener("webglcontextlost", event => {
        event.preventDefault()
        lost=true
        if (editor.open) editor.close()
        cancel()
        pause()
        inform("The display was interrupted. Recording paused.",true)
    })
    sky.addEventListener("webglcontextrestored", () => {
        renderer=rendererFor()
        lost=false
        inform("")
        update()
    })
    function interrupt(error) {
        if (pending) abandon("Replay interrupted.",true)
        else {
            pause()
            inform(error.message,true)
        }
    }
    function frame(now) {
        if (closed) return
        if (!lost && !document.hidden) {
            try {
                if (pending?.started) finish(course.pump(480))
                if (clock.advance(now)) {
                    if (!clock.running) {
                        if (v[2] || v[0]===36000) live = false
                        clearInput()
                    }
                    update()
                }
            } catch (e) { interrupt(e) }
            // A later input can fail after several good ticks in this frame.
            // Draw the last accepted boundary, but never loop on a GL error.
            if (dirty) try { draw() }
            catch (e) {
                interrupt(e)
                dirty = false
            }
        }
        nextFrame=requestAnimationFrame(frame)
    }
    addEventListener("pagehide",event=>{
        pause()
        if (event.persisted) return
        cancel()
        closed=true
        cancelAnimationFrame(nextFrame)
        observer.disconnect()
        renderer.destroy()
        scene.close()
        course.close()
    })
    update()
    draw()
    app.dataset.ready="true"
    nextFrame=requestAnimationFrame(frame)
}
