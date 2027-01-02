// Use the yard in Wasm with its solver. Play it again from the start, from saved
// states and in another world. Take the solver away. Ask the same questions of the
// solver and of the player's collision. Write every number for verify.py.
import assert from "node:assert/strict"
import {readFileSync, writeFileSync} from "node:fs"
import {lend, openSolver, work} from "./solver.mjs"

const [,,game,library,target,saved] = process.argv
const code = await WebAssembly.compile(readFileSync(game))
const physics = readFileSync(library)
const [LEFT,RIGHT,UP,DOWN,JUMP,CRANE_LEFT,CRANE_RIGHT,SHOVE,FIRE,DROP] = Array.from({length:10},(_,i)=>1<<i)
const M = 36000, END = 960, FREE = 20, NUMBERS = 40+4*FREE

async function yard(name) {
    const {exports:a} = await WebAssembly.instantiate(code)
    a.__wasm_call_ctors()
    const id = lend(a,new TextEncoder().encode(name),(p)=>a.hst_open(p,Buffer.byteLength(name)))
    assert(id)
    const read = (call,n,make) => lend(a,new make(n),p=>{ const k = call(p,n); assert(k>=0 && k<=n,`${k} of ${n}`); return new make(a.memory.buffer,p,k).slice() })
    return {
        a, id,
        seek:(take,tick) => { assert(a.hst_seek(id,take,tick),`${take} ${tick}`) },
        row:() => read((p,n)=>a.hst_read(id,p,n) ? n : -1,NUMBERS,Int32Array),
        log:() => { const v = read((p,n)=>3*a.hst_log(id,p,n),30000,Int32Array); return Array.from({length:v.length/3},(_,i)=>[...v.slice(3*i,3*i+3)]).reverse() },
        result:() => read((p,n)=>a.hst_result(id,p,n),8000,Uint32Array),
        state:() => read((p,n)=>a.hst_state(id,p,n),1000,Int32Array),
        file:() => Buffer.from(read((p,n)=>a.hst_write(id,p,n),1<<20,Uint8Array)).toString(),
        load:text => { const b = Buffer.from(text); return lend(a,b,p=>lend(a,new Uint8Array(200),q=>{ const n = a.hst_load(id,p,b.length,q,200); return Buffer.from(new Uint8Array(a.memory.buffer,q,n)).toString() })) },
    }
}
const solver = await openSolver(physics)
const y = await yard(solver.name)
assert(work(y.a,y.id,solver))

// What the game is at a boundary, without what is only about the session.
function look(y,take,tick) {
    y.seek(take,tick)
    const v = y.row()
    v[0] = v[2] = 0
    for (let i=18;i<30;i++) if (i !== 27) v[i] = 0
    const game = y.state()
    return Buffer.concat([v,Int32Array.of(game.length),game,y.result()].map(x=>Buffer.from(x.buffer)))
}
const run = (y,take,from=0,to=END) => Array.from({length:to-from+1},(_,i)=>look(y,take,from+i))
const same = (p,q,say) => { assert.equal(p.length,q.length); p.forEach((v,t)=>assert(v.equals(q[t]),`${say} at ${t}`)) }
const number = (words,i) => { const f = new DataView(new ArrayBuffer(4)); f.setUint32(0,words[i]); return f.getFloat32(0) }
const body = (words,id) => { for (let k=0;k<words[0];k++) if (words[4+15*k] === id) return {at:[0,1,2].map(i=>number(words,5+15*k+i)),speed:[0,1,2].map(i=>number(words,12+15*k+i)),asleep:words[18+15*k] === 1}; return null }

// --- The recording ----------------------------------------------------------------
const first = run(y,0)
y.seek(0,END)
const notes = y.log(), when = (what,id) => notes.find(n=>n[1] === what && (!id || n[2] === id))?.[0]
const [RESTS,MOVES,SHOVES,FIRES,DROPS,,FALLS] = [0,1,2,3,4,5,6]
for (const [what,id] of [[RESTS,43],[MOVES,43],[SHOVES,4],[SHOVES,70],[FIRES,200],[DROPS,3],[FALLS,43]]) assert(when(what,id),`${what} ${id}`)
// The person stands on a crate that a solver put there, until the load falls.
y.seek(0,600)
assert(y.row()[8] === 43 && Math.abs(y.row()[6]/M-1.6)<.01)
console.log(`The recording has ${notes.length} notes. The load swings into the stack at ${when(MOVES,46)}, and crate 43 goes from under the person at ${when(FALLS,43)}.`)

// --- The same again ------------------------------------------------------------------
// From the start, and from the saved state before each of these ticks.
for (const tick of [-1,0,59,60,61,180,199,240,400,655,700,957,END]) {
    y.seek(0,Math.max(tick,0))
    assert(y.a.hst_again(y.id,tick<0 ? 1 : 0) && work(y.a,y.id,solver))
    const v = y.row()
    assert(v[4] === 1 && v[21] === -1 && v[28] === END && !v[29] && v[19] === END-v[20] && v[20] === (tick<0 ? 0 : Math.min(Math.floor(tick/60)*60,900)),`${tick}: ${v.slice(18,23)}`)
}
same(run(y,0),first,"the recording")
// What a check said is about its own run, and about no other ticks.
y.seek(1,0)
assert(y.row()[28] === 0 && y.row()[19] === 0)
// Your run begins as the recording. With the same keys it stays the same, also in a
// world that came back from a saved state.
const press = (y,solver,keys) => { assert(y.a.hst_press(y.id,keys)); assert(work(y.a,y.id,solver)) }
const keysOf = y => JSON.parse(y.file()).keys
y.seek(0,0)
const keys = keysOf(y)
y.seek(0,500)
for (let t=500;t<END;t++) press(y,solver,keys[t])
same(run(y,1),first,"your run")
assert.equal(y.row()[24],-1)
// Two other ends of the same start. Each one is the same in a new world that plays it
// from its first tick.
let seed = 421
const random = n => { seed = (Math.imul(seed,1664525)+1013904223)>>>0; return Math.floor(seed/2**32*n) }
const takes = [], kinds = [LEFT,RIGHT,UP,DOWN,JUMP,CRANE_LEFT,CRANE_RIGHT,SHOVE,FIRE]
// Play the run of `y` from its keys in a new world. Each tick has to be the same.
async function afresh(say) {
    const end = y.row()[2], take = y.row()[0], rows = run(y,take,0,end), file = y.file()
    const other = await openSolver(physics), z = await yard(other.name)
    assert(work(z.a,z.id,other) && z.load(file) === "" && work(z.a,z.id,other))
    assert(z.row()[22] === -1 && z.row()[4] === 1 && z.row()[18] === y.row()[18])
    same(run(z,1,0,end),rows,say)
    return [file,rows]
}
for (const from of [1,330,600]) for (let end=0;end<2;end++) {
    y.seek(0,from)
    let now = 0
    for (let t=from;t<from+600;t++) {
        if (t%23 === 0) now = kinds.reduce((m,k)=>m|(random(4) ? 0 : k),0)|(random(30) ? 0 : DROP)
        press(y,solver,now)
    }
    assert.equal(y.row()[2],from+600)
    takes.push(await afresh("a branch"))
}
// A second run from the recording starts after the end of the first one, or inside
// it. The world of the first one has a bolt that the second one never fired.
for (const [first,second] of [[0,1],[0,0],[0,30],[59,61],[300,310]]) {
    y.seek(0,first)
    press(y,solver,FIRE)
    if (second === 30) for (let t=0;t<50;t++) press(y,solver,RIGHT)
    y.seek(0,second)
    press(y,solver,FIRE)
    for (let t=0;t<70;t++) press(y,solver,t%9 ? UP : CRANE_RIGHT)
    await afresh(`a run from ${second} after one from ${first}`)
}
// The longest run, and another end of it from late ticks. Each one needs a world that
// gets all that came and went before.
y.seek(0,END)
for (let t=END,now=0;t<2400;t++) {
    if (t%23 === 0) now = kinds.reduce((m,k)=>m|(random(4) ? 0 : k),0)
    press(y,solver,now)
}
takes.push(await afresh("the longest run"))
for (const from of [2395,1690]) {
    y.seek(1,from)
    for (let t=0;t<200 && from+t<2400;t++) press(y,solver,t%40<20 ? UP|FIRE : LEFT|SHOVE)
    takes.push(await afresh("a late end"))
}

// --- Without the solver --------------------------------------------------------------
// The keys and the boxes of what rests give the same game, in each of its numbers.
const played = (y,take,end) => Array.from({length:end+1},(_,t)=>{ y.seek(take,t); return y.state().join() })
const alone = await yard("")
assert.equal(alone.a.hst_job(alone.id),0)
y.seek(0,0)
takes.unshift([y.file(),first])
for (const [file,rows] of takes) {
    assert.equal(alone.load(file),"")
    assert.equal(y.load(file),"")
    assert(work(y.a,y.id,solver))
    const end = rows.length-1
    assert.deepEqual(played(alone,1,end),played(y,1,end))
    alone.seek(1,end)
    assert(alone.row()[4] === 0 && alone.row()[18] === 0 && alone.result().length === 0)
}
// The solver goes at tick 620, and the load falls through its own boxes. With the
// solver this run would be another one. So it has to stop where the run says.
const off = on => assert(y.a.hst_live(y.id,on ? 1 : 0))
y.seek(0,620)
off(false)
for (let t=620;t<660;t++) press(y,solver,t === 620 ? DROP : 0)
assert(y.row()[18] === 620 && y.row()[8] === 43)
const apart = played(y,1,660), halfway = y.file()
off(true)
for (const z of [y,alone]) {
    assert.equal(z.load(halfway),"")
    assert(work(z.a,z.id,solver))
    assert.deepEqual(played(z,1,660),apart)
    assert(z.row()[22] === -1 && z.row()[18] === (z === y ? 620 : 0))
}
// The check knows that it cannot do the rest. A new end has no check.
y.seek(1,660)
assert(y.a.hst_again(y.id,1) && work(y.a,y.id,solver))
assert(y.row()[21] === -1 && y.row()[19] === 620 && y.row()[28] === 620 && y.row()[2] === 660)
press(y,solver,0)
assert(y.row()[28] === 0 && y.row()[19] === 0 && y.row()[2] === 661)
// And a run that never had a solver.
y.seek(0,0)
off(false)
for (let t=0;t<200;t++) press(y,solver,t%30 ? RIGHT : JUMP)
const without = played(y,1,200), bare = y.file()
off(true)
assert(y.load(bare) === "" && y.a.hst_job(y.id) === 0)
assert.deepEqual(played(y,1,200),without)
assert(y.row()[18] === 0 && y.row()[22] === -1 && !y.a.hst_again(y.id,1))
// A check that cannot open, restore or go on says so, and it did not finish.
for (const [name,start] of [["open",1],["load",0],["tick",1]]) {
    const z = await yard(solver.name)
    assert(work(z.a,z.id,solver))
    z.seek(0,500)
    let n = 0
    const fails = name === "open" ? {...solver,open() { throw new WebAssembly.RuntimeError("no room") }} : name === "load" ? {...solver,load:()=>false} : {...solver,tick:(words,build)=>n++ === 40 ? null : solver.tick(words,build)}
    assert(z.a.hst_again(z.id,start) && work(z.a,z.id,fails))
    const v = z.row()
    assert(v[29] === 1 && v[4] === 0 && v[21] === -1 && v[20]+v[19]<v[28] && v[28] === END,`${name}: ${v.slice(18,30)}`)
}
// A restored world that is not the one of the run does not go on with it.
{
    const z = await yard(solver.name)
    assert(work(z.a,z.id,solver))
    z.seek(0,500)
    const turned = {...solver,tick:(words,build)=>{ const out = solver.tick(words,build); if (out && !build) out[5] ^= 1; return out }}
    assert(z.a.hst_press(z.id,0) && work(z.a,z.id,turned))
    assert(z.row()[4] === 0 && z.row()[1] === 501 && z.row()[18] === 500)
}
// Nor does a saved state from which a check did not come out the same. Both takes
// have it here. A new end at that very tick goes on from the one before.
{
    const z = await yard(solver.name), loaded = []
    assert(work(z.a,z.id,solver))
    z.seek(0,500)
    press(z,solver,0)
    z.seek(0,500)
    const count = z.row()[26]
    let broken = false
    const turned = {...solver,load:b=>{ broken = true; loaded.push(Buffer.from(b)); return solver.load(b) },tick:(words,build)=>{ const out = solver.tick(words,build); if (broken && out && !build) out[5] ^= 1; return out }}
    assert(z.a.hst_again(z.id,0) && work(z.a,z.id,turned))
    assert(z.row()[20] === 480 && z.row()[21] === 481 && z.row()[26] === count-1)
    for (const take of [1,0]) {
        z.seek(take,480)
        const honest = {...solver,load:b=>{ loaded.push(Buffer.from(b)); return solver.load(b) }}
        press(z,honest,0)
        assert(z.row()[4] === 1 && z.row()[1] === 481 && z.row()[18] === 481)
    }
    assert(loaded.length === 3 && loaded.slice(1).every(b=>!b.equals(loaded[0])))
}
// A file from another solver keeps its boxes from the tick on at which both differ.
const bent = {...solver,tick:(words,build)=>{ const out = solver.tick(words,build); if (out && !build && ++bent.ticks === 300) out[4+15*(out[0]-1)+1] ^= 1; return out },ticks:0}
assert.equal(y.load(takes[0][0]),"")
assert(work(y.a,y.id,bent))
assert(y.row()[22] === 300 && y.row()[18] === 299)
assert.deepEqual(played(y,1,END),played(alone.load(takes[0][0]) === "" && alone,1,END))
// That stays true of an end after it, and not of one before it.
for (const [from,says] of [[400,300],[200,-1]]) { y.seek(1,from); press(y,solver,0); assert(y.row()[22] === says && y.row()[1] === from+1) }
// It can fail at any tick. The game goes on without it.
for (const bad of [0,1,2,400]) {
    let n = 0
    const broken = {...solver,tick:(words,build)=>n++ === bad ? null : solver.tick(words,build)}
    const z = await yard(solver.name)
    assert(work(z.a,z.id,broken))
    z.seek(0,END)
    assert(z.row()[4] === 0 && z.row()[18] === Math.max(bad-1,0) && z.row()[5] !== -72000)
    z.seek(0,10)
    assert(z.a.hst_press(z.id,RIGHT) && z.a.hst_job(z.id) === 0 && z.row()[1] === 11)
}

// --- What the solver does ------------------------------------------------------------
// Play the recording in a new session with another solver or other commands.
async function play(solver,change) {
    const z = await yard(solver.name)
    let t = 0
    const through = {...solver,tick:(words,build)=>{ if (!build) { change?.(t,words); t++ }; return solver.tick(words,build) }}
    assert(work(z.a,z.id,through) && t === END)
    return z
}
// A bolt goes four metres in a tick, and the fence is four centimetres thick. It
// only stays inside if the solver looks at the whole way.
const added = (words,id) => { for (let i=0;i<words.length;) { if (words[i] === 1 && words[i+1] === id) return i; i += [0,19,2,13,2,9,5,5,11,14,11,4][words[i]] } return -1 }
const reach = async fast => {
    let most = -99
    const z = await play(solver,(t,words)=>{ const i = added(words,200); if (i>=0) { assert(words[i+4] === 1); words[i+4] = fast } })
    for (let t=181;t<250;t++) { z.seek(0,t); most = Math.max(most,body(z.result(),200).at[0]) }
    return most
}
const [kept,lost] = [await reach(1),await reach(0)]
assert(kept<9 && kept>8.5 && lost>12,`${kept} ${lost}`)
// The load swings, and the rope keeps its length.
let out = 0, long = 0
first.forEach((row,t)=>{ if (!t || t>640) return; y.seek(0,t); const r = y.result(), v = y.row(), l = body(r,3).at, x = v[11]/M; out = Math.max(out,Math.hypot(l[0]-x,l[2])); long = Math.max(long,Math.hypot(l[0]-x,l[1]-6.68,l[2])) })
assert(out>3 && long<4.58 && long>4.5,`${out} ${long}`)
console.log(`A bolt stays inside the fence at ${kept.toFixed(2)} m. Without a search of its whole way it is at ${lost.toFixed(2)} m. The load swings ${out.toFixed(2)} m to the side.`)

// --- Questions -------------------------------------------------------------------------
// The same questions for the solver and for the collision of the person, with the
// layers, masks and exclusion of both. At tick 190 all boxes lie as they were put.
// At tick 620 the pile is turned and leans, and the boxes of the game are smaller.
const float = v => { const f = new DataView(new ArrayBuffer(4)); f.setFloat32(0,v); return f.getUint32(0) }
const questions = {190:[0,0,0],620:[0,0,0]}
function compare(t) {
    y.seek(0,t)
    const saved = solver.save()
    for (let n=0;n<1500;n++) {
        const kind = n%3, units = (from,to) => Math.round((from+(to-from)*random(1e6)/1e6)*M)
        const at = [units(-8,8),units(.1,3.2),units(-5,5)], way = [units(-6,6),units(-2,2),units(-4,4)], half = [units(.05,.6),units(.05,.6),units(.05,.6)]
        // Half of them go where the crates are.
        if (n&1) { at[0] = units(2.5,7); at[2] = units(-1,2.4) }
        // What rests goes through the person, so that layer is not one of these.
        const layer = [1,4,8,16,32][random(5)], mask = random(3) ? 0xffffffff : 1<<random(6), exclude = random(3) ? 0 : 40+random(13)
        const game = grow => lend(y.a,Int32Array.from([...at,...way,...half.map(v=>v+grow)]),p=>lend(y.a,new Int32Array(64),q=>{ const k = y.a.hst_ask(y.id,kind,layer,mask,exclude,p,9,q,64); assert(k>=0); return [...new Int32Array(y.a.memory.buffer,q,2*k)] }))
        const words = [8+kind,7,layer,mask,exclude,...at.map(v=>float(v/M)),...(kind<2 ? way.map(v=>float(v/M)) : []),...(kind ? half.map(v=>float(v/M)) : [])]
        const r = solver.tick(Uint32Array.from(words),false), from = 4+15*r[0]+7*r[1]
        assert(solver.load(saved))
        // The fixed boxes of the yard and the crates. A barrel is round for the solver.
        const both = id => id>=20 && id !== 22 && id<60
        const theirs = new Map(), ours = new Map(), ids = v => v.filter((_,i)=>!(i%2)).filter(both)
        for (let i=0;i<r[2];i++) { const id = r[from+6*i+1]; if (both(id) && !theirs.has(id)) theirs.set(id,number(r,from+6*i+2)) }
        const mine = game(0)
        for (let i=0;i<mine.length;i+=2) if (both(mine[i])) ours.set(mine[i],mine[i+1]/1e6)
        const wide = new Set(ids(game(kind ? 540 : 0))), thin = new Set(ids(game(kind ? -540 : 0)))
        for (const id of new Set([...theirs.keys(),...ours.keys()])) {
            if (theirs.has(id) && ours.has(id)) {
                // Both know the same way to it, within two centimetres.
                if (t === 190 && kind<2) assert(Math.abs(theirs.get(id)-ours.get(id))*Math.hypot(...way)<.02*M,`${kind} ${id} ${theirs.get(id)} ${ours.get(id)}`)
                questions[t][0]++
            } else if (t === 190 ? kind && wide.has(id) && !thin.has(id) : ours.has(id)) questions[t][1]++ // A bare touch of 15 mm can go either way.
            else { assert(t === 620,`${kind} ${id} at ${t}`); questions[t][2]++ }
        }
    }
}
{
    const z = await play(solver,t=>{ if (questions[t]) compare(t) })
    same(run(z,0),first,"the recording with questions")
}
const [flat,pile] = [questions[190],questions[620]]
assert(flat[0]>500 && flat[1]<20 && flat[2] === 0 && pile[0]>300 && pile[1]<10,String([flat,pile]))
console.log(`With all boxes flat both collisions gave the same ${flat[0]} hits. ${flat[1]} more were a bare touch. In the pile the solver hits ${pile[2]} times what is not solid for the person, and ${pile[1]} times it is the other way round.`)

// The run that is in the repository is still this one.
if (saved) assert.equal(takes[0][0],readFileSync(saved).toString().trim(),"recording.json is out of date")

// --- For the other host -----------------------------------------------------------------
// Each run with all its ticks. Then the state of this solver at some ticks, with what
// it had to do to get there and all commands that follow.
if (target) {
    const states = []
    for (const [n,from] of [[0,180],[0,600],[2,600]]) {
        const jobs = [], z = await yard(solver.name)
        let saved
        const noted = {...solver,tick:(words,build)=>{ const out = solver.tick(words,build); if (!build && jobs.push(words) === from) saved = solver.save(); return out }}
        assert(work(z.a,z.id,noted))
        jobs.length = 0
        assert(z.load(takes[n][0]) === "" && work(z.a,z.id,noted))
        // The parts at that tick, as a session asks for them.
        z.seek(1,from)
        let parts
        const asked = {...solver,tick:(words,build)=>{ if (build) parts = words; return solver.tick(words,build) }}
        assert(z.a.hst_again(z.id,0) && work(z.a,z.id,asked) && parts.length)
        states.push([n,from,parts,saved,jobs.slice(from)])
    }
    const blobs = [], put = b => { const v = Buffer.from(b.buffer ?? b,b.byteOffset ?? 0,b.byteLength); blobs.push(v); return v.length }
    const head = {
        solver:solver.name, late:takes.length-1,
        takes:takes.map(([file,rows])=>({file,rows:rows.map(put)})),
        states:states.map(([take,tick,parts,bytes,jobs])=>({take,tick,parts:put(parts),bytes:put(bytes),jobs:jobs.map(put)})),
    }
    const text = Buffer.from(JSON.stringify(head)), size = Buffer.alloc(4)
    size.writeUInt32LE(text.length)
    writeFileSync(target,Buffer.concat([size,text,...blobs]))
}
