// What the tests need of a session in Wasm: its tick as numbers, and a file of many
// ticks for verify.py.
import assert from "node:assert/strict"
import {lend} from "./solver.mjs"

export const NUMBERS = 40+4*20

// Each session has a module of its own. With `person` it is one on the track.
export async function sessions(wasm) {
    const code = await WebAssembly.compile(wasm)
    return async (name,person) => {
        const {exports:a} = await WebAssembly.instantiate(code)
        a.__wasm_call_ctors()
        const title = new TextEncoder().encode(name)
        const id = lend(a,title,p=>person ? lend(a,person,q=>a.hst_track(p,title.length,q,person.length)) : a.hst_open(p,title.length))
        assert(id)
        const read = (call,n,make) => lend(a,new make(n),p=>{ const k = call(p,n); assert(k>=0 && k<=n,`${k} of ${n}`); return new make(a.memory.buffer,p,k).slice() })
        return {
            a, id,
            seek:(take,tick) => { assert(a.hst_seek(id,take,tick),`${take} ${tick}`) },
            row:() => read((p,n)=>a.hst_read(id,p,n) ? n : -1,NUMBERS,Int32Array),
            log:() => { const v = read((p,n)=>3*a.hst_log(id,p,n),30000,Int32Array); return Array.from({length:v.length/3},(_,i)=>[...v.slice(3*i,3*i+3)]).reverse() },
            result:() => read((p,n)=>a.hst_result(id,p,n),8000,Uint32Array),
            state:() => read((p,n)=>a.hst_state(id,p,n),1000,Int32Array),
            pose:() => read((p,n)=>a.hst_pose(id,p,n),100,Float32Array),
            file:() => Buffer.from(read((p,n)=>a.hst_write(id,p,n),1<<20,Uint8Array)).toString(),
            load:text => { const b = Buffer.from(text); return lend(a,b,p=>lend(a,new Uint8Array(200),q=>{ const n = a.hst_load(id,p,b.length,q,200); return Buffer.from(new Uint8Array(a.memory.buffer,q,n)).toString() })) },
        }
    }
}

// What the game is at a boundary, without what is only about the session.
export function look(y,take,tick) {
    y.seek(take,tick)
    const v = y.row()
    v[0] = v[2] = 0
    for (let i=18;i<30;i++) if (i !== 27) v[i] = 0
    const game = y.state()
    return Buffer.concat([v,Int32Array.of(game.length),game,y.result()].map(x=>Buffer.from(x.buffer)))
}
export const same = (p,q,say) => { assert.equal(p.length,q.length); p.forEach((v,t)=>assert(v.equals(q[t]),`${say} at ${t}`)) }
export const number = (words,i) => { const f = new DataView(new ArrayBuffer(4)); f.setUint32(0,words[i]); return f.getFloat32(0) }
export const body = (words,id) => {
    const some = (k,from,n) => Array.from({length:n},(_,i)=>number(words,4+15*k+from+i))
    for (let k=0;k<words[0];k++) if (words[4+15*k] === id) return {at:some(k,1,3),turn:some(k,4,4),speed:some(k,8,3),spin:some(k,11,3),asleep:words[18+15*k] === 1}
    return null
}

// The checksum of a file, as session.blood has it.
export function sealed(b) {
    const words = [b.keys.length,b.boxes.length,...b.keys,...b.boxes.flatMap(x=>[x.tick,x.id,x.at.length,...x.at]),...b.checks]
    if (b.place) words.push(...b.told.flatMap(t=>[t.tick,t.struck,t.stage ? 1 : 0,t.rise.length,...t.rise]),b.place)
    let h = 0xcbf29ce484222325n
    for (const w of words) h = BigInt.asUintN(64,(h^BigInt.asUintN(32,BigInt(Math.trunc(w))))*0x100000001b3n)
    return {...b,sum:Math.max(1,Number(h>>32n^h&0xffffffffn))}
}

// Each run as [file, its ticks]. A state is [run, tick, parts, bytes, jobs after it].
export function pack(solver,takes,states = [],late = 0) {
    const blobs = [], put = b => { const v = Buffer.from(b.buffer ?? b,b.byteOffset ?? 0,b.byteLength); blobs.push(v); return v.length }
    const text = Buffer.from(JSON.stringify({
        solver, late, takes:takes.map(([file,rows])=>({file,rows:rows.map(put)})),
        states:states.map(([take,tick,parts,bytes,jobs])=>({take,tick,parts:put(parts),bytes:put(bytes),jobs:jobs.map(put)})),
    })), size = Buffer.alloc(4)
    size.writeUInt32LE(text.length)
    return Buffer.concat([size,text,...blobs])
}
