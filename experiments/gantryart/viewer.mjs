export class ShaderAllocationError extends Error {}

export function linkViewerProgram(gl, program, vertexSource, fragmentSource) {
    for (const [stage, source] of [[gl.VERTEX_SHADER, vertexSource], [gl.FRAGMENT_SHADER, fragmentSource]]) {
        const shader = gl.createShader(stage)
        if (!shader) throw new ShaderAllocationError("Cannot allocate shader")
        try {
            gl.shaderSource(shader, "#version 300 es\nprecision highp float;\nprecision highp int;\n"+source)
            gl.compileShader(shader)
            if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader))
            gl.attachShader(program, shader)
        } finally { gl.deleteShader(shader) }
    }
    gl.linkProgram(program)
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program))
}

// Shared across the two steel maps and any live and pending deck textures.
// These are logical RGBA8 bytes including mipmaps, independent of driver packing.
const textureLimit = 1024*1024, deckBytes = 32*32*4
function mipBytes(size) {
    let bytes = 0
    for (;size;size=Math.floor(size/2)) bytes += size*size*4
    return bytes
}

// A dedicated WebGL2 context. The caller owns timing and context recovery.
export function createRenderer(canvas, vertexSource, fragmentSource, maps = []) {
    const gl = canvas.getContext("webgl2", { alpha: false, antialias: true })
    if (!gl) throw new Error("WebGL2 unavailable")
    const program = gl.createProgram()
    const vao = gl.createVertexArray()
    const vertices = gl.createBuffer()
    let texture = null, pending = null, disposed = false
    let materialBytes = 0, peakTextureBytes = 0, pixelLimit = null
    // Query only on demand. Reading GL state in the render loop can stall.
    function memory() {
        const lost = gl.isContextLost()
        const live = !disposed && !lost
        const maps = live ? materialBytes : 0
        const active = live && texture ? deckBytes : 0
        const staged = live && pending ? deckBytes : 0
        return {lost, disposed, materialBytes:maps, deckBytes:active, stagedBytes:staged,
            textureBytes:maps+active+staged, peakTextureBytes, textureLimit, pixelLimit,
            drawingPixels:live ? gl.drawingBufferWidth*gl.drawingBufferHeight : 0}
    }
    function resize(ratio, maxWidth, maxHeight, pixels=maxWidth*maxHeight) {
        pixelLimit = pixels
        const w = canvas.clientWidth, h = canvas.clientHeight
        const scale = Math.min(ratio,maxWidth/w,maxHeight/h,Math.sqrt(pixels/(w*h)))
        const width = Math.min(pixels,Math.max(1,Math.round(w*scale)))
        // Rounding both axes up can exceed the pixel budget.
        const height = Math.min(Math.floor(pixels/width), Math.max(1,Math.round(h*scale)))
        // Shrink before growing to avoid a large intermediate drawing buffer.
        if (height < canvas.height) canvas.height = height
        if (canvas.width !== width) canvas.width = width
        if (canvas.height !== height) canvas.height = height
        return width/height
    }
    const materials = []
    function destroy() {
        if (disposed) return
        disposed = true
        canvas.removeEventListener("webglcontextlost",destroy)
        if (canvas.framewakeMemory === memory) delete canvas.framewakeMemory
        if (pending) gl.deleteTexture(pending)
        pending = null
        gl.useProgram(null)
        gl.bindVertexArray(null)
        gl.deleteBuffer(vertices)
        gl.deleteVertexArray(vao)
        if (texture) gl.deleteTexture(texture)
        for (const map of materials) gl.deleteTexture(map)
        gl.deleteProgram(program)
    }

    try {
        if (!program || !vao || !vertices) throw new Error("Cannot allocate WebGL resources")
        linkViewerProgram(gl, program, vertexSource, fragmentSource)
        const vp = gl.getUniformLocation(program, "uVP")
        const data = gl.getUniformLocation(program, "uData[0]")
        const backdrop = gl.getUniformLocation(program, "uBackdrop")
        const viewmodel = gl.getUniformLocation(program, "uGun")
        const sampler = gl.getUniformLocation(program, "uDeck")
        if (!vp || !data) throw new Error("Missing camera uniforms")
        // Unit zero belongs to the editable deck. The other maps are immutable
        // for the life of this device. Convert sRGB before filtering colour.
        if (maps.length) {
            if (maps.length >= gl.getParameter(gl.MAX_TEXTURE_IMAGE_UNITS))
                throw RangeError("Material maps exceed available texture units")
            const maxSize = gl.getParameter(gl.MAX_TEXTURE_SIZE)
            // Validate the whole set before allocating the first texture.
            for (const {name,rgba} of maps) {
                const size = Math.sqrt(rgba?.length / 4)
                if (!(rgba instanceof Uint8Array) || !Number.isInteger(size) || size < 1 || size > maxSize)
                    throw Error("Invalid material map "+name)
                materialBytes += mipBytes(size)
                if (materialBytes > textureLimit)
                    throw RangeError("Material textures require "+materialBytes+" bytes, limit "+textureLimit)
            }
            gl.useProgram(program)
            for (const {name, rgba, srgb} of maps) {
                const location = gl.getUniformLocation(program,name)
                const size = Math.sqrt(rgba.length / 4)
                if (!location)
                    throw Error("Invalid material map "+name)
                const map = gl.createTexture()
                if (!map) throw Error("Cannot allocate "+name)
                materials.push(map)
                gl.activeTexture(gl.TEXTURE0+materials.length)
                gl.uniform1i(location,materials.length)
                gl.bindTexture(gl.TEXTURE_2D,map)
                gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR)
                gl.texImage2D(gl.TEXTURE_2D,0,srgb ? gl.SRGB8_ALPHA8 : gl.RGBA8,size,size,0,gl.RGBA,gl.UNSIGNED_BYTE,rgba)
                gl.generateMipmap(gl.TEXTURE_2D)
                gl.activeTexture(gl.TEXTURE0)
                if (gl.getError() !== gl.NO_ERROR || gl.isContextLost()) throw Error("Cannot upload "+name)
            }
        }
        gl.bindVertexArray(vao)
        gl.bindBuffer(gl.ARRAY_BUFFER, vertices)
        for (let i=0; i<4; i++) {
            gl.enableVertexAttribArray(i)
            gl.vertexAttribPointer(i, i === 3 ? 1 : 3, gl.FLOAT, false, 40, i*12)
        }
        // Keep the bound texture live until every pane in a comparison
        // has a replacement. The caller must accept or discard the upload.
        function stageTexture(rgba) {
            if (!sampler || !(rgba instanceof Uint8Array) || rgba.length !== deckBytes)
                throw new Error("Expected a 32 × 32 RGBA deck texture")
            if (disposed || gl.isContextLost()) throw Error("Deck renderer unavailable")
            if (pending) throw Error("Deck texture replacement already staged")
            const required = materialBytes + (texture ? 2 : 1)*deckBytes
            if (required > textureLimit)
                throw RangeError("Deck replacement exceeds texture budget of "+textureLimit+" bytes")
            const next = gl.createTexture()
            if (!next) throw new Error("Cannot allocate deck texture")
            try {
                gl.useProgram(program)
                gl.uniform1i(sampler,0)
                gl.bindTexture(gl.TEXTURE_2D,next)
                gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST)
                gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST)
                gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE)
                gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE)
                gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,32,32,0,gl.RGBA,gl.UNSIGNED_BYTE,rgba)
                if (gl.getError() !== gl.NO_ERROR || gl.isContextLost())
                    throw new Error("Cannot upload deck texture")
            } catch (error) {
                gl.deleteTexture(next)
                throw error
            } finally { gl.bindTexture(gl.TEXTURE_2D,texture) }
            peakTextureBytes = Math.max(peakTextureBytes,required)
            pending = next
            return accept => {
                if (pending !== next) return
                pending = null
                if (!accept || gl.isContextLost()) return gl.deleteTexture(next)
                gl.bindTexture(gl.TEXTURE_2D,next)
                if (texture) gl.deleteTexture(texture)
                texture = next
            }
        }
        function upload(rgba) { stageTexture(rgba)(true) }
        function draw(buffer, vertexCount, foreground=false) {
            if (foreground && !viewmodel) throw new Error("Missing foreground pass")
            if (!Number.isInteger(vertexCount) || vertexCount <= 0 || vertexCount > 65536 ||
                vertexCount%3 || buffer.length < 32+10*vertexCount) throw new RangeError("Invalid gantry frame")
            gl.viewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight)
            gl.enable(gl.DEPTH_TEST)
            gl.disable(gl.CULL_FACE)
            gl.enable(gl.BLEND)
            gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)
            // A first-person viewmodel has a separate camera and depth range.
            gl.clear(foreground ? gl.DEPTH_BUFFER_BIT : gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT)
            gl.useProgram(program)
            if (viewmodel) gl.uniform1i(viewmodel, foreground ? 1 : 0)
            gl.uniformMatrix4fv(vp, false, buffer, 0, 16)
            gl.uniform4fv(data, buffer, 16, 16)
            gl.bindVertexArray(vao)
            gl.bindBuffer(gl.ARRAY_BUFFER, vertices)
            gl.bufferData(gl.ARRAY_BUFFER, buffer, gl.STREAM_DRAW, 32, vertexCount*10)
            gl.drawArrays(gl.TRIANGLES, 0, vertexCount)
            if (backdrop) {
                gl.uniform1i(backdrop,1)
                gl.drawArrays(gl.TRIANGLES,0,3)
                gl.uniform1i(backdrop,0)
            }
        }
        peakTextureBytes = materialBytes
        // Restoring a context invalidates its old textures permanently,
        // even if the host cannot create the next renderer.
        canvas.addEventListener("webglcontextlost",destroy)
        canvas.framewakeMemory = memory
        return { program, draw, upload, stageTexture, resize, memory, destroy }
    } catch (error) {
        destroy()
        throw error
    }
}
