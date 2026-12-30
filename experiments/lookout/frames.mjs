// Release Wasm CPU work from frame entry to the return of the last
// triangle stream. No seeking, input copies, readback or GPU work.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {join} from "node:path"
import {createHash} from "node:crypto"

const [root, base] = process.argv.slice(2)
const aspect = 16/9, size = 32+10*65536
async function load(path,name) {
    const {instance:{exports:api}} = await WebAssembly.instantiate(readFileSync(join(path,name+".wasm")))
    api.__wasm_call_ctors()
    return api
}
function reserve(api,words) {
    const ptr = api.blood_alloc(words*4,16)>>>0
    assert(ptr)
    return ptr
}
function bytes(api,ptr,n) {
    assert(n>0 && n<=65536 && n%3===0)
    return new Uint8Array(api.memory.buffer,ptr,(32+10*n)*4)
}
async function freight(path) {
    const game = await load(path,"gantry"), art=await load(path,"gantryart")
    const id = game.yard_new()
    assert(id && game.yard_command(id,4,4))
    const view = reserve(game,64+207), input=reserve(art,236), out=reserve(art,size)
    new Float32Array(art.memory.buffer,input+232*4,4).set([.28,.4,7.5,aspect])
    let n
    return {
        seek(t) {
            assert(game.yard_command(id,1,t) && game.yard_view(id,view,64,view+256,207))
            const data = new Int32Array(art.memory.buffer,input,231)
            data.set(new Int32Array(game.memory.buffer,view,24))
            data.set(new Int32Array(game.memory.buffer,view+256,207),24)
        },
        frame() { n=art.art_frame(input,24,input+96,207,input+232*4,4,out,size) },
        read() { return [bytes(art,out,n)] },
        memory() { return game.memory.buffer.byteLength+art.memory.buffer.byteLength },
        close() { game.yard_drop(id) },
    }
}
async function rush(path) {
    const game = await load(path,"bloodrush")
    const id=game.rush_open()
    assert(id && game.rush_elapsed(id,6_816_666_667n)===409)
    for (let t=0;t<409;t++) assert(game.rush_step(id,0,0,0,0,850,25)>=0)
    // Keep both outputs for independent inspection after the timed section.
    const world=reserve(game,size), gun=reserve(game,size)
    let a,b
    return {
        seek(t) { assert(game.rush_scrub(id,t)) },
        frame() {
            a=game.rush_frame(id,aspect,0,world,size)
            b=game.rush_frame(id,aspect,1,gun,size)
        },
        read() { return [bytes(game,world,a),bytes(game,gun,b)] },
        memory() { return game.memory.buffer.byteLength },
        close() { game.rush_drop(id) },
    }
}
async function overview(source) {
    const app = await load(root,"look"), id=app.look_open(source)
    assert(id)
    const capacity=32+8192*10, out=reserve(app,capacity)
    let count
    return {
        seek(t) { assert(app.look_seek(id,t)) },
        frame() { count=app.look_frame(id,aspect,0,.96,out,capacity) },
        read() { return [bytes(app,out,count)] },
        memory() { return app.memory.buffer.byteLength },
        close() { app.look_drop(id) },
    }
}
for (const [source,game,end] of [[1,freight,1286],[2,rush,409]]) {
    const group = [await game(root),await overview(source)]
    if (base) group.push(await game(base))
    for (const item of group) {
        item.samples=[]
        item.peak=0
        item.hash=createHash("sha256")
    }
    for (let i=-16;i<=96;i++) {
        const t=Math.floor(Math.abs(i)*end/96)
        for (let j=0;j<group.length;j++) {
            const item=group[(i+18+j)%group.length]
            item.seek(t)
            const start=performance.now()
            item.frame()
            const elapsed=performance.now()-start
            if (i>=0) item.samples.push(elapsed)
            let upload=0
            for (const data of item.read()) {
                item.hash.update(data)
                upload+=data.byteLength-128
            }
            item.peak=Math.max(item.peak,upload)
        }
        if (base) {
            const before=group[2].read(), after=group[0].read()
            for (let k=0;k<after.length;k++)
                assert(Buffer.compare(before[k],after[k])===0,"changed frame at "+t+" layer "+k)
        }
    }
    group.forEach((item,index)=>{
        const ms=item.samples.sort((a,b)=>a-b)
        console.log(game.name,["game","lookout","base"][index],
            "median/p95 ms",ms[48].toFixed(4),ms[92].toFixed(4),"peak vertex bytes",item.peak,
            "linear bytes",item.memory(),"sha256",item.hash.digest("hex"))
        item.close()
    })
}
