// The packer supplies both modules from the same checkout as the hosts.
// Each mount gets its own Wasm memory. No pointers escape these adapters.
function decode64(data) {
    const raw = atob(data), bytes = new Uint8Array(raw.length)
    for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i)
    return bytes
}

// Keep one immutable copy of each binary, never a shared instance.
const binaries = new Map()
function wasm(name) {
    if (!binaries.has(name)) binaries.set(name,decode64(resources[name]))
    return binaries.get(name)
}

async function projectViewer(canvas, source, trial) {
    let input
    if (source instanceof Uint8Array) {
        if (!source.length || source.length > PROJECT_FILE_LIMIT)
            throw new RangeError("Choose a recording of up to 4 MiB.")
        input = new Uint8Array(source)
    } else if (source === "mote" || source === "crossing") {
        input = source === "mote" ? 1 : 2
    } else throw new TypeError("Unknown Framewake recording.")
    const projects = await createProjects(wasm("projects"))
    const session = projects.open(input)
    try {
        if (trial && !session.state.summary) throw new Error("This recording has no trial.")
        if (session.state.selection.trial !== trial) session.send({View:{trial}})
        const {scene} = session
        const names = new Map()
        const key = (entity, field) => [entity.birth_run,entity.serial,field].join("/")
        for (const group of scene.groups) for (const subject of group.subjects) {
            for (const field of subject.fields)
                names.set(key(subject.id,field.id), subject.name + " · " + field.name)
        }
        canvas.width = scene.width
        canvas.height = scene.height
        canvas.className = "pixels"
        const ctx = canvas.getContext("2d",{alpha:false})
        if (!ctx) throw new Error("Canvas 2D is unavailable.")
        const image = ctx.createImageData(canvas.width,canvas.height)
        function draw() {
            session.paint(image.data)
            ctx.putImageData(image,0,0)
        }
        function observe() {
            const {at,status,input,events,rows} = session.state
            const values = new Map()
            for (const row of rows) {
                const id = key(row.entity,row.field)
                values.set(id,{name:names.get(id) || id, value:Object.values(row.value)[0][0]})
            }
            values.set("status",{name:"Status",value:status})
            values.set("input",{name:"Next input mask",value:input})
            values.set("events",{name:"Events",value:structuredClone(events)})
            return {schema:JSON.stringify(at.version), values}
        }
        return {
            title:scene.game, end:session.state.end, plane:true,
            scope:"Inspector fields, status, next input mask and events at this boundary",
            observe, draw, close:session.close,
            seek(tick) {
                const s = session.send({Seek:{boundary:tick}})
                if (s.at.boundary !== tick) throw new Error("Cannot select this boundary.")
                return s.status
            }
        }
    } catch (error) { session.close(); throw error }
}

async function sceneViewer(canvas, source, trial) {
    if (trial) throw new Error("This recording has no trial.")
    const game = source === "gantry" ? 1 : 2
    const {instance:{exports:a}} = await WebAssembly.instantiate(wasm("lookout"))
    a.__wasm_call_ctors()
    const capacity = 32 + 10*8192
    const ptr = a.blood_alloc((capacity+64)*4,16) >>> 0
    if (!ptr) throw new Error("Cannot reserve the scene buffer.")
    const id = a.look_open(game)
    if (!id) throw new Error("Cannot open this scene.")
    let gl, renderer
    function close() {
        a.look_drop(id)
        renderer?.destroy()
        if (gl && !gl.isContextLost()) gl.getExtension("WEBGL_lose_context")?.loseContext()
    }
    function restore() {
        renderer = createRenderer(canvas,resources.vert,resources.frag)
    }
    try {
        gl = canvas.getContext("webgl2",{alpha:false,antialias:true})
        if (!gl) throw new Error("This example requires WebGL 2.")
        restore()
        const title = game === 1 ? "Gantry" : "Blood Rush"
        const count = game === 1 ? 64 : 30
        const state = () => new Int32Array(a.memory.buffer,ptr+4*capacity,count)
        return {
            title, end:a.look_end(game), close, restore,
            contextLost: () => gl.isContextLost(),
            scope:count + " integer " + title + " view fields at this boundary",
            observe() {
                const values = new Map()
                state().forEach((value,i) => values.set(i,{name:"View field " + i,value}))
                return {schema:source,values}
            },
            seek(tick) {
                if (!a.look_seek(id,tick) || !a.look_state(id,ptr+4*capacity,64))
                    throw new Error("Cannot select this scene boundary.")
                const current = state()
                return game === 1 ? current[1].toString(2).split("1").length - 1 + " of 5 cells" :
                    current[1] + " HP"
            },
            draw(yaw) {
                if (!canvas.clientWidth || !canvas.clientHeight || gl.isContextLost()) return
                const aspect = renderer.resize(window.devicePixelRatio,1920,1080)
                const n = a.look_frame(id,aspect,false,yaw,ptr,capacity)
                if (n < 0) throw new Error("Cannot project this scene.")
                gl.clearColor(.064,.102,.15,1)
                if (n) renderer.draw(new Float32Array(a.memory.buffer,ptr,capacity),n)
                else gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
            }
        }
    } catch (error) { close(); throw error }
}

const observations = new WeakMap()
function compareAt(left, right) {
    const a = observations.get(left), b = observations.get(right)
    if (!a || !b) throw new Error("Compare two mounted viewers.")
    const x = a(), y = b()
    const scope = x.scope
    if (x.schema !== y.schema || x.tick !== y.tick)
        return {equal:null, reason:x.schema !== y.schema ? "Different games or versions" : "Different ticks"}
    const differences = []
    for (const id of new Set([...x.values.keys(),...y.values.keys()])) {
        const first = x.values.get(id), second = y.values.get(id)
        if (!first || !second || JSON.stringify(first.value) !== JSON.stringify(second.value))
            differences.push({id,name:(first || second).name,left:first?.value,right:second?.value})
    }
    return {scope,tick:x.tick,equal:differences.length === 0,differences}
}
