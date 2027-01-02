const item = id => document.getElementById(id)
const update = (node, text) => { text = String(text); if (node.textContent !== text) node.textContent = text }

function start(api) {
    api.__wasm_call_ctors()
    const ROW = 14, NOTE = 31, ROOM = 16384
    const WORDS = ["Left to right", "Top to bottom", "Faces across", "Faces down", "Apples held", "Health", "Score", "Ticks on the ground", "Keys", "Picked", "Thrown", "Hits taken"]
    const COLOURS = ["#2f6fb2", "#d9822b", "#7d4fa3", "#2b8a78"]
    const TREES = [[2000, 1500], [5100, 1100], [8200, 1600], [2300, 4200], [5300, 4500], [8000, 4000]]
    const id = api.orchard_new(), scratch = api.blood_alloc(ROOM, 16) >>> 0
    if (!id || !scratch) throw Error("Cannot start")
    // Wasm growth detaches old views, so make a fresh one for each use.
    const numbers = n => new Int32Array(api.memory.buffer, scratch, n)
    const state = what => api.orchard_state(id, what) >>> 0
    const pen = item("field").getContext("2d")
    let keys = 0, tapped = 0, before = Math.floor(performance.now() * 1000), paused = false, drawn = "", seed = 7, chosen = null, listed = ""

    function rows(view) {
        const n = api.orchard_rows(id, view, scratch, ROOM / 4) >>> 0, all = numbers(n * ROW)
        return Array.from({length: n}, (_, i) => ({slot: all[i * ROW], use: all[i * ROW + 1], words: [...all.subarray(i * ROW + 2, (i + 1) * ROW)]}))
    }
    function notes() {
        const n = api.orchard_notes(id, scratch, ROOM / 4) >>> 0, all = numbers(n * NOTE)
        return Array.from({length: n}, (_, i) => {
            const [tick, last, word, pressed, jump, age, seen, ...rest] = all.subarray(i * NOTE, (i + 1) * NOTE)
            return {tick, last, word, pressed, jump, age, seen, guess: rest.slice(0, 12), real: rest.slice(12)}
        })
    }

    // --- The picture. Positions are sixteenths of a pixel of 640 by 360. ---------------
    const at = v => v / 8
    function disc(x, y, r, fill) { pen.beginPath(); pen.arc(x, y, r, 0, 7); pen.fillStyle = fill; pen.fill() }
    function apple(x, y, r = 9) {
        disc(x, y, r, "#c2242b")
        disc(x - r / 3, y - r / 3, r / 4, "#f0a9a0")
        pen.fillStyle = "#4d3a22"
        pen.fillRect(x - 1, y - r - 4, 2.5, 6)
    }
    function person({slot, words}, me) {
        const [x, y] = [at(words[0]), at(words[1])], down = words[7] > 0
        pen.globalAlpha = down ? .5 : 1
        pen.fillStyle = "rgba(40,50,20,.25)"
        pen.beginPath(); pen.ellipse(x, y + 17, 20, 8, 0, 0, 7); pen.fill()
        if (down) { pen.beginPath(); pen.ellipse(x, y + 8, 24, 13, 0, 0, 7); pen.fillStyle = COLOURS[slot]; pen.fill() }
        else {
            disc(x, y, 20, COLOURS[slot])
            const far = Math.hypot(words[2], words[3]) || 1
            disc(x + 10 * words[2] / far, y + 10 * words[3] / far, 6, "#fff")
        }
        pen.globalAlpha = 1
        for (let i = 0; i < words[4]; i++) apple(x - 14 + 14 * i, y + 31, 6)
        // The name is readable on a phone too. At the upper edge it is below the person.
        const size = Math.min(40, Math.max(20, 12 * 1280 / (item("field").clientWidth || 1280)))
        const low = y < 50 + size, bar = low ? y + 44 : y - 36
        pen.fillStyle = "#26291f"
        pen.fillRect(x - 22, bar, 44, 7)
        pen.fillStyle = words[5] > 50 ? "#8fd05a" : "#ffb02e"
        pen.fillRect(x - 21, bar + 1, 42 * words[5] / 100, 5)
        pen.font = "600 " + size + "px system-ui, sans-serif"
        pen.textAlign = "center"
        pen.lineJoin = "round"
        pen.lineWidth = size / 4
        pen.strokeStyle = "#f6f2e7"
        pen.fillStyle = "#26291f"
        const name = (me ? "You" : "P" + (slot + 1)) + " " + words[6], under = low ? bar + 8 + size : bar - 7
        const middle = Math.min(1280 - size * 1.6, Math.max(size * 1.6, x))
        pen.strokeText(name, middle, under)
        pen.fillText(name, middle, under)
    }
    function ring(x, y, colour) {
        pen.setLineDash([7, 5])
        pen.lineWidth = 3
        pen.strokeStyle = colour
        pen.beginPath(); pen.arc(x, y, 22, 0, 7); pen.stroke()
        pen.setLineDash([])
    }
    function paint() {
        const me = state(11), ahead = item("ahead").checked, last = rows(1), all = ahead ? rows(0) : last
        pen.fillStyle = "#b9cf8f"
        pen.fillRect(0, 0, 1280, 720)
        pen.fillStyle = "#aec682"
        for (let x = 0; x < 1280; x += 160) pen.fillRect(x, 0, 80, 720)
        for (const r of all) if (r.slot >= 4 && r.slot < 28) apple(at(r.words[0]), at(r.words[1]))
        for (const [x, y] of TREES) {
            pen.fillStyle = "rgba(40,50,20,.25)"
            pen.beginPath(); pen.ellipse(at(x) + 6, at(y) + 22, 46, 22, 0, 0, 7); pen.fill()
            disc(at(x), at(y), 40, "#4f7a34")
            disc(at(x) - 9, at(y) - 10, 24, "#6c9a48")
        }
        for (const r of all) if (r.slot < 4 && r.slot !== me) person(r, false)
        const mine = all.find(r => r.slot === me)
        if (mine && state(12)) person(mine, true)
        for (const r of all) if (r.slot >= 28) {
            const [x, y] = [at(r.words[0]), at(r.words[1])], far = Math.hypot(r.words[2], r.words[3]) || 1
            pen.strokeStyle = "rgba(194,36,43,.4)"
            pen.lineWidth = 8
            pen.beginPath(); pen.moveTo(x, y); pen.lineTo(x - 34 * r.words[2] / far, y - 34 * r.words[3] / far); pen.stroke()
            apple(x, y)
        }
        const old = last.find(r => r.slot === me)
        if (old && ahead && item("ghost").checked) ring(at(old.words[0]), at(old.words[1]), "#26291f")
        if (chosen) { ring(at(chosen.guess[0]), at(chosen.guess[1]), "#a3262c"); ring(at(chosen.real[0]), at(chosen.real[1]), "#fff") }
        return mine
    }

    // --- The panels ----------------------------------------------------------------------
    const plural = (n, one) => n.toLocaleString("en") + " " + one + (n === 1 ? "" : "s")
    const ms = ticks => Math.round(ticks * 1000 / 60) + " ms"
    function facts() {
        const asked = state(3)
        const list = [
            ["Server tick", state(0).toLocaleString("en")],
            ["Last snapshot", state(12) ? plural(state(0) - state(2), "tick") + " old" : "none"],
            ["You see", state(12) ? plural(state(1) - state(2), "tick") + " after it" : "nothing yet"],
            ["Guesses right", asked ? state(4).toLocaleString("en") + " of " + asked.toLocaleString("en") : "none yet"],
            ["Ticks done again", state(6).toLocaleString("en")],
            ["Too old to guess", plural(state(5), "tick")],
            ["Keys too late", state(9).toLocaleString("en")],
            ["Datagrams lost", state(10).toLocaleString("en")],
            ["Sounds", state(7).toLocaleString("en") + ", " + state(8).toLocaleString("en") + " of them wrong"],
        ]
        const node = item("facts")
        if (!node.children.length) for (const [name] of list) node.append(Object.assign(document.createElement("dt"), {textContent: name}), document.createElement("dd"))
        list.forEach(([, value], i) => update(node.children[2 * i + 1], value))
    }
    // Places are in pixels of the field, and all else is a whole number.
    const said = (i, v) => i < 2 ? (v / 16).toFixed(1) : String(v)
    const same = (a, b) => a && b && a.tick === b.tick
    function corrections() {
        const all = notes(), key = all.map(n => n.tick).join()
        if (key === listed) return
        listed = key
        // Keep the buttons that stay, and with them the focus and the place in the list.
        const list = item("list"), old = new Map([...list.children].map(node => [node.dataset.tick, node]))
        const top = list.scrollTop, height = list.scrollHeight
        list.replaceChildren(...all.map(n => {
            if (old.has(String(n.tick))) return old.get(String(n.tick))
            const row = document.createElement("li"), button = document.createElement("button")
            row.dataset.tick = n.tick
            button.type = "button"
            button.append(Object.assign(document.createElement("span"), {textContent: "Tick " + n.tick}), Object.assign(document.createElement("span"), {textContent: WORDS[n.word] + ": " + said(n.word, n.guess[n.word]) + " → " + said(n.word, n.real[n.word])}))
            button.setAttribute("aria-pressed", "false")
            button.onclick = () => choose(same(chosen, n) ? null : n)
            row.append(button)
            return row
        }))
        if (top) list.scrollTop = top + list.scrollHeight - height
        item("none").hidden = all.length > 0
    }
    function choose(n) {
        chosen = n
        drawn = ""
        for (const row of item("list").children) row.firstChild.setAttribute("aria-pressed", String(!!n && Number(row.dataset.tick) === n.tick))
        item("one").hidden = !n
        if (!n) return
        update(item("what"), "The answer for tick " + n.tick + (n.seen ? " came when you saw tick " : " came when the guess was at tick ") + n.last + (n.seen ? ". " : ", but you saw only snapshots. ") + (n.age < 0 ? "You sent no keys for it." : "Your keys for it were " + plural(n.age, "tick") + " old, or " + ms(n.age) + ".") + (n.seen ? " The correction moved you by " : " The guess moved by ") + said(0, n.jump) + (n.seen ? " pixels." : " pixels, and you did not see that.") + " In the picture, red is the guess and white is the server.")
        item("one").querySelector("tbody").replaceChildren(...WORDS.map((name, i) => {
            const row = document.createElement("tr")
            if (n.guess[i] !== n.real[i]) row.className = "apart"
            row.append(Object.assign(document.createElement("th"), {scope: "row", textContent: name}), Object.assign(document.createElement("td"), {textContent: said(i, n.guess[i])}), Object.assign(document.createElement("td"), {textContent: said(i, n.real[i])}))
            return row
        }))
    }
    function goal(mine) {
        if (state(0) >= 36000) return "Ten minutes are over. Start again."
        if (!state(12) || !mine) return "Asking the server for a seat…"
        if (state(14)) return "The pilot plays. Choose Play to take over."
        if (mine.words[7]) return "You are down. You get up again in a moment."
        if (mine.words[4]) return matchMedia("(pointer: coarse)").matches ? "Press Throw." : "Press Space to throw."
        return "Pick up apples. Move with the arrow keys or WASD."
    }

    // --- Sound -----------------------------------------------------------------------------
    let audio = null
    const TONES = [[520, 780, .09], [300, 140, .14], [150, 60, .2]]
    function hear() {
        const n = api.orchard_sounds(id, scratch, 64) >>> 0, all = [...numbers(n)], same = {}
        if (!audio || !item("loud").checked) return
        for (const sound of all) {
            // Two of a kind at once would be one loud one, so they go one after the other.
            const late = .06 * (same[sound] = (same[sound] ?? -1) + 1)
            const [from, to, long] = TONES[sound & 3], now = audio.currentTime + late, tone = audio.createOscillator(), gain = audio.createGain()
            tone.type = "triangle"
            tone.frequency.setValueAtTime(from, now)
            tone.frequency.exponentialRampToValueAtTime(to, now + long)
            gain.gain.setValueAtTime(sound & 4 ? .25 : .08, now)
            gain.gain.exponentialRampToValueAtTime(.001, now + long)
            tone.connect(gain).connect(audio.destination)
            tone.start(now)
            tone.stop(now + long)
        }
    }
    item("loud").onchange = () => { if (item("loud").checked) { audio ??= new AudioContext(); audio.resume() } }

    // --- Time --------------------------------------------------------------------------------
    // Run the ticks up to a moment of the page's clock. A hidden or paused page stands
    // still. Whole microseconds add up without a loss.
    let away = document.hidden
    function until(time) {
        const micros = Math.max(0, Math.floor(time * 1000) - before)
        before += micros
        if (away || paused) return
        // The server did not wait, so after a stall all of it runs, in parts that fit.
        for (let left = micros; left > 0; left -= 0xffffffff) {
            api.orchard_pass(id, Math.min(left, 0xffffffff), keys, tapped)
            tapped = 0
        }
    }
    function show() {
        const now = state(0) + " " + [...document.querySelectorAll(".checks input")].map(n => n.checked).join()
        if (now === drawn) return
        drawn = now
        const mine = paint()
        facts()
        corrections()
        update(item("goal"), goal(mine))
        hear()
    }
    addEventListener("resize", () => { drawn = "" })
    function frame(now) { until(now); show(); requestAnimationFrame(frame) }

    const KEYS = {ArrowLeft: 1, KeyA: 1, ArrowRight: 2, KeyD: 2, ArrowUp: 4, KeyW: 4, ArrowDown: 8, KeyS: 8, Space: 16}
    const held = new Set()
    const hold = () => { keys = [...held].reduce((all, code) => all | (KEYS[code] ?? Number(code)), 0) }
    const press = key => { if (!paused) tapped |= key }
    addEventListener("keydown", event => {
        if (!KEYS[event.code] || event.ctrlKey || event.metaKey || event.altKey || event.target.closest("input, button, summary, pre, ol")) return
        event.preventDefault()
        until(event.timeStamp)
        if (!event.repeat) press(KEYS[event.code])
        held.add(event.code)
        hold()
    })
    addEventListener("keyup", event => { until(event.timeStamp); held.delete(event.code); hold() })
    const release = () => { held.clear(); hold(); tapped = 0 }
    addEventListener("blur", event => { until(event.timeStamp); release() })
    document.addEventListener("visibilitychange", event => { until(event.timeStamp); away = document.hidden; release() })
    for (const button of document.querySelectorAll("#pad button")) {
        const key = button.dataset.key
        button.onpointerdown = event => { event.preventDefault(); button.setPointerCapture(event.pointerId); until(event.timeStamp); press(Number(key)); held.add(key); hold() }
        button.onpointerup = button.onpointercancel = button.onlostpointercapture = event => { until(event.timeStamp); held.delete(key); hold() }
        // A keyboard or a screen reader presses without a pointer.
        button.onclick = event => { if (!event.detail) { until(event.timeStamp); press(Number(key)) } }
        button.oncontextmenu = event => event.preventDefault()
    }

    // --- Controls --------------------------------------------------------------------------
    function line() {
        const [delay, jitter, loss] = ["delay", "jitter", "loss"].map(name => Number(item(name).value))
        api.orchard_line(id, delay, jitter, loss * 10)
        update(document.querySelector("output[for=delay]"), ms(delay))
        update(document.querySelector("output[for=jitter]"), jitter ? "0–" + ms(jitter) : ms(0))
        update(document.querySelector("output[for=loss]"), loss + "%")
    }
    for (const name of ["delay", "jitter", "loss"]) item(name).oninput = () => { until(performance.now()); line() }
    function play(demo) {
        until(performance.now())
        api.orchard_demo(id, demo)
        drawn = ""
        tapped = 0
        // The keys go to the game and not to the button.
        document.activeElement?.blur()
    }
    const guess = () => { until(performance.now()); api.orchard_guess(id, item("ahead").checked); drawn = "" }
    item("ahead").onchange = guess
    item("play").onclick = () => play(0)
    item("demo").onclick = () => play(1)
    item("pause").onclick = () => {
        until(performance.now())
        paused = !paused
        tapped = 0
        item("pause").setAttribute("aria-pressed", String(paused))
        item("step").disabled = !paused
    }
    item("step").onclick = () => { api.orchard_step(id, keys) }
    item("again").onclick = () => {
        until(performance.now())
        api.orchard_restart(id, ++seed, state(14))
        tapped = 0
        drawn = listed = ""
        item("list").replaceChildren()
        item("none").hidden = false
        choose(null)
        update(item("checked"), "")
    }
    item("check").onclick = () => {
        until(performance.now())
        const fine = api.orchard_check(id)
        update(item("checked"), fine
            ? "All " + plural(state(15), "tick") + " of the server came out the same. So did all " + plural(state(16), "snapshot") + " that you got. No guess is in the journal."
            : state(17) ? "The replay differs after tick " + state(15) + "." : "There is no snapshot to compare yet.")
    }
    line()
    guess()
    item("boot").hidden = true
    requestAnimationFrame(frame)
}

try {
    item("credits").textContent = item("notices").textContent.trim()
    const code = Uint8Array.from(atob(item("module").textContent), c => c.charCodeAt(0))
    const {instance} = await WebAssembly.instantiate(code, {})
    start(instance.exports)
} catch (error) {
    item("boot").hidden = false
    update(item("boot"), "The page stopped. Reopen it to try again.")
    throw error
}
