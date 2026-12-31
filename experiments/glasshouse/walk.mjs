const canvas = document.querySelector("canvas")
const notice = document.querySelector("#notice")
const range = document.querySelector("input")
const back = document.querySelector("#prev"), next = document.querySelector("#next")
const sizes = document.querySelector("fieldset")
const output = document.querySelector("output")
let level = 0, position = range.valueAsNumber
let api, id, ptr, generation = 0
const gl = canvas.getContext("webgl2",{alpha:false, antialias:false, preserveDrawingBuffer:true})
const bytes = str => Uint8Array.from(atob(str), c => c.charCodeAt(0))
const pack = bytes(sceneData)

function stop(message) {
    back.disabled = next.disabled = sizes.disabled = range.disabled = true
    notice.textContent = message
}

function show(frame, mip) {
    const change = !id || mip !== level
    const log = ptr + pack.length
    const candidate = change ? api.garden_open(ptr, pack.length, mip, log, 4095) : id
    if (!candidate) {
        const text = new Uint8Array(api.memory.buffer, log, 4096)
        const detail = new TextDecoder().decode(text.subarray(0,text.indexOf(0)))
        range.value = position
        notice.textContent = detail || "Could not load the scene at this texture size."
        return
    }
    if (!api.garden_draw(candidate,frame)) {
        if (change) api.garden_close(candidate)
        return stop("Could not draw the scene. Reload to try again.")
    }
    if (change && id) api.garden_close(id)
    id = candidate
    position = frame
    range.value = position
    level = mip
    for (const button of sizes.querySelectorAll("button"))
        button.setAttribute("aria-pressed", Number(button.dataset.level) === level)
    output.textContent = (position+1) + " / 25"
    range.disabled = sizes.disabled = false
    back.disabled = !position
    next.disabled = position === 24
    notice.textContent = ""
}

async function start() {
    if (!gl) return stop("WebGL 2 is required. Check browser hardware acceleration.")
    const token = ++generation
    let local
    const device = webGL(gl, () => local.memory)
    const {instance} = await WebAssembly.instantiate(bytes(wasmData),{env:device.env})
    if (token !== generation || gl.isContextLost()) return
    api = local = instance.exports
    api.__wasm_call_ctors()
    ptr = api.blood_alloc(pack.length+4096,16) >>> 0
    if (!ptr) return stop("Could not reserve memory for Glasshouse.")
    const storage = new Uint8Array(api.memory.buffer,ptr,pack.length+4096)
    storage.set(pack)
    storage.fill(0,pack.length)
    show(position,level)
}
function openScene() {
    start().catch(error => stop(error.message))
}
range.oninput = () => show(range.valueAsNumber,level)
back.onclick = () => show(position-1,level)
next.onclick = () => show(position+1,level)
for (const button of sizes.querySelectorAll("button"))
    button.onclick = () => show(position,Number(button.dataset.level))
canvas.addEventListener("webglcontextlost",event => {
    event.preventDefault()
    ++generation
    id = api = null
    stop("The graphics context was lost. Waiting for recovery…")
})
canvas.addEventListener("webglcontextrestored",openScene)
window.addEventListener("pagehide",event => {
    if (event.persisted) return
    ++generation
    if (id) api.garden_close(id)
    if (ptr && api) api.blood_free(ptr,pack.length+4096)
    id = api = null
})
openScene()
