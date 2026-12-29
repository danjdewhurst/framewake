import {Op} from "./engine.mjs"

// Queue input changes on the first tick that has not elapsed. A slow
// frame can leave ticks unpaid. Later keys must not rewrite those ticks.
export function timeline(course) {
    const changes = []
    const info = course.info
    let epoch = 0, done = 0, held = 0, jumps = 0, recording = false, running = false
    let suspended = null
    const due = time => Math.max(0, Math.floor((Math.round(time * 1000) - epoch) * 60 / 1000000))
    function stop() {
        suspended = null
        running = recording = false
        changes.length = 0
        held = jumps = 0
    }
    return {
        get running() { return running },
        get recording() { return running && recording },
        start(time, live) {
            if (suspended !== null && live === recording) {
                epoch += Math.max(0,Math.round(time * 1000) - suspended)
                suspended = null
                running = true
                return
            }
            stop()
            epoch = Math.round(time * 1000)
            done = 0
            running = true
            recording = live
        },
        stop,
        pause(time) {
            if (!running) return
            // Keep already elapsed ticks, queued jumps and the partial tick.
            // Reset the held keys only after the queued controls have run.
            this.buttons(time,0,false)
            suspended = Math.round(time * 1000)
            running = false
        },
        buttons(time, bits, press) {
            if (!running || !recording) return
            const last = changes.at(-1)
            const tick = Math.max(done, due(time), last?.tick ?? 0)
            if (last && last.tick === tick) {
                last.bits = bits
                if (press) last.jumps++
            } else changes.push({tick, bits, jumps: press ? 1 : 0})
        },
        advance(time) {
            const through = Math.min(due(time), done + 12)
            const initial = done
            while (running && done < through) {
                while (changes.length && changes[0].tick <= done) {
                    const next = changes.shift()
                    held = next.bits
                    jumps += next.jumps
                }
                const ok = recording ? course.command(Op.tick, held | (jumps ? 16 : 0)) :
                    course.command(Op.seek, info[0]+1)
                if (!ok) {
                    stop()
                    throw Error("Cannot continue this recording.")
                }
                if (jumps) jumps--
                done++
                if (info[2] || info[0] === 36000 || (!recording && info[0] === info[24])) stop()
            }
            return done !== initial
        }
    }
}
