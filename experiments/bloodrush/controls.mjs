// A frame may arrive many ticks late. A key pressed now must never affect
// those overdue ticks. Combine pointer deltas in one bucket per future tick.
export function makeInputs(game, sound) {
    const pending = new Map()
    let last, target, command, arrows, buttons
    function reset() {
        const s = game.info
        command = {buttons:0, turn:0, look:0, weapon:s.weapon, speed:s.speed, damage:s.damage}
        arrows = 0
        buttons = 0
        pending.clear()
        target = s.tick
    }
    function resume(ms) { last = Math.round(ms*1e6) }
    function stamp(ms) {
        const now = Math.max(last, Math.round(ms*1e6))
        target = game.elapsed(now-last)
        last = now
        return target
    }
    function send(ms, change) {
        const t = stamp(ms)
        if (t < 0 || t >= game.info.limit) return
        let bucket = pending.get(t)
        if (!bucket) {
            bucket = {turn:0, look:0, pressed:0}
            pending.set(t,bucket)
        }
        if (change.buttons !== undefined) {
            // Latch only new jump/fire edges. Other events can repeat held
            // buttons while the tick containing the last press is still queued.
            bucket.pressed |= change.buttons & ~buttons & 48
            buttons = change.buttons
            bucket.buttons = change.buttons
        }
        bucket.turn += change.turn ?? 0
        bucket.look += change.look ?? 0
        if (change.arrows !== undefined) bucket.arrows = change.arrows
        if (change.weapon !== undefined) bucket.weapon = change.weapon
        if (change.speed !== undefined) bucket.speed = change.speed
        if (change.damage !== undefined) bucket.damage = change.damage
    }
    const angle = n => Math.max(-32768,Math.min(32768,Math.round(n)))
    function pump(ms) {
        stamp(ms)
        let count = 0
        const s = game.info
        while (s.tick < target && count < 8 && !s.finished) {
            const b = pending.get(s.tick)
            if (b) {
                pending.delete(s.tick)
                command.buttons = b.buttons ?? command.buttons
                command.weapon = b.weapon ?? command.weapon
                command.speed = b.speed ?? command.speed
                command.damage = b.damage ?? command.damage
                arrows = b.arrows ?? arrows
            }
            const held = command.buttons
            command.buttons |= b?.pressed ?? 0
            command.turn = angle((b?.turn ?? 0)+((arrows&2)/2-(arrows&1))*370)
            command.look = angle((b?.look ?? 0)+((arrows&8)/8-(arrows&4)/4)*265)
            game.step(command)
            command.buttons = held
            if (s.cues) sound(s.tick,s.cues)
            count++
        }
        return count
    }
    reset()
    return {send, resume, pump, reset}
}

// The dry stereo channels are identical. Cache a mono source per effect.
// Audio output is optional. Device timing never feeds back into simulation.
export function makeAudio(game) {
    let context, bus, clips, origin
    function stop() {
        if (!bus) return
        bus.disconnect()
        bus = null
    }
    function start(tick) {
        stop()
        if (!window.AudioContext) return
        try {
            if (!context) {
                context = new AudioContext()
                clips = Array.from({length:8}, (_,i) => {
                    const pcm = game.clip(i)
                    const clip = context.createBuffer(1,pcm.length/2,48000)
                    const samples = clip.getChannelData(0)
                    for (let j=0;j<samples.length;j++) samples[j] = pcm[j*2]/32768
                    return clip
                })
            }
            context.resume().catch(stop)
            bus = context.createGain()
            bus.gain.value = 0.68
            bus.connect(context.destination)
            origin = context.currentTime-tick/60
        } catch {
            stop()
            context = null
        }
    }
    function play(tick,cues,source=game) {
        if (!bus) return
        const when = origin+tick/60
        // Skip elapsed samples after a delayed frame, not the simulation.
        const skip = Math.max(0,context.currentTime-when)
        for (let i=0;i<clips.length;i++) {
            if (!(cues & (1<<i)) || skip >= clips[i].duration) continue
            const voice = context.createBufferSource()
            voice.buffer = clips[i]
            const levels = source.route(i)
            if (levels[0] === 1 && levels[1] === 1) voice.connect(bus)
            else {
                const stereo = context.createChannelMerger(2)
                for (let ch=0;ch<2;ch++) {
                    const ear = context.createGain()
                    ear.gain.value = levels[ch]
                    voice.connect(ear).connect(stereo,0,ch)
                }
                stereo.connect(bus)
            }
            voice.start(Math.max(0,when),skip)
        }
    }
    return {start,stop,play}
}
