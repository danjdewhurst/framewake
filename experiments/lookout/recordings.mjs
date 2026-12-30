// Compare every selected observation with the original game in a different
// Wasm instance. Repeat the checks after drawing and picking at each tick.
import {checkScene} from "./landmarks.mjs"
import assert from "node:assert/strict"
import {readFileSync, writeFileSync} from "node:fs"
import {join} from "node:path"
import {createHash} from "node:crypto"

const root = process.argv[2]
const reference = process.argv[3] || root
async function load(where, name) {
    const {instance:{exports:api}} = await WebAssembly.instantiate(readFileSync(join(where,name+".wasm")))
    api.__wasm_call_ctors()
    return api
}
function reserve(api,words) {
    const ptr = api.blood_alloc(4*words,16)>>>0
    assert(ptr)
    return ptr
}
function bytes(api,ptr,words) {
    return Buffer.from(new Uint8Array(api.memory.buffer,ptr,4*words))
}
// Golden observations from the unmodified players at 1b1ddfd. Matching
// today's game alone would let an accidental change to both paths pass.
const recorded = [
    "5341e6b2646979a70e57653007a1f310169421ec9bdd9f1a5648f75ade005af1",
    "a65d0df3f96d3fe6e734dd6c7036723037321f8703425e523c2dd0e175b4db69",
    "e8c81919d171a9835461848e4b690249eb58608538e3d81ddda4c773b452a7e1",
]
const l = await load(root,"look")
const words = 32+10*8192
const data = reserve(l,words)
const state = reserve(l,64)
assert.equal(l.look_open(3),0n)
for (const source of [0,1,2]) {
    const id = l.look_open(source)
    assert(id)
    const n = l.look_end(source)
    const game = source === 1 ? await load(reference,"gantry") :
                 source === 2 ? await load(reference,"bloodrush") : null
    const original = source === 1 ? game.yard_new() : source === 2 ? game.rush_open() : 0n
    const ptr = game ? reserve(game,64+207) : 0
    const fields = source === 2 ? 30 : 64
    if (source === 1) assert(game.yard_command(original,4,4))
    if (source === 2) {
        assert.equal(game.rush_elapsed(original,6_816_666_667n),409)
        for (let i=0;i<409;i++) assert(game.rush_step(original,0,0,0,0,850,25)>=0)
    }
    const stream = []
    for (let t=0;t<=n;t++) {
        assert(l.look_seek(id,t))
        assert(l.look_state(id,state,64))
        if (source === 1) {
            assert(game.yard_command(original,1,t))
            assert(game.yard_view(original,ptr,64,ptr+256,207))
        } else if (source === 2) {
            assert(game.rush_scrub(original,t))
            assert(game.rush_read(original,ptr,fields))
        }
        const expected = game ? bytes(game,ptr,fields) : Buffer.alloc(fields*4)
        assert.deepEqual(bytes(l,state,fields),expected,"before draw at "+t)
        stream.push(expected)
        const aspect = t%3 ? 16/9 : 9/16
        const count = l.look_frame(id,aspect,t%2,.96,data,words)
        assert(source ? count>0 && count%3===0 : count===0)
        if (game) {
            const originalView = new Int32Array(game.memory.buffer,ptr,source === 1 ? 64+207 : fields)
            const frame = new Float32Array(l.memory.buffer,data,32+10*count)
            checkScene(source,originalView,frame,aspect,t%2,(x,y)=>l.look_pick(id,aspect,t%2,.96,x,y))
            l.look_clear(id)
        } else assert.equal(l.look_pick(id,aspect,t%2,.96,0,0),0)
        assert(l.look_state(id,state,64))
        assert.deepEqual(bytes(l,state,fields),expected,"after draw at "+t)
    }
    assert(!l.look_seek(id,n+1))
    assert.equal(l.look_frame(id,0,0,.96,data,words),-1)
    assert.equal(l.look_frame(id,1,0,.96,data,31),-1)
    assert.equal(l.look_pick(id,1,0,.96,NaN,0),-1)
    for (let t=n;t>=0;t--) {
        assert(l.look_seek(id,t))
        assert(l.look_state(id,state,64))
        assert.deepEqual(bytes(l,state,fields),stream[t],"reverse at "+t)
    }
    const trace = Buffer.concat(stream)
    const hash = createHash("sha256").update(trace).digest("hex")
    assert.equal(hash,recorded[source])
    console.log("Source",source,"boundaries 0.."+n,fields,"words",hash)
    writeFileSync(join(root,source+".trace"),trace)
    if (source === 1) game.yard_drop(original)
    if (source === 2) game.rush_drop(original)
    l.look_drop(id)
    assert(!l.look_seek(id,0))
}
