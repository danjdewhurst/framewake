// Only sample elapsed time here. Blood owns tick debt, including across pauses.
export function createFrameLoop(onFrame, onSuspend, unitsPerMs = 1000000) {
    let active, request

    function start() {
        if (active || document.hidden) return
        let last
        function frame(timestamp) {
            // A cancelled callback may arrive after another run has started.
            if (active !== frame) return
            const now = Math.max(last ?? 0, Math.round(timestamp * unitsPerMs))
            const delta = now - (last ?? now)
            last = now
            onFrame(delta)
            if (active === frame) request = requestAnimationFrame(frame)
        }
        active = frame
        request = requestAnimationFrame(frame)
    }

    function stop() {
        if (!active) return
        active = undefined
        cancelAnimationFrame(request)
    }

    function suspend() {
        stop()
        onSuspend()
    }
    window.addEventListener("blur", suspend)
    document.addEventListener("visibilitychange", () => { if (document.hidden) suspend() })
    return {start, stop}
}
