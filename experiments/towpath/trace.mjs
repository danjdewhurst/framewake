// Play the recording and a run of random inputs in Wasm, with the correction on
// and off. Measure feet and hands, and try maps that are no good. Write every
// number of every tick, for verify.py to compare with Linux.
import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {readFileSync, writeFileSync} from "node:fs"

const [,,wasm,dir,target,model] = process.argv
const {instance:{exports:a}} = await WebAssembly.instantiate(readFileSync(wasm))
a.__wasm_call_ctors()
const files = ["lamplighter.fwc","ferryman.fwc","ferryman.json"].map(f=>readFileSync(dir+"/"+f))
const room = 65536, NUMBERS = 12*(18+20)+8
const info = a.blood_alloc(320,16)>>>0, pose = a.blood_alloc(8*NUMBERS,16)>>>0, text = a.blood_alloc(room,16)>>>0
const words = 32+10*(2*(12288+72*32)+9216), frame = a.blood_alloc(4*words,16)>>>0
function lend(list,use) {
    const at = list.flatMap(data=>{
        const p = a.blood_alloc(Math.max(data.length,1),16)>>>0
        new Uint8Array(a.memory.buffer,p,data.length).set(data)
        return [p,data.length]
    })
    const out = use(...at)
    for (let i=0;i<at.length;i+=2) a.blood_free(at[i],Math.max(at[i+1],1))
    return out
}
const said = n => new TextDecoder().decode(new Uint8Array(a.memory.buffer,text,n))
const id = lend(files,(...f)=>a.tow_open(...f))
assert(id)
// Everything that a game has, without what the picture measured.
const rules = row => Buffer.concat([0,1].map(lane=>Buffer.concat([row.subarray(64+128*lane,64+128*lane+28),row.subarray(64+128*lane+44,64+128*lane+128)])))
function look(run=id) {
    assert(a.tow_read(run,info,80))
    const ints = Buffer.from(new Uint8Array(a.memory.buffer,info,320))
    assert.equal(a.tow_pose(run,pose,NUMBERS),NUMBERS)
    const row = Buffer.concat([ints,Buffer.from(new Uint8Array(a.memory.buffer,pose,8*NUMBERS))])
    for (let i=0;i<NUMBERS;i++) assert(Number.isFinite(row.readDoubleLE(320+8*i)))
    return row
}
const word = (row,i) => row.readInt32LE(4*i)
const along = (row,lane,foot) => row.readDoubleLE(320+8*(lane ? 12*38+4+foot : 12*18+foot))

// Hold what the last roll gave, and greet now and then.
let seed = 451
const random = n => { seed = (Math.imul(seed,1664525)+1013904223)>>>0; return Math.floor(seed/2**32*n) }
assert(a.tow_seek(id,0,300))
const inputs = []
for (let way=0;inputs.length<3300;) {
    if (!random(40)) way = [0,1,1,3,4,4,5][random(7)]
    inputs.push(way | (random(60) ? 0 : 8))
}
for (const input of inputs) { look(); assert(a.tow_drive(id,input)) }
assert(!a.tow_drive(id,0))

// Another game that plays the same inputs without the correction, from its
// start. Nothing of the first one is in it. Both make each picture on the way.
const other = lend(files,(...f)=>a.tow_open(...f))
assert(other && a.tow_correct(other,0) && a.tow_seek(other,0,300))
for (const input of inputs) { look(other); assert(a.tow_drive(other,input)) }

const takes = []
const names = ["Lamplighter","Ferryman"]
for (const take of [0,1]) {
    const end = a.tow_end(id,take), both = []
    for (const on of [1,0]) {
        assert(a.tow_correct(id,on))
        const rows = []
        for (let t=0;t<=end;t++) { assert(a.tow_seek(id,take,t)); rows.push(look()) }
        // Back again, and then in leaps. The same tick is the same in every way.
        for (let t=end;t>=0;t-=3) { assert(a.tow_seek(id,take,t)); assert(look().equals(rows[t]),"backwards at "+t) }
        for (let n=0;n<300;n++) {
            const t = random(end+1)
            assert(a.tow_seek(id,take,t))
            for (const who of [0,1,2]) assert(a.tow_frame(id,16/9,random(63)/10,random(11)/10,who+8*(n%2),frame,words)>0)
            assert(look().equals(rows[t]),"at "+t)
        }
        both.push(rows)
    }
    // The correction changes the picture of a tick and nothing of the game.
    for (let t=0;t<=end;t++) {
        assert(rules(both[0][t]).equals(rules(both[1][t])),"another game at "+t)
        assert(a.tow_seek(other,take,t) && look(other).equals(both[1][t]),"another run at "+t)
    }
    takes.push(both)
}

// --- Drift ------------------------------------------------------------------
// A foot is down while its sole is less than half a millimetre off the ground.
// While it is down it should stay where it came down.
const LIMITS = {deep:.1, walk:1, run:1, any:10, hand:.01}
const worst = [1,0].map(()=>names.map(()=>({deep:0,walk:0,run:0,any:0,hand:0,held:0,short:0,down:0})))
takes.forEach((both)=>both.forEach((rows,off)=>{
    for (const lane of [0,1]) {
        const at = 16+32*lane, out = worst[off][lane], low = [null,null]
        rows.forEach((row,t)=>{
            const [speed,pace,holds,grasp] = [1,2,3,4].map(i=>word(row,at+i))
            for (const foot of [0,1]) {
                const gap = word(row,at+7+foot)/1000
                out.deep = Math.max(out.deep,-gap)
                // The mark of the corrected run tells when the clip has it down.
                if (word(both[0][t],at+7+foot)>500) { low[foot] = null; continue }
                const x = along(row,lane,foot), was = low[foot] ??= {from:x,to:x,steady:true}
                was.from = Math.min(was.from,x)
                was.to = Math.max(was.to,x)
                was.steady &&= t>0 && (pace === 1000 || pace === 999 || pace === 2000 || pace === 1999) && Math.abs(speed-word(rows[t-1],at+1))<2
                const slide = 1000*(was.to-was.from)
                out.down++
                out.any = Math.max(out.any,slide)
                if (was.steady) { const k = pace>1500 ? "run" : "walk"; out[k] = Math.max(out[k],slide) }
            }
            if (holds && grasp === 12) {
                out.held++
                if (word(row,at+10)) out.short = Math.max(out.short,word(row,at+10)/1000)
                else if (!off || !word(both[0][t],at+10)) out.hand = Math.max(out.hand,word(row,at+9)/1000)
            }
        })
    }
}))
for (const off of [0,1]) for (const lane of [0,1]) {
    const w = worst[off][lane]
    console.log(`${names[lane]}, correction ${off ? "off" : "on"}: a sole is at most ${w.deep.toFixed(2)} mm in the ground. Along the path a foot that is down slides ${w.walk.toFixed(1)} mm at a walk, ${w.run.toFixed(1)} mm at a run and ${w.any.toFixed(1)} mm when the speed changes. A hand is ${w.hand.toFixed(2)} mm from a handle in its reach.`)
    assert(w.down>1000 && w.held>200)
    if (!off) {
        for (const k in LIMITS) assert(w[k]<=LIMITS[k],names[lane]+" "+k+" "+w[k])
        assert(w.short>20,"no handle was too far")
    } else assert(w.deep>20 && w.hand>100)
}

// --- Maps -------------------------------------------------------------------
assert(a.tow_correct(id,1) && a.tow_seek(id,1,500))
const before = look(), map = JSON.parse(files[2])
const fit = m => { const n = lend([Buffer.from(typeof m === "string" ? m : JSON.stringify(m))],(at,size)=>a.tow_fit(id,at,size,text,room)); assert(n>=0); return said(n) }
const edit = change => { const m = structuredClone(map); change(m); return m }
const pair = (m,from) => m.joints.find(p=>p.from === from)
for (const [bad,why] of [
    ["not a map","not JSON"],[edit(m=>{ pair(m,"shin.L").to = "knee_l" }),"no joint knee_l"],[edit(m=>{ m.joints.pop() }),"foot.R"],
    [edit(m=>{ pair(m,"hand.L").to = "sole_l" }),"two pairs"],[edit(m=>{ [pair(m,"thigh.L").to,pair(m,"shin.L").to] = ["calf_l","thigh_l"] }),"hangs on the pair"],
    [edit(m=>{ pair(m,"head").to = "satchel" }),"head hangs on the pair chest and ribs, but satchel hangs on the pair hips and pelvis"],
    [edit(m=>{ m.limbs.push(m.limbs[0]) }),"shares joints"],
    [edit(m=>{ m.id = 2**32+9100 }),"at most"],[edit(m=>{ m.id = 9100 }),"ID of its own"],
    [edit(m=>{ m.clips = ["idle","walk"] }),"no clip run"],[edit(m=>{ m.scale = 9 }),"speed"],[edit(m=>{ pair(m,"hips").moves = false }),"hips changes its place"],
]) {
    const reason = fit(bad)
    assert(reason.includes(why),reason)
    assert(look().equals(before))
}
// Another map is another ferryman. The lamplighter and the first map stay.
a.tow_drop(other)
assert.equal(fit(edit(m=>{ for (const p of m.joints) p.aim = false })),"")
const fitted = look()
assert(!fitted.equals(before) && fitted.subarray(64,192).equals(before.subarray(64,192)))
assert.equal(fit(map),"")
assert(look().equals(before))
// A ferryman without a bone of the map is refused, and the old one stays.
const rename = (name,to) => {
    const glb = readFileSync(model), at = glb.indexOf(`"name":"${name}"`)
    assert(at>0 && name.length === to.length)
    glb.write(to,at+8)
    writeFileSync(target+".glb",glb)
    execFileSync(dir+"/rig",["build",target+".glb",target+".fwc"])
    const n = lend([readFileSync(target+".fwc")],(p,size)=>a.tow_swap(id,p,size,text,room))
    execFileSync("rm",[target+".glb",target+".fwc"])
    return said(n)
}
assert(rename("calf_l","shank_").includes("no joint calf_l"))
assert(look().equals(before))
// One that only has another name for a bone that nobody uses is welcome.
assert.equal(rename("satchel","handbag".slice(0,7)),"")
assert(look().equals(before))
for (const at of [0,5,20,400,files[1].length>>1,files[1].length-1]) {
    const bad = Buffer.from(files[1])
    bad[at] ^= 64
    assert(lend([bad],(p,size)=>a.tow_swap(id,p,size,text,room))>0)
    assert.equal(lend([files[0],bad,files[2]],(...f)=>a.tow_open(...f)),0n)
}
assert(look().equals(before))

// A clip on its own changes nothing but the poses.
for (let what=1;what<7;what++) { assert(a.tow_alone(id,what,9)); look() }
assert(!a.tow_alone(id,7,0) && a.tow_alone(id,0,0))
assert(look().equals(before))
// Going on from tick 500 drops what came after it in this run only.
assert(a.tow_drive(id,0))
assert.equal(a.tow_end(id,1),501)
assert.equal(a.tow_end(id,0),takes[0][0].length-1)
a.tow_drop(id)
assert(!a.tow_seek(id,0,0))

const head = Buffer.alloc(8)
head.writeInt32LE(300,0)
head.writeInt32LE(inputs.length,4)
writeFileSync(target,Buffer.concat([head,Buffer.from(inputs),...takes.flat(2)]))
console.log(`Wasm: ${takes[0][0].length} and ${takes[1][0].length} ticks, each with the correction on and off, forwards, backwards and in random order. The game is the same.`)
