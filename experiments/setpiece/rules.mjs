// The Wasm build without a device. build.sh puts wasm.mjs in front of this.
import {readFileSync} from "node:fs"
import {gzipSync} from "node:zlib"
const root = process.argv[2]
globalThis.MODULE = gzipSync(readFileSync(root+"/setpiece.wasm")).toString("base64")
const wasm = await load({}), must = (ok,why) => { if (!ok) throw Error(why) }
for (const [game,name] of ["causeway","swift"].entries()) {
    const text = readFileSync(root+"/bin/"+name+".scene3d.json","utf8")
    // The file of Linux comes back from Wasm as the same text.
    const view = wasm.open(game,text,640,400)
    must(view.text() === text && wasm.open(game,"",640,400).text() === text,name+": the same text")
    must(!view.play().length,name+" plays")
    const rows = readFileSync(root+"/"+name+".run","utf8").trim().split("\n")
    must(rows.length === 1801 && rows[0] === view.state(),name+": the same start")
    for (let t = 0; t < 1800; t++) {
        view.tick((Math.trunc(t/41)+Math.trunc(t/7))%3-1,t%200 < 150 ? 1 : -1,t%70 < 4)
        must(rows[t+1] === view.state(),name+": the same game after tick "+(t+1))
    }
    let refused = ""
    try { wasm.open(1-game,text,640,400) } catch (error) { refused = error.message }
    must(refused.includes("another game"),name+" is not for the other game")
    must(view.close() && !view.close(),name+" closes once")
}
console.log("Linux and Wasm have the same whole state after each of 1,800 ticks of both games, and write the same files.")
