// The yard without any solver, as a player has it whose device cannot run one. Play
// the saved run from its keys and boxes, other keys with the same boxes, and ticks
// that no solver made. Refuse damaged files. Write all numbers for verify.py.
import assert from "node:assert/strict"
import {readFileSync, writeFileSync} from "node:fs"
import {lend} from "./solver.mjs"

const [,,game,saved,target] = process.argv
const {instance:{exports:a}} = await WebAssembly.instantiate(readFileSync(game))
a.__wasm_call_ctors()
const id = a.hst_open(0,0), NUMBERS = 40+4*20, END = 960
assert(id && a.hst_job(id) === 0)
const row = (take,tick) => { assert(a.hst_seek(id,take,tick)); return lend(a,new Int32Array(NUMBERS),p=>{ assert(a.hst_read(id,p,NUMBERS)); return new Int32Array(a.memory.buffer,p,NUMBERS).slice() }) }
const load = b => lend(a,b,p=>lend(a,new Uint8Array(200),q=>{ const n = a.hst_load(id,p,b.length,q,200); return Buffer.from(new Uint8Array(a.memory.buffer,q,n)).toString() }))
const write = () => { const n = a.hst_write(id,0,0); return Buffer.from(lend(a,new Uint8Array(n),p=>{ a.hst_write(id,p,n); return new Uint8Array(a.memory.buffer,p,n).slice() })) }
const state = () => { const n = a.hst_state(id,0,0); return lend(a,new Int32Array(n),p=>{ a.hst_state(id,p,n); return new Int32Array(a.memory.buffer,p,n).slice() }) }
// Each tick has what the page shows, and then every number of the game.
const rows = end => Array.from({length:end+1},(_,t)=>{ const v = row(1,t), s = state(); return Int32Array.of(...v,s.length,...s) })
const whole = v => v.subarray(NUMBERS).join(), same = (p,q) => p.length === q.length && p.every((v,t)=>whole(v) === whole(q[t]))
// The checksum of a file, as session.blood has it.
function sealed(b) {
    const words = [b.keys.length,b.boxes.length,...b.keys,...b.boxes.flatMap(x=>[x.tick,x.id,x.at.length,...x.at]),...b.checks]
    let h = 0xcbf29ce484222325n
    for (const w of words) h = BigInt.asUintN(64,(h^BigInt.asUintN(32,BigInt(Math.trunc(w))))*0x100000001b3n)
    return {...b,sum:Math.max(1,Number(h>>32n^h&0xffffffffn))}
}

const file = readFileSync(saved), run = JSON.parse(file), takes = []
assert(run.keys.length === END && run.boxes.length>20 && run.checks.every(Boolean))
assert.equal(load(file),"")
const first = rows(END)
assert.equal(sealed(run).sum,run.sum)
// The comparison sees one box that is one unit wider, where nobody is.
const wider = structuredClone(run)
wider.boxes.find(b=>b.id === 60).at[3]++
assert.equal(load(Buffer.from(JSON.stringify(sealed(wider)))),"")
const other = rows(END)
assert(!same(other,first) && other.every((v,t)=>v.subarray(0,NUMBERS).every((n,i)=>n === first[t][i])))
assert.equal(load(file),"")
takes.push([file.toString(),first])
// The person stands on a crate that a solver put there once, until the load falls.
const gone = run.boxes.find(b=>b.id === 43 && !b.at.length && b.tick>600).tick
assert(first[600][8] === 43 && Math.abs(first[600][6]/36000-1.6)<.01 && first[gone+1][8] !== 43 && first[END][8] === 20)
assert(first[END][4] === 0 && first[END][15]>0)
const again = JSON.parse(write())
assert.deepEqual([again.keys,again.boxes],[run.keys,run.boxes])

// Other keys from six ticks on. What rests there stays.
let seed = 421
const random = n => { seed = (Math.imul(seed,1664525)+1013904223)>>>0; return Math.floor(seed/2**32*n) }
for (let n=0;n<6;n++) {
    assert.equal(load(file),"")
    row(1,100*n)
    let now = 0
    for (let t=100*n;t<END;t++) { if (t%19 === 0) now = random(1024); assert(a.hst_press(id,now)) }
    const played = rows(END), text = write()
    assert.equal(load(text),"")
    assert(same(rows(END),played))
    takes.push([text.toString(),played])
}
// New ticks go on with what rests, and stop at the longest run.
const live = () => { assert.equal(load(file),""); row(1,600); for (let t=600;t<2400;t++) assert(a.hst_press(id,t<640 ? 1 : 0) && a.hst_job(id) === 0); assert(!a.hst_press(id,0)); return rows(2400) }
const long = live()
assert(same(long.slice(0,601),first.slice(0,601)) && long[2400][15] === first[600][15] && same(live(),long))
takes.push([write().toString(),long])
assert(!a.hst_press(id,1024) && !a.hst_seek(id,2,0) && !a.hst_seek(id,1,2401) && !a.hst_again(id,1) && !a.hst_live(id,1))

// A damaged file changes nothing.
row(1,1500)
const change = f => { const b = structuredClone(run); f(b); return Buffer.from(JSON.stringify(sealed(b))) }, big = [-(2**31),2**31-1]
const bad = [Buffer.from(""),Buffer.from("{}"),Buffer.from([255,254]),file.subarray(0,file.length-4),Buffer.alloc(4_000_001,32),
    change(b=>{ b.format = "hoist 9" }),change(b=>{ b.keys.pop() }),change(b=>{ b.checks.push(1) }),change(b=>{ b.keys[7] = 1024 }),change(b=>{ b.keys[7] = -1 }),change(b=>{ b.keys[7] = 1.5 }),
    change(b=>{ b.keys = Array(2401).fill(0); b.checks = Array(2401).fill(0) }),change(b=>{ b.boxes[3].tick = 0 }),change(b=>{ b.boxes.at(-1).tick = END+1 }),change(b=>{ b.boxes.reverse() }),
    ...[0,4,20,70,72,200].map(id=>change(b=>{ b.boxes[0].id = id })),change(b=>{ b.boxes[0].at.pop() }),
    ...[...Array(6).keys()].flatMap(i=>big.map(v=>change(b=>{ b.boxes[0].at[i] = v }))),change(b=>{ b.boxes[0].at[3] = b.boxes[0].at[0] }),
    // Whole as JSON and wrong as a run: the sum, no boxes, the same box twice, a box that
    // goes before it came or does not change, one in the person, and a solver that comes back.
    Buffer.from(JSON.stringify({...run,boxes:[]})),Buffer.from(JSON.stringify({...run,keys:run.keys.with(5,1)})),
    change(b=>{ b.boxes.splice(1,0,b.boxes[0]) }),change(b=>{ b.boxes.unshift({tick:1,id:43,at:[]}) }),change(b=>{ b.boxes.splice(1,0,{...b.boxes[0],tick:b.boxes[0].tick+1}); b.boxes.sort((p,q)=>p.tick-q.tick) }),
    change(b=>{ b.boxes.push({tick:END,id:43,at:[first[END][5]-9000,0,first[END][7]-9000,first[END][5]+9000,20000,first[END][7]+9000]}) }),change(b=>{ b.checks[10] = 0 })]
for (const [i,b] of bad.entries()) { assert(load(b),`file ${i} was not refused`); assert.equal(row(1,1500)[1],1500); assert(whole(rows(1500)[1500]) === whole(long[1500])); assert(write().toString() === takes.at(-1)[0]) }
assert(same(rows(2400),long))

const blobs = [], put = v => { const b = Buffer.from(v.buffer,v.byteOffset,v.byteLength); blobs.push(b); return b.length }
const text = Buffer.from(JSON.stringify({states:[],takes:takes.map(([file,rows])=>({file,rows:rows.map(put)}))})), size = Buffer.alloc(4)
size.writeUInt32LE(text.length)
writeFileSync(target,Buffer.concat([size,text,...blobs]))
console.log(`Without a solver the saved run is the same game. ${takes.length} runs are for the other host. ${bad.length} damaged files were refused.`)
