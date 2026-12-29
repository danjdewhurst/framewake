// Test only. Render the game's own snapshot at both ends of the grid.
// Keep the camera, input, shaders and WebGL draw path unchanged.
(() => {
    const instantiate = WebAssembly.instantiate
    let sign = 0, count = 0
    WebAssembly.instantiate = async (...args) => {
        const built = await instantiate(...args)
        const api = built.instance.exports
        if (!api.art_frame) return built
        function render(s, ns, t, nt, camera, nc, out, size) {
            if (!sign) {
                count = api.art_frame(s,ns,t,nt,camera,nc,out,size)
                return count
            }
            const sizeBytes = (24+207+3)*4
            const scratch = api.blood_alloc(sizeBytes,16)
            if (!scratch) throw Error("No space for translated snapshot")
            const memory = api.memory.buffer
            const copy = new Int32Array(memory,scratch,24+207+3)
            copy.set(new Int32Array(memory,s,ns))
            copy.set(new Int32Array(memory,t,nt),24)
            const origin = [sign*1792012345,-sign*1799000431,sign*1794000997]
            copy.set(origin,231)
            for (let axis=0;axis<3;axis++) {
                copy[4+axis] += origin[axis]
                copy[7+axis] += origin[axis]
                if (copy[10]) copy[11+axis] += origin[axis]
                for (let j=24;j<231;j+=9) if (copy[j]) {
                    copy[j+3+axis] += origin[axis]
                    copy[j+6+axis] += origin[axis]
                }
            }
            count = api.art_frame_at(scratch,ns,scratch+96,nt,camera,nc,scratch+231*4,3,out,size)
            api.blood_free(scratch,sizeBytes)
            return count
        }
        return {instance:{exports:{...api,art_frame:render}}}
    }
    window.compareOrigins = async () => {
        const gl = document.querySelector("#sky").getContext("webgl2")
        const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight
        const pixels = new Uint32Array(w*h)
        let reference, vertices
        for (const placement of [0,1,-1]) {
            sign = placement
            count = 0
            document.querySelector("#boxes").dispatchEvent(new Event("change"))
            // Read in the same frame, before the compositor clears the buffer.
            await new Promise(resolve => requestAnimationFrame(resolve))
            gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(pixels.buffer))
            if (count<=0 || gl.getError() || !pixels.some(value => value!==pixels[0]))
                throw Error("Missing Gantry frame")
            if (!sign) {
                reference = pixels.slice()
                vertices = count
            } else if (vertices!==count || !pixels.every((value,i) => value===reference[i])) {
                throw Error("Course placement changed the drawing")
            }
        }
        sign = 0
    }
})()
