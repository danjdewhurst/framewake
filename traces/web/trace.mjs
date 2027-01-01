const item = id => document.getElementById(id)
const update = (node, text) => { if (node.textContent !== text) node.textContent = text }
function make(tag, text, attributes = {}) {
    const node = document.createElement(tag)
    if (text !== undefined) node.textContent = text
    for (const name in attributes) node.setAttribute(name, attributes[name])
    return node
}

// Tells two builds apart. The page cannot know more about its module.
function checksum(bytes) {
    let crc = -1
    for (const byte of bytes) {
        crc ^= byte
        for (let bit = 0; bit < 8; bit++) crc = crc >>> 1 ^ (crc & 1 ? 0xedb88320 : 0)
    }
    return ~crc >>> 0
}

function failure(error) {
    item("boot").hidden = false
    update(item("boot"), "The page stopped. Reopen it to try again.")
    throw error
}

// Checked together against the panel colour for contrast and colour vision.
const HUES = {A: "#3987e5", B: "#d95926", simulation: "#3987e5", drawing: "#d95926", device: "#199e70", other: "#8b91b5"}
const INK = "#f4efe9", QUIET = "#b9bdd8", GRID = "#2c335a", ACCENT = "#f7c77e"
const NONE = 0xffffffff
const number = new Intl.NumberFormat("en-GB")
const time = ns => ns >= 1e6 ? (ns / 1e6).toFixed(2) + " ms" : (ns / 1e3).toFixed(1) + " µs"
const size = bytes => bytes >= 1048576 ? (bytes / 1048576).toFixed(1) + " MiB" : bytes >= 1024 ? (bytes / 1024).toFixed(1) + " KiB" : bytes + " bytes"

// Shows the picture, and times the device where the browser can.
function screen(canvas, lost) {
    const gl = canvas.getContext("webgl2", {alpha: false, antialias: false})
    if (!gl) {
        const flat = canvas.getContext("2d", {alpha: false})
        return {gl: false, timer: false, draws: 0, show: pixels => flat.putImageData(new ImageData(pixels, canvas.width, canvas.height), 0, 0), poll: () => 0, forget() {}}
    }
    let timer = null, waiting = []
    function setup() {
        const program = gl.createProgram()
        for (const [type, source] of [
            [gl.VERTEX_SHADER, "#version 300 es\nout vec2 at;void main(){at=vec2(gl_VertexID&1,gl_VertexID>>1)*2.;gl_Position=vec4(at.x*2.-1.,1.-at.y*2.,0,1);}"],
            [gl.FRAGMENT_SHADER, "#version 300 es\nprecision mediump float;in vec2 at;uniform sampler2D picture;out vec4 colour;void main(){colour=vec4(texture(picture,at).rgb,1);}"]
        ]) {
            const shader = gl.createShader(type)
            gl.shaderSource(shader, source)
            gl.compileShader(shader)
            gl.attachShader(program, shader)
        }
        gl.linkProgram(program)
        if (!gl.getProgramParameter(program, gl.LINK_STATUS) && !gl.isContextLost()) throw Error("Cannot draw the picture")
        gl.useProgram(program)
        gl.bindVertexArray(gl.createVertexArray())
        gl.bindTexture(gl.TEXTURE_2D, gl.createTexture())
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST)
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST)
        gl.viewport(0, 0, canvas.width, canvas.height)
        timer = gl.getExtension("EXT_disjoint_timer_query_webgl2")
        waiting = []
    }
    setup()
    canvas.addEventListener("webglcontextlost", event => { event.preventDefault(); timer = null; waiting = []; lost(false) })
    canvas.addEventListener("webglcontextrestored", () => { setup(); lost(true) })
    return {
        gl: true,
        get timer() { return !!timer },
        draws: 1,
        // `then` gets the device's nanoseconds some frames later, if they come.
        show(pixels, then) {
            gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, canvas.width, canvas.height, 0, gl.RGBA, gl.UNSIGNED_BYTE, pixels)
            const query = timer && then ? gl.createQuery() : null
            if (query) gl.beginQuery(timer.TIME_ELAPSED_EXT, query)
            gl.drawArrays(gl.TRIANGLES, 0, 3)
            if (query) { gl.endQuery(timer.TIME_ELAPSED_EXT); waiting.push({query, then}) }
        },
        // Returns how many results are still to come.
        poll() {
            if (!timer || !waiting.length) return 0
            // The device's clock broke off, so no open result means anything.
            if (gl.getParameter(timer.GPU_DISJOINT_EXT)) this.forget()
            while (waiting.length && gl.getQueryParameter(waiting[0].query, gl.QUERY_RESULT_AVAILABLE)) {
                const {query, then} = waiting.shift()
                then(gl.getQueryParameter(query, gl.QUERY_RESULT))
                gl.deleteQuery(query)
            }
            return waiting.length
        },
        forget() {
            for (const {query} of waiting) gl.deleteQuery(query)
            waiting = []
        }
    }
}

function start(api, build) {
    api.__wasm_call_ctors()
    const WIDTH = 320, HEIGHT = 180, TICKS = 600, ROOM = 4 * 1024 * 1024
    const [GAME, DRAWING, GPU, , DISPLAY] = [0, 1, 2, 3, 4]
    const [TICK, , , PAINT, PRESENT, FRAME, , , CHECK, INTERVAL] = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
    const id = api.trace_new()
    const scratch = api.blood_alloc(ROOM, 16) >>> 0
    if (!id || !scratch) throw Error("Cannot start")
    // Wasm growth detaches old views, so make a fresh one for each use.
    const memory = length => new Uint8Array(api.memory.buffer, scratch, length)
    const picture = () => new Uint8ClampedArray(api.memory.buffer, scratch, 4 * WIDTH * HEIGHT)

    let view = 0                            // 0 run A, 1 run B, 2 compare
    const runs = [null, null]               // overviews
    let kind = "Game / tick"
    let tick = 0
    let focus = NONE                        // the sample of a chosen spike
    let live = null
    let plotted = null, drawn = null        // geometry for the pointer
    const canvas = item("flock")
    const shown = screen(canvas, back => {
        if (live) stop("The graphics device went away. The capture stopped.")
        if (back) fly()
    })

    function bytes(what, slot, a = 0, b = 0) {
        const length = api.trace_make(id, what, slot, a, b)
        if (length < 0) return null
        const out = new Uint8Array(length)
        for (let at = 0; at < length;) {
            const n = api.trace_take(id, at, scratch, ROOM)
            if (n <= 0) throw Error("Missing session")
            out.set(memory(n), at)
            at += n
        }
        return out
    }
    const json = (...request) => { const data = bytes(...request); return data && JSON.parse(new TextDecoder().decode(data)) }
    const title = (run, sample) => run.lanes[sample.lane].name + " / " + run.names[sample.name]
    const find = (run, name) => run.stats.find(s => title(run, s) === name)
    const shownRun = () => view === 2 ? runs[0] : runs[view]

    function notice(text, failed = false) {
        item("notice").classList.toggle("error", failed)
        update(item("notice"), text)
    }

    // The flock flies again up to the tick, so no trace has to hold pictures.
    function fly() {
        const run = shownRun()
        if (live || !run) return
        const same = run.flock && tick < TICKS
        if (same && api.trace_picture(id, tick, scratch, WIDTH * HEIGHT)) shown.show(picture())
        canvas.classList.toggle("other", !same)
        update(item("caption"), same ? "The flock just after tick " + tick + ", flown again from the same inputs." : "This trace comes from another program, so there is no picture of it.")
    }

    function select(next, sample = NONE) {
        const run = shownRun()
        if (!run) return
        focus = sample
        const [first, last] = range()
        tick = Math.min(last, Math.max(first, Math.round(next)))
        item("tick").value = tick
        later()
    }
    let asked = false
    function later() {
        if (asked) return
        asked = true
        requestAnimationFrame(() => { asked = false; if (live || !shownRun()) return; try { fly(); plot(); near() } catch (error) { failure(error) } })
    }
    function range() {
        const list = view === 2 ? runs : [runs[view]]
        return [Math.min(...list.map(r => r.first ?? 0)), Math.max(...list.map(r => r.last ?? 0))]
    }

    // Everything that depends on the chosen run. The tick and kind stay.
    function render() {
        for (const input of document.querySelectorAll("[name=run]")) {
            input.checked = Number(input.value) === view
            input.disabled = !!live || (input.value === "2" && !(runs[0] && runs[1]))
        }
        const both = view === 2
        const run = shownRun()
        update(item("named"), ["Run A", "Run B", "Run A and run B"][view])
        for (const name of ["open", "fault"]) item(name).disabled = !!live || both
        item("capture").disabled = both
        update(item("capture"), live ? "Stop" : "Capture")
        for (const name of ["save", "events"]) item(name).disabled = !!live || both || !run
        item("results").hidden = !!live || !run
        const about = item("about")
        about.replaceChildren()
        canvas.classList.toggle("other", !live && !run)
        if (live) return
        if (!run) { update(item("caption"), "4,096 starlings wait for a capture."); return }
        item("near").hidden = item("spiked").hidden = item("covered").hidden = both
        if (both) comparison()
        else single(run, about)
        const [first, last] = range()
        item("tick").min = first
        item("tick").max = last
        select(tick, focus)
    }

    function facts(list, rows) { for (const [name, value] of rows) list.append(make("dt", name), make("dd", value || "Unknown")) }

    function single(run, about) {
        facts(about, [
            ["Workload", run.about.workload], ["Build", run.about.build], ["Host", run.about.host], ["Clock", run.about.clock],
            ["Output", run.output === "0" ? "" : run.output],
            ["Samples", number.format(run.samples) + " kept, " + (run.dropped ? number.format(run.dropped) + " older ones dropped" : "none dropped")]
        ])
        if (!find(run, kind)) kind = run.stats.length ? title(run, run.stats.find(s => run.lanes[s.lane].device === "Cpu") ?? run.stats[0]) : ""
        const spikes = item("spikes")
        spikes.replaceChildren()
        for (const spike of run.spikes) {
            const button = make("button", undefined, {type: "button"})
            const [value, usual] = [spike.value, spike.usual].map(spike.cause === "Time" ? time : spike.cause === "Memory" ? size : n => number.format(n))
            button.append(make("strong", title(run, spike.at) + (spike.tick === null ? "" : " at tick " + spike.tick)),
                make("span", {Time: "Took " + value + ". Usually " + usual + ".", Allocations: "Allocated " + value + " times. Usually " + usual + ".", Memory: "Grew to " + value + " from " + usual + "."}[spike.cause]))
            button.onclick = () => { pick(title(run, spike.at)); if (spike.tick !== null) select(spike.tick, spike.index); later() }
            const row = make("li")
            row.append(button)
            spikes.append(row)
        }
        if (!run.spikes.length) spikes.append(make("li", "No sample took over four times its usual time and 0.1 ms, and none allocated or held much more than usual."))
        work(run)
        const coverage = item("coverage")
        coverage.replaceChildren()
        // Lanes that add nothing to the one before, such as workers, share a row.
        const same = (a, b) => !b.note && a.device === b.device && JSON.stringify(a.cover) === JSON.stringify(b.cover)
        const groups = []
        for (const lane of run.lanes) {
            const last = groups.at(-1)
            if (last && !last[0].note && same(last[0], lane)) last.push(lane)
            else groups.push([lane])
        }
        for (const [lane, ...more] of groups) {
            const c = lane.cover
            const what = [[c.time, "time"], [c.allocations, "allocations"], [c.copies, "buffer copies"], [c.bytes, "bytes"]].filter(x => x[0]).map(x => x[1])
            const row = make("li")
            row.append(make("strong", more.length ? lane.name + " to " + more.at(-1).name : lane.name), " (" + {Cpu: "thread", Gpu: "device", Memory: "memory", Display: "display"}[lane.device] + "): " +
                (what.length ? what.join(", ") + ". " : "") + lane.note)
            coverage.append(row)
        }
    }

    // A strange file can hold thousands of rows. Nobody reads that many.
    const ROWS = 400
    function table(node, heads, all, total = all.length) {
        const rows = all.slice(0, ROWS)
        const head = make("thead"), body = make("tbody"), line = make("tr")
        for (const text of heads) line.append(make("th", text, {scope: "col"}))
        head.append(line)
        for (const cells of rows) {
            const row = make("tr")
            cells.forEach((cell, n) => {
                const box = make(n ? "td" : "th", typeof cell === "string" ? cell : undefined, n ? {} : {scope: "row"})
                if (typeof cell !== "string") box.append(cell)
                row.append(box)
            })
            body.append(row)
        }
        node.replaceChildren(head, body)
        if (total > rows.length) node.prepend(make("caption", number.format(rows.length) + " of " + number.format(total) + ". Export the trace to see the rest."))
    }
    function choice(name) {
        const button = make("button", name, {type: "button", "aria-pressed": name === kind})
        button.onclick = () => { pick(name); plot() }
        return button
    }
    function pick(name) {
        kind = name
        for (const other of document.querySelectorAll("#work [aria-pressed]")) other.setAttribute("aria-pressed", other.textContent === name)
    }
    // A lane that does not measure something says so and never shows a zero.
    const counted = (on, text) => on ? text : "not measured"

    // The same for a time that no sample has.
    const timed = (lane, s, ns) => !lane.cover.time ? "not measured" : s.samples === s.unknown ? "unknown" : time(ns)

    function work(run) {
        table(item("work"), ["Work", "Samples", "Median", "99th percentile", "Longest", "Allocations", "Buffer copies"], run.stats.map(s => {
            const lane = run.lanes[s.lane], name = title(run, s)
            if (lane.device === "Memory") return [choice(name), number.format(s.samples), "–", "–", "largest " + size(s.peak), "–", "–"]
            return [choice(name), number.format(s.samples) + (s.unknown && lane.cover.time ? ", " + number.format(s.unknown) + " without a time" : ""),
                ...[s.median, s.p99, s.most].map(ns => timed(lane, s, ns)),
                counted(lane.cover.allocations, number.format(s.allocations)), counted(lane.cover.copies, number.format(s.copies))]
        }))
    }

    function comparison() {
        const c = json(2, 0)
        const about = item("about")
        if (!c) {
            facts(about, [["Workload", "These runs did different work. Their ticks do not match."]])
            item("results").hidden = true
            return
        }
        about.replaceChildren()
        facts(about, [
            ["Output", c.same_output === null ? "" : c.same_output ? "The same in both runs" : "Different. Do not compare the times."],
            ["Build", c.same_build ? "The same" : "Different: " + runs.map(r => r.about.build || "unknown").join(" and ")],
            ["Host", c.same_host ? "The same" : "Different: " + runs.map(r => r.about.host || "unknown").join(" and ")],
            ["Only in run A", c.only_left.join(", ") || "Nothing"], ["Only in run B", c.only_right.join(", ") || "Nothing"],
            ["Dropped", c.left_dropped + c.right_dropped ? "Run A lost " + number.format(c.left_dropped) + " samples and run B " + number.format(c.right_dropped) + ". Medians and totals leave those out." : "Nothing"]
        ])
        const names = c.changes.map(x => title(runs[0], x.left))
        if (!names.includes(kind)) kind = names[0] ?? ""
        table(item("work"), ["Work", "Median A", "Median B", "99th percentile A", "99th percentile B", "Allocations A", "Allocations B", "Most extra time in B"], c.changes.map((x, n) => {
            const lanes = [runs[0].lanes[x.left.lane], runs[1].lanes[x.right.lane]], sides = [x.left, x.right]
            if (lanes[0].device === "Memory") return [choice(names[n]), "–", "–", "largest " + size(x.left.peak), "largest " + size(x.right.peak), "–", "–", "–"]
            let extra = x.ticks ? "none" : "no tick has both times"
            if (x.tick !== null) {
                extra = make("button", "Tick " + x.tick + ": " + time(x.left_ns) + " to " + time(x.right_ns), {type: "button"})
                extra.onclick = () => { pick(names[n]); select(x.tick); item("plot").scrollIntoView({block: "nearest"}) }
            }
            return [choice(names[n]), ...sides.map((s, k) => timed(lanes[k], s, s.median)), ...sides.map((s, k) => timed(lanes[k], s, s.p99)),
                ...sides.map((s, k) => counted(lanes[k].cover.allocations, number.format(s.allocations))), extra]
        }))
    }

    function surface(node, height) {
        // Browsers refuse a canvas that is much taller than this.
        const ratio = Math.min(devicePixelRatio || 1, 16000 / height)
        const width = node.clientWidth
        node.style.height = height + "px"
        node.width = Math.round(width * ratio)
        node.height = Math.round(height * ratio)
        const ctx = node.getContext("2d")
        ctx.scale(ratio, ratio)
        ctx.font = "12px system-ui, sans-serif"
        return [ctx, width]
    }

    // The longest sample of a kind at each tick. Unknown times stay apart.
    function series(slot) {
        const s = find(runs[slot], kind)
        const points = new Map(), unknown = new Set()
        for (const [at, value] of s ? json(5, slot, s.lane, s.name) : []) {
            if (at < 0) continue
            if (value < 0) unknown.add(at)
            else points.set(at, Math.max(points.get(at) ?? 0, value))
        }
        for (const at of unknown) points.delete(at)
        // What a tick says when it has a sample and no value.
        const missing = s && !runs[slot].lanes[s.lane].cover.time ? "not measured" : "unknown"
        return {points, unknown, missing, bytes: !!s && runs[slot].lanes[s.lane].device === "Memory"}
    }

    function legend(node, entries) {
        node.replaceChildren(...entries.map(([name, hue]) => { const key = make("span", name); key.style.setProperty("--hue", hue); return key }))
    }

    function plot() {
        const slots = view === 2 ? [0, 1] : [view]
        const all = slots.map(series)
        const format = all.some(s => s.bytes) ? size : time
        update(item("plotted"), kind + " at each tick")
        legend(item("legend"), view === 2 ? [["Run A", HUES.A], ["Run B", HUES.B]] : [])
        const height = 200
        const [ctx, width] = surface(item("plot"), height)
        const [first, last] = range()
        // Ticks that were dropped keep their place.
        const gone = slots.some(s => runs[s].dropped) ? 0 : first
        const left = 76, right = width - 12, top = 14, floor = height - 26
        const x = t => left + (t - gone) / Math.max(1, last - gone) * (right - left)
        // An axis needs a length even when nothing was measured.
        let longest = -1
        for (const s of all) for (const value of s.points.values()) longest = Math.max(longest, value)
        const most = Math.max(longest, 1)
        const unit = 10 ** Math.floor(Math.log10(most))
        const top_value = [1, 2, 5, 10].map(k => k * unit).find(v => v >= most)
        const y = value => floor - value / top_value * (floor - top)
        ctx.lineWidth = 1
        ctx.textAlign = "right"
        ctx.textBaseline = "middle"
        for (const part of [0, .5, 1]) {
            ctx.strokeStyle = GRID
            ctx.beginPath(); ctx.moveTo(left, y(top_value * part)); ctx.lineTo(right, y(top_value * part)); ctx.stroke()
            ctx.fillStyle = QUIET
            ctx.fillText(part ? format(top_value * part) : "0", left - 8, y(top_value * part))
        }
        ctx.textBaseline = "alphabetic"
        ctx.textAlign = "left"
        ctx.fillText("Tick " + gone, left, height - 8)
        ctx.textAlign = "right"
        ctx.fillText(String(last), right, height - 8)
        if (gone < first) {
            ctx.fillStyle = "#232950"
            ctx.fillRect(left, top, x(first) - left, floor - top)
            ctx.fillStyle = QUIET
            ctx.textAlign = "left"
            ctx.fillText("Dropped", left + 8, top + 16)
        }
        const budget = 1e9 / 60
        if (format === time && top_value > budget && top_value < 20 * budget) {
            ctx.setLineDash([4, 4])
            ctx.strokeStyle = QUIET
            ctx.beginPath(); ctx.moveTo(left, y(budget)); ctx.lineTo(right, y(budget)); ctx.stroke()
            ctx.setLineDash([])
            ctx.fillStyle = QUIET
            ctx.textAlign = "right"
            ctx.fillText("one frame at 60 Hz", right, y(budget) - 5)
        }
        ctx.strokeStyle = ACCENT
        ctx.beginPath(); ctx.moveTo(x(tick), top - 6); ctx.lineTo(x(tick), floor); ctx.stroke()
        all.forEach((s, n) => {
            const hue = view === 2 ? [HUES.A, HUES.B][n] : HUES.A
            ctx.strokeStyle = ctx.fillStyle = hue
            ctx.lineWidth = 2
            ctx.lineJoin = "round"
            // A frame can hold several ticks and has its sample at the last, so
            // a line joins samples up to eight ticks apart. Memory is read now
            // and then and has no such limit. A line never crosses a tick with
            // an unknown value. A point with no neighbour is a dot.
            const ticks = [...s.points.keys(), ...s.unknown].sort((a, b) => a - b)
            const joined = n => n > 0 && n < ticks.length && s.points.has(ticks[n - 1]) && s.points.has(ticks[n]) && (ticks[n] - ticks[n - 1] <= 8 || s.bytes)
            ctx.beginPath()
            ticks.forEach((at, n) => {
                if (!s.points.has(at)) return
                if (joined(n)) ctx.lineTo(x(at), y(s.points.get(at)))
                else ctx.moveTo(x(at), y(s.points.get(at)))
                if (!joined(n) && !joined(n + 1)) ctx.lineTo(x(at) + .01, y(s.points.get(at)))
            })
            ctx.lineCap = "round"
            ctx.stroke()
            for (const at of s.unknown) ctx.strokeRect(x(at) - 2, floor - 5, 4, 4)
            const here = s.points.get(tick)
            if (here !== undefined) {
                ctx.beginPath(); ctx.arc(x(tick), y(here), 4, 0, 7); ctx.fill()
                ctx.strokeStyle = "#161a33"; ctx.stroke()
            }
        })
        const values = all.map((s, n) => (view === 2 ? ["A ", "B "][n] : "") + (s.points.has(tick) ? format(s.points.get(tick)) : s.unknown.has(tick) ? s.missing : "no sample"))
        update(item("position"), "Tick " + tick + ": " + values.join(", "))
        item("tick").setAttribute("aria-valuetext", "Tick " + tick + ", " + values.join(", "))
        const unknown = new Set(all.flatMap(s => [...s.unknown])).size
        item("plot").setAttribute("aria-label", kind + " from tick " + gone + " to " + last + ". " + (longest < 0 ? "No tick has a measured value. " : (format === size ? "The largest is " : "The longest is ") + format(longest) + ". ") +
            (unknown ? unknown + " ticks have a sample without a time. " : "") + "Use the slider to read each tick.")
        plotted = {x, gone, last, all, format, left, right}
    }

    const part = (run, sample) => {
        const lane = run.lanes[sample.lane]
        if (lane.device === "Gpu") return "device"
        if (lane.device === "Display" || run.names[sample.name] === "frame") return "other"
        return lane.name === "Drawing" ? "drawing" : "simulation"
    }

    // Lay the samples near the tick out by lane. Work inside other work goes
    // one row down, and what is deeper than that shares the last row.
    const DEEP = 6
    function near() {
        if (view === 2) return
        const run = runs[view]
        const near = json(1, view, tick, focus)
        // Sizes have no length, so only the table shows them.
        const samples = near.samples.filter(s => run.lanes[s.lane].device !== "Memory")
        update(item("around"), "Around tick " + tick)
        drawn = null
        rowsOf(run, near)
        if (!samples.length) {
            surface(item("lanes"), 40)
            legend(item("key"), [])
            item("lanes").setAttribute("aria-label", "No timed work near this tick. The table below lists the sizes.")
            return
        }
        samples.sort((a, b) => a.start - b.start || b.duration - a.duration)
        const rows = [], lanes = new Map()
        for (const s of samples) {
            if (!lanes.has(s.lane)) lanes.set(s.lane, [])
            const depths = lanes.get(s.lane)
            let depth = 0
            while (depth < Math.min(depths.length, DEEP - 1) && depths[depth] > s.start) depth += 1
            depths[depth] = s.start + Math.max(s.duration, 1)
            rows.push([s, depth])
        }
        const step = 18, gap = 8
        const order = [...lanes.keys()].sort((a, b) => a - b)
        const tops = new Map()
        let height = 22
        for (const lane of order) { tops.set(lane, height); height += lanes.get(lane).length * step + gap }
        height += 4
        const [ctx, width] = surface(item("lanes"), height)
        // A wait before the first work would squeeze the work itself.
        const active = samples.filter(s => run.lanes[s.lane].device !== "Display")
        const list = active.length ? active : samples
        const low = Math.min(...list.map(s => s.start)), high = Math.max(...list.map(s => s.start + s.duration), low + 1)
        const left = Math.min(140, width * .3), right = width - 12
        const x = at => left + Math.min(1, Math.max(0, (at - low) / (high - low))) * (right - left)
        ctx.fillStyle = QUIET
        ctx.textAlign = "left"
        ctx.fillText("0", left, 14)
        ctx.textAlign = "right"
        ctx.fillText(time(high - low), right, 14)
        for (const lane of order) {
            ctx.strokeStyle = GRID
            ctx.lineWidth = 1
            ctx.beginPath(); ctx.moveTo(8, tops.get(lane) - gap / 2); ctx.lineTo(right, tops.get(lane) - gap / 2); ctx.stroke()
            ctx.fillStyle = INK
            ctx.textAlign = "left"
            ctx.fillText(run.lanes[lane].name, 10, tops.get(lane) + 13)
        }
        const boxes = []
        for (const [s, depth] of rows) {
            const box = {s, x: x(s.start), y: tops.get(s.lane) + depth * step, w: Math.max(2, x(s.start + s.duration) - x(s.start) - 1), h: step - 2}
            const hue = HUES[part(run, s)]
            ctx.globalAlpha = s.tick === tick ? 1 : .45
            if (told(run, s)) {
                ctx.fillStyle = hue
                ctx.beginPath(); ctx.roundRect(box.x, box.y, box.w, box.h, Math.min(3, box.w / 2)); ctx.fill()
                const name = run.names[s.name]
                if (box.w > ctx.measureText(name).width + 12) {
                    ctx.globalAlpha = 1
                    ctx.fillStyle = "#ffffff"
                    ctx.fillText(name, box.x + 6, box.y + 12)
                }
            } else {
                box.w = 8
                ctx.strokeStyle = hue
                ctx.strokeRect(box.x + .5, box.y + .5, 7, box.h - 1)
            }
            boxes.push(box)
        }
        ctx.globalAlpha = 1
        drawn = {boxes, run}
        const names = {simulation: "Simulation", drawing: "Drawing", device: "GPU", other: "Frame and display"}
        const used = new Set(samples.map(s => part(run, s)))
        legend(item("key"), Object.keys(names).filter(k => used.has(k)).map(k => [names[k], HUES[k]]))
        const ticks = new Set(samples.filter(s => s.tick !== NONE).map(s => s.tick)), frames = new Set(samples.filter(s => s.frame !== NONE).map(s => s.frame))
        item("lanes").setAttribute("aria-label", samples.length + " samples of " + ticks.size + " ticks in " + frames.size + " frames. The table below lists them.")
    }

    // A lane without a clock has no time to show, and not a time of zero.
    const told = (run, s) => s.known && run.lanes[s.lane].cover.time

    function rowsOf(run, near) {
        table(item("samples"), ["Work", "Tick", "Frame", "Start", "Time or size", "Count", "Allocations", "Buffer copies"], near.samples.map(s => {
            const c = run.lanes[s.lane].cover, held = run.lanes[s.lane].device === "Memory"
            return [title(run, s), s.tick === NONE ? "–" : String(s.tick), s.frame === NONE ? "–" : String(s.frame), time(s.start), held ? size(s.bytes) : !c.time ? "not measured" : s.known ? time(s.duration) : "unknown",
                s.count ? number.format(s.count) : "–", counted(c.allocations, number.format(s.allocations)), counted(c.copies, number.format(s.copies))]
        }), near.total)
    }

    // The same facts as the table and the slider, beside the pointer.
    function tip(event, lines) {
        const node = item("tip")
        node.hidden = !lines
        if (!lines) return
        node.replaceChildren(make("strong", lines[0]), ...lines.slice(1).map(text => make("div", text)))
        node.style.left = Math.min(event.clientX + 14, innerWidth - node.offsetWidth - 8) + "px"
        node.style.top = Math.min(event.clientY + 14, innerHeight - node.offsetHeight - 8) + "px"
    }
    const pointed = event => {
        const {x, gone, last, left, right} = plotted
        const at = event.clientX - item("plot").getBoundingClientRect().left
        return x ? Math.round(gone + Math.min(1, Math.max(0, (at - left) / (right - left))) * (last - gone)) : 0
    }
    item("plot").addEventListener("pointermove", event => {
        if (!plotted) return
        const at = pointed(event)
        tip(event, ["Tick " + at, ...plotted.all.map((s, n) => (view === 2 ? ["Run A: ", "Run B: "][n] : "") +
            (s.points.has(at) ? plotted.format(s.points.get(at)) : s.unknown.has(at) ? s.missing : "no sample"))])
        if (event.buttons & 1) select(at)
    })
    item("plot").addEventListener("pointerdown", event => { if (plotted && event.button === 0) select(pointed(event)) })
    item("lanes").addEventListener("pointermove", event => {
        if (!drawn) return
        const edge = item("lanes").getBoundingClientRect()
        const [px, py] = [event.clientX - edge.left, event.clientY - edge.top]
        const box = drawn.boxes.findLast(b => px >= b.x - 3 && px <= b.x + b.w + 3 && py >= b.y && py <= b.y + b.h)
        if (!box) return tip(event, null)
        const {s} = box
        tip(event, [title(drawn.run, s), told(drawn.run, s) ? time(s.duration) : drawn.run.lanes[s.lane].cover.time ? "unknown time" : "time not measured", (s.tick === NONE ? "" : "Tick " + s.tick + ", ") + "frame " + s.frame])
    })
    for (const name of ["plot", "lanes"]) item(name).addEventListener("pointerleave", event => tip(event, null))

    // A capture in this page. Times come from the page's clock in whole
    // microseconds, and each call is measured from outside.
    function host() {
        const [name] = navigator.userAgent.match(/(Firefox|Chrome|Version)\/\d+/) ?? ["Unknown browser"]
        let step = Infinity
        for (const end = performance.now() + 4; performance.now() < end;) {
            const a = performance.now()
            let b = a
            while (b === a) b = performance.now()
            step = Math.min(step, b - a)
        }
        return [name.replace("/", " ").replace("Version", "Safari") + " on " + (navigator.platform || "an unknown system"), "performance.now in steps of " + Number(step.toPrecision(2)) + " ms"]
    }

    function capture() {
        reading += 1
        const slot = view
        const text = new TextEncoder().encode([...host(), build].join("\n"))
        memory(text.length).set(text)
        const handle = api.trace_begin(Number(item("fault").value), shown.timer ? 2 : shown.gl ? 1 : 0, scratch, text.length)
        if (!handle) return notice("Cannot start a capture.", true)
        shown.forget()
        live = {handle, slot, zero: 0, before: 0, frames: 0, warm: true, timed: shown.timer}
        notice("Warming up…")
        update(item("caption"), "The flock flies live.")
        render()
        next(live)
    }
    // A frame belongs to one capture. One that was asked for before a stop must
    // not drive the capture after it.
    const next = run => requestAnimationFrame(now => {
        if (live !== run) return
        try { advance(run, now) } catch (error) { failure(error) }
    })
    function stop(text) {
        if (!live) return
        api.trace_abort(live.handle)
        live = null
        shown.forget()
        render()
        notice(text, true)
    }
    function advance(run, now) {
        run.zero ||= Math.min(now, performance.now())
        const clock = () => Math.round((performance.now() - run.zero) * 1000)
        const note = (lane, name, count, from, to) => api.trace_note(run.handle, lane, name, count, from, to === undefined ? NONE : Math.max(0, to - from))
        const began = clock()
        const ticks = api.trace_due(run.handle, began)
        if (ticks < 0) return settle(run, 90)
        shown.poll()
        for (let n = 0; n < ticks; n++) {
            const a = clock()
            api.trace_tick(run.handle)
            const b = clock()
            note(GAME, TICK, 0, a, b)
            api.trace_check(run.handle)
            note(GAME, CHECK, 0, b, clock())
        }
        const state = api.trace_at(run.handle) >>> 0
        const warm = state >>> 31 === 1
        if (run.before && warm === run.warm) note(DISPLAY, INTERVAL, 0, Math.round((run.before - run.zero) * 1000), Math.round((now - run.zero) * 1000))
        run.before = now
        run.warm = warm
        const paint = clock()
        const count = api.trace_draw(run.handle, ticks)
        const painted = clock()
        note(DRAWING, PAINT, count, paint, painted)
        api.trace_pixels(run.handle, scratch, WIDTH * HEIGHT)
        if (run.timed) {
            const open = note(GPU, PRESENT, 1, painted)
            shown.show(picture(), ns => api.trace_settle(run.handle, open, Math.min(ns, 0xffffffff)))
        } else shown.show(picture())
        note(DRAWING, PRESENT, shown.draws, painted, clock())
        note(GAME, FRAME, 0, began, clock())
        if (run.frames++ % 30 === 0) api.trace_memory(run.handle, clock(), api.memory.buffer.byteLength)
        notice(warm ? "Warming up…" : "Capturing tick " + (state & 0x7fffffff) + " of " + TICKS)
        next(run)
    }
    // Give late results from the device some frames to arrive. The rest stay
    // unknown.
    function settle(run, left) {
        if (live !== run) return
        if (shown.poll() && left) return requestAnimationFrame(() => { try { settle(run, left - 1) } catch (error) { failure(error) } })
        shown.forget()
        const done = api.trace_finish(id, run.handle, run.slot)
        live = null
        if (!done) { render(); return notice("The capture did not finish.", true) }
        open(run.slot)
        notice("Captured " + number.format(runs[run.slot].samples) + " samples of " + TICKS + " ticks.")
    }

    // Show a new run at what stands out most in it.
    function open(slot) {
        runs[slot] = json(0, slot)
        const spike = runs[slot].spikes.find(s => s.tick !== null)
        focus = spike ? spike.index : NONE
        tick = spike ? spike.tick : runs[slot].first ?? 0
        if (spike) kind = title(runs[slot], spike.at)
        render()
    }

    function download(data, name) {
        const link = document.createElement("a")
        link.href = URL.createObjectURL(new Blob([data]))
        link.download = name
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href), 1000)
        notice("Saved " + name + ".")
    }

    for (const input of document.querySelectorAll("[name=run]")) input.onchange = () => { reading += 1; focus = NONE; view = Number(input.value); notice(""); render() }
    item("capture").onclick = () => live ? stop("The capture stopped. Nothing changed.") : capture()
    item("save").onclick = () => download(bytes(4, view), "run-" + "ab"[view] + ".fwtc")
    item("events").onclick = () => download(bytes(3, view), "run-" + "ab"[view] + ".json")
    item("open").onclick = () => item("file").click()
    // A file can take a while to read. Only the newest one counts, and only if
    // nobody has moved on.
    let reading = 0
    item("file").onchange = async event => {
        const [file] = event.target.files
        const slot = view, turn = ++reading
        // The same file can then be chosen again.
        event.target.value = ""
        if (!file) return
        let data = new Uint8Array()
        try { if (file.size <= ROOM) data = new Uint8Array(await file.arrayBuffer()) }
        catch { if (turn === reading) notice("Cannot read this file. Nothing changed.", true); return }
        if (turn !== reading) return
        memory(data.length).set(data)
        if (!data.length || !api.trace_open(id, slot, scratch, data.length)) return notice("This file is not a complete trace. Nothing changed.", true)
        view = slot
        open(slot)
        notice("Opened " + file.name + ".")
    }
    item("tick").oninput = event => select(Number(event.target.value))
    item("back").onclick = () => select(tick - 1)
    item("on").onclick = () => select(tick + 1)
    // A hidden page gets no frames, so its times would mean nothing.
    document.addEventListener("visibilitychange", () => { if (document.hidden) stop("The capture stopped because the page went out of sight.") })
    let width = innerWidth
    addEventListener("resize", () => { if (innerWidth !== width) { width = innerWidth; if (!live && shownRun()) later() } })
    item("boot").hidden = true
    render()
}

try {
    item("credits").textContent = item("notices").textContent.trim()
    const code = Uint8Array.from(atob(item("module").textContent), c => c.charCodeAt(0))
    const {instance} = await WebAssembly.instantiate(code, {})
    start(instance.exports, "Blood 0.0.25, Wasm module " + checksum(code))
} catch (error) {
    failure(error)
}
