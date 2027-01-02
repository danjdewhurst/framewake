// Use the garden in Wasm. Work out from the saved plan alone where the ground is,
// and hold every gardener to it at every tick. Then edit at random, undo, save and
// open. Write every number of every tick, for verify.py to compare with Linux.
import assert from "node:assert/strict"
import {readFileSync, writeFileSync} from "node:fs"

const [,,wasm,target] = process.argv
const {instance:{exports:a}} = await WebAssembly.instantiate(readFileSync(wasm))
a.__wasm_call_ctors()
const NUMBERS = 113, NOTES = 400, room = 1<<20, END = 1800, WIDE = 18, DEEP = 12
const [info,notes,text,digest] = [4*NUMBERS,16*NOTES,room,32].map(n=>a.blood_alloc(n,16)>>>0)
const copy = (at,n) => Buffer.from(new Uint8Array(a.memory.buffer,at,n))
const why = n => { assert(n>=0 && n<room); return copy(text,n).toString() }
function read(id) { assert(a.ter_read(id,info,NUMBERS)); return new Int32Array(a.memory.buffer,info,NUMBERS).slice() }
function log(id) { const n = a.ter_log(id,notes,4*NOTES); assert(n>=0 && n<NOTES); const v = new Int32Array(a.memory.buffer,notes,4*n).slice(); return Array.from({length:n},(_,i)=>[...v.slice(4*i,4*i+4)]) }
const save = id => why(a.ter_save(id,text,room))
function load(id,data) {
    data = Buffer.from(data)
    const at = a.blood_alloc(Math.max(data.length,1),16)>>>0
    new Uint8Array(a.memory.buffer,at,data.length).set(data)
    const out = why(a.ter_load(id,at,data.length,text,room))
    a.blood_free(at,Math.max(data.length,1))
    return out
}
const tool = (id,what,from=0,to=from) => why(a.ter_tool(id,what,from,to,text,room))
const limit = (id,...v) => why(a.ter_limit(id,...v,text,room))
const aim = (id,who,x,y,z) => why(a.ter_aim(id,who,x,y,z,text,room))
const send = id => why(a.ter_send(id,text,room))
function mesh(id) { assert(a.ter_mesh(id,digest,8)); return [...new Uint32Array(a.memory.buffer,digest,8)] }
// One tick without what is only about the session.
function look(id) {
    const v = read(id)
    v[3] = v[4] = v[5] = v[23] = 0
    return Buffer.concat([Buffer.from(v.buffer),Buffer.from(Int32Array.from([...log(id).slice(0,5).flat(),...Array(20).fill(0)].slice(0,20)).buffer)])
}
function run(id,take=1) { return Array.from({length:END+1},(_,t)=>{ assert(a.ter_seek(id,take,t)); return look(id) }) }
const same = (p,q,from=0,to=END) => { for (let t=from;t<=to;t++) if (!p[t].equals(q[t])) { const d=[]; for (let i=0;i<p[t].length/4;i++) if (p[t].readInt32LE(4*i)!==q[t].readInt32LE(4*i)) d.push([i,p[t].readInt32LE(4*i),q[t].readInt32LE(4*i)].join(":")); assert(false,"tick "+t+" "+d.join(" ")) } }
const person = (row,i) => Array.from({length:13},(_,k)=>row.readInt32LE(4*(48+13*i+k)))

// --- The ground, apart from the engine -------------------------------------------
const M = 36000, Q = 900, TALL = [0,20,56]
// Every solid of a tile as a box, or as a slope with its way up.
function solids(tiles) {
    const out = []
    tiles.forEach((t,at)=>{
        const x = at%WIDE*M, z = Math.floor(at/WIDE)*M, y = t.height*Q, top = (t.height+t.rise)*Q
        const box = (x0,x1,z0,z1,y0,y1,up=-1) => out.push({x0,x1,z0,z1,y0,y1,up})
        box(x,x+M,z,z+M,-80*Q,y)
        if (t.shape>4) for (let k=0;k<4;k++) {
            const p = k*M/4, r = (k+1)*M/4, h = y+t.rise*Q*(k+1)/4
            ;[()=>box(x+p,x+r,z,z+M,y,h),()=>box(x+M-r,x+M-p,z,z+M,y,h),()=>box(x,x+M,z+p,z+r,y,h),()=>box(x,x+M,z+M-r,z+M-p,y,h)][t.shape-5]()
        } else if (t.shape) box(x,x+M,z,z+M,y,top,t.shape-1)
        if (t.thing) box(x,x+M,z,z+M,y,top+TALL[t.thing]*Q)
        if (t.deck) box(x,x+M,z,z+M,(t.deck-5)*Q,t.deck*Q)
    })
    return out
}
// The top of a solid under a footprint, rounded up as the controller does.
function height(s,p) {
    if (s.up<0) return s.y1
    const along = [p.x1-s.x0,s.x1-p.x0,p.z1-s.z0,s.z1-p.z0][s.up]
    return s.y0+Math.ceil((s.y1-s.y0)*Math.min(along,M)/M)
}
const meets = (p,q) => p.x0<q.x1 && p.x1>q.x0 && p.z0<q.z1 && p.z1>q.z0 && p.y0<q.y1 && p.y1>q.y0
const body = (v,l) => { const half = Math.floor(l.width*36/2); return {x0:v[0]-half,x1:v[0]+half,z0:v[2]-half,z1:v[2]+half,y0:v[1],y1:v[1]+l.height*36} }
const seen = {ticks:0,slopes:0,steps:0,decks:0,rides:0}
function judge(plan,rows) {
    const tiles = plan.tiles.slice(), l = plan.limits
    let act = 0, ground = solids(tiles)
    const near = p => ground.filter(s=>p.x0<s.x1 && p.x1>s.x0 && p.z0<s.z1 && p.z1>s.z0)
    rows.forEach((row,t)=>{
        let changed = false
        for (;act<plan.acts.length && plan.acts[act].tick<=t;act++) for (const p of plan.acts[act].tiles) { tiles[p.at] = p.tile; changed = true }
        if (changed) ground = solids(tiles)
        const all = [0,1,2,3,4].map(i=>person(row,i)), bodies = all.map(v=>body(v,l))
        all.forEach((v,i)=>{
            const p = bodies[i], under = near(p)
            for (const s of under) assert(p.y0>=height(s,p) || p.y1<=s.y0,`${i} is in something at ${t}`)
            for (let k=0;k<i;k++) assert(!meets(p,bodies[k]),`${i} is in ${k} at ${t}`)
            if (v[4]>=10) { seen.rides++; return }
            const floor = under.filter(s=>height(s,p) === p.y0)
            assert(floor.length,`${i} stands on nothing at ${t}`)
            for (const s of floor) if (s.up>=0) { seen.slopes++; assert(100*(s.y1-s.y0)<=l.slope*M || floor.length>1,`too steep at ${t}`) }
            if (v[4] === 2) seen.steps++
            if (v[4] === 4) seen.decks++
            if (t && person(rows[t-1],i)[4]<10) assert(Math.abs(v[1]-person(rows[t-1],i)[1])<=l.step*36,`too high a step at ${t}`)
            seen.ticks++
        })
        assert(row.readInt32LE(28) === -1)
    })
}

// --- The recording ---------------------------------------------------------------
const id = a.ter_open()
assert(id)
const first = run(id,0), plan0 = JSON.parse(save(id))
same(run(id,1),first.map(r=>{ const b = Buffer.from(r); b.writeInt32LE(1,0); return b }))
for (let t=END;t>=0;t-=7) { assert(a.ter_seek(id,0,t)); assert(look(id).equals(first[t])) }
judge(plan0,first)
a.ter_seek(id,0,END)
const told = log(id).map(n=>n[2])
for (const what of [0,1,2,3,4,5]) assert(told.includes(what),"nothing of sort "+what)
// Nothing that you do goes into the recording.
assert(a.ter_seek(id,0,500))
for (const say of [tool(id,1,20,20),tool(id,0)]) assert(say.includes("recording stays"))

// --- Change a slope -----------------------------------------------------------------
const mine = run(id,1)
const takes = []
const slope = i => 5*WIDE+i, steep = row => row.readInt32LE(4*13)
assert(a.ter_seek(id,1,0) && steep(look(id)) === 0)
// Birch goes up that slope in the recording.
const walks = (rows,i,floor) => rows.some(r=>person(r,i)[4] === floor)
assert(walks(mine,1,1))
assert.equal(tool(id,1,slope(1),slope(2)),"")
const raised = run(id)
judge(JSON.parse(save(id)),raised)
assert(steep(raised[0]) === 8 && !walks(raised,1,1) && person(raised[700],1)[1] === 72000)
assert(a.ter_seek(id,1,0))
const now = read(id)
assert(now[3] === 0 && now[18]>0 && now[18]<100 && now[19]<200 && now[20] === 864)
assert.deepEqual(mesh(id).slice(0,4),mesh(id).slice(4))
takes.push([save(id),raised])
// Who is on the slope already still goes on, and who would have come looks again.
assert(a.ter_undo(id,1))
same(run(id),mine)
const on = mine.findIndex(r=>person(r,1)[4] === 1)
assert(a.ter_seek(id,1,on-30))
assert.equal(tool(id,1,slope(1),slope(2)),"")
const late = run(id)
same(late,mine,0,on-31)
assert(late.slice(on-30).every(r=>person(r,1)[4] !== 1 || person(r,1)[1]<36000) && read(id)[21]>=1)
judge(JSON.parse(save(id)),late)
takes.push([save(id),late])
// Nobody can lose the ground under their feet.
assert(a.ter_undo(id,1) && a.ter_seek(id,1,on+40))
const at = person(mine[on+40],1), under = Math.floor(at[2]/M)*WIDE+Math.floor(at[0]/M)
assert(tool(id,1,under).includes("Birch would stand in something"))
same(run(id),mine)

// --- A way to try ------------------------------------------------------------------
assert(a.ter_seek(id,1,1750))
assert.equal(aim(id,2,1.25*M,0,8.25*M),"")
let v = read(id)
assert(v[24] === 2 && v[27] === 0 && v[28] === 2000 && v[29]<=60 && v[30]<=165 && v[31]>=1800,v.slice(24,36).join())
// A limit that this way does not keep closes it.
const before = v.slice(24,33)
assert(before[29-24]>0 || before[30-24]>0)
assert(aim(id,2,0.25*M,0,0.25*M) === "" && aim(id,2,0.25*M,0,0.25*M) === "")
assert(aim(id,9,0,0,0).includes("no such gardener") && aim(id,2,2.5*M,0,40*M).includes("Nobody can stand"))
// Each one in a garden of their own gets there when the figures say.
let arrived = 0
for (let n=0;n<40;n++) {
    const fresh = JSON.parse(JSON.stringify(plan0))
    fresh.acts = []
    // From the second one on it is the same plan, if the last one went nowhere.
    const said = load(id,JSON.stringify(fresh))
    assert(said === "" || n && said === "This changes nothing.",said)
    const who = 1+n%5, tick = (n*53)%400, x = (n*7)%WIDE, z = (n*5)%DEEP
    assert(a.ter_seek(id,1,tick))
    if (aim(id,who,x*M+9000,(n%3)*M,z*M+9000)) continue
    v = read(id)
    assert.equal(send(id),"")
    const end = tick+v[25]
    if (end>END) continue
    const rows = run(id), goal = [v[33],v[34],v[35]], when = rows.findIndex((r,t)=>t>tick && person(r,who-1)[11] === 0)
    assert.deepEqual(person(rows[when],who-1).slice(0,3),goal)
    a.ter_seek(id,1,END)
    // Someone who stands in the way, or the cart, can make it longer. It is never shorter.
    if (log(id).every(l=>l[2] !== 1 && (l[2] !== 2 || l[3]<30 && l[3]>20))) { assert(when<=end+1 && when>=end-1,`${when} and not ${end}`); arrived++ } else assert(when>=end-1)
}
assert(arrived>15,String(arrived))

// --- The same place for two ---------------------------------------------------------
{
    const two = JSON.parse(JSON.stringify(plan0))
    // Ash and Elm want the same square, and Birch and Fir another one. All four need
    // the gate. The one who is there first stays, and the other one waits beside.
    two.acts = [[1,8],[2,2],[4,8],[5,2]].map(([who,x])=>({tick:0,what:1,who,x:x*M+9000,y:0,z:9*M+9000,tiles:[]}))
    assert.equal(load(id,JSON.stringify(two)),"")
    const rows = run(id), end = rows[END]
    judge(two,rows)
    for (const [p,q] of [[0,3],[1,4]]) {
        const there = [p,q].filter(i=>person(end,i)[11] === 0), other = p+q-there[0]
        assert(there.length === 1 && person(end,other)[5] === there[0]+1,`${there} ${person(end,p)} ${person(end,q)}`)
    }
    takes.push([save(id),rows])
    // The same plan again, in a new garden, gives the same run.
    const other = a.ter_open()
    assert.equal(load(other,JSON.stringify(two)),"")
    same(run(other),rows)
    a.ter_drop(other)
}

// --- Edits at random ----------------------------------------------------------------
let seed = 420
const random = n => { seed = (Math.imul(seed,1664525)+1013904223)>>>0; return Math.floor(seed/2**32*n) }
assert.equal(load(id,JSON.stringify(plan0)),"")
let rows = run(id), done = 0, refused = 0
const reasons = new Set()
for (let n=0;n<160;n++) {
    const tick = random(3) ? random(END) : 0, kind = random(12), old = save(id)
    assert(a.ter_seek(id,1,tick))
    let say
    if (kind === 10) say = limit(id,300+50*random(8),1500+100*random(6),80+20*random(8),30+10*random(6))
    else if (kind === 11) { say = aim(id,1+random(5),random(18)*M+9000,random(3)*M,random(12)*M+9000); if (!say) say = send(id) }
    else { const x = random(WIDE), z = random(DEEP), from = z*WIDE+x; say = tool(id,kind,from,Math.min(DEEP-1,z+random(4))*WIDE+Math.min(WIDE-1,x+random(4))) }
    if (say) {
        reasons.add(say.replace(/\d+/g,"N").replace(/Ash|Birch|Cedar|Elm|Fir/g,"X"))
        refused++
        assert.equal(save(id),old)
        same(run(id),rows)
        continue
    }
    done++
    const next = run(id), plan = JSON.parse(save(id))
    if (kind !== 10) same(next,rows,0,tick-1)
    judge(plan,next)
    for (const t of new Set([0,tick,END])) { assert(a.ter_seek(id,1,t)); const m = mesh(id); assert.deepEqual(m.slice(0,4),m.slice(4),"baked again at "+t) }
    assert(a.ter_undo(id,1))
    assert.equal(save(id),old)
    same(run(id),rows)
    assert(a.ter_undo(id,0))
    assert.deepEqual(JSON.parse(save(id)),plan)
    same(run(id),next)
    if (done%3 === 0) { a.ter_undo(id,1) } else rows = next
}
assert(done>60 && refused>20 && reasons.size>6,`${done} ${refused} ${[...reasons].join("\n")}`)
takes.push([save(id),rows])
a.ter_seek(id,0,0)
for (let t=0;t<=END;t+=5) { assert(a.ter_seek(id,0,t)); assert(look(id).equals(first[t])) }
const undone = () => { let n = 0; while (a.ter_undo(id,1)) n++; return n }
const many = undone()
assert(many>30,`${many}`)
for (let n=0;n<many;n++) assert(a.ter_undo(id,0))
same(run(id),rows)
// It keeps the last hundred.
assert(a.ter_seek(id,1,END-5))
for (let n=0;n<130;n++) assert.equal(tool(id,0),"")
assert.equal(undone(),100)
assert.equal(JSON.parse(save(id)).acts.length,30+JSON.parse(takes.at(-1)[0]).acts.length)
assert.equal(load(id,takes.at(-1)[0]),"")
same(run(id),rows)

// --- Files -----------------------------------------------------------------------------
// The recording again, as its first act is known.
assert.equal(load(id,JSON.stringify(plan0)),"")
rows = run(id)
const good = JSON.parse(save(id))
const edit = work => { const p = JSON.parse(JSON.stringify(good)); work(p); return JSON.stringify(p) }
for (const bad of ["","{}","[]","null",Buffer.from([255,254]),edit(p=>p.tiles.pop()),edit(p=>{ p.tiles[3].height = 999 }),edit(p=>{ p.tiles[3].shape = 9 }),edit(p=>{ p.tiles[3].rise = -4 }),
    edit(p=>{ p.tiles[3].deck = 1 }),edit(p=>{ p.tiles[4*WIDE+11].height = 40 }),edit(p=>{ p.limits.width = 0 }),edit(p=>{ p.limits.height = 1e6 }),edit(p=>{ p.acts[0].tick = 1801 }),
    edit(p=>{ p.acts[0].tick = 1799 }),edit(p=>{ p.acts[0].what = 9 }),edit(p=>{ p.acts[0].who = 6 }),edit(p=>{ p.acts[0].x = 2e9 }),edit(p=>{ p.acts[0].tiles = [{at:999,tile:p.tiles[0]}] }),edit(p=>{ p.more = 1 }),
    ...[-2147483648,2147483647].flatMap(v=>[edit(p=>{ p.acts[0].x = v }),edit(p=>{ p.acts[0].y = v }),edit(p=>{ p.acts[0].z = v }),edit(p=>{ p.tiles[3].height = v }),edit(p=>{ p.tiles[3].deck = v }),edit(p=>{ p.limits.width = v }),edit(p=>{ p.limits.step = v })]),
    edit(p=>{ p.acts = Array(401).fill(p.acts[0]) }),JSON.stringify(good).slice(0,-9)]) {
    const say = load(id,bad)
    assert(say,String(bad).slice(0,200))
    assert.equal(save(id),JSON.stringify(good))
}
same(run(id),rows)
a.ter_drop(id)
assert(!a.ter_seek(id,0,0))

const head = Buffer.alloc(8), parts = []
head.writeInt32LE(takes.length,0)
head.writeInt32LE(first[0].length,4)
for (const [plan,rows] of takes) { const n = Buffer.alloc(4); n.writeInt32LE(Buffer.byteLength(plan)); parts.push(n,Buffer.from(plan),...rows) }
writeFileSync(target,Buffer.concat([head,...parts]))
assert(seen.slopes && seen.steps && seen.decks && seen.rides)
console.log(`In ${seen.ticks} cases a gardener stands on the ground that the plan alone gives, and in nothing and nobody: ${seen.slopes} on a slope, ${seen.steps} on steps, ${seen.decks} on a deck. ${seen.rides} more were on a ferry.`)
console.log(`${done} random edits and ${refused} that were refused. Each part of a bake is the same as a whole bake. Undo gives back every tick. ${arrived} of the ways that were tried took as long as their figures say.`)
