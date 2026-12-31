// Package local source and binaries. No remote imports, bundler or runtime loader.
import {readFileSync, writeFileSync, copyFileSync, mkdirSync} from "node:fs"
import {join} from "node:path"
import {createProjects} from "../studio/project_engine.mjs"

const [, , work, site = join(work,"site")] = process.argv
const read = path => readFileSync(new URL("../"+path,import.meta.url),"utf8")
const source = path => read(path).replace(/^export /gm,"")
const save = (file,data) => writeFileSync(join(site,file),data,{flag:"wx"})

function binary(file,api) {
    const bytes = readFileSync(join(work,file+".wasm"))
    const module = new WebAssembly.Module(bytes)
    const names = new Set(WebAssembly.Module.exports(module).map(e => e.name))
    if (WebAssembly.Module.imports(module).length ||
        !["memory","blood_alloc","__wasm_call_ctors",...api].every(name => names.has(name)))
        throw new Error("Wrong viewer module: "+file)
    return bytes
}

const projects = binary("projects",["project_open","project_close","project_paint","project_command"])
const lookout = binary("lookout/look",["look_open","look_state","look_seek","look_frame","look_drop"])
const notices = readFileSync(join(work,"lookout/NOTICES.txt"),"utf8")
const resources = {
    projects:projects.toString("base64"), lookout:lookout.toString("base64"),
    vert:"#define LOOKOUT\n"+read("experiments/lookout/vert.glsl"),
    frag:"#define LOOKOUT\n"+read("experiments/lookout/frag.glsl"),
    css:read("embed/viewer.css")
}
const library = [
    source("studio/project_engine.mjs"), source("experiments/gantryart/viewer.mjs"),
    "const resources = "+JSON.stringify(resources), read("embed/adapters.mjs"), read("embed/viewer.mjs")
].join("\n")

// Have the same engine that reads trials create the demonstration pair.
const original = (await createProjects(projects)).open(2)
let jump
try {
    original.send({Seek:{boundary:29}})
    original.send({Stage:{mask:2}})
    original.send("ApplyInput")
    jump = Buffer.from(original.save()).toString("base64")
} finally { original.close() }

function inline(page,script) {
    if (/<\/script/i.test(script) || /<\/style/i.test(resources.css)) throw Error("Invalid inline resource")
    const license = notices.replaceAll("&","&amp;").replaceAll("<","&lt;")
    return page.replace("<!-- notices -->",() => "<div hidden>"+license+"</div>")
        .replace("<!-- module -->",() => '<script type="module">\n'+script+"\n</script>")
}

mkdirSync(site)
save("framewake.mjs",library)
save("NOTICES.txt",notices)
copyFileSync(join(work,"lookout/lookout.html"),join(site,"lookout.html"))
const minimal = read("embed/minimal.html")
save("minimal.html",minimal)
const example = /<script type="module">\s*import {mount} from "\.\/framewake\.mjs"([\s\S]+?)<\/script>/
const match = minimal.match(example)
if (!match) throw Error("Missing import")
save("offline.html",inline(minimal.replace(example,"<!-- module -->"),library+match[1]))
mkdirSync(join(site,"source"))
for (const [name,path] of Object.entries({mote:"minimal/game/game",crossing:"crossing/run",
    gantry:"experiments/gantry/simulation","blood-rush":"experiments/bloodrush/combat"}))
    save("source/"+name+".blood.txt",read(path+".blood"))
save("index.html",inline(read("embed/catalogue.html").replace("/* styles */",() => read("embed/catalogue.css")),
    library+"\nconst jump = "+JSON.stringify(jump)+"\n"+read("embed/catalogue.mjs")))
