import {createRenderer} from "../../gantryart/viewer.mjs"
import {createCourse, createScene, Op} from "../engine.mjs"
import {timeline} from "../timeline.mjs"
import {displayTimer} from "./display_timer.mjs"

const ticks = 1286
const frameLimit = 32768
const node = id => document.getElementById(id)

function state(name, badge, title, message) {
    node("probe").dataset.state = name
    node("overlay").textContent = badge
    node("title").textContent = title
    node("status").textContent = message
    node("actionLabel").textContent = name === "running" ? "Cancel" :
        name === "ready" ? "Run test" : "Run again"
}

function displayError(error) {
    state("error", "Incomplete", "No report saved", error.message)
    node("saveReport").hidden = true
}

function verifyTape(course, tape) {
    const saved = course.save()
    if (saved.length !== tape.length || saved.some((b,i) => b !== tape[i])) {
        throw Error("The saved controls differ from the delivery.")
    }
}

// Build the reference outside the timed run. Check every seek, including
// boundaries visited and left again within one animation frame.
export function verifiedPlayback(course, tape) {
    const {info, tiles} = course
    if (!course.open(tape) || info[24] !== ticks || info[25] !== ticks || info[26] !== 4) {
        throw Error("Cannot load the reference delivery.")
    }
    const columns = [info,tiles]
    const stride = info.length + tiles.length
    const reference = new Int32Array((ticks+1)*stride)
    for (let i=0; i<=ticks; i++) {
        if (!course.command(Op.seek,i) || info[0] !== i) throw Error("Cannot index the recording.")
        reference.set(info,i*stride)
        reference.set(tiles,i*stride+info.length)
    }
    if (info[1] !== 31 || info[2] !== 3) throw Error("Incomplete reference delivery.")
    let next = 0
    function command(op, i) {
        if (op !== Op.seek || i !== next || i > ticks || !course.command(op,i)) {
            throw Error("Playback missed boundary " + next + ".")
        }
        let offset = i*stride
        for (const words of columns) {
            for (let j=0; j<words.length; j++) {
                if (reference[offset++] !== words[j]) throw Error("Playback changed at boundary " + i + ".")
            }
        }
        next++
        return true
    }
    const clock = timeline({info, command})
    return {
        reset() {
            clock.stop()
            if (!course.command(Op.demo,4)) throw Error("Cannot start the demonstration.")
            verifyTape(course,tape)
            next = 0
            command(Op.seek,0)
        },
        clock,
        finish() {
            if (next !== ticks+1 || info[0] !== ticks || info[1] !== 31 || info[2] !== 3) {
                throw Error("The courier did not complete the delivery.")
            }
            verifyTape(course,tape)
        }
    }
}

function metrics(report) {
    const rows = report.frames.slice(60)
    function p95(id, index) {
        const samples = rows.map(row => row[index]).filter(ms => ms !== null).sort((a,b) => a-b)
        const time = samples[Math.ceil(samples.length*.95)-1]
        node(id).textContent = samples.length ? time.toFixed(2) + " ms" : "Unknown"
        return samples.length
    }
    p95("interval",1)
    p95("hostCost",2)
    const gpu = p95("gpuCost",4)
    const link = node("saveReport")
    link.href = URL.createObjectURL(new Blob([JSON.stringify(report)],{type:"application/json"}))
    link.hidden = false
    node("backend").textContent = `Tested at ${report.width} × ${report.height}`
    state("complete","Delivered","All 1,286 ticks verified",
        gpu ? `GPU times for ${gpu} of ${rows.length} measured frames.` :
            `No GPU timings available for the ${rows.length} measured frames.`)
}

export async function startDisplay(data, tape) {
    const canvas = node("surface"), button = node("run")
    const course = await createCourse(data.simulation)
    const playback = verifiedPlayback(course,tape)
    playback.reset()
    const scene = await createScene(data.art)
    const renderer = createRenderer(canvas,data.vertex,data.fragment)
    const gl = canvas.getContext("webgl2")
    const ext = gl.getExtension("WEBGL_debug_renderer_info")
    const device = gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER)
    const context = gl.getParameter(gl.VERSION)
    const samples = gl.getParameter(gl.SAMPLES)
    node("renderer").textContent = device
    const pose = new Float32Array([.28,.4,7.5,1])
    // Build the JSON rows after playback, outside the measured loop.
    const samplesByFrame = new Float64Array(3*frameLimit)
    let requested, deadline, expires, timer, count, ratio, cssWidth, cssHeight
    const measured = {
        draw(vertices,vertexCount) {
            timer.begin()
            try { renderer.draw(vertices,vertexCount) }
            finally { timer.end() }
        }
    }

    function resize() {
        const w = canvas.clientWidth, h = canvas.clientHeight
        const scale = Math.min(devicePixelRatio || 1,2,1920/w,1080/h)
        const width = Math.max(1, Math.round(w*scale)), height = Math.max(1, Math.round(h*scale))
        if (timer) {
            if (canvas.width !== width || canvas.height !== height || cssWidth !== w || cssHeight !== h) {
                fail(Error("The surface changed size. Keep the window still during playback."))
            }
            return
        }
        canvas.width = width
        canvas.height = height
        cssWidth = w
        cssHeight = h
        pose[3] = width/height
        if (node("probe").dataset.state !== "complete") {
            node("backend").textContent = `WebGL 2 · ${width} × ${height}`
        }
        scene.draw(renderer,course,pose,false)
    }

    function update() {
        const boundary = course.info[0]
        node("verified").textContent = boundary + " / 1286"
        node("frameCount").textContent = count
        node("progress").style.transform = `scaleX(${boundary/ticks})`
    }

    function releaseTimer() {
        cancelAnimationFrame(requested)
        clearTimeout(deadline)
        const current = timer
        timer = null
        return current?.finish()
    }

    function fail(error) {
        releaseTimer()
        displayError(error)
        button.disabled = gl.isContextLost()
    }

    function checkDensity() {
        if (devicePixelRatio !== ratio) throw Error("The display pixel density changed. Run the test on one display.")
    }

    function frame(now) {
        const start = performance.now()
        try {
            checkDensity()
            if (count >= frameLimit) throw Error("The frame limit was reached.")
            if (!count) playback.clock.start(now,false)
            timer.poll()
            playback.clock.advance(now)
            scene.draw(measured,course,pose,false)
            const submitted = performance.now()
            if (submitted > expires) throw Error("Playback exceeded 90 seconds.")
            if (gl.isContextLost() ||
                gl.drawingBufferWidth !== canvas.width || gl.drawingBufferHeight !== canvas.height) {
                throw Error("Drawing failed. Reload to start a fresh test.")
            }
            samplesByFrame[3*count] = course.info[0]
            samplesByFrame[3*count+1] = start
            samplesByFrame[3*count+2] = submitted-start
            count++
            update()
            if (playback.clock.running) {
                requested = requestAnimationFrame(frame)
                return
            }
            const gpu = releaseTimer()
            if (gpu.length !== count) throw Error("The draw count differs from the frame count.")
            if (gl.getError() !== gl.NO_ERROR) throw Error("A WebGL command failed during playback.")
            playback.finish()
            checkDensity()
            if (canvas.clientWidth !== cssWidth || canvas.clientHeight !== cssHeight) {
                throw Error("The surface changed size during playback.")
            }
            const rows = Array.from({length:count}, (_,i) => [
                samplesByFrame[3*i], i ? samplesByFrame[3*i+1]-samplesByFrame[3*i-2] : null,
                samplesByFrame[3*i+2], null, gpu[i]
            ])
            metrics({version:1,host:"web",renderer:device,context,width:canvas.width,height:canvas.height,
                double_buffer:null,samples,swap_interval:null,
                verified_ticks:course.info[0],cells:course.info[1],status:course.info[2],frames:rows})
        } catch (error) { fail(error) }
    }

    button.onclick = () => {
        if (timer) return fail(Error("Test cancelled. Start again for a complete run."))
        try {
            const link = node("saveReport")
            if (link.href) URL.revokeObjectURL(link.href)
            link.removeAttribute("href")
            link.hidden = true
            playback.reset()
            state("running","Playing","Verifying playback","Keep this tab visible and the window at its current size.")
            count = 0
            update()
            for (const id of ["interval","hostCost","gpuCost"]) node(id).textContent = "—"
            resize()
            ratio = devicePixelRatio
            timer = displayTimer(gl,frameLimit)
            expires = performance.now()+90000
            deadline = setTimeout(() => fail(Error("Playback exceeded 90 seconds.")), 90000)
            requested = requestAnimationFrame(frame)
        } catch (error) { fail(error) }
    }
    const observer = new ResizeObserver(resize)
    observer.observe(canvas)
    canvas.addEventListener("webglcontextlost", () => {
        button.disabled = true
        if (node("probe").dataset.state !== "complete") fail(Error("Display interrupted. Reload the page."))
    })
    document.addEventListener("visibilitychange", () => {
        if (document.hidden && timer) fail(Error("The tab was hidden during playback."))
    })
    state("ready","Ready","Measure the delivery","Replay 1,286 ticks at 60 ticks per second. Allow about 22 seconds.")
    resize()
    button.disabled = false
}
