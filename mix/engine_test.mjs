// Exercise the verified offline module and the native file reader with
// identical PCM samples. All input and output stays in a fresh directory.
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync} from "node:fs"
import {join, resolve} from "node:path"
import {tmpdir} from "node:os"
import {createMix} from "./engine.mjs"

const path = process.argv[2] ?? "target/mix.html"
const wasm = path.endsWith(".wasm") ? readFileSync(path) :
    Buffer.from(readFileSync(path,"utf8").match(/id="module">([A-Za-z0-9+/=]+)<\/script>/)[1],"base64")
const open = await createMix(wasm)
const cli = resolve(process.argv[3] ?? "target/ferry")
const dir = mkdtempSync(join(tmpdir(),"framewake-mix-"))
function file(name) { return join(dir,name) }
function run(status, ...args) {
    const r = spawnSync(cli,args,{cwd:dir,env:{},encoding:"utf8",timeout:10000})
    assert.equal(r.status,status,r.stderr || String(r.error))
    return status ? null : JSON.parse(r.stdout)
}
function music(n, channels) {
    const bytes = n*channels*2
    const wav = Buffer.alloc(bytes+44)
    wav.write("RIFF")
    wav.writeUInt32LE(36+bytes,4)
    wav.write("WAVEfmt ",8)
    wav.writeUInt32LE(16,16)
    wav.writeUInt16LE(1,20)
    wav.writeUInt16LE(channels,22)
    wav.writeUInt32LE(48000,24)
    wav.writeUInt32LE(96000*channels,28)
    wav.writeUInt16LE(2*channels,32)
    wav.writeUInt16LE(16,34)
    wav.write("data",36)
    wav.writeUInt32LE(bytes,40)
    for (let i = 0; i < n*channels; ++i) wav.writeInt16LE((i*53)%32768-16384,44+i*2)
    return wav
}
function source(bytes) {
    const file = new Blob([bytes])
    const reads = []
    return {size:file.size, reads, slice(start,end) {
        assert(start >= 0 && end <= file.size && end-start <= 16384)
        reads.push([start,end])
        return file.slice(start,end)
    }}
}
async function compare(name, track, voice, settings) {
    const args = [name+".wav"]
    const score = track && source(track)
    if (track) {
        writeFileSync(file(name+"-track.wav"),track)
        args.push(name+"-track.wav")
    }
    if (voice) {
        writeFileSync(file(name+"-radio.wav"),voice)
        args.push(name+"-radio.wav")
    }
    if (settings) {
        writeFileSync(file(name+".json"),settings)
        args.push(name+".json")
    }
    const native = run(0,...args)
    const wav = readFileSync(file(name+".wav"))
    assert.equal(wav.length,44+768000*4)
    assert.deepEqual(wav.subarray(0,44),music(768000,2).subarray(0,44))
    const d = await open(score,voice && new Blob([voice]))
    if (settings) assert(d.adjust(settings))
    const blocks = [11,2048,503,2047,1400,31]
    let pos = 0, block = 0
    while (pos < 768000) {
        await d.refill()
        const n = Math.min(768000-pos,blocks[block++ % blocks.length])
        const pcm = d.render(n)
        assert(wav.subarray(44+4*pos,44+4*(pos+n)).equals(
            Buffer.from(pcm.buffer,pcm.byteOffset,pcm.byteLength)),name+" mismatch at frame "+pos)
        pos += n
    }
    const report = d.state()
    for (const key of ["at","starts","missing","silent","underruns"]) assert.equal(report[key],native[key])
    assert.equal(report.underruns,0)
    assert.equal(report.starts,12)
    assert.equal(report.at,report.length)
    if (score) {
        assert.deepEqual(score.reads[0],[0,44])
        assert(score.reads.length > 180 && score.reads.slice(1).every(([at]) => at >= 44))
    }
    assert(d.close())
    assert(!d.close())
    assert.throws(() => d.state())
    assert.throws(() => d.render(0))
    // The destination remains byte-identical if the command is repeated.
    run(1,...args)
    assert.deepEqual(readFileSync(file(name+".wav")),wav)
    console.log(name,report.at,"stereo frames and",report.starts,"starts match, no missed music")
}

try {
    const d = await open()
    const saved = d.settings()
    const v = JSON.parse(saved)
    v.music.low_pass = 72
    v.effects.level = 47
    v.duck = 88
    const changed = JSON.stringify(v)
    assert(d.adjust(changed,4800))
    for (const invalid of [changed+"x",changed.replace("88","101"),"",changed.replace("false","42"), "{\"duck\":50}"])
        assert(!d.adjust(invalid))
    assert.equal(d.settings(),changed)
    assert(!d.adjust(saved,480001))
    assert(!d.seek(768001) && !d.seek(-1) && !d.listen(2147483648,0))
    assert(d.seek(11500))
    await d.refill()
    assert(d.pause(true))
    assert(d.render(1000).every(sample => sample === 0))
    assert.equal(d.state().at,11500)
    assert(d.pause(false))
    assert(d.render(1000,false).every(sample => sample === 0))
    assert.equal(d.state().silent,1000)
    assert.equal(d.state().starts,1)
    assert(d.trial() && !d.trial())
    assert(d.state().trial)
    assert(d.render(512).some(sample => sample !== 0))
    assert(d.discard() && !d.discard())
    assert.equal(d.state().starts,1)
    assert(d.close())

    await compare("demo")
    await compare("mono",music(2048,1))
    await compare("stereo",music(12347,2),music(11400,1),changed)
    symlinkSync("demo.wav",file("existing"))
    run(1,"existing")
    run(1,"refused","existing")
    writeFileSync(file("truncated"),music(48000,2).subarray(0,48))
    run(1,"refused","truncated")
    run(1,"refused","-","demo.wav")
    assert(!existsSync(file("refused")))
    assert.equal(readdirSync(dir).length,9)
    await assert.rejects(open(new Blob([music(2047,2)])))
    await assert.rejects(open(new Blob([readFileSync(file("truncated"))])))
    await assert.rejects(open(null,new Blob([music(9000,2)])))

    const ranges = source(music(96000,2))
    const stream = await open(ranges)
    const read = ranges.slice
    let release
    ranges.slice = (a,b) => ({arrayBuffer: () => new Promise(resolve => {
        release = () => resolve(read(a,b).arrayBuffer())
    })})
    stream.render(100)
    const pending = stream.refill()
    assert.equal(stream.refill(),pending)
    assert(stream.seek(0))
    release()
    await pending
    assert.equal(stream.state().queued,0)
    assert(stream.render(1000).every(x => !x))
    stream.render(512)
    assert.equal(stream.state().underruns,1)
    assert.equal(stream.state().missing,1512)
    ranges.slice = read
    await stream.refill()
    assert.equal(ranges.reads.at(-2)[0],44+1512*4)
    assert(stream.render(512).some(x => x !== 0))
    assert.equal(stream.state().missing,1512)
    ranges.slice = () => ({arrayBuffer: async () => { throw new Error("file removed") }})
    const failed = stream.refill()
    assert(stream.seek(400))
    await failed // A rejected range from the old position is obsolete.
    await assert.rejects(stream.refill(),/file removed/)
    ranges.slice = read
    await stream.refill()
    assert.equal(stream.state().at,400)
    assert.equal(stream.state().queued,8192)
    // Startup may already be awaiting a read when the user pauses
    // and seeks. The new refill must service that destination too.
    stream.render(100)
    ranges.slice = (a,b) => ({arrayBuffer: () => new Promise(resolve => {
        release = () => resolve(read(a,b).arrayBuffer())
    })})
    const startup = stream.refill()
    assert(stream.seek(500))
    const latest = stream.refill()
    ranges.slice = read
    release()
    await Promise.all([startup,latest])
    assert.equal(stream.state().at,500)
    assert.equal(stream.state().queued,8192)
    assert(stream.close())

    // The first stall drains the whole ring. Thereafter the file delivers
    // 4,096 frames per 30 ms. Each read still overlaps another render.
    const song = music(96000,2)
    const slow = source(song)
    const desk = await open(slow)
    const levels = JSON.parse(desk.settings())
    levels.music.level = 100
    levels.voice.mute = levels.effects.mute = true
    assert(desk.adjust(JSON.stringify(levels)))
    for (let i = 0; i < 4; ++i) desk.render(2048)
    const slice = slow.slice
    let first = true
    slow.slice = (a,b) => ({arrayBuffer: async () => {
        if (first) {
            first = false
            for (let i = 0; i < 3; ++i) desk.render(2048)
        } else desk.render(1440)
        return slice(a,b).arrayBuffer()
    }})
    await desk.refill()
    for (let i = 0; i < 20; ++i) {
        await desk.refill()
        const {at, queued} = desk.state()
        assert(queued >= 2048)
        const frame = desk.render(2048)
        for (let j = 0; j < frame.length; ++j)
            assert.equal(frame[j],song.readInt16LE(44+((at*2+j)%192000)*2))
    }
    assert.equal(desk.state().underruns,1)
    assert.equal(desk.state().missing,6144+1440)
    assert(desk.close())
    console.log("Stale reads, late music, pause, silent device, discard, settings and no-clobber output passed.")
} finally {
    rmSync(dir,{recursive:true,force:true})
}
