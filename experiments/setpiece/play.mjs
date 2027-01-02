// Keys, buttons and the clock of a game. The studio and the player share it.
const GAMES = [
    {key:"causeway",name:"Causeway",item:"beacons",help:"Arrows or WASD to walk, Space to jump. Light every beacon, then go through the gate."},
    {key:"swift",name:"Swift",item:"hoops",help:"Arrows or WASD to fly. Go through every hoop in order."}
]
function controls(root) {
    const held = new Set(), fresh = new Set()
    const KEYS = {ArrowLeft:"left",KeyA:"left",ArrowRight:"right",KeyD:"right",ArrowUp:"up",KeyW:"up",ArrowDown:"down",KeyS:"down",Space:"jump"}
    function key(event,down) {
        const name = KEYS[event.code]
        if (!name) return false
        // A key that comes up is up, whatever else is down.
        if (!down) held.delete(name)
        if (event.ctrlKey || event.metaKey || event.altKey) return false
        if (down && !event.repeat) { held.add(name); fresh.add(name) }
        event.preventDefault()
        return true
    }
    for (const b of root.querySelectorAll("[data-hold]")) {
        const name = b.dataset.hold
        b.onpointerdown = event => { event.preventDefault(); b.setPointerCapture(event.pointerId); held.add(name); fresh.add(name) }
        b.onpointerup = b.onpointercancel = b.onlostpointercapture = () => held.delete(name)
        b.oncontextmenu = event => event.preventDefault()
    }
    return {
        key, clear() { held.clear(); fresh.clear() },
        read() {
            const on = name => held.has(name) || fresh.has(name)
            const out = [on("right")-on("left"),on("up")-on("down"),on("jump")]
            fresh.clear()
            return out
        }
    }
}
// Whole ticks for the time since the start. One picture makes up for six at most,
// and the next ones do the rest. So no time gets lost. A pause takes a new clock.
function ticker(began=performance.now()) {
    let done = 0
    return now => { const n = Math.max(0,Math.min(6,Math.floor((now-began)*60/1000)-done)); done += n; return n }
}
const report = (game,s) => s.won ? "You made it in "+(s.tick/60).toFixed(1)+" s" : s.done+" of "+s.all+" "+GAMES[game].item+(s.tries > 1 ? " · try "+s.tries : "")
