// Reuse one Wasm session and the web player's timeline across deliveries.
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
        for (let frame = 1; frame <= 24 * hz && playback.clock.running; frame++) {
            // Leave a half-second backlog and require the clock to recover.
            if (frame > hz && frame <= hz * 1.5) continue
            playback.clock.advance(frame * 1000 / hz)
        }
        playback.finish()
    }
    console.log(`Verified ${runs} deliveries, ${runs * 1286} simulated ticks`)
} finally {
    course.close()
}
