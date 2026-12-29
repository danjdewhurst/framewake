import {linkViewerProgram} from "../gantryart/viewer.mjs"

// One light, one depth-only pass in the viewer's dedicated WebGL2 context.
// No handles outlive this device. Unsupported depth targets omit the beam.
export function createShadowMap(gl, size) {
    if (!size || size > gl.getParameter(gl.MAX_TEXTURE_SIZE)) return null
    const depth = gl.createTexture(), target = gl.createFramebuffer()
    let shader, vertices, vao
    function destroy() {
        gl.deleteFramebuffer(target)
        gl.deleteTexture(depth)
        if (vertices) gl.deleteBuffer(vertices)
        if (vao) gl.deleteVertexArray(vao)
        if (shader) gl.deleteProgram(shader)
    }
    try {
        if (!depth || !target) { destroy(); return null }
        gl.bindTexture(gl.TEXTURE_2D,depth)
        gl.texStorage2D(gl.TEXTURE_2D,1,gl.DEPTH_COMPONENT24,size,size)
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR)
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR)
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE)
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE)
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE)
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_COMPARE_FUNC,gl.LEQUAL)
        gl.bindFramebuffer(gl.FRAMEBUFFER,target)
        gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,depth,0)
        gl.drawBuffers([gl.NONE])
        gl.readBuffer(gl.NONE)
        const complete = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE
        gl.bindFramebuffer(gl.FRAMEBUFFER,null)
        gl.bindTexture(gl.TEXTURE_2D,null)
        if (gl.getError() !== gl.NO_ERROR || !complete) { destroy(); return null }

        shader = gl.createProgram()
        vertices = gl.createBuffer()
        vao = gl.createVertexArray()
        if (!shader || !vertices || !vao) { destroy(); return null }
        linkViewerProgram(gl,shader,`
            layout(location=0) in vec3 position;
            uniform mat4 uVP;
            void main() { gl_Position = uVP * vec4(position,1.0); }
        `, "void main() {}")
        const vp = gl.getUniformLocation(shader,"uVP")
        gl.bindVertexArray(vao)
        gl.bindBuffer(gl.ARRAY_BUFFER,vertices)
        gl.enableVertexAttribArray(0)
        gl.vertexAttribPointer(0,3,gl.FLOAT,false,40,0)
        gl.bindVertexArray(null)

        function bind(program,unit) {
            const transform = gl.getUniformLocation(program,"uLampVP")
            const pose = gl.getUniformLocation(program,"uLamp[0]")
            const sampler = gl.getUniformLocation(program,"uDepth")
            if (!transform || !pose || !sampler) throw Error("Missing searchlight uniforms")
            gl.useProgram(program)
            gl.activeTexture(gl.TEXTURE0+unit)
            gl.bindTexture(gl.TEXTURE_2D,depth)
            gl.uniform1i(sampler,unit)
            gl.activeTexture(gl.TEXTURE0)
            return function cast(buffer,count) {
                if (!Number.isInteger(count) || count<=0 || count%3 || buffer.length<32+10*count)
                    throw RangeError("Invalid caster stream")
                gl.bindFramebuffer(gl.FRAMEBUFFER,target)
                gl.viewport(0,0,size,size)
                gl.useProgram(shader)
                gl.uniformMatrix4fv(vp,false,buffer,0,16)
                gl.bindVertexArray(vao)
                gl.bindBuffer(gl.ARRAY_BUFFER,vertices)
                gl.bufferData(gl.ARRAY_BUFFER,buffer,gl.STREAM_DRAW,32,count*10)
                gl.enable(gl.DEPTH_TEST)
                gl.clear(gl.DEPTH_BUFFER_BIT)
                gl.enable(gl.POLYGON_OFFSET_FILL)
                // A tap is 0.75 texel off centre. Linear comparison can
                // reach another texel in each axis on a diagonal wall.
                gl.polygonOffset(3.5,2)
                gl.drawArrays(gl.TRIANGLES,0,count)
                gl.disable(gl.POLYGON_OFFSET_FILL)
                gl.bindFramebuffer(gl.FRAMEBUFFER,null)
                // The following colour pass sets its viewport and vertex array.
                gl.useProgram(program)
                gl.uniformMatrix4fv(transform,false,buffer,0,16)
                gl.uniform4fv(pose,buffer,16,8)
            }
        }
        return {bind,destroy}
    } catch (error) {
        destroy()
        throw error
    }
}
