// Run the players' real release Wasm bridges. Time through the final CPU
// submission. Copy streams on a separate draw, outside both measurements.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {join} from "node:path"
import {createHash} from "node:crypto"
import {createCourse,createScene,Op} from "../gantry/engine.mjs"
import {loadArena} from "../bloodrush/bridge.mjs"

const [root, base] = process.argv.slice(2)
const aspect = 16/9
const binary = (path,name) => readFileSync(join(path,name+".wasm"))

// Observe the actual linear memories, including the private Gantry
// simulation module. Restore the loader before running any measurements.
async function prepare(create) {
    const memories = []
    const instantiate = WebAssembly.instantiate
    WebAssembly.instantiate = async (...params) => {
        const result = await instantiate(...params)
        memories.push(result.instance.exports.memory)
        return result
    }
    try {
        const item=await create()
        item.memory = () => memories.reduce((n,m)=>n+m.buffer.byteLength,0)
        return item
    } finally {
        WebAssembly.instantiate = instantiate
    }
}

async function freight(path) {
    const course=await createCourse(binary(path,"gantry"))
    const art=await createScene(binary(path,"gantryart"))
    const pose=[.28,.4,7.5,aspect]
    assert(course.command(Op.demo,4))
    return {
        seek(t) { return course.command(Op.seek,t) },
        frame(sink) { art.draw(sink,course,pose,false) },
        close() { art.close(); course.close() },
    }
}

async function rush(path) {
    const game=await loadArena(binary(path,"bloodrush").toString("base64"))
    assert.equal(game.elapsed(6_816_666_667n),409)
    for (let t=0;t<409;t++) game.step({buttons:0,turn:0,look:0,weapon:0,speed:850,damage:25})
    return {
        seek(t) { return game.scrub(t) },
        frame(sink) { game.draw(sink,aspect) },
    }
}

async function overview(source) {
    const {instance:{exports:a}} = await WebAssembly.instantiate(binary(root,"look"))
    a.__wasm_call_ctors()
    const capacity=32+8192*10, out=a.blood_alloc((capacity+64)*4,16)>>>0
    const id=a.look_open(source)
    assert(out && id)
    return {
        seek(t) { return a.look_seek(id,t) },
        frame(sink) {
            const count=a.look_frame(id,aspect,0,.96,out,capacity)
            assert(a.look_state(id,out+capacity*4,64))
            sink.draw(new Float32Array(a.memory.buffer,out,capacity),count)
        },
        close() { a.look_drop(id) },
    }
}

const submit = {draw(){},cast(){}}
function capture(item) {
    const frames=[]
    function copy(words,n) {
        assert(n>0 && n%3===0 && 32+10*n<=words.length)
        frames.push(Buffer.from(new Uint8Array(words.buffer,words.byteOffset,(32+10*n)*4)))
    }
    item.frame({draw:copy,cast:copy})
    return frames
}
function stats(values) {
    const ms=values.sort((a,b)=>a-b)
    return [ms[48],ms[92]].map(t=>t.toFixed(4)).join("/")
}
for (const [source,game,end] of [[1,freight,1286],[2,rush,409]]) {
    const group = [await prepare(()=>game(root)),await prepare(()=>overview(source))]
    if (base) group.push(await prepare(()=>game(base)))
    for (const item of group) {
        item.samples=[]
        item.combined=[]
        item.peak=0
        item.hash=createHash("sha256")
    }
    for (let i=-16;i<=96;i++) {
        const t=Math.floor(Math.abs(i)*end/96)
        for (let j=0;j<group.length;j++) {
            const item=group[(i+18+j)%group.length]
            const start=performance.now()
            const ok=item.seek(t)
            const ready=performance.now()
            item.frame(submit)
            const done=performance.now()
            assert(ok)
            if (i>=0) {
                item.samples.push(done-ready)
                item.combined.push(done-start)
            }
        }
        for (const item of group) {
            item.frames=capture(item)
            assert.equal(item.frames.length,source===2 && item!==group[1] ? 3 : 1)
            let upload=0
            for (const data of item.frames) {
                item.hash.update(data)
                upload+=data.byteLength-128
            }
            item.peak=Math.max(item.peak,upload)
        }
        if (base) {
            const before=group[2].frames, after=group[0].frames
            for (let k=0;k<after.length;k++)
                assert(Buffer.compare(before[k],after[k])===0,"changed frame at "+t+" layer "+k)
        }
    }
    group.forEach((item,index)=>{
        console.log(game.name,["game","lookout","base"][index],
            "median/p95 ms frame",stats(item.samples),"seek+frame",stats(item.combined),
            "peak vertex bytes",item.peak,"linear bytes",item.memory(),"sha256",item.hash.digest("hex"))
        item.close?.()
    })
}
