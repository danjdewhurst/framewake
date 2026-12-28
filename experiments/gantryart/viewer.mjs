// A dedicated WebGL2 context. The caller owns sizing, timing and context recovery.
export function createRenderer(canvas, vertexSource, fragmentSource) {
    const gl = canvas.getContext("webgl2", { alpha: false, antialias: true })
    if (!gl) throw new Error("WebGL2 unavailable")
    const program = gl.createProgram()
    const vao = gl.createVertexArray()
    const vertices = gl.createBuffer()
    function destroy() {
        gl.useProgram(null)
        gl.bindVertexArray(null)
        gl.deleteBuffer(vertices)
        gl.deleteVertexArray(vao)
        gl.deleteProgram(program)
    }

    try {
        if (!program || !vao || !vertices) throw new Error("Cannot allocate WebGL resources")
        for (const [stage, source] of [[gl.VERTEX_SHADER, vertexSource], [gl.FRAGMENT_SHADER, fragmentSource]]) {
            const shader = gl.createShader(stage)
            if (!shader) throw new Error("Cannot allocate shader")
            try {
                gl.shaderSource(shader, "#version 300 es\nprecision highp float;\nprecision highp int;\n"+source)
                gl.compileShader(shader)
                if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader))
                gl.attachShader(program, shader)
            } finally { gl.deleteShader(shader) }
        }
        gl.linkProgram(program)
        if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program))
        const vp = gl.getUniformLocation(program, "uVP")
        const data = gl.getUniformLocation(program, "uData[0]")
        if (!vp || !data) throw new Error("Missing camera uniforms")
        gl.bindVertexArray(vao)
        gl.bindBuffer(gl.ARRAY_BUFFER, vertices)
        for (let i=0; i<4; i++) {
            gl.enableVertexAttribArray(i)
            gl.vertexAttribPointer(i, i === 3 ? 1 : 3, gl.FLOAT, false, 40, i*12)
        }
        function draw(buffer, vertexCount) {
            if (!Number.isInteger(vertexCount) || vertexCount <= 0 || vertexCount > 65536 ||
                vertexCount%3 || buffer.length < 32+10*vertexCount) throw new RangeError("Invalid gantry frame")
            gl.viewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight)
            gl.enable(gl.DEPTH_TEST)
            gl.disable(gl.CULL_FACE)
            gl.enable(gl.BLEND)
            gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)
            gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT)
            gl.useProgram(program)
            gl.uniformMatrix4fv(vp, false, buffer, 0, 16)
            gl.uniform4fv(data, buffer, 16, 16)
            gl.bindVertexArray(vao)
            gl.bindBuffer(gl.ARRAY_BUFFER, vertices)
            gl.bufferData(gl.ARRAY_BUFFER, buffer, gl.STREAM_DRAW, 32, vertexCount*10)
            gl.drawArrays(gl.TRIANGLES, 0, vertexCount)
        }
        return { draw, destroy }
    } catch (error) {
        destroy()
        throw error
    }
}
