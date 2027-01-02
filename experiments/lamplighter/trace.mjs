// Play the recording and a run of random inputs in Wasm. Check the rules and
// write every number of every tick, for verify.py to compare with Linux.
import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {readFileSync, writeFileSync} from "node:fs"

const [,,wasm,pack,target,report,rig,model] = process.argv
const {instance:{exports:a}} = await WebAssembly.instantiate(readFileSync(wasm))
a.__wasm_call_ctors()
const bytes = readFileSync(pack)
const NUMBERS = 18*12+8
const from = a.blood_alloc(bytes.length,16)>>>0
const info = a.blood_alloc(256,16)>>>0, pose = a.blood_alloc(8*NUMBERS,16)>>>0
const words = 32+10*23040, frame = a.blood_alloc(4*words,16)>>>0
const body = 3*JSON.parse(readFileSync(report)).character.triangles
const put = data => new Uint8Array(a.memory.buffer,from,bytes.length).set(data)
put(bytes)
const id = a.lamp_open(from,bytes.length)
assert(id)
function look() {
    assert(a.lamp_read(id,info,64))
    const ints = Buffer.from(new Uint8Array(a.memory.buffer,info,256))
    assert.equal(a.lamp_pose(id,pose,NUMBERS),NUMBERS)
    return Buffer.concat([ints,Buffer.from(new Uint8Array(a.memory.buffer,pose,8*NUMBERS))])
}
const word = (row,i) => row.readInt32LE(4*i)

// Two thirds of the run hold a key, and some of it taps the others.
let seed = 720
const random = n => { seed = (Math.imul(seed,1664525)+1013904223)>>>0; return Math.floor(seed/2**32*n) }
assert(a.lamp_seek(id,0,300))
const inputs = []
for (let way=0;inputs.length<3300;) {
    if (!random(24)) way = [0,1,2,2,5,6][random(6)]
    inputs.push(way | (random(50) ? 0 : 8) | (random(40) ? 0 : 16))
}
for (const input of inputs) assert(a.lamp_drive(id,input))
assert(!a.lamp_drive(id,0))
assert.equal(a.lamp_end(id,1),3600)
const takes = []
// The street and the joints each have a share of a frame.
let street = 0, bones = 0
let leaps = 0, lit = 0
for (const take of [0,1]) {
    const end = a.lamp_end(id,take), rows = []
    let events = 0
    for (let t=0;t<=end;t++) {
        assert(a.lamp_seek(id,take,t))
        const row = look()
        rows.push(row)
        const x = word(row,3)
        assert(Math.abs(x)<=342000)
        if (t) {
            const was = word(rows[t-1],3), air = word(rows[t-1],9)>0
            // Only a leap is ever over the water, and it always gets across.
            if (x>162000 && x<198000) assert(air,"stands in the water at "+t)
            if (x>162000 && x<198000 && was<=162000) leaps++
            assert(word(row,32)>=events)
            for (let n=0;n<word(row,32)-events;n++) assert.equal(word(row,33+3*n),t,"an event of another tick")
        }
        events = word(row,32)
        lit |= word(row,7)
        let weight = 0
        for (let i=0;i<3;i++) weight += word(row,14+4*i)
        assert.equal(weight,1000)
        for (const yaw of [-1.1,0,1.1]) {
            const bare = a.lamp_frame(id,16/9,yaw,.5,0,frame,words), all = a.lamp_frame(id,16/9,yaw,.5,1,frame,words)
            assert(bare>body && all>bare)
            street = Math.max(street,bare-body)
            bones = Math.max(bones,all-bare)
        }
    }
    // Back again, and then in leaps. The same tick is the same in every way.
    for (let t=end;t>=0;t--) { assert(a.lamp_seek(id,take,t)); assert(look().equals(rows[t]),"backwards at "+t) }
    for (let n=0;n<500;n++) {
        const t = random(end+1)
        assert(a.lamp_seek(id,take,t))
        assert(a.lamp_frame(id,16/9,.3,.2,n%2,frame,words)>0)
        assert(look().equals(rows[t]),"at "+t)
    }
    takes.push(rows)
}
assert(street<=6144 && bones<=72*18, street+" and "+bones)
assert(leaps>2 && lit === 15)
for (let t=0;t<=300;t++) assert(takes[0][t].subarray(12,40).equals(takes[1][t].subarray(12,40)),"the runs part before tick 300")

// A clip on its own changes nothing but the pose.
assert(a.lamp_seek(id,1,77))
for (let clip=0;clip<5;clip++) { assert(a.lamp_preview(id,clip,9)); look() }
assert(!a.lamp_preview(id,5,0))
assert(a.lamp_preview(id,-1,0))
assert(look().equals(takes[1][77]))

// A damaged character is refused with a reason, and the run is still there.
for (const at of [0,5,20,400,bytes.length>>1,bytes.length-1]) {
    const bad = Buffer.from(bytes)
    bad[at] ^= 64
    put(bad)
    assert(!a.lamp_swap(id,from,bytes.length))
    assert(a.lamp_why(from,bytes.length,frame,1024)>0)
    assert.equal(a.lamp_open(from,bytes.length),0n)
}
assert(look().equals(takes[1][77]))
put(bytes)
assert(a.lamp_swap(id,from,bytes.length))
assert(a.lamp_seek(id,1,77))
assert(look().equals(takes[1][77]))
// Going on from tick 77 drops what came after it in this run only.
assert(a.lamp_drive(id,0))
assert.equal(a.lamp_end(id,1),78)
assert.equal(a.lamp_end(id,0),takes[0].length-1)

// The most crowded street: an idle clip and a greeting that both land in
// every tick, on top of each other. Every frame still has its room.
{
    const glb = readFileSync(model), size = glb.readUInt32LE(12)
    const doc = JSON.parse(glb.subarray(20,20+size))
    for (const clip of doc.animations) {
        if (clip.name === "idle" || clip.name === "greet") clip.extras.fw_marks = Array.from({length:32},(_,i)=>[i,i%2 ? 5 : 4]).flat()
    }
    let text = Buffer.from(JSON.stringify(doc))
    text = Buffer.concat([text,Buffer.alloc((4-text.length%4)%4,32)])
    const top = Buffer.from(glb.subarray(0,20)), rest = glb.subarray(20+size)
    top.writeUInt32LE(20+text.length+rest.length,8)
    top.writeUInt32LE(text.length,12)
    writeFileSync(target+".glb",Buffer.concat([top,text,rest]))
    execFileSync(rig,["build",target+".glb",target+".fwc"])
    const crowd = readFileSync(target+".fwc"), at = a.blood_alloc(crowd.length,16)>>>0
    new Uint8Array(a.memory.buffer,at,crowd.length).set(crowd)
    assert(a.lamp_swap(id,at,crowd.length))
    assert(a.lamp_seek(id,0,0))
    let most = 0
    for (let t=0;t<60;t++) {
        assert(a.lamp_drive(id,t ? 0 : 8))
        for (const yaw of [-1.1,-.6,0,.6,1.1]) for (const near of [0,1]) {
            const n = a.lamp_frame(id,16/9,yaw,near,1,frame,words)
            assert(n>0)
            most = Math.max(most,a.lamp_frame(id,16/9,yaw,near,0,frame,words)-body)
        }
    }
    assert(a.lamp_read(id,info,64) && new Int32Array(a.memory.buffer,info,64)[32]>50)
    assert(most>street && most<=6144, most+" corners in a crowded street")
    console.log(`With a mark in every tick it takes ${most}.`)
}
a.lamp_drop(id)
assert(!a.lamp_seek(id,0,0))
const head = Buffer.alloc(8)
head.writeInt32LE(300,0)
head.writeInt32LE(inputs.length,4)
writeFileSync(target,Buffer.concat([head,Buffer.from(inputs),...takes.flat()]))
console.log(`The street takes at most ${street} corners of 6144, and 18 joints ${bones}.`)
console.log(`Wasm: ${takes[0].length} and ${takes[1].length} ticks, forwards, backwards and in random order. ${leaps} leaps over the water.`)
