import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {join} from "node:path"
import {createDeck, PACK_BYTES} from "./deck.mjs"

const root = process.argv[2], poses = JSON.parse(process.argv[3])
const read = file => readFileSync(join(root,file))
const deck = await createDeck(read("deck.wasm"))
assert.equal(deck.prepare(poses[0]),0)
assert.equal(deck.texture,null)
for (const name of ["original","visual","trial","beacon"]) {
    const pack = read(name+".pack")
    assert(deck.open(pack))
    assert.equal(deck.frame,null)
    assert.equal(deck.prepare([0,0,0,1]),0)
    assert.equal(deck.frame,null)
    const texture = read(name+".rgba")
    assert(texture.equals(deck.texture))
    for (const [i,pose] of poses.entries()) {
        const n = deck.prepare(pose)
        assert(n > 0)
        assert.equal(deck.frame.length,32+10*n)
        const expected = read(name+"."+i)
        assert(expected.equals(Buffer.from(deck.frame.buffer,deck.frame.byteOffset,4*(32+10*n))),
               name+" frame "+i)
    }
    const bad = Buffer.from(pack)
    bad.writeInt32LE(-1,1036*4)
    const version = Buffer.from(pack)
    version[3]++
    for (const data of [null,new Uint8Array(),new Uint8Array(PACK_BYTES+4),
                        pack.subarray(1),pack.subarray(4),bad,version]) {
        const submitted = deck.frame.slice()
        assert.equal(deck.open(data),false)
        assert.deepEqual(deck.frame,submitted)
        assert(texture.equals(deck.texture))
        const n = deck.prepare(poses[0])
        assert(read(name+".0").equals(Buffer.from(deck.frame.buffer,deck.frame.byteOffset,4*(32+10*n))))
    }
    const before = deck.frame.slice()
    const other = read(name === "beacon" ? "original.pack" : "beacon.pack")
    assert.throws(() => deck.open(other,() => { throw Error("GPU failure") }),/GPU failure/)
    assert(texture.equals(deck.texture))
    assert.deepEqual(deck.frame,before)
    for (const badPose of [null,undefined,[0,1,2],[null,0,1,1],[0,false,1,1],["0",0,1,1],
                           [0,0,NaN,1],[0,0,1,Infinity],[0,0,1,1e100],[,0,1,1]]) {
        assert.equal(deck.prepare(badPose),0)
        assert.deepEqual(deck.frame,before)
    }
    assert(deck.prepare(new Float32Array(poses[0])))
}
deck.close()
deck.close()
assert(!deck.open(read("original.pack")) && !deck.prepare(poses[0]))
assert.equal(deck.frame,null)
assert.equal(deck.texture,null)
console.log("Native and Wasm streams and texels match. Invalid loads preserve the active view.")
