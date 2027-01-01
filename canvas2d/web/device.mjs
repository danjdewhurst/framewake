// Draws the plans of canvas2d with WebGL 2. The plan says what each call does,
// so this file holds no rule about batches, lights or blending. canvas2d/gl
// does the same with OpenGL.
//
// `text` has the shaders of canvas2d/shaders.blood: quadVertex, quadFragment,
// lightVertex, lightFragment, wholeVertex, postFragment and showFragment.
// `atlases` is a list of {width, height, pixels}, and `pictures` the checksum
// of Art.pictures. Throws if the browser cannot open a device. After a
// "webglcontextlost" event, throw the device away and make a new one on
// "webglcontextrestored".
const HEADER = 16, BATCH = 4, QUAD = 8, LAMP = 8, BLOCKER = 2, MATERIAL = 8, MAGIC = 0x31503243
const ROW = 1024, BLOCKERS = 4096

function createDevice(canvas, text, atlases, pictures) {
    const gl = canvas.getContext("webgl2", {alpha: false, antialias: false, depth: false})
    if (!gl) throw Error("This browser has no WebGL 2.")
    if (gl.isContextLost()) throw Error("The graphics device is gone.")
    const {width, height} = canvas
    const TOP = "#version 300 es\nprecision highp float;\nprecision highp int;\nprecision highp sampler2D;\n"

    function program(vertex, fragment) {
        const id = gl.createProgram(), parts = []
        try {
            for (const [kind, code] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
                const part = gl.createShader(kind)
                parts.push(part)
                gl.shaderSource(part, TOP + code)
                gl.compileShader(part)
                if (!gl.getShaderParameter(part, gl.COMPILE_STATUS)) throw Error((gl.getShaderInfoLog(part) || "The shader does not compile.").replace(/\0/g, "").trim())
                gl.attachShader(id, part)
            }
            gl.linkProgram(id)
            if (!gl.getProgramParameter(id, gl.LINK_STATUS)) throw Error((gl.getProgramInfoLog(id) || "The shader does not link.").replace(/\0/g, "").trim())
        } catch (error) {
            gl.deleteProgram(id)
            throw error
        } finally {
            for (const part of parts) gl.deleteShader(part)
        }
        gl.useProgram(id)
        const at = name => gl.getUniformLocation(id, name)
        gl.uniform2i(at("canvas"), width, height)
        gl.uniform1i(at("light"), 1)
        gl.uniform1i(at("blockers"), 2)
        return {id, tick: at("tick"), lit: at("lit"), materials: at("materials"), grade: at("grade")}
    }
    function texture() {
        const t = gl.createTexture()
        gl.bindTexture(gl.TEXTURE_2D, t)
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST)
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST)
        return t
    }
    function target() {
        const t = {texture: texture(), frame: gl.createFramebuffer()}
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, null)
        gl.bindFramebuffer(gl.FRAMEBUFFER, t.frame)
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t.texture, 0)
        if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) throw Error("The device cannot draw into a picture.")
        return t
    }
    function bind(unit, t) {
        gl.activeTexture(gl.TEXTURE0 + unit)
        gl.bindTexture(gl.TEXTURE_2D, t)
    }

    gl.disable(gl.DITHER)
    gl.bindVertexArray(gl.createVertexArray())
    const quads = gl.createBuffer(), lamps = gl.createBuffer()
    for (const i of [0, 1]) { gl.enableVertexAttribArray(i); gl.vertexAttribDivisor(i, 1) }
    const blockers = texture()
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16I, ROW, BLOCKERS / ROW, 0, gl.RGBA_INTEGER, gl.SHORT, null)
    const light = target(), scene = target(), post = target()
    const sheets = atlases.map(a => {
        const t = texture()
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, a.width, a.height, 0, gl.RGBA, gl.UNSIGNED_BYTE, a.pixels)
        return t
    })
    // In the place of an atlas while there is none.
    const blank = texture()
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4))
    const programs = [program(text.quadVertex, text.quadFragment)]
    const lamp = program(text.lightVertex, text.lightFragment)
    const grade = program(text.wholeVertex, text.postFragment)
    const window = program(text.wholeVertex, text.showFragment)
    let last = scene, calls = 0
    if (gl.getError() !== gl.NO_ERROR) throw Error("The device has no room for this canvas and its art.")

    function begin(t, colour) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, t.frame)
        gl.clearColor((colour & 255) / 255, (colour >>> 8 & 255) / 255, (colour >>> 16 & 255) / 255, (colour >>> 24) / 255)
        gl.clear(gl.COLOR_BUFFER_BIT)
    }
    // WebGL 2 has no first instance, so the attributes start at the first one.
    function boxes(first, count) {
        for (const i of [0, 1]) gl.vertexAttribIPointer(i, 4, gl.UNSIGNED_INT, 32, first * 32 + i * 16)
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count)
        calls += 1
    }
    function upload(buffer, words, usage = gl.STREAM_DRAW) {
        gl.bindBuffer(gl.ARRAY_BUFFER, buffer)
        gl.bufferData(gl.ARRAY_BUFFER, words, usage)
    }

    return {
        get calls() { return calls },
        // True as soon as the browser took the device away, before its event.
        get lost() { return gl.isContextLost() },
        // Use the whole fragment shader of a material, or none. Throws the
        // compiler's message and keeps the last shader that worked.
        load(id, fragment) {
            const next = fragment ? program(text.quadVertex, fragment) : null
            if (programs[id]) gl.deleteProgram(programs[id].id)
            programs[id] = next
        },
        // Returns false for a plan of another size or with other pictures, for
        // a lost device and after an error of the device. Then paint the frame
        // in software. It does not check the shaders. Load each one that
        // changed first, or the last one stays.
        draw(plan) {
            if (gl.isContextLost() || plan[0] !== MAGIC || plan[1] !== width || plan[2] !== height || plan[14] !== pictures >>> 0) return false
            const [, , , tick, background, ambient, saturation, vignette, nquads, nbatches, nlights, nblockers, nmaterials, lit] = plan
            const q = HEADER + nbatches * BATCH, l = q + nquads * QUAD, b = l + nlights * LAMP, m = b + nblockers * BLOCKER
            calls = 0
            gl.viewport(0, 0, width, height)
            if (lit) {
                begin(light, ambient)
                if (nlights) {
                    bind(2, blockers)
                    for (let first = 0; first < nblockers; first += ROW) {
                        const n = Math.min(nblockers - first, ROW)
                        gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, first / ROW, n, 1, gl.RGBA_INTEGER, gl.SHORT, new Int16Array(plan.buffer, plan.byteOffset + 4 * (b + first * BLOCKER), n * 4))
                    }
                    upload(lamps, plan.subarray(l, b))
                    gl.enable(gl.BLEND)
                    gl.blendFunc(gl.ONE, gl.ONE)
                    gl.useProgram(lamp.id)
                    boxes(0, nlights)
                    gl.disable(gl.BLEND)
                }
            }
            begin(scene, background)
            upload(quads, plan.subarray(q, l))
            bind(1, light.texture)
            gl.enable(gl.BLEND)
            gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE)
            const materials = new Int32Array(plan.buffer, plan.byteOffset + 4 * m, nmaterials * MATERIAL)
            // The last picture can still be on this unit, and a device must not
            // read what it draws into.
            bind(0, blank)
            let atlas = -1, used = null
            for (let i = 0; i < nbatches; i++) {
                const at = HEADER + i * BATCH
                // A refused shader leaves the built-in effect of its material.
                const wanted = programs[plan[at + 1]] || programs[0]
                if (wanted !== used) {
                    used = wanted
                    gl.useProgram(used.id)
                    gl.uniform1i(used.lit, lit)
                    gl.uniform1i(used.tick, tick)
                    gl.uniform4iv(used.materials, materials)
                }
                if (plan[at] !== atlas && sheets.length) { atlas = plan[at]; bind(0, sheets[atlas]) }
                boxes(plan[at + 2], plan[at + 3])
            }
            gl.disable(gl.BLEND)
            last = scene
            if (saturation !== 256 || vignette !== 0) {
                gl.bindFramebuffer(gl.FRAMEBUFFER, post.frame)
                bind(0, scene.texture)
                gl.useProgram(grade.id)
                gl.uniform2i(grade.grade, saturation, vignette)
                gl.drawArrays(gl.TRIANGLES, 0, 3)
                calls += 1
                last = post
            }
            // Put the picture in the page.
            gl.bindFramebuffer(gl.FRAMEBUFFER, null)
            bind(0, last.texture)
            gl.useProgram(window.id)
            gl.drawArrays(gl.TRIANGLES, 0, 3)
            calls += 1
            return gl.getError() === gl.NO_ERROR && !gl.isContextLost()
        },
        // Copy the last picture, with the top row first.
        read(pixels) {
            gl.bindFramebuffer(gl.FRAMEBUFFER, last.frame)
            gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, pixels)
            return gl.getError() === gl.NO_ERROR && !gl.isContextLost()
        }
    }
}
