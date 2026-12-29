// The packed page uses these same modules. Run without a display.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {join} from "node:path"
import {createCourse, Op} from "../engine.mjs"
import {verifiedPlayback} from "./display.mjs"

const read = name => new Uint8Array(readFileSync(join(process.argv[2],name)))
const course = await createCourse(read("yard.wasm"))
const tape = read("win.gtry")
let damage = false
const playback = verifiedPlayback({
    ...course,
    command(op,value) {
        if (!course.command(op,value)) return false
        if (damage && op === Op.seek && value === 5) course.tiles[117]++
        return true
    }
},tape)
playback.reset()
playback.clock.start(8000,false)
assert.throws(() => playback.finish(),/did not complete/)
// One late frame can advance twelve ticks. A change at tick five must
// be reported before the next seek overwrites it.
damage = true
assert.throws(() => playback.clock.advance(8200),/at boundary 5\./)
damage = false
playback.reset()
playback.clock.start(0,false)
playback.clock.advance(2000)
assert.equal(course.info[0],12)
for (let now=2000; playback.clock.running && now<30000; now+=17) playback.clock.advance(now)
playback.finish()
assert.equal(course.info[0],1286)
tape[72] ^= 1
assert.throws(() => playback.finish(),/controls differ/)
course.close()
console.log("Delivery verified every boundary and rejected a mid-frame change")
