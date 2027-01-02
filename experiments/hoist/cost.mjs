// What a tick of the yard costs, with and without its solver, and what it takes of
// memory. It runs in Node, and verify.py runs it in Chrome.
import {lend, openSolver, work} from "./solver.mjs"

export async function cost(game,physics) {
    const now = () => performance.now(), sorted = v => [...v].sort((a,b)=>a-b)
    const figures = v => { const s = sorted(v), at = p => s[Math.min(s.length-1,Math.floor(p*s.length))]; return {ticks:s.length,median:at(.5),p99:at(.99),most:s.at(-1)} }
    const began = now()
    const solver = await openSolver(physics)
    const ready = now()-began
    // Each way of playing has memory of its own, so that both can be told apart.
    const fresh = async () => { const {instance:{exports:x}} = await WebAssembly.instantiate(game); x.__wasm_call_ctors(); return x }
    const a = await fresh(), b = await fresh()
    const open = (a,name) => lend(a,new TextEncoder().encode(name),p=>a.hst_open(p,name.length))
    // Only the ticks of the solver. Every second round has more bodies awake.
    const ticks = [], asked = [], awake = []
    let bytes = 0
    const timed = {...solver,
        tick(words,build) { const from = now(), out = solver.tick(words,build), took = now()-from; if (!build) { ticks.push(took); asked.push(solver.asked()); awake.push(out[3]) } else solver.asked(); return out },
        save() { const out = solver.save(); solver.asked(); bytes = Math.max(bytes,out.length); return out },
    }
    const sessions = []
    let file
    for (let round=0;round<5;round++) {
        // Chrome may still translate the modules in the first round.
        if (round === 1) { ticks.length = asked.length = awake.length = 0 }
        const id = open(a,"x"), from = now()
        work(a,id,timed)
        if (round) sessions.push((now()-from)/960)
        const n = a.hst_write(id,0,0)
        file = lend(a,new Uint8Array(n),p=>{ a.hst_write(id,p,n); return new Uint8Array(a.memory.buffer,p,n).slice() })
        a.hst_drop(id)
    }
    // The same keys and boxes without a solver. This is the controller of the person.
    const alone = []
    for (let round=0;round<12;round++) {
        const id = open(b,""), from = now()
        const bad = lend(b,file,p=>lend(b,new Uint8Array(200),q=>b.hst_load(id,p,file.length,q,200)))
        if (bad) throw Error("The file was refused.")
        if (round) alone.push((now()-from)/960)
        b.hst_drop(id)
    }
    const busy = ticks.filter((_,i)=>awake[i]>=15)
    return {ready,solver:figures(ticks),busy:figures(busy),awake:Math.max(...awake),session:sorted(sessions)[2],alone:sorted(alone)[5],asked:figures(asked),state:bytes,memory:solver.bytes(),game:a.memory.buffer.byteLength,without:b.memory.buffer.byteLength,file:file.length}
}
if (typeof process !== "undefined" && process.argv[2]) {
    const {readFileSync} = await import("node:fs")
    console.log(JSON.stringify(await cost(readFileSync(process.argv[2]),readFileSync(process.argv[3])),(_,v)=>typeof v === "number" ? +v.toPrecision(3) : v,1))
}
