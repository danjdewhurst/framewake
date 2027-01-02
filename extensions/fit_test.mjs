// Run the module of the importer outside of Studio, and print what it makes of each file.
// usage: fit_test.mjs fit.wasm SOUND.wav ...
import {readFileSync} from "node:fs"
import {basename} from "node:path"
import {readReply} from "../studio/tools/host.mjs"

const [module, ...files] = process.argv.slice(2), made = {}
const {exports: api} = (await WebAssembly.instantiate(readFileSync(module), {})).instance
api.__wasm_call_ctors()
for (const path of files) {
    const name = Buffer.from(basename(path)), file = Buffer.concat([name, readFileSync(path)]), room = 8388608 + 65536
    const input = api.blood_alloc(file.length, 16) >>> 0, output = api.blood_alloc(room, 16) >>> 0
    new Uint8Array(api.memory.buffer, input, file.length).set(file)
    const size = api.tool_convert(name.length, input, file.length, output, room)
    const {text, name: called, file: sound} = await readReply(new Uint8Array(api.memory.buffer, output, size).slice())
    made[basename(path)] = {text, name: called, file: Buffer.from(sound ?? []).toString("base64")}
}
console.log(JSON.stringify(made))
