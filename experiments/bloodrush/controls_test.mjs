// node controls_test.mjs path/to/rush.wasm
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {test} from "node:test"
import {loadArena} from "./bridge.mjs"
import {makeInputs} from "./controls.mjs"

const wasm = readFileSync(process.argv[2], "base64")
const forward = 1, jump = 16, fire = 32

async function session() {
    const game = await loadArena(wasm)
    const commands = [], states = [], sounds = []
    // The adapter reuses both objects. Capture each command before step returns.
    const step = game.step
    game.step = command => {
        commands.push({...command})
        states.push({...step(command)})
        return game.info
    }
    const input = makeInputs(game, (tick, cues) => sounds.push([tick, cues]))
    input.resume(0)
    return {game, input, commands, states, sounds}
}

test("a 350 ms delay retains all 21 ticks and drains at most eight per pump", async () => {
    const {input, states} = await session()
    for (const [count, tick] of [[8,8], [8,16], [5,21], [0,21]]) {
        assert.equal(input.pump(350), count)
        assert.equal(states.length, tick)
        assert.equal(states.at(-1).tick, tick)
    }
})

test("resume includes overdue ticks and fractional time on the sound clock", async () => {
    const {game, input} = await session()
    assert.equal(input.pump(355), 8)
    assert.equal(game.audioTick(), 21.3)
    input.resume(2000)
    assert.equal(input.pump(2000), 8)
    assert.equal(input.pump(2000), 5)
    assert.equal(game.audioTick(), 21.3)
    assert.ok(game.branch(12))
    assert.equal(game.audioTick(), 12)
})

test("new input cannot affect the 18 overdue ticks", async () => {
    const {input, commands, states, sounds} = await session()
    input.send(300, {buttons:fire, turn:200})
    for (const n of [8, 8, 3]) assert.equal(input.pump(317), n)
    for (const c of commands.slice(0, 18)) assert.deepEqual([c.buttons, c.turn], [0, 0])
    assert.deepEqual([commands[18].buttons, commands[18].turn], [fire, 200])
    assert.ok(states[18].fired)
    assert.deepEqual(sounds, [[19, states[18].cues]])
})

for (const [name, button] of [["fire", fire], ["jump", jump]]) {
    test("short " + name + " tap survives for exactly one tick", async () => {
        const {input, commands, states} = await session()
        input.send(2, {buttons:button})
        input.send(5, {buttons:0})
        input.pump(34)
        assert.deepEqual(commands.map(c => c.buttons), [button, 0])
        assert.ok(button === jump ? states[0].y > 0 : states[0].fired)
    })

    for (const timing of ["already applied", "still queued"]) {
        test(`moving then releasing held ${name} adds no press (first press ${timing})`, async () => {
            const {input, commands} = await session()
            input.send(2, {buttons:button})
            if (timing === "already applied") input.pump(17)
            input.send(20, {buttons:button | forward})
            input.send(22, {buttons:forward})
            input.pump(50)
            assert.deepEqual(commands.map(c => c.buttons), [button, forward, forward])
        })
    }
}

test("reset discards held controls and future changes", async () => {
    const {game, input, commands, sounds} = await session()
    input.send(0, {buttons:forward, arrows:2})
    input.pump(17)
    input.send(50, {buttons:fire, turn:100, weapon:2})
    game.reset()
    input.reset()
    input.resume(500)
    assert.equal(input.pump(600), 6)
    const idle = await session()
    idle.input.pump(100)
    assert.deepEqual(commands.slice(1), idle.commands)
    assert.deepEqual(sounds, [])
})

test("frame partitions preserve every command, Wasm snapshot and sound cue", async () => {
    async function run(frames) {
        const {input, commands, states, sounds} = await session()
        const events = [
            [5, {buttons:forward}], [24, {buttons:forward | jump}], [28, {buttons:forward}],
            [73, {turn:100, look:40}], [80, {turn:-30}], [100, {arrows:2}],
            [176, {buttons:fire}], [180, {buttons:0}], [215, {arrows:0}]
        ]
        for (const ms of frames) {
            while (events.length && events[0][0] <= ms) input.send(...events.shift())
            input.pump(ms)
        }
        assert.equal(states.length, 24)
        assert.ok(sounds.length > 0)
        return {commands, states, sounds}
    }
    const smooth = await run(Array.from({length:40}, (_, i) => (i+1)*10))
    assert.deepEqual(await run([400, 400, 400]), smooth)
})

test("retuning leaves the selected pose, recording and partial tick intact", async () => {
    const {game, input} = await session()
    input.send(0, {buttons:forward, speed:850})
    assert.equal(input.pump(125), 7)
    assert.equal(game.watch(2).tick, 2)
    const selected = {...game.info}, tape = game.save()
    function unchanged() {
        assert.deepEqual(game.info, selected)
        assert.deepEqual(game.read(), selected)
        assert.deepEqual(game.save(), tape)
        assert.equal(game.audioTick(), 7.5)
    }

    // Wasm would truncate the fractional tick to a valid command.
    assert.equal(game.retune(0, 3.5, 0, 400), null)
    assert.equal(game.retune(0, 2**32, 0, 400), null)
    assert.equal(game.tuning(0, 3.5), null)
    assert.deepEqual(game.tuning(0, 3), {speed:850, damage:25})
    unchanged()
    const trial = game.retune(0, 3, 0, 400)
    assert.notEqual(trial.info, game.info)
    assert.equal(trial.watch(7).speed, 850)
    assert.equal(trial.scrub(7).speed, 400)
    assert.equal(trial.compare().input, 3)
    assert.notDeepEqual(trial.save(), tape)
    trial.draw({draw() {}}, 16/9)
    unchanged()
    trial.dispose()
    const another = game.retune(0, 3, 0, 900)
    trial.dispose()
    assert.equal(trial.watch(2), null)
    assert.equal(trial.compare(), null)
    assert.throws(() => trial.save(), /unavailable/)
    assert.equal(another.scrub(7).speed, 900)
    another.dispose()
    unchanged()
    assert.equal(game.watch(-1).tick, 7)
    assert.equal(input.pump(134), 1)
})

test("routing uses the selected run and pose, even for a trial without its own clips", async () => {
    const {game, input} = await session()
    const start = game.route(7)
    assert.deepEqual(start,[181/256,181/256])
    input.send(0,{buttons:forward})
    for (let i=1;i<=5;i++) input.pump(i*100)
    const near = game.route(7)
    assert.ok(near[0] > start[0])
    const trial = game.retune(0,0,0,400)
    try {
        assert.equal(trial.scrub(30).tick,30)
        const slow = trial.route(7)
        assert.ok(slow[0] > start[0] && slow[0] < near[0])
        assert.deepEqual(trial.route(3),slow)
        assert.deepEqual(trial.route(4),slow)
        assert.deepEqual(trial.route(5),[1,1])
        assert.deepEqual(game.route(7),near)
        assert.equal(trial.watch(30).tick,30)
        assert.deepEqual(trial.route(7),near)
        assert.equal(trial.watch(0).tick,0)
        assert.deepEqual(trial.route(7),start)
    } finally {
        trial.dispose()
    }
    assert.throws(()=>trial.route(7), /unavailable/)
    game.reset()
    assert.deepEqual(game.route(7),start)
})
