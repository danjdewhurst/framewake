import {createGame} from "./engine.mjs"

export const EVIDENCE_LIMIT = 8 * 1024 * 1024

function checkEvidence(ok, reason) {
    if (!ok) throw new Error("Invalid Firefly evidence. " + reason)
}

function readEvidence(bytes) {
    if (!(bytes instanceof Uint8Array)) throw new TypeError("Expected evidence bytes.")
    const size = Reflect.get(Uint8Array.prototype, "byteLength", bytes)
    checkEvidence(size > 0 && size <= EVIDENCE_LIMIT, "Expected at most 8 MiB.")
    const text = new TextDecoder("utf-8", {fatal: true, ignoreBOM: true}).decode(bytes)
    let data
    try { data = JSON.parse(text) }
    catch { throw new Error("Invalid Firefly evidence. Expected JSON.") }

    checkEvidence(data?.evidence === 1 && data.course === 1 && data.flight?.firefly === 1,
        "Unsupported version or course.")
    const {flight, fork, baseline, candidate} = data
    const {inputs} = flight
    checkEvidence(Object.keys(data).length === 7 && Object.keys(flight).length === 2 &&
        typeof inputs === "string" && inputs.length <= 1200 && /^[.UDB]+$/.test(inputs),
        "Invalid flight.")
    checkEvidence(Number.isInteger(fork) && fork >= 0 && fork < inputs.length, "Invalid fork.")
    checkEvidence(Array.isArray(baseline) && baseline.length === inputs.length &&
        Array.isArray(candidate) && candidate.length > fork && candidate.length <= inputs.length,
        "Invalid trace length.")

    // JSON.parse collapses duplicate keys and rounds fractional numbers.
    // In this schema no string contains a colon and every number is an
    // object field. Count field separators and require integer tokens.
    function fields(s) {
        let count = 0
        for (let i = s.indexOf(":"); i >= 0; i = s.indexOf(":", i + 1)) ++count
        return count
    }
    checkEvidence(!/:\s*-?\d+[.eE]/.test(text) && fields(text) === fields(JSON.stringify(data)),
        "Expected unique fields and integers.")
    return data
}

// Walk the engine report in native field order, independent of file key
// order. The same walk verifies saved reports and locates the first change.
function evidenceDifference(left, right, field = "") {
    if (left === right) return null
    if (Array.isArray(left) && Array.isArray(right)) {
        for (let i = 0; i < Math.min(left.length, right.length); ++i) {
            const change = evidenceDifference(left[i], right[i], field + "[" + i + "]")
            if (change) return change
        }
        return evidenceDifference(left.length, right.length, field + ".length")
    }
    if (left && right && typeof left === "object" && typeof right === "object" &&
        !Array.isArray(left) && !Array.isArray(right)) {
        const keys = Object.keys(left)
        if (keys.length === Object.keys(right).length) {
            for (const key of keys) {
                const change = evidenceDifference(left[key], right[key], field ? field + "." + key : key)
                if (change) return change
            }
            return null
        }
    }
    return {field, left, right}
}

function replayEvidence(game, inputs, ticks, fork) {
    for (let i = 0; i < ticks.length; ++i) {
        const up = "UB".includes(inputs[i]), down = "DB".includes(inputs[i])
        // A trusted rule can change only vertical motion. Drive the same
        // motion through Blood, then put the original buttons back in the
        // report. Never publish the synthetic controls as a recording.
        const dy = ticks[i]?.resolved?.y
        checkEvidence(dy === -2 || dy === 0 || dy === 2, "Invalid displacement at tick " + i)
        checkEvidence(i < fork ? game.step(up, down) : game.step(dy === -2, dy === 2),
            "Unexpected step at tick " + i)
        const report = game.explain(i)
        checkEvidence(report.result === "ready", "Missing report at tick " + i)
        if (i >= fork) report.input = {up, down}
        checkEvidence(!evidenceDifference(report, ticks[i]), "Report mismatch at tick " + i)
        ticks[i] = report
    }
    const {end, score, status} = game.state()
    checkEvidence(end === inputs.length || status !== "playing", "Incomplete trace.")
    return Object.freeze({end, score, status})
}

// Sides are "baseline" and "candidate". Tick i ends at boundary i + 1.
// Verification establishes a possible replay, not which rule produced it.
export async function openEvidence(wasm, bytes) {
    const data = readEvidence(bytes)
    const {flight: {inputs}, fork, baseline, candidate} = data
    const [original, trial] = await Promise.all([createGame(wasm), createGame(wasm)])
    const a = replayEvidence(original, inputs, baseline, inputs.length)
    const b = replayEvidence(trial, inputs, candidate, fork)
    const boundaries = []
    let firstChange = null
    for (let i = 0; i < candidate.length; ++i) {
        const change = evidenceDifference(baseline[i], candidate[i])
        if (change) {
            boundaries.push(i + 1)
            firstChange ??= change
        }
    }
    const comparison = Object.freeze({
        first: boundaries[0] ?? null, last: boundaries.at(-1) ?? null,
        field: firstChange?.field ?? null, left: firstChange?.left ?? null, right: firstChange?.right ?? null,
        differing: boundaries.length, unmatched: a.end - b.end
    })
    checkEvidence(!evidenceDifference(comparison, data.comparison), "Inconsistent comparison.")

    function sideTicks(side) {
        if (side === "baseline") return baseline
        if (side === "candidate") return candidate
        throw new RangeError("Unknown evidence side.")
    }
    return Object.freeze({
        summary: Object.freeze({inputs, fork, baseline: a, candidate: b, comparison,
            boundaries: Object.freeze(boundaries)}),
        tick(side, index) {
            const ticks = sideTicks(side)
            if (!Number.isInteger(index) || index < 0 || index >= ticks.length)
                throw new RangeError("Tick outside the flight.")
            return structuredClone(ticks[index])
        },
        paint(side, boundary, pixels, boxes = true) {
            const ticks = sideTicks(side)
            const game = side === "baseline" ? original : trial
            if (!Number.isInteger(boundary) || boundary < 0 || boundary > ticks.length || !game.seek(boundary))
                throw new RangeError("Boundary outside the flight.")
            return game.paint(false, pixels, boxes)
        }
    })
}
