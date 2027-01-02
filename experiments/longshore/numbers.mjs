// The Wasm module gives every number that numbers.c wrote. Then each camera plays
// again with late, lost and damaged packs and with seeks, and the game stays the
// same at every tick.
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"

const [,,module,level,list] = process.argv
const expected = readFileSync(list,"utf8").trim().split("\n").map(line => line.split(" "))
const env = new Proxy({},{get: (_,name) => () => { throw Error(String(name)+" needs a device") }})
const a = (await WebAssembly.instantiate(readFileSync(module),{env})).instance.exports
a.__wasm_call_ctors()
const data = a.blood_alloc(512,16)>>>0
const file = name => new Uint8Array(readFileSync(`${level}/${name}.pack`))
function lend(bytes,call) {
    const at = a.blood_alloc(Math.max(1,bytes.length),16)>>>0
    assert(at)
    new Uint8Array(a.memory.buffer,at,bytes.length).set(bytes)
    try { return call(at,bytes.length) } finally { a.blood_free(at,Math.max(1,bytes.length)) }
}
const map = file("map"), take = file("take"), packs = Array.from({length:96},(_,i) => file(i))
const open = route => {
    const id = lend(map,(m,n) => lend(take,(t,k) => a.shore_open(m,n,t,k,960,540,0)))
    assert(id && a.shore_look(id,route,.1,0,7,1000))
    return id
}
const read = id => { assert(a.shore_read(id,data,40)); return new Int32Array(a.memory.buffer,data,40).slice() }
const sums = id => { assert(a.shore_sums(id,data,2)); return Array.from(new BigUint64Array(a.memory.buffer,data,2),n => n.toString(16).padStart(16,"0")) }
const give = (id,i,bytes) => lend(bytes,(p,n) => a.shore_give(id,i,p,n,data,256))

const game = new Map()
let n = 0, end
for (let route=0;route<4;route++) {
    const id = open(route)
    end = read(id)[2]
    for (let tick=0;tick<=end;tick+=20) {
        assert(a.shore_play(id,tick) && a.shore_run(id,20) && a.shore_plan(id))
        for (let i;(i=a.shore_ask(id))>=0;) { assert.equal(give(id,i,packs[i]),1); assert(a.shore_plan(id)) }
        assert(a.shore_run(id,20) && a.shore_write(id))
        const now = sums(id)
        assert.deepEqual(now,expected[n++],`camera ${route}, tick ${tick}`)
        // Every camera sees the same game.
        if (route) assert.equal(now[0],game.get(tick))
        else game.set(tick,now[0])
    }
    assert(a.shore_close(id))
}
assert.equal(n,expected.length)
console.log(`Linux and Wasm have the same ${n} frames bit by bit, and all four cameras see the same game.`)

let seed = 7, waits = 0, holes = 0, seeks = 0, damaged = 0, seen = 0
const random = most => ((seed = (Math.imul(seed,1664525)+1013904223)>>>0)>>>8)%most
for (let route=0;route<4;route++) {
    const id = open(route), flying = []
    a.shore_play(id,end)
    for (let frame=0;;frame++) {
        assert(frame < 40000)
        if (!random(400) && seeks < 10*(route+1)) { seeks++; assert(a.shore_seek(id,20*random(Math.floor(end*3/80)))) }
        assert(a.shore_plan(id))
        for (let i;(i=a.shore_ask(id))>=0;) flying.push([i,frame+1+random(random(20) ? 40 : 300)])
        for (let k=flying.length-1;k>=0;k--) {
            const [i,at] = flying[k]
            if (at > frame) continue
            flying.splice(k,1)
            let bytes = packs[i]
            const wrong = !random(25)
            if (wrong) { damaged++; bytes = random(2) ? new Uint8Array(0) : bytes.slice(); if (bytes.length) bytes[random(bytes.length)] ^= 1 }
            assert.equal(give(id,i,bytes),wrong ? 3 : 1)
        }
        if (frame%500 === 0) assert(a.shore_retry(id))
        // Stop at the ticks that are known.
        let now = read(id)
        assert(a.shore_run(id,Math.min(4,20-now[0]%20)))
        now = read(id)
        assert(now[4] < 0 && now[7] <= 1310720)
        waits += now[3]
        if (now[0]%20 === 0) { assert.equal(sums(id)[0],game.get(now[0])); seen++ }
        if (frame%50 === 0) { assert(a.shore_write(id)); holes += read(id)[15] > 0 }
        if (now[0] === end) break
        if (now[0] === now[1]) assert(a.shore_play(id,end))
    }
    assert(a.shore_close(id))
}
assert(waits && holes && damaged && seeks > 10)
console.log(`The same game again with ${damaged} lost or damaged packs, ${seeks} seeks and ${waits} frames of waiting: ${seen} checks.`)
