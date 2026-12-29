import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {join} from "node:path"
import {createCourse, MAX_BYTES, Op} from "./engine.mjs"
import {timeline} from "./timeline.mjs"

// Exercise the packaged Wasm bytes against the two native recordings.
const root = process.argv[2]
const read = name => readFileSync(join(root, name))
const simulation = /simulation: decode\("([A-Za-z0-9+/=]+)"\)/.exec(read("gantry.html").toString())
const wasm = Buffer.from(simulation[1], "base64")
const fall = new Uint8Array(read("fall.gtry")), win = new Uint8Array(read("win.gtry"))
const bits = win.subarray(24,-4)
assert.equal(bits.length,1286)
assert.deepEqual(bits,fall.subarray(24,-4))

const expected = await createCourse(wasm)
assert.ok(expected.open(win))
const reference = []
for (let t=0;t<=1286;t++) {
    assert.ok(expected.command(Op.seek,t))
    reference.push(expected.info.slice())
}
assert.deepEqual(Array.from(expected.info.slice(0,3)),[1286,31,3])
assert.equal(reference[37][33],1)
expected.close()

for (const hz of [30,60,144]) {
    const course = await createCourse(wasm)
    const v = course.info
    assert.deepEqual(course.save(),fall)
    assert.ok(course.command(Op.restart,4))
    let checked = 0
    // Check each tick even on a frame that advances by two or more.
    const clock = timeline({
        info:v,
        command(op,value) {
            if (!course.command(op,value)) return false
            assert.equal(v[0],++checked)
            const row = reference[checked]
            // The selected pose, actor, incoming step and contacts match.
            // A growing live recording has different tail metadata.
            assert.deepEqual(v.subarray(0,24),row.subarray(0,24))
            assert.deepEqual(v.subarray(31,49),row.subarray(31,49))
            assert.deepEqual(v.subarray(53,59),row.subarray(53,59))
            return true
        },
    })
    const start=459
    clock.start(start,true)
    let next=0
    // Skip ~0.5 s of presentation. The host must retain the time debt,
    // associate later inputs with their own ticks, and cap frame work.
    for (let frame=1;clock.running && frame<=hz*23;frame++) {
        const ms = 1000*frame/hz
        if (ms>401 && ms<904) continue
        while (next<bits.length && (next+.25)*1000/60<=ms) {
            const b = bits[next]
            clock.buttons(start+(next+.25)*1000/60,b&~16,!!(b&16))
            next++
        }
        const before=checked
        clock.advance(start+ms)
        assert.ok(checked-before<=12)
    }
    assert.equal(clock.running,false)
    assert.equal(checked,1286)
    assert.deepEqual(course.save(),win)
    assert.ok(course.open(fall))
    const playback = timeline(course)
    playback.start(0,false)
    for (let i=1;i<=hz*2;i++) playback.advance(1000*i/hz)
    assert.equal(v[0],91)
    assert.equal(v[2],1)
    assert.equal(playback.running,false)
    assert.deepEqual(course.save(),fall)
    course.close()
    console.log(hz+" Hz: 1286 live ticks, retained debt, matching files and terminal replay")
}

const c = await createCourse(wasm)
const v = c.info
assert.ok(c.command(Op.seek,37))
assert.equal(v[33],3)
assert.equal(v[30],32)
const saved = v.slice()
assert.ok(c.command(Op.edit,4))
assert.deepEqual(c.save(true),fall)
assert.deepEqual(c.save(),win)
assert.equal(v[28],33)
assert.equal(v[10],1)
for (const at of [32,33,37,91,92,240,1286]) {
    assert.ok(c.command(Op.seek,at))
    assert.equal(v[10],Number(at<=91))
}
const trial = v.slice()
for (const [op,value] of [[Op.seek,1287],[Op.edit,-1],[Op.edit,9],[Op.demo,3],[Op.restart,0],[Op.branch,0]]) {
    assert.equal(c.command(op,value),false)
    assert.deepEqual(v,trial)
}
assert.equal(c.open(win),false)
assert.deepEqual(c.save(true),fall)
assert.deepEqual(c.save(),win)
assert.ok(c.command(Op.discard))
assert.deepEqual(v,saved)
const bad = win.slice()
bad[34] ^= 1
for (const file of [new Uint8Array(),new Uint8Array(36029),fall.slice(0,100),bad]) {
    assert.equal(c.open(file),false)
    assert.deepEqual(c.save(),fall)
    assert.deepEqual(v,saved)
}
assert.ok(c.command(Op.seek,32))
assert.ok(c.command(Op.branch))
assert.ok(c.command(Op.tick,17))
assert.deepEqual(c.save(true),fall)
assert.equal(v[28],33)
assert.equal(c.command(Op.edit,4),false)
assert.ok(c.command(Op.discard))
assert.equal(v[0],32)
assert.deepEqual(c.save(),fall)
// Two taps between presented frames become presses on consecutive ticks,
// as in the SDL host. An interrupted sequence cannot leak into a new run.
assert.ok(c.command(Op.restart,3))
const clock = timeline(c)
clock.start(0,true)
clock.buttons(1,1,true)
clock.buttons(2,1,true)
clock.advance(50)
assert.deepEqual([...c.save().subarray(24,-4)],[17,17,1])
clock.buttons(51,2,true)
clock.stop()
clock.start(100,true)
clock.advance(117)
assert.equal(v[31],0)
// A 500 ms stall leaves 18 unpaid ticks after the first capped frame.
// Paused wall time is excluded, including a second pause within a tick.
assert.ok(c.command(Op.restart,3))
clock.stop()
clock.start(0,true)
clock.buttons(250,1,true)
clock.buttons(350,0,false)
clock.advance(500)
assert.equal(v[0],12)
clock.pause(500)
clock.buttons(800,2,true)
clock.advance(2500)
assert.equal(v[0],12)
clock.start(2500,true)
clock.advance(2500)
assert.equal(v[0],24)
clock.advance(2500)
assert.equal(v[0],30)
const elapsed = [...c.save().subarray(24,-4)]
assert.deepEqual(elapsed, [...Array(15).fill(0),17,...Array(5).fill(1),...Array(9).fill(0)])
clock.advance(2510)
clock.pause(2510)
clock.start(9010,true)
clock.advance(9016)
assert.equal(v[0],30)
clock.advance(9017)
assert.equal(v[0],31)
c.close()
console.log("Inspection, ghost lifetime, rollback, branch and rejected edits passed")

const held = new Uint8Array(read("held.gscn"))
const delivered = new Uint8Array(read("delivered.gscn"))
const cut = new Uint8Array(read("cut.gscn"))

// A pair of independent recordings can differ before the first changed
// input. Keep a stable report even when the ghost disappears or we save.
{
    const desk = await createCourse(wasm)
    const early = new Uint8Array(read("early.gtry"))
    assert.equal(desk.prepare(held),2)
    assert.equal(desk.pump(1286),1)
    assert.ok(desk.command(Op.seek,37))
    const original = desk.info.slice()
    for (const data of [null,{},early.subarray(1),new Uint8Array(MAX_BYTES+1)]) {
        assert.equal(desk.compare(data),0)
    }
    assert.equal(desk.compare(early),2)
    assert.equal(desk.pump(120),122)
    assert.equal(desk.comparison(),null)
    assert.ok(desk.cancel())
    assert.deepEqual(desk.info,original)
    assert.equal(desk.compare(early),2)
    for (const result of [482,962,1]) assert.equal(desk.pump(480),result)
    const report = desk.comparison()
    assert.deepEqual(report,{
        shared:92, unusedSource:1194, unusedCandidate:0,
        input:{first:35,last:36,count:2,source:1,candidate:17},
        courier:{at:13,detail:"bounds.lo.y -3600 > -3900"},
        trace:{at:13,detail:"support.delta.y 0 > -300"},
        collider:{at:13,detail:"kind 0 > 1",body:1},
    })
    assert.equal(desk.command(Op.keep),false)
    assert.equal(desk.retry(5),0)
    assert.ok(desk.command(Op.seek,93))
    assert.equal(desk.info[10],0)
    assert.deepEqual(desk.save(),early)
    assert.deepEqual(desk.save(true),held)
    assert.deepEqual(desk.comparison(),report)
    assert.ok(desk.command(Op.discard))
    assert.deepEqual(desk.info,original)
    assert.equal(desk.comparison(),null)
    assert.ok(desk.open(win))
    assert.equal(desk.compare(new Uint8Array(read("missing.gscn"))),2)
    assert.equal(desk.pump(480),1)
    const missing = desk.comparison()
    assert.equal(missing.input,null)
    assert.equal(missing.courier.at,96)
    assert.deepEqual(missing.collider,{at:1,detail:"present 1 > absent",body:2})
    assert.ok(desk.command(Op.discard))
    assert.equal(desk.compare(win),2)
    desk.close()
    assert.equal(desk.compare(win),0)
    assert.equal(desk.comparison(),null)
}
console.log("Paired playback, first changed values, exact saves and undo passed")

// Move the same press as the native CLI. The timing label describes
// an active experiment, never a property inferred from a reopened file.
for (const [file,source] of [["early.gtry",fall],["early.gscn",held]]) {
    const shifted = new Uint8Array(read(file))
    const desk = await createCourse(wasm)
    function finish(status) {
        for (let i=0;i<3 && status>1;i++) status = desk.pump(480)
        assert.equal(status,1)
    }
    finish(desk.prepare(source))
    assert.ok(desk.command(Op.seek,37))
    const miss = desk.info.slice()
    assert.equal(desk.jumpTargets(),3)
    for (const bad of [0,NaN,37.5,37+2**32,"37",36]) assert.equal(desk.moveJump(bad,1),0)
    for (const bad of [0,NaN,1.5,1+2**32,"1",3]) assert.equal(desk.moveJump(37,bad),0)
    finish(desk.moveJump(37,1))
    const moved = desk.trialJump()
    assert.equal(desk.info[0],36)
    assert.equal(desk.info[28],36)
    assert.equal(desk.info[33],1)
    assert.equal(desk.jumpTargets(),0)
    assert.deepEqual(desk.save(true),source)
    assert.deepEqual(desk.save(),shifted)
    assert.deepEqual(moved,{source:36,target:35})
    assert.ok(desk.command(Op.discard))
    assert.deepEqual(desk.info,miss)
    finish(desk.prepare(shifted))
    assert.equal(desk.trialJump(),null)
    assert.ok(desk.command(Op.seek,1286))
    assert.deepEqual([...desk.info.subarray(0,3)],[1286,31,3])
    assert.ok(desk.command(Op.seek,36))
    finish(desk.moveJump(36,2))
    assert.deepEqual(desk.save(),source)
    desk.close()
    assert.equal(desk.jumpTargets(),0)
    assert.equal(desk.moveJump(37,1),0)
    assert.equal(desk.trialJump(),null)
}
console.log("Earlier and later jump trials matched the native CLI in both formats")

const player = await createCourse(wasm)
const view = player.info
assert.equal(player.prepare(held),2)
assert.equal(player.pump(0),2)
assert.equal(player.pump(12),14)
assert.deepEqual(player.save(),fall)
assert.equal(player.pump(80),1)
assert.equal(view[62],1)
assert.equal(view[63],23)
assert.ok(player.command(Op.seek,12))
assert.equal(player.tiles[1],1)
assert.ok(player.command(Op.seek,13))
assert.equal(player.tiles[1],0)
assert.equal(player.tiles[7],-3600)
assert.ok(player.command(Op.seek,37))
const original = view.slice()
assert.equal(player.retry(4),2)
assert.equal(player.pump(120),122)
assert.ok(player.cancel())
assert.deepEqual(view,original)
assert.deepEqual(player.save(),held)
assert.equal(player.retry(4),2)
for (let i=1;i<=10;i++) assert.equal(player.pump(120),120*i+2)
assert.equal(player.pump(120),1)
assert.equal(view[0],37)
assert.equal(view[28],33)
assert.equal(view[33],1)
assert.deepEqual(player.save(),delivered)
assert.deepEqual(player.save(true),held)
for (const t of [0,32,37,92,93,120,121,1286]) {
    assert.ok(player.command(Op.seek,t))
    assert.equal(view[10],Number(t<=92))
}
assert.deepEqual([...view.subarray(0,3)],[1286,31,3])
assert.ok(player.command(Op.discard))
assert.deepEqual(view,original)
assert.equal(player.prepare(cut),2)
assert.equal(player.pump(36000),1)
assert.ok(player.command(Op.seek,121))
assert.equal(view[1],1)
assert.equal(view[63],22)
assert.deepEqual(player.tiles.slice(135,144),new Int32Array(9))
assert.equal(player.retry(3),2)
assert.equal(player.pump(120),0)
assert.deepEqual(player.save(),cut)
assert.equal(player.prepare(win),1)
assert.equal(view[62],0)
assert.deepEqual(player.save(),win)
assert.ok(player.command(Op.seek,12))
assert.equal(player.movingSupport(),1)
for (const bad of [NaN, Infinity, -1, 1.1, "1", 2**32+1]) {
    assert.equal(player.hold(12,bad),0)
    assert.equal(player.hold(bad,1),0)
}
assert.equal(player.hold(12+2**32,1),0)
assert.equal(player.hold(12,1),2)
assert.equal(player.pump(480),482)
assert.equal(player.trialHold(),null)
assert.ok(player.cancel())
assert.equal(player.movingSupport(),1)
assert.equal(player.hold(12,1),2)
assert.equal(player.pump(36000),1)
const tag = player.trialHold()
assert.deepEqual(tag,{at:12,deck:1})
assert.deepEqual(player.save(),delivered)
assert.deepEqual(player.save(true),win)
assert.deepEqual(tag,{at:12,deck:1}) // Still valid after the shared buffer was reused.
assert.ok(player.command(Op.keep))
assert.equal(player.trialHold(),null)
assert.equal(player.retry(3),2)
assert.equal(player.pump(36000),1)
assert.deepEqual(player.save(),held)
assert.equal(player.trialHold(),null)
player.close()
assert.equal(player.movingSupport(),0)
assert.equal(player.hold(12,1),0)
assert.equal(player.trialHold(),null)
console.log("Native GSCN import, sliced replay, retry, ghost, cancellation and sparse rows passed")

// Exercise the public Wasm ABI directly, including stale host requests.
async function testHold() {
    const {instance:{exports:api}} = await WebAssembly.instantiate(wasm)
    api.__wasm_call_ctors()
    const ptr = api.blood_alloc(MAX_BYTES,16) >>> 0
    const id = api.yard_new()
    assert.ok(ptr && id)
    function snapshot() {
        assert.equal(api.yard_view(id,ptr,64,ptr+256,207),1)
        return new Int32Array(api.memory.buffer,ptr,64+207).slice()
    }
    function seek(t) {
        assert.equal(api.yard_command(id,Op.seek,t),1)
        return snapshot()
    }
    function checkSave(active,source) {
        for (const [original,file] of [[0,active],[1,source]]) {
            assert.equal(api.yard_save(id,original,ptr,MAX_BYTES),file.length)
            assert.deepEqual(new Uint8Array(api.memory.buffer,ptr,file.length),file)
        }
    }

    const at = 12, lift = 1
    const end = snapshot()[24]
    assert.ok(end > at && end < bits.length)
    const source = Array.from({length:end+1},(_,t) => seek(t))
    function checkGhost() {
        for (const [t,row] of source.entries()) {
            const trial = seek(t)
            assert.equal(trial[10],1)
            assert.deepEqual(trial.slice(11,14),row.slice(4,7),`ghost position at ${t}`)
            assert.equal(trial[22],row[3])
            // The held deck no longer lies under the original courier.
            assert.equal(trial[23],row[15],`ghost support at ${t}`)
        }
        assert.equal(seek(end+1)[10],0)
    }

    const paused = seek(at)
    assert.equal(api.yard_moving_support(id),lift)
    seek(at+1)
    assert.equal(api.yard_moving_support(id),lift)
    assert.equal(api.yard_hold(id,at,lift),0)
    seek(at)
    assert.equal(api.yard_hold(id,at,4),0) // Another moving deck, away from the feet.
    assert.equal(api.yard_hold(id,at,lift),2)
    assert.equal(api.yard_moving_support(id),0)
    assert.equal(api.yard_hold(id,at,lift),0)
    assert.equal(api.yard_command(id,Op.seek,0),0)
    assert.equal(api.yard_retry(id,4),0)
    assert.ok(api.yard_pump(id,at+1)>1)
    assert.deepEqual(snapshot(),paused)
    checkSave(fall,fall)
    assert.equal(api.yard_cancel(id),1)
    assert.equal(api.yard_pump(id,1),0)
    assert.deepEqual(snapshot(),paused)

    function publishHold() {
        assert.equal(api.yard_hold(id,at,lift),2)
        assert.equal(api.yard_pump(id,bits.length),1)
        const trial = snapshot()
        assert.equal(trial[0],at)
        assert.equal(trial[27],1)
        assert.equal(trial[28],at+1)
        assert.equal(trial[49],end)
        assert.equal(trial[62],1)
        checkSave(held,fall)
    }
    publishHold()
    seek(at-1) // Still moving here, but a second hold cannot nest.
    assert.equal(api.yard_moving_support(id),0)
    assert.equal(api.yard_hold(id,at-1,lift),0)
    const changed = seek(at+1)
    assert.notDeepEqual(changed.slice(4,7),source[at+1].slice(4,7))
    assert.equal(changed[65],0)
    assert.deepEqual(changed.slice(67,73),paused.slice(67,73))
    checkGhost()

    const selected = seek(37)
    assert.equal(selected[33],3)
    assert.equal(api.yard_retry(id,4),2)
    assert.ok(api.yard_pump(id,120)>1)
    assert.equal(api.yard_cancel(id),1)
    assert.deepEqual(snapshot(),selected)
    checkSave(held,fall)
    assert.equal(api.yard_retry(id,4),2)
    assert.equal(api.yard_pump(id,bits.length),1)
    const retry = snapshot()
    assert.equal(retry[0],selected[0])
    assert.equal(retry[33],1)
    assert.equal(retry[28],at+1)
    checkSave(delivered,fall)
    checkGhost()
    assert.equal(api.yard_command(id,Op.discard,0),1)
    assert.deepEqual(snapshot(),paused)
    checkSave(fall,fall)

    publishHold()
    assert.equal(api.yard_command(id,Op.keep,0),1)
    const kept = snapshot()
    assert.equal(kept[27],0)
    assert.equal(kept[62],1)
    checkSave(held,held)
    // The kept scene is now editable before its scheduled replacement.
    const earlier = seek(at-1)
    assert.equal(api.yard_moving_support(id),lift)
    assert.equal(api.yard_hold(id,at-1,lift),2)
    assert.equal(api.yard_pump(id,bits.length),1)
    assert.equal(snapshot()[28],at)
    assert.equal(api.yard_command(id,Op.discard,0),1)
    assert.deepEqual(snapshot(),earlier)
    checkSave(held,held)
    seek(at+1)
    assert.equal(api.yard_moving_support(id),0)
    assert.equal(api.yard_hold(id,at+1,lift),0)
    assert.equal(api.yard_command(id,Op.restart,3),1)
    assert.equal(snapshot()[15],lift)
    assert.equal(api.yard_moving_support(id),0) // No recorded input.
    assert.equal(api.yard_hold(id,0,lift),0)
    api.yard_drop(id)
    api.blood_free(ptr,MAX_BYTES)
}
await testHold()
console.log("Moving support, hold, cancellation, ghost, grace retry, discard and keep passed")

async function testDeckShift() {
    const landing = new Uint8Array(read("catch.gscn"))
    const missing = new Uint8Array(read("missing.gscn"))
    const mask = [2,3,5,6,7,8,10,11,12,13,14,15].reduce((bits,id) => bits | (1<<id),0)
    const desk = await createCourse(wasm)
    const args = [32,2,-150,-50,0]
    const edit = {at:32,deck:2,x:-150,y:-50,z:0}
    const v = desk.info
    assert.ok(desk.command(Op.seek,91))
    assert.equal(desk.fixedDecks(),0)
    assert.ok(desk.command(Op.seek,32))
    const paused = v.slice()
    const tiles = desk.tiles.slice()
    assert.equal(desk.fixedDecks(),mask)
    assert.equal(desk.trialDeck(),null)
    // Include values that Wasm coercion would turn into a valid request.
    for (const [index,value] of args.entries()) {
        for (const bad of [String(value),value+Math.sign(value || 1)*0.5,value+2**32,NaN,Infinity]) {
            const invalid = args.slice()
            invalid[index] = bad
            assert.equal(desk.shiftDeck(...invalid),0)
        }
    }
    for (const bad of [-5965233,5965233]) assert.equal(desk.shiftDeck(32,2,bad,0,0),0)
    for (const deck of [0,1,4,9,16,23]) assert.equal(desk.shiftDeck(32,deck,1,0,0),0)
    assert.equal(desk.shiftDeck(32,2,0,0,0),0)
    assert.equal(desk.shiftDeck(31,2,-150,-50,0),0)
    assert.equal(desk.shiftDeck(...args),2)
    assert.equal(desk.fixedDecks(),0)
    assert.equal(desk.shiftDeck(...args),0)
    assert.equal(desk.pump(0),2)
    assert.equal(desk.pump(50),52)
    assert.equal(desk.trialDeck(),null)
    assert.deepEqual(desk.save(),fall)
    assert.ok(desk.cancel())
    assert.equal(desk.pump(1),0)
    assert.equal(desk.fixedDecks(),mask)
    assert.deepEqual(v,paused)
    assert.deepEqual(desk.tiles,tiles)

    function publish() {
        assert.equal(desk.shiftDeck(...args),2)
        assert.equal(desk.pump(480),482)
        assert.equal(desk.pump(bits.length-480),1)
        assert.equal(desk.fixedDecks(),0)
        assert.equal(desk.shiftDeck(...args),0)
        const tag = desk.trialDeck()
        assert.deepEqual(desk.save(),landing)
        assert.deepEqual(desk.save(true),fall)
        assert.deepEqual(tag,edit)
    }
    publish()
    assert.equal(v[0],32)
    assert.equal(v[26],3)
    assert.equal(v[28],50)
    assert.deepEqual(desk.tiles,tiles)
    assert.ok(desk.command(Op.seek,37))
    assert.equal(v[33],3)
    assert.ok(desk.command(Op.seek,50))
    assert.equal(v[15],2)
    assert.equal(v[23],0)
    assert.ok(desk.command(Op.seek,1286))
    assert.deepEqual([...v.slice(0,3)],[1286,31,3])
    assert.ok(desk.command(Op.seek,37))
    assert.equal(desk.retry(4),2)
    assert.equal(desk.pump(bits.length),1)
    assert.equal(v[26],4)
    assert.deepEqual(desk.trialDeck(),edit)
    assert.deepEqual(desk.save(true),fall)
    assert.ok(desk.command(Op.discard))
    assert.equal(desk.trialDeck(),null)
    assert.deepEqual(desk.save(),fall)
    assert.deepEqual(v,paused)
    assert.deepEqual(desk.tiles,tiles)

    publish()
    assert.ok(desk.command(Op.keep))
    assert.equal(desk.trialDeck(),null)
    assert.deepEqual(desk.save(true),landing)
    // Apply the inverse after the scheduled replacement at this same input.
    assert.equal(desk.fixedDecks(),mask)
    assert.equal(desk.shiftDeck(32,2,150,50,0),2)
    assert.equal(desk.pump(bits.length),1)
    assert.ok(desk.command(Op.seek,33))
    assert.deepEqual(desk.tiles.slice(9,18),tiles.slice(9,18))
    assert.ok(desk.command(Op.discard))
    assert.deepEqual(desk.save(),landing)
    assert.equal(desk.prepare(missing),2)
    assert.equal(desk.pump(bits.length),1)
    // Deck 2 is still visible at zero, but removed before input zero.
    assert.equal(desk.tiles[9],2)
    assert.equal(desk.fixedDecks(),mask & ~(1<<2))
    assert.equal(desk.shiftDeck(0,2,1,0,0),0)
    assert.deepEqual(desk.save(),missing)
    assert.ok(desk.command(Op.restart,3))
    assert.equal(desk.fixedDecks(),0)
    assert.equal(desk.shiftDeck(0,2,1,0,0),0)
    desk.close()
    assert.equal(desk.fixedDecks(),0)
    assert.equal(desk.shiftDeck(...args),0)
    assert.equal(desk.trialDeck(),null)
}

async function testDeckBuffer() {
    const {instance:{exports:api}} = await WebAssembly.instantiate(wasm)
    api.__wasm_call_ctors()
    const id = api.yard_new()
    const ptr = api.blood_alloc(28,16) >>> 0
    assert.ok(id && ptr)
    assert.equal(api.yard_command(id,Op.seek,32),1)
    assert.equal(api.yard_shift_deck(id,31,2,-150,-50,0),0)
    assert.equal(api.yard_shift_deck(id,32,2,-150,-50,0),2)
    assert.equal(api.yard_pump(id,bits.length),1)
    const words = new Int32Array(api.memory.buffer,ptr,7).fill(-1)
    const untouched = words.slice()
    for (const length of [0,4,6]) {
        assert.equal(api.yard_trial_deck(id,ptr+4,length),0)
        assert.deepEqual(words,untouched)
    }
    assert.equal(api.yard_trial_deck(id,ptr+4,5),1)
    assert.deepEqual([...words],[-1,32,2,-150,-50,0,-1])
    api.yard_drop(id)
    api.blood_free(ptr,28)
}
await testDeckShift()
await testDeckBuffer()
console.log("Deck shift matched native landing, cancellation, retry, discard, keep and buffer guards")
