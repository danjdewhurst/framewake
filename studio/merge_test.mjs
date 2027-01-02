// Open a level that `wake level merge` wrote in the real Studio module.
// tools/merge_verify.py --studio makes the file and runs this.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {createProjects} from "./project_engine.mjs"

const html = readFileSync("target/framewake.html", "utf8")
const {levels} = await createProjects(Buffer.from(html.match(/id="projectWasm">([A-Za-z0-9+/=]+)<\/script>/)[1], "base64"))
const file = new Uint8Array(readFileSync(process.argv[2]))
const editor = levels.open(file)
assert.deepEqual(Buffer.from(editor.projectFile()), Buffer.from(file), "Studio gives back the same bytes")
const was = new Map(JSON.parse(new TextDecoder().decode(levels.example().projectFile())).scenes.flatMap(s => s.entities).map(e => [e.id, e]))
const now = new Map(JSON.parse(new TextDecoder().decode(file)).scenes.flatMap(s => s.entities).map(e => [e.id, e]))
for (const [id, old] of was) assert.equal(now.get(id)?.kind, old.kind, `object ${id} is the same thing`)
assert.deepEqual([...now.keys()].filter(id => !was.has(id)), [48])
// The player of the second scene cannot go up: the shelf of one designer is over the start of the other.
editor.send({Scene: {id: 34}})
editor.send("Play")
editor.send("Pause")
const at = editor.query().status.position
for (let i = 0; i < 8; ++i) editor.send({Step: {input: 4}})
const moved = at.y - editor.query().status.position.y
assert.ok(moved > 0 && moved < 16, `moved ${moved} pixels`)
console.log("Studio opens the merged level, keeps its bytes and numbers, and plays it.")
