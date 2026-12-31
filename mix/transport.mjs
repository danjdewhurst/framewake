// The mixer counts submitted frames. Keep the device queue short and
// suspend it on pause. An explicit seek cancels it and starts a new epoch.
export function transport(desk, refresh, failure, lost) {
    const rate = 48000, block = 1024
    const nodes = new Set()
    let context, timer, running = false, silent = false, starting = false
    let next = 0, anchor = 0, generation = 0, filling = false, late = 0
    let refused = 0, seekNumber = 0
    const state = () => {
        const {silent: silentFrames, ...meters} = desk.state()
        return {...meters, running, starting, silent, silentFrames: silentFrames + refused, late, tail: nodes.size > 0}
    }
    const show = () => refresh(state())
    function clear() {
        for (const node of nodes) {
            node.onended = null
            node.stop()
            node.disconnect()
        }
        nodes.clear()
        next = 0
    }
    function pause() {
        if (!desk) return
        ++generation
        clearInterval(timer)
        running = starting = false
        desk.pause(true)
        if (context && context.state !== "closed") {
            const device = context
            device.suspend().catch(() => { if (device === context) drop() })
        }
        show()
    }
    function drop() {
        clear()
        const device = context
        context = undefined
        if (device) {
            device.onstatechange = null
            if (device.state !== "closed") device.close().catch(() => {})
        }
        if (silent) return
        const resume = running || starting
        pause()
        silent = true
        lost()
        if (resume && desk.state().at < desk.state().length) play()
        else show()
    }
    function refill() {
        if (filling) return
        const active = desk, position = seekNumber
        filling = true
        active.refill().catch(error => {
            if (active !== desk) return
            pause()
            failure(error)
        }).finally(() => {
            if (active !== desk) return
            filling = false
            // Paused playback has no timer to repaint or retry a seek
            // that superseded the in-flight range.
            if (!running && !starting) {
                if (position !== seekNumber) refill()
                show()
            }
        })
    }
    function submit(pcm, frames) {
        const buffer = context.createBuffer(2, frames, rate)
        for (let i = 0; i < 2; ++i) {
            const lane = buffer.getChannelData(i)
            for (let j = 0; j < frames; ++j) lane[j] = pcm[2*j+i] / 32768
        }
        const node = context.createBufferSource()
        node.buffer = buffer
        node.connect(context.destination)
        node.onended = () => { nodes.delete(node); node.disconnect() }
        // A delayed task creates a gap in the host. Never replay an onset
        // or submit a burst of late blocks on top of one another.
        const now = context.currentTime
        if (next && next < now) ++late
        if (!next || next < now) next = now + .012
        try { node.start(next) }
        catch (error) { node.disconnect(); throw error }
        nodes.add(node)
        next += frames / rate
    }
    function pump() {
        if (!running) return
        if (!silent && context.state !== "running") return drop()
        let {at, length} = desk.state()
        const target = silent ? Math.floor((performance.now() - anchor)*rate/1000) : length
        for (let work = 0; work < 5 && at < length; ++work) {
            if (silent ? at >= target : next >= context.currentTime + .08 || nodes.size >= 6) break
            const n = Math.min(length - at, block, target - at)
            const pcm = desk.render(n, !silent)
            if (!silent) {
                try { submit(pcm, n) }
                catch { refused += n; return drop() }
            }
            at += n
        }
        if (at === length && (silent || context.currentTime >= next)) {
            pause()
            clear()
            return
        }
        if (at < length && desk.state().queued <= 4096) refill()
        show()
    }
    function tick() {
        try { pump() } catch (error) { pause(); clear(); failure(error) }
    }
    async function play() {
        if (running || starting) return
        const token = ++generation
        starting = true
        if (desk.state().at === desk.state().length && !nodes.size) {
            clear()
            desk.seek(0)
            ++seekNumber
            late = refused = 0
        }
        show()
        if (!silent) {
            try {
                if (!context) {
                    const device = context = new AudioContext()
                    device.onstatechange = () => {
                        if (device === context && (device.state === "closed" ||
                            device.state === "interrupted" || (running && device.state !== "running"))) drop()
                    }
                }
                await context.resume()
            } catch {
                if (token === generation) drop()
                return
            }
        }
        if (token !== generation) return
        try {
            // The first promise might still refer to a pre-seek read.
            await desk.refill()
            if (token !== generation) return
            if (!desk.state().queued) await desk.refill()
        } catch (error) {
            if (token === generation) { pause(); failure(error) }
            return
        }
        if (token !== generation) return
        starting = false
        running = true
        desk.pause(false)
        anchor = performance.now() - desk.state().at*1000/rate
        timer = setInterval(tick, 12)
        tick()
    }
    function seek(frame) {
        const resume = running || starting
        pause()
        clear()
        desk.seek(frame)
        ++seekNumber
        late = refused = 0
        if (resume && frame < desk.state().length) play()
        else { refill(); show() }
    }
    function setSilent(value) {
        const resume = running || starting
        pause()
        clear()
        silent = value
        if (resume && desk.state().at < desk.state().length) play()
        else show()
    }
    function replace(value) {
        pause()
        clear()
        desk.close()
        desk = value
        late = refused = 0
        filling = false
        desk.pause(true)
        show()
    }
    function close() {
        if (!desk) return
        pause()
        clear()
        if (context) {
            context.onstatechange = null
            context.close().catch(() => {})
            context = undefined
        }
        desk.close()
        desk = null
    }
    return {state, show, play, pause, seek, setSilent, replace, close}
}
