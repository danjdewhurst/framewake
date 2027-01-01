// Read the real Studio module. --trace streams the authored document, then
// each boundary's full report and RGBA bytes to levels_compare.py.
import assert from "node:assert/strict"
import {once} from "node:events"
import {readFileSync} from "node:fs"
import {createProjects, LEVEL_FILE_LIMIT} from "./project_engine.mjs"

const html = readFileSync("target/framewake.html", "utf8")
const wasm = Buffer.from(html.match(/id="projectWasm">([A-Za-z0-9+/=]+)<\/script>/)[1], "base64")
assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
assert(!readFileSync("target/crossing.html", "utf8").includes("levelDesk"))
const projects = await createProjects(wasm)
const {levels} = projects
const text = data => new TextDecoder("utf-8", {fatal: true}).decode(data)
const asFile = obj => new TextEncoder().encode(JSON.stringify(obj))
const pixels = Buffer.alloc(384*216*4)

async function route(trace) {
    const editor = levels.example()
    const original = editor.projectFile()
    const start = editor.query()
    assert.equal(start.at.version.game, 6)
    const foreign = {...start.at, version: {...start.at.version, game: 3}}
    assert.throws(() => editor.send("Play", foreign), /scene changed/)
    assert.deepEqual(editor.query(), start)
    if (trace) process.stdout.write(JSON.stringify(JSON.parse(text(original))) + "\n")
    editor.send("Play")
    const nanos = i => Math.ceil(i*1e9/60)
    const frames = []
    for (let i = 0; i <= 193; ++i) {
        if (i) {
            const held = i <= 28 ? 2 : i <= 56 ? 4 : i <= 144 ? 2 : i <= 172 ? 8 : 2
            editor.advance(nanos(i)-nanos(i-1), held)
        }
        const state = editor.query()
        assert.equal(state.status.tick, i)
        assert.equal(state.status.mode, i === 193 ? "Won" : "Playing")
        assert.equal(state.status.collected, Number(i >= 21) + Number(i >= 93) + Number(i >= 165))
        assert.deepEqual(editor.state, state, "Live report at boundary " + i)
        editor.paint(pixels)
        frames.push({status: state.status, image: Buffer.from(pixels)})
        if (trace) {
            process.stdout.write(JSON.stringify(state) + "\n")
            if (!process.stdout.write(Buffer.from(pixels))) await once(process.stdout, "drain")
        }
    }
    const file = editor.recording()
    if (trace) process.stdout.write(Buffer.from(file))
    assert.throws(() => levels.replay(file.slice(0,-4)))
    const replay = levels.replay(file)
    const rendered = new Uint8ClampedArray(pixels.length)
    for (const at of [193, 43, 42, 0, ...frames.keys()]) {
        const result = replay.seek(at, rendered)
        assert.equal(result.end, 193)
        assert.deepEqual(result.status, frames[at].status)
        assert(frames[at].image.equals(Buffer.from(rendered.buffer)), "Replay image at tick " + at)
    }
    assert.throws(() => replay.seek(194, rendered))
    assert.throws(() => replay.seek(2**32, rendered))
    assert.throws(() => replay.seek(1, rendered.subarray(4)))
    assert(replay.close())
    assert(!replay.close())
    assert.throws(() => replay.seek(0, rendered))
    assert.deepEqual(editor.recording(), file)
    assert.deepEqual(editor.projectFile(), original)
    assert.equal(editor.send("Stop").selected, start.selected)
    assert.deepEqual(editor.projectFile(), original)
    assert(editor.close())
}
await route(process.argv[2] === "--trace")
if (process.argv[2] === "--trace") process.exitCode = 0
else {
    const live = levels.create("Orchard")
    const place = (kind, x, parent = 0) => live.edit({Add: {kind, x, y: 104, parent}}).selected
    const branch = place("Group", 0), child = place("Group", 0, branch)
    const actor = place("Player", 40, child)
    place("Tree", 8, branch)
    const pickup = place("Crystal", 56)
    const source = live.projectFile()
    live.send("Play")
    live.send("Pause")
    live.send({Select: {id: child}})
    const stationary = live.send("Resume")
    for (let i = 1; i <= 8; i++) {
        const frame = live.advance(16666667, 2)
        assert.deepEqual(frame, live.query(), "Nested group at boundary " + i)
        assert.equal(frame.nodes.find(n => n.id === pickup).taken, true)
        assert.equal(frame.nodes.find(n => n.id === child).rect.x, 40 + 2*i)
        assert.equal(frame.nodes.find(n => n.id === branch).rect.width, 48 + 2*i)
    }
    assert.equal(stationary.nodes.find(n => n.id === child).rect.x, 40)
    live.send("Pause")
    assert.equal(live.send({Select: {id: pickup}}).selected, pickup)
    assert.equal(live.send({Pick: {x: 64, y: 112}}).selected, actor)
    live.send("Stop")
    assert.deepEqual(live.projectFile(), source)
    assert(live.close())

    const editor = levels.create("A grove")
    const add = (kind, x, y, parent = 0) => editor.edit({Add: {kind, x, y, parent}})
    assert(!editor.state.nodes.length && editor.state.dirty)
    assert.throws(() => editor.send("Play"), /one player/)
    const stale = editor.state.at
    const group = add("Group",0,0).selected
    const player = add("Player",11,13,group).selected
    const gem = add("Crystal",32,16,group).selected
    const wall = add("Wall",80,40).selected
    assert.equal(editor.state.nodes[1].name,"Player")
    assert.deepEqual(editor.state.nodes[1].rect, {x: 8,y: 16,width: 16,height: 16})
    editor.edit({Inspect:{id:player,name:"Firefly",parent:group,rect:{x:9,y:16,width:16,height:16}}})
    assert.equal(editor.state.nodes[1].name,"Firefly")
    assert.equal(editor.state.nodes[1].rect.x,8)
    assert.throws(() => editor.send("Undo",stale),/scene changed/)
    assert.deepEqual(editor.preview({Place: {kind: "Wall", x: 359,y: 38}}), {x:320,y:40,width:64,height:16})
    editor.edit({Order: {id: group,down: true}})
    assert.deepEqual(editor.state.nodes.map(n => n.id),[wall,group,player,gem])
    const copy = editor.edit({Duplicate: {id: group}}).selected
    assert.equal(editor.state.nodes.at(-1).parent,copy)
    editor.edit({Delete: {id: copy}})
    editor.send("Undo")
    const prior = editor.query()
    assert.throws(() => editor.edit({Parent: {id: group, parent: player}}))
    assert.deepEqual(editor.query(),prior)
    editor.send("Redo")
    const area = {x: 48,y: 48,width:16,height:16}
    editor.edit({Inspect:{id:gem,name:'Green: "light"',parent:0,rect:area}})
    const file = editor.projectFile(), scene = editor.sceneFile()
    assert.equal(text(file),JSON.stringify(JSON.parse(text(file)),null,2) + "\n")
    const other = levels.open(file)
    assert.deepEqual(other.projectFile(),file)
    const checkout = levels.open(text(file).replaceAll("\n","\r\n"))
    assert.deepEqual(checkout.projectFile(),file)
    assert(checkout.close())
    assert.throws(() => other.send("Undo",editor.state.at),/scene changed/)
    assert.throws(() => other.sceneFile(2**32+1))
    editor.edit({Import: {file: text(scene)}})
    assert.equal(editor.state.files.length,2)
    assert.deepEqual(editor.sceneFile(1),scene)
    assert(editor.state.active !== 1)
    assert.deepEqual(editor.state.nodes.map(n=>n.name),other.state.nodes.map(n=>n.name))
    editor.edit("StartScene")
    const reopened = levels.open(editor.projectFile())
    assert.equal(reopened.state.active,editor.state.active)
    assert(reopened.close())
    assert.throws(() => reopened.send("Play"))
    const saved = other.prepare()
    other.acknowledge(saved.at)
    const second = levels.open(saved.text,true)
    other.edit({RenameScene:{name:"Spring"}})
    const ticket = other.prepare(saved.text)
    assert.throws(() => other.acknowledge(saved.at))
    assert.throws(() => second.prepare(ticket.text), /Another save/)
    assert.equal(other.prepare(saved.text).text,ticket.text)
    const fork = other.fork("Another grove")
    assert.throws(() => fork.prepare(saved.text))
    assert.equal(fork.state.name, "Another grove")
    other.acknowledge(ticket.at)
    assert(!other.state.dirty && other.state.stored)
    const author = other.projectFile()
    other.send("Play")
    other.advance(16666667,2)
    other.send("Pause")
    other.edit({Transform: {id:wall,rect:{x:88,y:56,width:72,height:16}}})
    const paused = other.query()
    const x = {id:player,field:"X"}, y = {id:wall,field:"Y"}
    assert.throws(() => other.send({Apply:{fields:[x,x]}}))
    assert.deepEqual(other.query(),paused)
    assert.deepEqual(other.projectFile(),author)
    assert.throws(() => other.sceneFile())
    other.send({Apply:{fields:[x,y]}})
    assert.equal(other.state.nodes.find(n=>n.id===player).rect.x,10)
    assert.deepEqual(other.state.nodes.find(n=>n.id===wall).rect, {x:80,y:56,width:64,height:16})
    other.send("Undo")
    assert.deepEqual(other.projectFile(),author)
    const flat = levels.open(asFile({framewake_project:1,name:"Field",entities:[
        {id:21,name:"Stone",kind:"Wall",rect:{x:0,y:0,width:16,height:16}}
    ]}))
    assert.equal(flat.state.active,22)
    assert.equal(flat.state.nodes[0].id,21)
    assert.equal(JSON.parse(text(flat.projectFile())).framewake_project,2)
    const obj = JSON.parse(text(file))
    for (const bad of [new Uint8Array(),new Uint8Array([255]),new Uint8Array(LEVEL_FILE_LIMIT+1),
        file.slice(0,-3),asFile({...obj,start:999}),asFile({...obj,extra:true}),
        text(file).replace('"parent": 0','"parent": 9'),text(file).replace('"id": 1','"id": 1, "id": 1')])
        assert.throws(() => levels.open(bad))
    assert.deepEqual(other.projectFile(),author)
    for (const instance of [editor,other,second,fork,flat]) assert(instance.close() && !instance.close())
    // Even fully occupied projects with long multibyte names can be
    // downloaded, parsed and re-emitted inside the same transfer limit.
    // Compare a kept playtest with a later draft and keep both revisions.
    const pier = levels.create("Pier")
    const put = (kind, x, y) => pier.edit({Add: {kind, x, y, parent: 0}}).selected
    put("Player", 16, 40)
    const deck = put("Wall", 96, 64)
    put("Gate", 200, 32)
    pier.send("Play")
    while (pier.advance(16666667, 2).status.mode !== "Won");
    const win = pier.recording()
    assert.throws(() => pier.review([{name: "pier", data: win}]), /Stop the playtest/)
    pier.send("Stop")
    const clean = pier.review([{name: "pier", data: win}])
    assert.equal(clean.report.checks[0].verdict, "Unaffected")
    assert(clean.close() && !clean.close())
    assert.throws(() => pier.review([{name: "bad", data: win.slice(0, -4)}]), /Cannot check/)
    pier.edit({Transform: {id: deck, rect: {...pier.state.nodes.find(n => n.id === deck).rect, y: 48}}})
    const trial = pier.review([{name: "pier", data: win}], true)
    const [hit] = trial.report.checks
    assert.deepEqual([hit.verdict, hit.contact.before.x, hit.contact.after.x], ["Failed", [], [deck]])
    assert.equal(trial.accepted("pier"), null)
    assert.equal(trial.trial("another"), null)
    const blocked = levels.replay(trial.trial("pier")), kept = levels.replay(win)
    const view = new Uint8ClampedArray(pixels.length), end = kept.seek(0, view).end
    assert.notEqual(blocked.seek(end, view).status.mode, "Won")
    assert.equal(kept.seek(end, view).status.mode, "Won")
    assert(blocked.close() && kept.close() && trial.close() && pier.close())

    const name = "木".repeat(40)
    const entities = i => Array.from({length:128}, (_, j) => ({
        id:17+i*128+j, parent:0, name, kind:"Tree", rect:{x:0, y:0, width:24, height:32}
    }))
    const scenes = Array.from({length:16}, (_,i) => ({id:i+1, name, entities:entities(i)}))
    const full = levels.open(asFile({framewake_project:2, name, start:16, next_id:2065, scenes}))
    const fullFile = full.projectFile()
    assert(fullFile.length <= LEVEL_FILE_LIMIT)
    assert.throws(() => full.edit({AddScene:{name}}), /16 scenes/)
    assert.throws(() => full.edit({Duplicate:{id:2064}}), /128 objects/)
    const roundtrip = levels.open(fullFile)
    assert.deepEqual(roundtrip.projectFile(),fullFile)
    assert.equal(roundtrip.state.nodes.at(-1).id,2064)
    assert(full.close() && roundtrip.close())
    const linked = {...JSON.parse(text(fullFile)),framewake_project:3, library:{
        templates:[17], instances:Array.from({length:2047},(_,i)=>({
            members:[{source:17, id:i+18, overrides:["Name","X","Y"]}]
        }))
    }}
    assert(Buffer.byteLength(JSON.stringify(linked,null,2)) > LEVEL_FILE_LIMIT)
    const dense = levels.open(asFile(linked))
    assert.deepEqual(JSON.parse(text(dense.projectFile())),linked)
    assert(dense.close())
    console.log("Studio levels passed. All 194 route boundaries, files, migration, commands, save conflicts and field selection.")
}
