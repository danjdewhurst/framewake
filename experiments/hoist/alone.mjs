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
// What belongs to the game and not to the session.
const GAME = [1,5,6,7,8,9,10,11,12,13,15]
const rows = end => Array.from({length:end+1},(_,t)=>row(1,t)), same = (p,q) => p.length === q.length && p.every((v,t)=>GAME.every(i=>v[i] === q[t][i]))

const file = readFileSync(saved), run = JSON.parse(file), takes = []
assert(run.keys.length === END && run.boxes.length>20 && run.checks.every(Boolean))
assert.equal(load(file),"")
const first = rows(END)
takes.push([file.toString(),first])
// The person stands on a crate that a solver put there once, until the load falls.
const gone = run.boxes.find(b=>b.id === 43 && !b.at.length && b.tick>600).tick
assert(first[600][8] === 43 && Math.abs(first[600][6]/36000-1.6)<.01 && first[gone+1][8] !== 43 && first[END][8] === 20)
assert(first[END][4] === 0 && first[END][15]>0)
const again = JSON.parse(write())
assert.deepEqual([again.keys,again.boxes],[run.keys,run.boxes])

// Other keys meet the same boxes.
let seed = 421
const random = n => { seed = (Math.imul(seed,1664525)+1013904223)>>>0; return Math.floor(seed/2**32*n) }
for (let n=0;n<6;n++) {
    const other = {...run,keys:[...run.keys]}
    let now = 0
    for (let t=100*n;t<END;t++) { if (t%19 === 0) now = random(1024); other.keys[t] = now }
    const text = JSON.stringify(other)
    assert.equal(load(Buffer.from(text)),"")
    takes.push([text,rows(END)])
}
// New ticks go on with what rests, and stop at the longest run.
const live = () => { assert.equal(load(file),""); row(1,600); for (let t=600;t<2400;t++) assert(a.hst_press(id,t<640 ? 1 : 0) && a.hst_job(id) === 0); assert(!a.hst_press(id,0)); return rows(2400) }
const long = live()
assert(same(long.slice(0,601),first.slice(0,601)) && long[2400][15] === first[600][15] && same(live(),long))
takes.push([write().toString(),long])
assert(!a.hst_press(id,1024) && !a.hst_seek(id,2,0) && !a.hst_seek(id,1,2401) && !a.hst_again(id,1) && !a.hst_live(id,1))

// A damaged file changes nothing.
row(1,1500)
const change = f => { const b = structuredClone(run); f(b); return Buffer.from(JSON.stringify(b)) }, big = [-(2**31),2**31-1]
const bad = [Buffer.from(""),Buffer.from("{}"),Buffer.from([255,254]),file.subarray(0,file.length-4),Buffer.alloc(4_000_001,32),
    change(b=>{ b.format = "hoist 9" }),change(b=>{ b.keys.pop() }),change(b=>{ b.checks.push(1) }),change(b=>{ b.keys[7] = 1024 }),change(b=>{ b.keys[7] = -1 }),change(b=>{ b.keys[7] = 1.5 }),
    change(b=>{ b.keys = Array(2401).fill(0); b.checks = Array(2401).fill(0) }),change(b=>{ b.boxes[3].tick = 0 }),change(b=>{ b.boxes.at(-1).tick = END+1 }),change(b=>{ b.boxes.reverse() }),
    ...[0,4,20,70,72,200].map(id=>change(b=>{ b.boxes[0].id = id })),change(b=>{ b.boxes[0].at.pop() }),
    ...[...Array(6).keys()].flatMap(i=>big.map(v=>change(b=>{ b.boxes[0].at[i] = v }))),change(b=>{ b.boxes[0].at[3] = b.boxes[0].at[0] })]
for (const [i,b] of bad.entries()) { assert(load(b),`file ${i} was not refused`); assert.equal(row(1,1500)[1],1500); assert(write().toString() === takes.at(-1)[0]) }
assert(same(rows(2400),long))

const blobs = [], put = v => { const b = Buffer.from(v.buffer,v.byteOffset,v.byteLength); blobs.push(b); return b.length }
const text = Buffer.from(JSON.stringify({game:GAME,states:[],takes:takes.map(([file,rows])=>({file,rows:rows.map(put)}))})), size = Buffer.alloc(4)
size.writeUInt32LE(text.length)
writeFileSync(target,Buffer.concat([size,text,...blobs]))
console.log(`Without a solver the saved run is the same game. ${takes.length} runs are for the other host. ${bad.length} damaged files were refused.`)
