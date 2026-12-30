// Reuse one Wasm session and the web player's timeline across deliveries.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {join} from "node:path"
import {createCourse} from "../engine.mjs"
import {verifiedPlayback} from "./display.mjs"

const runs = Number(process.env.GANTRY_RUNS ?? 6)
if (!Number.isInteger(runs) || runs < 1 || runs > 1344) throw Error("Expected 1..1344 deliveries")
const read = name => new Uint8Array(readFileSync(join(process.argv[2], name)))
const course = await createCourse(read("yard.wasm"))
const playback = verifiedPlayback(course, read("win.gtry"))
const rates = [30, 60, 144]
try {
    for (let i = 0; i < runs; i++) {
        const hz = rates[i % rates.length]
        playback.reset()
        playback.clock.start(0, false)
        // The host rounds frame stamps to microseconds before scheduling.
        const endUs = Math.ceil(1286 * 1_000_000 / 60)
        for (let frame = 1; ; frame++) {
            // Leave a half-second backlog and require the clock to recover.
            if (frame > hz && frame <= hz * 1.5) continue
            const stamp = frame * 1000 / hz
            playback.clock.advance(stamp)
            if (frame === 2 * hz) assert.equal(course.info[0], 120, "Unpaid tick debt at two seconds")
            const due = Math.round(stamp * 1000) >= endUs
            assert.equal(playback.clock.running, !due, "Incorrect delivery time at " + hz + " Hz")
            if (due) break
        }
        playback.finish()
    }
    console.log(`Verified ${runs} deliveries, ${runs * 1286} simulated ticks`)
} finally {
    course.close()
}
