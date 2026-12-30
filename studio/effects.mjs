// One device clock for live and recorded effects. The simulation still owns
// the events. A silent tick occupies exactly the same time as an audible one.
export function createEffects(game, count, sampleRate = 48000) {
    let context, clips, enabled = false, next, interval, change = 0, resets = 0
    const voices = new Set()

    function clearVoices() {
        next = undefined
        for (const voice of voices) voice.stop()
        voices.clear()
    }

    // Explicit interruptions cancel feedback too. A suspended device
    // can simply be waiting for the user's resume request to finish.
    function quiet() {
        ++resets
        clearVoices()
    }
    function prepare() {
        if (!context) {
            context = new AudioContext()
            context.onstatechange = () => {
                if (context.state !== "running") clearVoices()
            }
        }
        clips ??= Array.from({length: count}, (_, i) => {
            const pcm = game.sound(i)
            const clip = context.createBuffer(1, pcm.length, sampleRate)
            clip.copyToChannel(pcm, 0)
            return clip
        })
    }

    // A pack change retires any queued voices. Keep the device and mute
    // preference. Muted games load the replacement on the next toggle.
    function reload() {
        quiet()
        clips = undefined
        if (!enabled) return
        try {
            prepare()
        } catch (error) {
            ++change
            enabled = false
            throw error
        }
    }

    // A second click can mute a pending resume. Only the newest click
    // updates the button or plays confirmation, even on device failure.
    async function toggle({suspend = false, confirmation = -1, enable = !enabled} = {}) {
        const id = ++change, before = resets
        enabled = enable
        try {
            if (enabled) {
                prepare()
                await context.resume()
                if (context.state !== "running") throw new Error("Audio unavailable.")
                // A seek or blur cancels feedback, not the preference.
                if (id === change && before === resets) play(confirmation)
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
        if (context.state !== "running") return clearVoices()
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
        if (next === undefined) next = now + lead
    }
    function tick() {
        const when = next
        if (next !== undefined) next += interval
        return when
    }
    function play(index, when) {
        if (index < 0) return
        if (!enabled) return "Muted"
        if (context.state !== "running") return "Device paused"
        // Late ticks keep their original deadlines. Skip only samples
        // already missed, so a later effect in this batch stays on time.
        const late = when === undefined ? 0 : Math.max(0, context.currentTime - when)
        if (late >= clips[index].duration) return "Skipped late"
        const voice = context.createBufferSource()
        voice.buffer = clips[index]
        voice.connect(context.destination)
        voice.onended = () => voices.delete(voice)
        voice.start((when ?? 0) + late, late)
        voices.add(voice)
        return late ? "Scheduled late" : "Scheduled"
    }
    return {toggle, quiet, reload, frame, tick, play}
}
