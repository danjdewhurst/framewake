// Play the recording and a run of random inputs in Wasm. Work out from the files
// where each item has to be, and follow who has it. Then branch, save, load and
// bring files again. Write every number of every tick, for verify.py to compare
// with Linux.
import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {readFileSync, writeFileSync} from "node:fs"

const [,,wasm,dir,target,models] = process.argv
const {instance:{exports:a}} = await WebAssembly.instantiate(readFileSync(wasm))
a.__wasm_call_ctors()
const files = ["lamplighter.fwc","ferryman.fwc","lamplighter.sockets.json","ferryman.sockets.json","wares.json"].map(f=>readFileSync(dir+"/"+f))
const room = 65536, WORDS = 112, NOTE = 12, BONES = [18,20]
const NUMBERS = 2*14+12*(BONES[0]+BONES[1])+96, corners = 32+10*(2*12288+18432)
const [info,pose,text,notes,frame] = [4*WORDS,8*NUMBERS,room,4*NOTE*400,4*corners].map(n=>a.blood_alloc(n,16)>>>0)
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
const copy = (at,n) => Buffer.from(new Uint8Array(a.memory.buffer,at,n))
const open = list => lend(list,(...f)=>a.por_open(...f))
const id = open(files)
assert(id)
const start = open(files)
const save = run => { const n = a.por_save(run,text,room); assert(n>0); return copy(text,n) }
const load = (run,data) => Boolean(lend([data],(at,n)=>a.por_load(run,at,n)))
function log(run=id) {
    const n = a.por_log(run,notes,NOTE*400), all = copy(notes,4*NOTE*n)
    return Array.from({length:n},(_,i)=>Array.from({length:NOTE},(_,k)=>all.readInt32LE(4*(NOTE*i+k))))
}
// A tick: what the page shows, the last five notes, a save and all places.
function look(run=id) {
    assert(a.por_read(run,info,WORDS))
    const ints = copy(info,4*WORDS), told = Buffer.alloc(4*NOTE*5)
    const n = a.por_log(run,notes,NOTE*5)
    copy(notes,4*NOTE*n).copy(told)
    assert.equal(a.por_pose(run,pose,NUMBERS),NUMBERS)
    const row = Buffer.concat([ints,told,save(run),copy(pose,8*NUMBERS)])
    for (let i=0;i<NUMBERS;i++) assert(Number.isFinite(row.readDoubleLE(row.length-8*NUMBERS+8*i)))
    return row
}
const word = (row,i) => row.readInt32LE(4*i)
const size = look().length, POSE = size-8*NUMBERS
const items = row => { const out = []; for (let at=48;at<WORDS;at+=8) if (word(row,at+1)) out.push([0,1,2,3,4,5].map(i=>word(row,at+i))); return out }
const held = row => JSON.stringify(items(row))

// --- Where an item has to be --------------------------------------------------
// Twelve numbers: three axes and a place. All of this is apart from the engine.
const at12 = (row,i) => Array.from({length:12},(_,k)=>row.readDoubleLE(POSE+8*(i+k)))
const turned = (m,v) => [0,1,2].map(i=>m[i]*v[0]+m[3+i]*v[1]+m[6+i]*v[2])
const then = (m,b) => [0,3,6].flatMap(i=>turned(m,b.slice(i,i+3))).concat(turned(m,b.slice(9)).map((v,i)=>v+m[9+i]))
const back = m => { const r = [m[0],m[3],m[6],m[1],m[4],m[7],m[2],m[5],m[8],0,0,0]; return r.slice(0,9).concat(turned(r,m.slice(9)).map(v=>-v)) }
function spot({x=0,y=0,z=0,yaw=0,pitch=0,roll=0}) {
    const [[a,b],[c,d],[e,f]] = [yaw,pitch,roll].map(v=>[Math.sin(v*Math.PI/180),Math.cos(v*Math.PI/180)])
    const turn = [[b,0,-a,0,1,0,a,0,b],[1,0,0,0,d,c,0,-c,d],[f,e,0,-e,f,0,0,0,1]].map(r=>[...r,0,0,0])
    const m = then(then(turn[0],turn[1]),turn[2])
    return [...m.slice(0,9),x,y,z]
}
let held_by = files.slice(2).map(f=>JSON.parse(f))
const shown = run => { const n = a.por_files(run,text,0); const at = a.blood_alloc(n,16)>>>0; a.por_files(run,at,n); const out = JSON.parse(copy(at,n)); a.blood_free(at,n); return out }
const names = shown(id).porters.map(p=>p.joints)
assert.deepEqual(names.map(n=>n.length),BONES)
const unit = m => { // Axes of length one, as a joint of another size must not change an item.
    const long = v => { const n = Math.hypot(...v); return v.map(x=>x/n) }
    return [...long(m.slice(0,3)),...long(m.slice(3,6)),...long(m.slice(6,9)),...m.slice(9)]
}
function place(row,item,list) {
    const [,,kind,what,n,socket] = item, grip = back(spot(held_by[2].kinds.find(k=>k.id === kind)))
    // A peg or a stand does not move, so take it as it is.
    if (what<2) return at12(row,NUMBERS-96+12*item[0])
    if (what === 2) {
        const from = n*(14+12*BONES[0]), own = held_by[n].sockets.find(s=>s.id === socket)
        const joint = at12(row,from+12+12*names[n].indexOf(own.joint))
        return then(then(then(at12(row,from),unit(joint)),spot(own)),grip)
    }
    const on = list.find(i=>i[0] === n), hook = held_by[2].kinds.find(k=>k.id === on[2]).sockets.find(s=>s.id === socket)
    return then(then(place(row,on,list),spot(hook)),grip)
}
const seen = {ticks:0,far:0,turn:0,places:new Set(),paces:new Set()}
function check(row,settled) {
    const list = items(row)
    // Nobody has the same place twice, and the log says who had what.
    assert.equal(new Set(list.map(i=>JSON.stringify(i.slice(3)))).size,list.length)
    for (const item of list) {
        if (item[3]<2 || !settled(item,list)) continue
        const want = place(row,item,list), got = at12(row,NUMBERS-96+12*item[0])
        seen.far = Math.max(seen.far,1000*Math.hypot(...[9,10,11].map(i=>want[i]-got[i])))
        seen.turn = Math.max(seen.turn,...want.slice(0,9).map((v,i)=>Math.abs(v-got[i])))
        seen.ticks++
        seen.places.add(item[3] === 2 ? (item[4] ? "ferryman " : "lamplighter ")+item[5] : "on an item")
        if (item[3] === 2) seen.paces.add(item[4]+" "+Math.ceil(word(row,16+16*item[4]+3)/500))
    }
}

// --- Two takes --------------------------------------------------------------
let seed = 454
const random = n => { seed = (Math.imul(seed,1664525)+1013904223)>>>0; return Math.floor(seed/2**32*n) }
assert(a.por_seek(id,0,300))
const inputs = []
for (let way=0,who=0;inputs.length<3300;) {
    if (!random(45)) way = [0,1,2,1,2,5,6][random(7)]
    if (!random(140)) who = 1-who
    inputs.push(way|(random(6) ? 0 : 8*(1+random(5)))|64*who)
}
for (const input of inputs) { look(); assert(a.por_drive(id,input)) }
assert(!a.por_drive(id,0))
for (const bad of [3,48,56,128,1e6]) { assert(a.por_seek(id,1,500)); assert(!a.por_drive(id,bad)) }
// The refused inputs cut nothing off.
assert.equal(a.por_end(id,1),3600)

const takes = [], ends = [0,1].map(t=>a.por_end(id,t))
let trades = 0, nothing = 0
for (const take of [0,1]) {
    const rows = []
    for (let t=0;t<=ends[take];t++) { assert(a.por_seek(id,take,t)); rows.push(look()) }
    for (let t=ends[take];t>=0;t-=3) { assert(a.por_seek(id,take,t)); assert(look().equals(rows[t]),"backwards at "+t) }
    for (let n=0;n<300;n++) {
        const t = random(ends[take]+1)
        assert(a.por_seek(id,take,t))
        for (const who of [0,1,2]) assert(a.por_frame(id,16/9,random(63)/10,random(11)/10,who+8*(n%2),frame,corners)>0)
        assert(look().equals(rows[t]),"at "+t)
    }
    // Start with what lay there and apply the log. That must be who has what at
    // every tick, so the order of the log is right.
    assert(a.por_seek(id,take,ends[take]))
    const all = log().reverse(), now = new Map(items(rows[0]).map(i=>[i[0],i])), last = new Map()
    assert(all.every((n,i)=>!i || all[i-1][0]<=n[0]))
    let next = 0
    rows.forEach((row,t)=>{
        for (;next<all.length && all[next][0]<=t;next++) {
            const [tick,who,act,kind,why] = all[next], [from,to] = [all[next].slice(5,8),all[next].slice(8,11)], item = now.get(all[next][11])
            if (why) { nothing++; continue }
            assert(item && item[2] === kind && item[3] === from[0] && item[5] === from[2],"note at "+tick)
            if (to[0] === 3) { const on = [...now.values()].find(i=>i[2] === to[1] && i[3] === 2 && i[4] === who || i[2] === to[1] && items(row).some(x=>x[0] === item[0] && x[4] === i[0])); to[1] = on[0] }
            now.set(item[0],[...item.slice(0,3),...to])
            last.set(item[0],tick)
            trades++
        }
        assert.equal(JSON.stringify([...now.values()]),held(row),"who has what at "+t)
        // An item needs ten ticks to its place, and so does what it hangs on.
        const calm = (i,list) => t-(last.get(i[0]) ?? -99)>=10 && (i[3] !== 3 || calm(list.find(x=>x[0] === i[4]),list))
        check(row,calm)
    })
    takes.push(rows)
}
console.log(`Each of ${seen.ticks} times that somebody has an item it is at its socket: at most ${seen.far.toExponential(0)} mm away and ${seen.turn.toExponential(0)} turned.`)
// The models hold their rest as short numbers, so their axes are not quite square.
assert(seen.far<1e-3 && seen.turn<1e-6 && seen.places.size === 7 && seen.paces.size>=8,[...seen.places,...seen.paces].join())
assert(trades>40,String(trades))

// --- Branch and discard ------------------------------------------------------
// All of a tick but the number of the take and its ends.
const game = row => row.subarray(4*16)
// A new game that plays the same inputs has the same ticks.
assert(a.por_seek(start,0,300))
for (const input of inputs) assert(a.por_drive(start,input))
for (let t=0;t<=3600;t+=7) { assert(a.por_seek(start,1,t)); assert(look(start).equals(takes[1][t])) }
// Go back in your run and do something else. What came after it goes, with its
// notes. The recording and all before this tick stay.
const swap = log().findLast(n=>!n[4] && n[0]>1000), from = swap[0]-20
for (const at of [from,swap[0]-1,swap[0],swap[0]+3]) {
    assert(a.por_seek(start,1,at))
    const before = log(start)
    for (let i=0;i<50;i++) assert(a.por_drive(start,0))
    assert.equal(a.por_end(start,1),at+50)
    assert(log(start).filter(n=>n[0]<=at).every((n,i)=>JSON.stringify(n) === JSON.stringify(before[i])))
    assert(a.por_seek(start,1,at) && game(look(start)).equals(game(takes[1][at])))
    for (let t=at;t<3600;t++) { assert(a.por_drive(start,inputs[t-300])); if (t<at+80) assert(game(look(start)).equals(game(takes[1][t+1]))) }
    assert(game(look(start)).equals(game(takes[1][3600])))
}
for (let t=0;t<=ends[0];t+=3) { assert(a.por_seek(start,0,t)); assert(game(look(start)).equals(game(takes[0][t]))) }

// --- Save and load -----------------------------------------------------------
// The state goes on as it would have. The log starts again, so an item that was
// on its way is at its place at once.
const rules = row => row.subarray(4*(WORDS+NOTE*5),POSE)
let saves = 0
for (const note of log().filter(n=>!n[4]).slice(0,40)) for (const by of [-1,0,12]) {
    const t = note[0]+by
    assert(a.por_seek(id,1,t))
    const data = save(id)
    if (t+30>3600) continue
    assert(load(start,data) && a.por_end(start,1) === 0 && save(start).equals(data))
    for (let i=0;i<30;i++) assert(a.por_drive(start,inputs[t+i-300] ?? 0) || t<300)
    if (t>=300) {
        assert(rules(look(start)).equals(rules(takes[1][t+30])))
        if (by !== -1 && log().every(n=>n[0]+10<=t || n[0]>t)) assert(look(start).subarray(POSE).equals(takes[1][t+30].subarray(POSE)))
        saves++
    }
}
assert(saves>20)
// Saves that are no good: each byte, a shorter one, and ones with a right
// checksum that say what cannot be.
assert(a.por_seek(id,1,1500) && a.por_seek(start,0,500))
const good = save(id), old = look(start)
const refuse = (data,why) => { assert(!load(start,data),why); assert(look(start).equals(old),why) }
for (let i=0;i<good.length;i++) { const bad = Buffer.from(good); bad[i] ^= 1<<random(8); refuse(bad,"byte "+i) }
for (const n of [0,1,4,100,good.length-4]) refuse(good.subarray(0,n),"length "+n)
function forge(edit) {
    const w = Array.from({length:good.length/4},(_,i)=>good.readUInt32LE(4*i))
    edit((slot,k,v)=>{ w[31+6*slot+k] = v },w)
    let h = 2166136261
    for (const v of w.slice(0,-1)) h = Math.imul(h^v,16777619)>>>0
    w[w.length-1] = h
    const out = Buffer.alloc(4*w.length)
    w.forEach((v,i)=>out.writeUInt32LE(v>>>0,4*i))
    return out
}
assert(load(start,forge(()=>{})) && a.por_seek(start,0,500))
// Slots: 0 and 2 are lamps, 1 the boathook, 3 the basket, 4 and 5 crates.
const put = (set,slot,...place) => place.forEach((v,i)=>set(slot,2+i,v))
for (const [why,edit] of [
    ["a socket that is not there",set=>put(set,0,1,0,9,0)],["a third porter",set=>put(set,0,1,2,1,0)],["a lamp on a back",set=>put(set,0,1,0,3,0)],
    ["two in one hand",set=>{ put(set,0,1,0,1,0); put(set,2,1,0,1,0) }],["an item that is gone",set=>put(set,0,2,3,7,1)],
    ["a circle",set=>{ put(set,4,2,5,1,2); put(set,5,2,4,1,2) }],["on itself",set=>put(set,4,2,4,1,2)],["an empty slot",set=>put(set,0,2,7,1,1)],
    ["an unknown kind",set=>set(0,1,99)],["a place that is not on the quay",set=>put(set,0,0,1234,1,0)],["a place of no sort",set=>put(set,0,3,0,0,0)],
    ["more slots than the quay has",(_,w)=>{ w[30]++; w.splice(-1,0,0,0,0,0,0,0) }],["fewer slots",(_,w)=>{ w[30]--; w.splice(-7,6) }],
    ["a porter off the quay",(_,w)=>{ w[1] = 200000 }],["the lowest speed of all",(_,w)=>{ w[2] = 0x80000000 }],["an act that is not there",(_,w)=>{ w[4] = 6 }]
]) refuse(forge(edit),why)

// --- Files that come again ----------------------------------------------------
const change = (what,data) => { const n = lend([Buffer.isBuffer(data) ? data : Buffer.from(typeof data === "string" ? data : JSON.stringify(data))],(at,size)=>a.por_change(id,what,at,size,text,room)); assert(n>=0); return copy(text,n).toString() }
const edit = (file,work) => { const v = JSON.parse(files[file]); work(v); return v }
// Everybody has something at this tick, in two places each.
const busy = takes[1].findIndex(row=>[0,1].every(w=>items(row).filter(i=>i[3] === 2 && i[4] === w).length>1))
assert(busy>0 && a.por_seek(id,1,busy))
const before = look()
for (let i=0;i<5;i++) { assert.equal(change(i,files[i]),""); assert(look().equals(before)) }
for (const [what,data,why] of [
    [2,edit(2,o=>{ o.sockets[0].joint = "hand.X" }),"needs a joint hand.X"],[3,edit(3,o=>{ o.sockets[2].joint = "chest" }),"needs a joint chest"],
    [2,files[3],"another character"],[2,"{}","not JSON"],[3,edit(3,o=>{ o.sockets[1].id = 1 }),"ID or the name"],[2,edit(2,o=>{ o.sockets[0].x = 11 }),"10 metres"],
    [2,edit(2,o=>{ o.sockets[0].id = 7 }),"would h"],[3,edit(3,o=>{ o.sockets.splice(2,1) }),"would h"],[2,edit(2,o=>{ o.sockets[2].takes = "tool" }),"would h"],
    [4,edit(4,w=>{ w.kinds.splice(1,1) }),"would h"],[4,edit(4,w=>{ w.kinds[0].class = "load" }),"would h"],[4,edit(4,w=>{ w.kinds[2].sockets = [] }),"would h"],
    [4,edit(4,w=>{ w.kinds.push({id:9,name:"Anvil",class:"load"}) }),"no shape"],[4,edit(4,w=>{ w.kinds[3].id = 3 }),"ID of another item"],
    [0,files[1],"another character"],[1,files[0],"another character"]
]) {
    const reason = change(what,data)
    assert(reason.includes(why),`${why}: ${reason}`)
    assert(look().equals(before),why)
}
for (const at of [0,5,20,400,files[1].length>>1,files[1].length-1]) {
    const bad = Buffer.from(files[1])
    bad[at] ^= 64
    assert(change(1,bad) && look().equals(before))
}
// Every tick of both takes again, after a change that fits.
function again(what,data) {
    assert.equal(change(what,data),"")
    held_by = [shown(id).outfits[0],shown(id).outfits[1],{kinds:shown(id).kinds}]
    seen.far = seen.turn = seen.ticks = 0
    let moved = 0
    for (const take of [0,1]) for (let t=0;t<=ends[take];t+=5) {
        assert(a.por_seek(id,take,t))
        const row = look(), notes = log()
        assert.equal(held(row),held(takes[take][t]))
        assert(rules(row).equals(rules(takes[take][t])))
        if (!row.subarray(POSE).equals(takes[take][t].subarray(POSE))) moved++
        const calm = (i,list) => notes.every(n=>n[4] || n[11] !== i[0] || t-n[0]>=10) && (i[3] !== 3 || calm(list.find(x=>x[0] === i[4]),list))
        check(row,calm)
    }
    assert(seen.ticks>500 && seen.far<1e-3 && seen.turn<1e-6)
    assert(moved>20 && a.por_seek(id,1,busy))
}
// Another offset and another grip move just the picture.
again(2,edit(2,o=>{ Object.assign(o.sockets[0],{x:.03,yaw:40,pitch:150,roll:-20}) }))
assert.equal(change(2,files[2]),"")
again(4,edit(4,w=>{ Object.assign(w.kinds[1],{y:-.2,pitch:30,roll:10}) }))
assert.equal(change(4,files[4]),"")
assert(look().equals(before))
// The models come again. One has other arms, and everybody keeps what he has.
const rig = (...args) => execFileSync(dir+"/rig",args)
const map = JSON.parse(readFileSync(models+"/ferryman.json"))
for (const p of map.joints) if (p.from.includes("arm")) p.aim = false
writeFileSync(target+".json",JSON.stringify(map))
rig("fit",models+"/lamplighter.glb",models+"/ferryman.glb",target+".json",target+".arms")
again(1,readFileSync(target+".arms"))
assert.equal(change(1,files[1]),"")
// One has lost the joint that the basket hangs on.
const glb = readFileSync(models+"/lamplighter.glb"), name = glb.indexOf('"name":"chest"')
assert(name>0)
glb.write("torso",name+8)
writeFileSync(target+".glb",glb)
rig("build",target+".glb",target+".lost")
assert(change(0,readFileSync(target+".lost")).includes("The socket back needs a joint chest"))
held_by = files.slice(2).map(f=>JSON.parse(f))
assert(look().equals(before))

// A save can start a take in the middle of a step. An idle loop of half the length
// has no such tick, so the old one stays and plays on. At the start of the loop it
// fits.
{
    const glb = readFileSync(models+"/lamplighter.glb"), size = glb.readUInt32LE(12), j = JSON.parse(glb.subarray(20,20+size))
    for (const n of new Set(j.animations.find(x=>x.name === "idle").samplers.map(s=>s.input))) {
        const c = j.accessors[n], from = 28+size+(j.bufferViews[c.bufferView].byteOffset ?? 0)+(c.byteOffset ?? 0)
        for (let i=0;i<c.count;i++) glb.writeFloatLE(glb.readFloatLE(from+4*i)/2,from+4*i)
        c.max = [c.max[0]/2]
    }
    const json = Buffer.from(JSON.stringify(j))
    assert(json.length<=size)
    glb.fill(" ",20,20+size)
    json.copy(glb,20)
    writeFileSync(target+".glb",glb)
    rig("build",target+".glb",target+".short")
    const short = readFileSync(target+".short"), late = open(files), early = open(files)
    assert(a.por_end(late,1) === -1 && !a.por_seek(late,1,0))
    assert(a.por_seek(late,0,560) && load(late,save(late)))
    assert(a.por_end(late,1) === 0 && a.por_seek(late,1,0))
    const there = look(late)
    assert(lend([short],(at,n)=>a.por_change(late,0,at,n,text,room))>0 && look(late).equals(there))
    for (let i=0;i<90;i++) assert(a.por_drive(late,0))
    look(late)
    assert.equal(lend([short],(at,n)=>a.por_change(early,0,at,n,text,room)),0)
    look(early)
    a.por_drop(late)
    a.por_drop(early)
}
execFileSync("rm",[".json",".arms",".glb",".lost",".short"].map(e=>target+e))

// Each clip on its own, with every item in every socket, leaves the game alone.
for (let what=1;what<5;what++) for (const who of [1,2]) for (const socket of [1,2,3]) for (const kind of [1,2,3,4]) {
    assert(a.por_alone(id,what,9,who,socket,kind))
    assert(a.por_frame(id,16/9,1,.5,8,frame,corners)>0)
}
assert(!a.por_alone(id,5,0,0,0,0) && a.por_alone(id,0,0,0,0,0))
assert(look().equals(before))
a.por_drop(id)
a.por_drop(start)
assert(!a.por_seek(id,0,0))

const head = Buffer.alloc(12)
head.writeInt32LE(300,0)
head.writeInt32LE(inputs.length,4)
head.writeInt32LE(size,8)
writeFileSync(target,Buffer.concat([head,Buffer.from(inputs),...takes.flat()]))
console.log(`Wasm: ${ends[0]+1} and ${ends[1]+1} ticks, forwards, backwards and in random order. The log gives who has what at each of them, over ${trades} changes. ${nothing} acts came to nothing.`)
console.log(`${saves} saves play on as the game did. A branch drops only what came after it. Files that do not fit change nothing.`)
