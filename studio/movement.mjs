// Both workshops describe the same Blood movement report. The host only formats it.
export function describeMovement(step) {
    const {before, after, input, jump, support, requested, resolved} = step
    const ticks = n => n + (n === 1 ? " tick" : " ticks")
    const buttons = ["Left", "Right", "Jump"].filter((_, i) => input & (1 << i))
    const title = "Tick " + step.tick + " · " + (buttons.join(" + ") || "No input")
    const footing = support === "ground" ? "On ground" :
        support === "grace" ? ticks(before.grace) + " of grace" : "No ground or grace"
    const details = []
    if (jump === "press") details.push(footing, "Jumped on press")
    else if (jump === "buffer") details.push(footing, "Jumped from buffer")
    else if (input & 4) details.push(footing, "No jump")
    else if (step.walked_off) details.push("Walked off the platform", ticks(after.grace) + " of grace")
    else if (before.buffer && !after.buffer) details.push("Buffered press expired")
    else if (before.grounded && !resolved.y) details.push("On ground")
    else if (!after.grounded) {
        details.push(support === "grace" ? footing : "Airborne")
        if (resolved.y) details.push(resolved.y < 0 ? "Rising" : "Falling")
    }
    // A fast step can reach a lower platform with both endpoints grounded.
    if (after.grounded && (!before.grounded || resolved.y > 0)) details.push("Landed")
    for (const axis of ["x", "y"]) {
        // The floor cancels gravity on every ordinary walking tick.
        if (axis === "y" && before.grounded && after.grounded && requested.y > 0 && !resolved.y) continue
        if (requested[axis] !== resolved[axis])
            details.push(axis.toUpperCase() + " clipped from " + requested[axis] + " to " + resolved[axis] + " px")
    }
    let result = "Boundary " + after.boundary + " · X " + after.x + " · Y " + after.y
    if (after.buffer) result += " · Buffered for " + ticks(after.buffer)
    return {title, detail: details.join(" · "), result}
}
