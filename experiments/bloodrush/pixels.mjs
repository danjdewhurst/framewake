// Capture-only WebGL 2 pass for pixels.py. The player does not load this file.
// Keep material selection in the real shader and save the winning owner's
// bytes alongside its colour. Both outputs are opaque, including the sky.
function identify(assets, fault) {
    function edit(source, token, change) {
        if (source.split(token).length !== 2) throw Error("Unexpected shader at "+token)
        return source.replace(token,change)
    }
    const vert = "flat out int tag;\n"+edit(assets.vert,"surface = int(material);",
        "tag = int(material); surface = tag & 7;")
    let frag = edit(assets.frag,"out vec4 fragColor;",`
        layout(location=0) out vec4 fragColor;
        layout(location=1) out vec4 owner;
        flat in int tag;`)
    frag = edit(frag,"void main() {","void shade() {") + `
        void main() {
            shade();
            owner = vec4(vec3(ivec3(tag,tag >> 8,tag >> 16) & 255)/255.0,1.0);
            ${fault ? "if (tag/8 == 1000 && int(round(uData[0].w * 60.0)) == 43) fragColor.rgb = vec3(1,0,1);" : ""}
        }`
    return {...assets,vert,frag}
}

async function recording(assets,width,height,mode) {
    const arena = await loadArena(assets.wasm)
    const states = recordPath(arena)
    const canvas = document.createElement("canvas")
    // Four fixed centres per saved pixel. No dependence on browser MSAA locations.
    const w = canvas.width = width*2, h = canvas.height = height*2
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:false})
    if (!gl || gl.drawingBufferWidth!==w || gl.drawingBufferHeight!==h)
        throw Error("Cannot allocate the inspection buffer")
    const ext = gl.getExtension("WEBGL_debug_renderer_info")
    const device = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : "unknown"
    const inspect = mode !== "plain"
    const source = inspect ? identify(assets,mode==="fault") : assets
    const view = createRushRenderer(canvas,source,arena)
    const target = gl.createFramebuffer(), buffers = []
    function attach(slot,format) {
        const buffer = gl.createRenderbuffer()
        if (!buffer) throw Error("Missing renderbuffer")
        buffers.push(buffer)
        gl.bindRenderbuffer(gl.RENDERBUFFER,buffer)
        gl.renderbufferStorage(gl.RENDERBUFFER,format,w,h)
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER,slot,gl.RENDERBUFFER,buffer)
    }
    function check() {
        if (gl.isContextLost() || gl.getError()!==gl.NO_ERROR) throw Error("Pixel capture failed")
    }
    function destroy() {
        view.destroy()
        gl.deleteFramebuffer(target)
        for (const buffer of buffers) gl.deleteRenderbuffer(buffer)
    }
    try {
        if (!target) throw Error("Missing framebuffer")
        gl.disable(gl.DITHER)
        gl.bindFramebuffer(gl.FRAMEBUFFER,target)
        attach(gl.DEPTH_ATTACHMENT,gl.DEPTH_COMPONENT24)
        attach(gl.COLOR_ATTACHMENT0,gl.RGBA8)
        if (inspect) {
            attach(gl.COLOR_ATTACHMENT1,gl.RGBA8)
            gl.drawBuffers([gl.COLOR_ATTACHMENT0,gl.COLOR_ATTACHMENT1])
        }
        if (gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)
            throw Error("Incomplete inspection framebuffer")
        check()
    } catch (e) { destroy(); throw e }

    // The lamp pass binds its own target. Rebind ours before drawing the
    // world and the gun, retaining the player's depth clear between them.
    const renderer = {inspect,cast:view.cast,draw(data,count,gun) {
        gl.bindFramebuffer(gl.FRAMEBUFFER,target)
        view.draw(data,count,gun)
    }}
    const rgba = new Uint8Array(w*h*4)
    const tags = inspect ? new Uint8Array(rgba.length) : null
    function frame(t) {
        const state = arena.scrub(t)
        if (!state || Object.entries(states[t-1]).some(([k,v])=>state[k]!==v))
            throw Error("Unexpected state at "+t)
        const before = performance.now()
        arena.draw(renderer,width/height)
        const sent = performance.now()
        gl.readBuffer(gl.COLOR_ATTACHMENT0)
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,rgba)
        const read = performance.now()
        if (tags) {
            gl.readBuffer(gl.COLOR_ATTACHMENT1)
            gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,tags)
        }
        const done = performance.now()
        check()
        return [sent-before, read-sent, done-read]
    }
    return {device,light:!!view.cast,states,frame,rgba,tags,destroy}
}

// WebGL rows run bottom to top. Keep both raw planes in that order.
// Display and query coordinates start at the top left.
function resolveFrame(rgba,width,height) {
    const image = new ImageData(width,height)
    const stride = 8*width
    for (let y=0;y<height;y++) for (let x=0;x<width;x++) {
        const i = (2*(height-1-y))*stride+8*x
        const j = 4*(width*y+x)
        for (let k=i,c=0;c<3;c++,k++) {
            image.data[j+c] = Math.round((rgba[k]+rgba[k+4]+rgba[k+stride]+rgba[k+stride+4])/4)
        }
        image.data[j+3]=255
    }
    return image
}

function png(image) {
    const c = document.createElement("canvas")
    c.width=image.width
    c.height=image.height
    c.getContext("2d").putImageData(image,0,0)
    return c.toDataURL("image/png").split(",")[1]
}

function encode(bytes) {
    let result = ""
    for (let i=0;i<bytes.length;i+=8192)
        result+=String.fromCharCode(...bytes.subarray(i,i+8192))
    return btoa(result)
}

// Check every winning sample, including partially covered edge pixels.
function comparePixels(t,plain,clean,fault,fixed,width,height) {
    let changed=0, full=0, mixed=0
    let example,edge
    const owners = new Set()
    const coverage = new Uint8Array(width*height)
    if (t===43) {
        // Fixed landmarks from the recorded shot. Check the eye and a
        // metal edge against the sky, independently of which pixels changed.
        function tagsAt(x,y) {
            const start = 8*(2*width*(height-1-y)+x)
            return [8*width,8*width+4,0,4].map(offset=>{
                const i = start+offset
                return clean.tags[i]+256*clean.tags[i+1]+65536*clean.tags[i+2]
            })
        }
        const eye = tagsAt(width/2,height/2)
        const edge = width===320 ? tagsAt(112,57) : tagsAt(222,122)
        if (eye.some(code=>code!==8002) || !edge.includes(9) || !edge.includes(8000))
            throw Error("Incorrect eye or sky edge at "+t)
    }
    for (let i=0;i<clean.rgba.length;i+=4) {
        const tag = clean.tags[i] + 256*clean.tags[i+1] + 65536*clean.tags[i+2]
        if (tag<8 || (tag&7)>5 || clean.tags[i+3]!==255 || clean.rgba[i+3]!==255)
            throw Error("Missing sample at "+t+"/"+i)
        const drone = (tag>>3)===1000
        if (drone) coverage[(i>>3)%width + width*(height-1-Math.floor(i/(width*16)))]++
        let different = false
        for (let c=0;c<4;c++) {
            const j=i+c
            if (clean.tags[j]!==fixed.tags[j] || clean.tags[j]!==fault.tags[j])
                throw Error("Ownership changed at "+t+"/"+i)
            if (clean.rgba[j]!==plain.rgba[j]) throw Error("Inspection changed colour at "+t+"/"+i)
            if (clean.rgba[j]!==fixed.rgba[j]) throw Error("Fault survived repair at "+t+"/"+i)
            if (clean.rgba[j]!==fault.rgba[j]) different=true
        }
        if (different) {
            changed++
            owners.add(tag>>3)
        }
    }
    if (changed && (owners.size!==1 || !owners.has(1000))) throw Error("Fault escaped target at "+t)
    if (changed) {
        const a = resolveFrame(clean.rgba,width,height).data
        const b = resolveFrame(fault.rgba,width,height).data
        for (let k=0;k<coverage.length;k++) {
            const j=4*k
            if (a[j]===b[j] && a[j+1]===b[j+1] && a[j+2]===b[j+2]) continue
            const xy=[k%width,Math.floor(k/width)]
            if (coverage[k]===4) { full++; example ??= xy }
            else if (coverage[k]) { mixed++; edge ??= xy }
            else throw Error("Changed unrelated pixel at "+xy)
        }
    }
    return {boundary:t,tick:t-1,owners:[...owners],changed,full,mixed,example,edge}
}

function comparisonSheet(rows,width,height) {
    const c = document.createElement("canvas")
    c.width = 3*width+4*12
    c.height = 3*height+4*36
    const ctx = c.getContext("2d")
    ctx.fillStyle = "#0d1219"
    ctx.fillRect(0,0,c.width,c.height)
    ctx.font = "bold 16px sans-serif"
    for (let y=0;y<3;y++) for (let x=0;x<3;x++) {
        const left = 12+x*(width+12), top = 40+y*(height+36)
        ctx.fillStyle = x===1 && y===1 ? "#ff9475" : "#deebf4"
        ctx.fillText(["Before","Injected fault","After repair"][x]+"   /   boundary "+(42+y),left,top-12)
        ctx.putImageData(rows[y][x],left,top)
    }
    return c.toDataURL("image/png").split(",")[1]
}

window.capturePixel = async (assets,width,height,boundary) => {
    const game = await recording(assets,width,height,"clean")
    try {
        game.frame(boundary)
        return {device:game.device,light:game.light,state:game.states[boundary-1],
            rgba:encode(game.rgba),tags:encode(game.tags),
            image:png(resolveFrame(game.rgba,width,height))}
    } finally { game.destroy() }
}

window.checkPixels = async (assets,width,height) => {
    const games=[], rows=[], failures=[]
    try {
        for (const kind of ["plain","clean","fault","fixed"])
            games.push(await recording(assets,width,height,kind))
        const [plain,clean,fault,fixed] = games
        for (const game of games) {
            if (game.light!==plain.light || game.device!==plain.device ||
                JSON.stringify(game.states)!==JSON.stringify(plain.states))
                throw Error("Different recording or device")
        }
        for (let t=1;t<=plain.states.length;t++) {
            for (const game of games) game.frame(t)
            const result = comparePixels(t,plain,clean,fault,fixed,width,height)
            if (result.changed) failures.push(result)
            if (t>=42 && t<=44) rows.push([clean,fault,fixed].map(g=>resolveFrame(g.rgba,width,height)))
        }
        if (failures.length!==1 || failures[0].boundary!==43 || !failures[0].full || !failures[0].mixed)
            throw Error("Incorrect fault interval or coverage "+JSON.stringify(failures))
        return {device:plain.device,light:plain.light,frames:plain.states.length,fault:failures[0],
            image:comparisonSheet(rows,width,height)}
    } finally { for (const game of games) game.destroy() }
}

window.measurePixels = async (assets,width,height,mode) => {
    const game = await recording(assets,width,height,mode)
    try {
        const submit=[],read=[],owners=[]
        for (let pass=0;pass<2;pass++) for (const t of expected.keys()) game.frame(t)
        for (const {tick} of game.states) {
            const [a,b,c] = game.frame(tick)
            submit.push(a)
            read.push(b)
            if (game.tags) owners.push(c)
        }
        return {device:game.device,light:game.light,states:game.states,submit,read,owners}
    } finally { game.destroy() }
}
