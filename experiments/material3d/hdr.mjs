import {linkViewerProgram, ShaderAllocationError} from "../gantryart/viewer.mjs"

// Fixed-size capture in the viewer's dedicated context. Unit 4 stays bound
// across scene draws so the same linear frame can be exposed repeatedly.
export function createHdrTarget(gl, displaySource) {
    if (!gl.getExtension("EXT_color_buffer_float")) return null
    const width = gl.drawingBufferWidth, height = gl.drawingBufferHeight
    if (!width || !height) return null
    let target, colour, depth, program
    function destroy() {
        gl.useProgram(null)
        if (program) gl.deleteProgram(program)
        if (target) gl.deleteFramebuffer(target)
        if (depth) gl.deleteRenderbuffer(depth)
        if (colour) gl.deleteTexture(colour)
    }
    try {
        target = gl.createFramebuffer()
        colour = gl.createTexture()
        depth = gl.createRenderbuffer()
        program = gl.createProgram()
        // Consume setup errors before the ordinary renderer checks its own
        // shadow allocation. A null handle can also set a GL error.
        if (gl.getError() !== gl.NO_ERROR || !target || !colour || !depth || !program) {
            destroy()
            return null
        }

        gl.activeTexture(gl.TEXTURE4)
        gl.bindTexture(gl.TEXTURE_2D,colour)
        gl.texStorage2D(gl.TEXTURE_2D,1,gl.RGBA16F,width,height)
        if (gl.getError() !== gl.NO_ERROR) { destroy(); return null }
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST)
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST)
        gl.bindRenderbuffer(gl.RENDERBUFFER,depth)
        gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT24,width,height)
        if (gl.getError() !== gl.NO_ERROR) { destroy(); return null }
        gl.bindFramebuffer(gl.FRAMEBUFFER,target)
        gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,colour,0)
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,depth)
        const complete = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE
        if (gl.getError() !== gl.NO_ERROR || !complete) { destroy(); return null }

        linkViewerProgram(gl,program,`
            void main() {
                vec2 corner = vec2(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0);
                gl_Position = vec4(corner,0.0,1.0);
            }
        `, `
            uniform highp sampler2D uLinear;
            uniform float uExposure;
            out vec4 colour;
            ${displaySource}
            void main() {
                vec4 linear = texelFetch(uLinear,ivec2(gl_FragCoord.xy),0);
                colour = vec4(displayRGB(linear.rgb * uExposure),1.0);
            }
        `)
        const scale = gl.getUniformLocation(program,"uExposure")
        gl.useProgram(program)
        gl.uniform1i(gl.getUniformLocation(program,"uLinear"),4)
        if (gl.getError() !== gl.NO_ERROR || gl.isContextLost()) { destroy(); return null }

        function bind() {
            gl.bindFramebuffer(gl.FRAMEBUFFER,target)
            gl.viewport(0,0,width,height)
        }
        function present(exposure) {
            const value = typeof exposure === "number" ? Math.fround(exposure) : NaN
            if (!Number.isFinite(value) || value < 1/256 || value > 256)
                throw RangeError("Expected an exposure between 1/256 and 256")
            gl.bindFramebuffer(gl.FRAMEBUFFER,null)
            gl.viewport(0,0,width,height)
            gl.disable(gl.BLEND)
            gl.disable(gl.DEPTH_TEST)
            gl.bindVertexArray(null)
            gl.useProgram(program)
            gl.uniform1f(scale,value)
            gl.drawArrays(gl.TRIANGLES,0,3)
        }
        return {bind,present,destroy}
    } catch (error) {
        destroy()
        // Lack of storage can disable this pass. A shader source error
        // must still stop the probe and report the compiler diagnostic.
        if (error instanceof ShaderAllocationError) {
            gl.getError()
            return null
        }
        throw error
    } finally {
        gl.activeTexture(gl.TEXTURE0)
        gl.bindRenderbuffer(gl.RENDERBUFFER,null)
        gl.bindFramebuffer(gl.FRAMEBUFFER,null)
    }
}
