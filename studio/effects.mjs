// One device clock for live and recorded effects. The simulation still owns
// the events. A silent tick occupies exactly the same time as an audible one.
export function createEffects(game, count, sampleRate = 48000) {
    let context, clips, enabled = false, next, interval, change = 0
    const voices = new Set()

    function quiet() {
        next = undefined
        for (const voice of voices) voice.stop()
        voices.clear()
    }
    function prepare() {
        if (!context) {
            context = new AudioContext()
            context.onstatechange = () => {
                if (context.state !== "running") quiet()
            }
        }
        clips ??= Array.from({length: count}, (_, i) => {
            const pcm = game.sound(i)
            const clip = context.createBuffer(1, pcm.length, sampleRate)
            clip.copyToChannel(pcm, 0)
            return clip
        })
    }

    // A second click can mute a pending resume. Only the newest click
    // updates the button or plays confirmation, even on device failure.
    async function toggle(suspend = false) {
        const id = ++change
        enabled = !enabled
        try {
            if (enabled) {
                prepare()
                await context.resume()
                if (context.state !== "running") throw new Error("Audio unavailable.")
            } else {
                quiet()
                if (suspend) await context.suspend()
            }
        } catch (error) {
            if (id !== change) return
            enabled = false
            quiet()
            throw error
        }
        if (id === change) return enabled
    }

    function frame(ticks, rate = 1) {
        if (!enabled) return
        if (context.state !== "running") return quiet()
        if (!ticks) return
        const now = context.currentTime
        interval = 1 / (60 * rate)
        // Rounding can move one tick into the next frame. Allow 20 ms
        // for that slip. All eight ticks in a full batch fit within 150 ms.
        const lead = 0.020 / rate, horizon = 0.150 / rate
        if (next !== undefined) {
            // Replace stale audio on a clock jump or rapid debt repayment.
            const last = next + (ticks - 1) * interval
            if (next < now - horizon || last > now + horizon) quiet()
        }
        if (next === undefined || next < now) next = now + lead
    }
    function tick() {
        const when = next
        if (next !== undefined) next += interval
        return when
    }
    function play(index, when = 0) {
        if (!enabled || context.state !== "running" || index < 0) return
        const voice = context.createBufferSource()
        voice.buffer = clips[index]
        voice.connect(context.destination)
        voice.onended = () => voices.delete(voice)
        voice.start(when)
        voices.add(voice)
    }
    return {toggle, quiet, frame, tick, play}
}
