// Offline comparison against the Wasm actually embedded by webexport.
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {readFileSync, writeFileSync, mkdtempSync, rmSync} from "node:fs"
import {tmpdir} from "node:os"
import {join} from "node:path"
import {crc32, deflateSync, inflateSync} from "node:zlib"
import {createTerrain,TERRAIN_LIMIT} from "./engine.mjs"

const html = readFileSync("target/terrain.html","utf8")
const wasm = Buffer.from(html.match(/id="terrainWasm">([A-Za-z0-9+/=]+)<\/script>/)[1],"base64")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)),[])
assert.deepEqual(wasm,readFileSync("target/terrain.wasm"))
const host = await createTerrain(wasm)
function cli(args, input, reject = false) {
    const res = spawnSync(process.argv[2] || "target/terrainctl",args,{input,timeout:10000,maxBuffer:4<<20})
    assert.equal(res.status,reject ? 1 : 0,String(res.stderr))
    if (reject) assert.equal(res.stdout.length,0)
    return res.stdout
}
function equal(bytes,other,note) {
    assert(Buffer.from(bytes).equals(Buffer.from(other)),note)
}
function pixels(png) {
    // The engine emits one RGBA IDAT and filter zero on every row.
    const w = png.readUInt32BE(16), h = png.readUInt32BE(20)
    assert.equal(w,384)
    assert.equal(h,192)
    const raw = inflateSync(png.subarray(41,41+png.readUInt32BE(33)))
    const out = Buffer.alloc(4*w*h)
    for (let y = 0; y < h; ++y) {
        const row = y*(4*w+1)
        assert.equal(raw[row],0)
        raw.copy(out,y*4*w,row+1,row+1+4*w)
    }
    return out
}
const authored = cli(["example"])
assert.equal(authored.toString("ascii",0,4),"FWTD")
const initial = host.example()
equal(initial.save(),authored,"Native level")
equal(initial.atlas(),cli(["atlas"],authored),"Native atlas PNG")
equal(initial.manifest(),cli(["manifest"],authored),"Native atlas JSON")
assert.deepEqual(initial.report(),JSON.parse(cli(["inspect"],authored)))
const repack = {Pack:{width:53}}
const packed = cli(["edit",JSON.stringify(repack)],authored)
const changed = host.open(authored)
changed.command(repack)
equal(changed.save(),packed,"Native repack")
equal(changed.atlas(),cli(["atlas"],packed),"Repacked atlas PNG")
equal(changed.manifest(),cli(["manifest"],packed),"Repacked atlas JSON")
assert.notEqual(initial.manifest(),changed.manifest())
for (const id of [1,12,16,17,28,35]) {
    const art = cli(["sheet",String(id)],authored)
    equal(art,initial.sheet(id),"Source pixels for " + id)
    equal(art,changed.sheet(id),"Repacked source pixels for " + id)
    if (id <= 16) equal(art,initial.sheet(1),"One sheet for all masks")
}
for (const bad of [0,36,129,2**32+1]) {
    assert.throws(() => initial.sheet(bad))
    cli(["sheet",String(bad)],authored,true)
}
assert.deepEqual(initial.report().tiles,changed.report().tiles)
assert.deepEqual(initial.report().resolved,changed.report().resolved)
assert(changed.close() && !changed.close())
assert.throws(() => changed.report())
const replay = host.open(packed)
const native = cli(["trace"],authored)
equal(native,cli(["trace"],packed),"Repacking changed a boundary")
const samples = native.toString().trim().split("\n").map(line => JSON.parse(line))
assert.equal(samples.length,162)
const rgba = new Uint8ClampedArray(384*192*4), other = rgba.slice()
const nanos = i => Math.ceil(i*1e9/60)
initial.command("Replay")
replay.command("Replay")
for (const [tick,expected] of samples.entries()) {
    if (tick) {
        initial.command({Step:{input:0}})
        replay.advance(nanos(tick)-nanos(tick-1))
    }
    assert.deepEqual(initial.sample(),expected,"First pose difference at " + tick)
    assert.deepEqual(replay.sample(),expected,"First repacked pose difference at " + tick)
    initial.paint(rgba)
    replay.paint(other)
    equal(rgba,other,"First repacked pixel difference at " + tick)
    const png = cli(["frame",String(tick)],authored)
    equal(png,initial.frame(),"First PNG difference at " + tick)
    equal(pixels(png),rgba,"First display difference at " + tick)
    if ([0,7,37,48,79,161].includes(tick)) {
        replay.paint(other,7,true)
        const overlay = cli(["frame",String(tick),"collisions"],packed)
        equal(overlay,replay.frame(true),"Overlay bytes at " + tick)
        equal(pixels(overlay),other,"Overlay pixels at " + tick)
        assert(!Buffer.from(other).equals(Buffer.from(rgba)))
    }
}
for (const tick of [6,7,48,54,55,78,86,115,161]) assert(samples[tick].grounded)
assert.equal(samples[6].x,31)
assert.equal(samples[7].x,33)
assert.equal(samples[48].y,98)
assert.equal(samples[161].x,341)
for (const e of [initial,replay]) e.command("Stop")
equal(replay.save(),packed,"Watching changed the level")

function stroke(tile,cells,layer=1,fill=false) {
    return {Stroke:{brush:{layer,tile,cells,fill}}}
}
const origin = {x:0,y:0}, corner = {x:23,y:11}
const line = stroke(1,[origin,{x:1,y:0},{x:2,y:0}])
initial.paint(other,7,true,line.Stroke.brush)
equal(initial.save(),authored)
initial.command(line)
initial.paint(rgba,7,true)
equal(rgba,other,"Stroke preview")
const painted = cli(["edit",JSON.stringify(line)],authored)
equal(painted,initial.save(),"Native stroke")
initial.command("Undo")
const original = initial.report()
assert(original.redo)
for (const bad of [stroke(1,[origin,{x:1,y:12}]),stroke(2,[origin]),stroke(17,[corner],3),
    stroke(1,[origin,corner],0,true),stroke(1,[{x:2**32,y:0}]),{Pack:{width:513}},{Pack:{width:53,extra:true}}]) {
    assert.throws(() => initial.command(bad))
    assert.deepEqual(initial.report(),original)
    cli(["edit",JSON.stringify(line),JSON.stringify(bad)],authored,true)
}
initial.command("Redo")
equal(initial.save(),painted)
for (const corrupted of [authored.slice(0,-1),Buffer.from("FWTR"),Buffer.alloc(TERRAIN_LIMIT+1)]) {
    assert.throws(() => host.open(corrupted))
    equal(initial.save(),painted)
    cli(["inspect"],corrupted,true)
}
const blank = host.blank()
equal(blank.save(),cli(["blank"]))
for (let i = 0; i < 14; ++i) blank.command(stroke(i%2 ? 0 : 1,[origin],1,true))
assert.equal(blank.report().remaining,64)
const exact = stroke(17,Array.from({length:64},(_,i) => ({x:i%24,y:Math.floor(i/24)})))
blank.command(exact)
const full = blank.save()
assert.equal(blank.report().remaining,0)
assert.throws(() => blank.command(stroke(1,[corner])),/full/)
blank.command("Undo")
assert.throws(() => blank.command(stroke(1,[origin],1,true)),/full/)
blank.command("Redo")
equal(blank.save(),full)
assert(blank.close())

// An independent 8 × 8 PNG with a distinct RGBA value in every pixel.
function word(n) { const data = Buffer.alloc(4); data.writeUInt32BE(n); return data }
function chunk(kind,data) {
    const body = Buffer.concat([Buffer.from(kind),data])
    return Buffer.concat([word(data.length),body,word(crc32(body))])
}
const rows = Buffer.alloc(8*33)
for (let i = 0; i < 64; i++) rows.writeUInt32BE((i+1)*0x1010101,1+4*i+Math.floor(i/8))
const src = Buffer.concat([Buffer.from("89504e470d0a1a0a","hex"),
    chunk("IHDR",Buffer.concat([word(8),word(8),Buffer.from([8,6,0,0,0])])),
    chunk("IDAT",deflateSync(rows)),chunk("IEND",Buffer.alloc(0))])
const temp = mkdtempSync(join(tmpdir(),"terrain-"))
try {
    const file = join(temp,"sheet.png")
    writeFileSync(file,src)
    assert.throws(() => initial.slice(src,3,2))
    assert.throws(() => initial.slice(src,8,8,true))
    equal(initial.save(),painted)
    initial.slice(src,2,2,true)
    const imported = cli(["slice",file,"2","2","auto"],painted)
    equal(initial.save(),imported)
    const output = Buffer.from(initial.sheet(38))
    equal(inflateSync(output.subarray(41,41+output.readUInt32BE(33))),rows,"Sheet pixels in mask order")
    const sprite = {Sprite:{id:36,settings:{kind:"OneWay",x:0,y:1,width:2,height:1,pivot_x:0,pivot_y:2}}}
    const path = stroke(36,[origin,{x:1,y:0}])
    for (const action of [sprite,path]) initial.command(action)
    const final = cli(["edit",JSON.stringify(sprite),JSON.stringify(path)],imported)
    equal(initial.save(),final)
    assert.equal(initial.report().resolved[288],38)
    equal(initial.atlas(),cli(["atlas"],final))
    equal(initial.manifest(),cli(["manifest"],final))
    initial.command("Undo")
    initial.command("Undo")
    initial.command("Undo")
    assert.throws(() => initial.command(path))
    for (let i = 0; i < 3; ++i) initial.command("Redo")
    equal(initial.save(),final)
} finally { rmSync(temp,{recursive:true,force:true}) }
assert(initial.close() && replay.close())
console.log("Native and packaged terrain Wasm match files, input edits, atlas pixels, manifests, all 162 poses and RGBA frames, and six collision overlays.")

if (process.argv.includes("--profile")) {
    const runs = [host.open(authored),host.open(packed)]
    const step = [[],[]], paint = [[],[]]
    for (let pass = 0; pass < 12; pass++) {
        for (const i of pass%2 ? [1,0] : [0,1]) {
            const e = runs[i]
            e.command("Replay")
            let simulation = 0, rendering = 0
            for (let tick = 1; tick <= 161; ++tick) {
                const dt = nanos(tick)-nanos(tick-1)
                const start = performance.now()
                e.advance(dt)
                const middle = performance.now()
                e.paint(rgba)
                const end = performance.now()
                simulation += middle-start
                rendering += end-middle
            }
            assert.deepEqual(e.sample(),samples.at(-1))
            e.command("Stop")
            if (pass >= 3) { step[i].push(simulation); paint[i].push(rendering) }
        }
    }
    const median = data => +(data.sort((a,b)=>a-b)[4]*1000/161).toFixed(2)
    for (const [i,e] of runs.entries()) {
        console.log(JSON.stringify({width:JSON.parse(e.manifest()).width,advance_us:median(step[i]),paint_copy_us:median(paint[i])}))
        assert(e.close())
    }
}
