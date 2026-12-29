// Replace the red channel of seven fragments with receiver visibility.
// Keep the production beam, depth texture, caster pass and replay bridge.
window.checkSearchlight = async assets => {
    const canvas = document.querySelector("canvas")
    const gl = canvas.getContext("webgl2")
    const arena = await loadArena(assets.wasm)
    const aspect = canvas.width/canvas.height
    function picture(size,expected) {
        const view = createRushRenderer(canvas,assets,arena,size)
        try {
            if (!!view.cast !== expected) throw Error("Wrong shadow mode")
            arena.draw(view,aspect)
            const bytes = new Uint8Array(canvas.width*canvas.height*4)
            gl.readPixels(0,0,canvas.width,canvas.height,gl.RGBA,gl.UNSIGNED_BYTE,bytes)
            if (gl.getError() || gl.isContextLost()) throw Error("Failed colour pass")
            return bytes
        } finally { view.destroy() }
    }
    const unlit = picture(0,false)
    // Simulate a device that allocates a texture but refuses the attachment.
    gl.checkFramebufferStatus = () => gl.FRAMEBUFFER_UNSUPPORTED
    try {
        if (picture(undefined,false).some((v,i)=>v!==unlit[i])) throw Error("Broken depth fallback")
    } finally { delete gl.checkFramebufferStatus }
    const lit = picture(undefined,true)
    // At spawn the camera looks down +X from (-9,1.6,0). Project the lit
    // patch and the centre of the drone shadow into the actual colour pass.
    function delta(x,z) {
        const scale = 1.42*canvas.height*0.5/(x+9)
        const column = Math.floor(canvas.width*0.5 + z*scale)
        const row = Math.floor(canvas.height*0.5 - 1.6*scale)
        const i = 4*(row*canvas.width+column)
        return [0,1,2].map(c=>lit[i+c]-unlit[i+c])
    }
    const floor = delta(3,-3), shadow = delta(3.25,-0.75)
    if (Math.max(...floor)<10 || shadow.some(v=>v!==0))
        throw Error("Unexpected light on floor "+JSON.stringify({floor,shadow}))
    const probe = assets.frag.replace("void main() {","void colour() {") + `
        void main() {
            colour();
            if (gl_FragCoord.y < 1.0 && gl_FragCoord.x < 7.0) {
                const vec3 samples[6] = vec3[6](
                    vec3(3,0,-3),vec3(3.25,0,-0.75),vec3(2,0,10),
                    vec3(-1.5,2.2,-13),vec3(-1.5,3.6,-13),vec3(-10,0,-11));
                // Inside the cone but before the 0.25 m near plane. The
                // cone test alone cannot reject this last receiver.
                vec3 nearPoint = uLamp[0].xyz + 0.1*uLamp[1].xyz;
                fragColor.r = beam(gl_FragCoord.x < 6.0 ? samples[int(gl_FragCoord.x)] : nearPoint);
            }
        }`
    const renderer = createRushRenderer(canvas,{...assets,frag:probe},arena)
    if (!renderer.cast) throw Error("Depth map unavailable")
    function sample(tick,original=false) {
        if (!(original ? arena.watch(tick) : arena.scrub(tick))) throw Error("Cannot seek")
        const row = new Uint8Array(28)
        arena.draw(renderer,aspect)
        gl.readPixels(0,0,7,1,gl.RGBA,gl.UNSIGNED_BYTE,row)
        if (gl.getError() || gl.isContextLost()) throw Error("Cannot read light probes")
        return Array.from(row.filter((_,index)=>index%4===0))
    }
    const move = {buttons:0,turn:0,look:0,weapon:2,speed:850,damage:25}
    try {
        arena.elapsed(2000000000)
        for (let i=0;i<120;i++) arena.step(move)
        const start = sample(0), first = sample(1), end = sample(120)
        if (sample(0).some((v,i)=>v!==start[i])) throw Error("Shadow changed on rewind")
        if (!arena.scrub(-1) || !arena.branch(0)) throw Error("Cannot retry")
        arena.elapsed(16666667)
        arena.step({...move,buttons:32})
        const kill = sample(1)
        if (arena.info.botHp) throw Error("Expected the drone to be destroyed")
        if (sample(1,true).some((v,i)=>v!==first[i])) throw Error("Original shadow changed")
        if (start[0]<250 || start[1]>5 || first[1]>5 || start[2]>5 || end[3]<250 || end[4]>5 ||
            end[5]>5 || start[6]>5 || end[6]>5 || kill[1]<250)
            throw Error("Bad receiver probes "+JSON.stringify({start,end,kill}))
        return {floor,shadow,start,first,end,kill}
    } finally {
        renderer.destroy()
    }
}
