// The Wasm module gives every number that numbers.c wrote, also backwards and
// in leaps. It has no device here either.
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"

const [,,module,list] = process.argv
const expected = readFileSync(list,"utf8").trim().split("\n")
const env = new Proxy({},{get: (_,name) => () => { throw Error(String(name)+" needs a device") }})
const a = (await WebAssembly.instantiate(readFileSync(module),{env})).instance.exports
a.__wasm_call_ctors()
const data = a.blood_alloc(80,16)>>>0
assert(data)
let n = 0, leaps = 0, seed = 1
const random = most => (seed = Math.imul(seed,48271)>>>0)%most
for (let game=0;game<2;game++) {
    const id = a.cinders_open(game,640,360)
    assert(id)
    const sum = (take,t) => { assert(a.cinders_seek(id,take,t)); assert(a.cinders_write(id,.2)); const sum = a.cinders_sum(id); assert(sum); return BigInt.asUintN(64,sum).toString(16).padStart(16,"0") }
    for (let limit=0;limit<2;limit++) {
        assert(a.cinders_values(id,limit+1,data,18) && a.cinders_tune(id,data,18))
        for (let take=0;take<2;take++) {
            assert(a.cinders_seek(id,take,0) && a.cinders_read(id,data,20))
            const end = new Int32Array(a.memory.buffer,data,20)[2], step = limit ? 7 : 1, rows = []
            for (let t=0;t<=end;t+=step) {
                rows.push(sum(take,t))
                assert.equal(rows.at(-1),expected[n++],`game ${game}, take ${take}, tick ${t}`)
            }
            for (let i=rows.length-1;i>=0;i--) assert.equal(sum(take,i*step),rows[i])
            for (let k=0;k<(limit?30:300);k++) { const i = random(rows.length); assert.equal(sum(take,i*step),rows[i]); leaps++ }
        }
    }
    assert(a.cinders_close(id) && !a.cinders_close(id))
}
assert.equal(n,expected.length)
console.log(`Linux and Wasm have the same ${n} ticks bit by bit: the game, every particle and every word of its frame. Wasm gives them again backwards, and for ${leaps} leaps.`)
