// Run after frames.py. Compare Wasm through the same adapter as the two panes.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {join} from "node:path"
import {createFlight} from "../flight.mjs"

const read = file => readFileSync(join(process.argv[2],file))
const flight = await createFlight(read("jump.wasm"))
const ids = new Map([[null,0n]])
const row = new Int32Array(40)
const camera = [1.1,0.56,1,16/9]

function reject(id,other,at,flags=0,pose=camera) {
    assert.equal(flight.paint(id,other,at,flags,pose,() => assert.fail("Unexpected draw")),false)
}

const packs = new Map()
for (const name of ["original","visual","trial"]) {
    const pack = read(name+".pack")
    packs.set(name,pack)
    const id = flight.load(pack,ids.get("original"))
    assert(id && ![...ids.values()].includes(id),name)
    ids.set(name,id)
}
packs.set("later",packs.get("trial"))
const trial = ids.get("trial")
const discarded = flight.later(trial)
assert(discarded && ![...ids.values()].includes(discarded))
flight.drop(discarded)
const later = flight.later(trial)
assert(later && later !== discarded && ![...ids.values()].includes(later))
ids.set("later",later)
for (const bad of [0n,discarded,later]) assert.equal(flight.later(bad),0n)
assert(!flight.read(discarded,1,row))

for (const [name,end] of [["original",180],["visual",180],["trial",98],["later",180]]) {
    const id = ids.get(name), pack = packs.get(name)
    assert(read(name+".gscn").equals(flight.recording(id)),name)
    const rgba = Buffer.from(pack.subarray(44,44+4096))
    for (let i=3; i<rgba.length; i+=4) rgba[i] = 255
    assert(rgba.equals(flight.texture(id)),name)

    // Seek backwards so an accidentally forward-only cursor cannot pass.
    const expected = read(name+".rows")
    assert.equal(expected.length,(end+1)*row.byteLength)
    for (let at=end; at>=0; at--) {
        assert(flight.read(id,at,row),name+" "+at)
        assert(expected.subarray(at*160,(at+1)*160).equals(Buffer.from(row.buffer)),name+" "+at)
    }
    assert(!flight.read(id,end+1,row))
    reject(id,0n,end+1)
}

const cases = JSON.parse(read("frames.json"))
function compare(index) {
    const [name,other,at,flags,pose] = cases[index]
    const expected = read(`frame-${index}.f32`)
    const label = `${name} boundary ${at} flags ${flags}`
    let calls = 0
    assert(flight.paint(ids.get(name),ids.get(other),at,flags,pose,(vertices,n) => {
        calls++
        assert.equal((32+10*n)*4,expected.length,label)
        for (let i=0; i<32+10*n; i++) {
            const want = expected.readFloatLE(4*i), got = vertices[i]
            if (!Number.isFinite(want) || !Number.isFinite(got) || Math.abs(got-want) > 1e-5+1e-6*Math.abs(want))
                assert.fail(`${label} word ${i}: expected ${want}, got ${got}`)
        }
    }),label)
    assert.equal(calls,1)
}

for (const index of cases.keys()) compare(index)
const original = ids.get("original"), stale = ids.get("visual")
flight.drop(stale)
const pack = read("original.pack")
const unsupported = Buffer.from(pack)
unsupported.write("FWA2")
for (const bad of [pack.subarray(0,-4),pack.subarray(1),unsupported,read("beacon.pack")])
    assert.equal(flight.load(bad,original),0n)
assert.equal(flight.load(pack,stale),0n)
assert(!flight.read(stale,1,row))
assert.throws(() => flight.recording(stale))
assert.throws(() => flight.texture(stale))
reject(stale,0n,1)
reject(original,stale,1)
reject(original,original,1)
reject(original,0n,1,8)
reject(original,0n,1,0,[0,0,NaN,1])
flight.drop(trial)
assert.equal(flight.later(trial),0n)
assert(read("later.gscn").equals(flight.recording(later)))
flight.drop(later)
assert(read("original.gscn").equals(flight.recording(original)))
assert(flight.read(original,1,row))
assert(read("original.rows").subarray(160,320).equals(Buffer.from(row.buffer)))
compare(cases.findIndex(([name,other,at]) => name === "original" && other === null && at === 1))
flight.drop(original)
console.log(`Wasm matches native at 642 boundaries and ${cases.length} frames. Rejected loads preserve the original.`)
