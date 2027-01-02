// One WebGL 2 context per Wasm instance. Blood holds numeric names only.
// Refresh memory views on every import, including after memory.grow().
export function webGL(gl, memory) {
    const text = new TextDecoder(), encoder = new TextEncoder()
    const bytes = (p,n) => new Uint8Array(memory().buffer,p>>>0,n)
    const ids = p => new Uint32Array(memory().buffer,p>>>0,6)
    const source = (p,n) => text.decode(bytes(p,n))
    const preamble = "#version 300 es\nprecision highp float;\nprecision highp int;\nprecision highp sampler2D;\n#line 1\n"
    const objects = new Map(), locations = new Map()
    let next = 1, current
    function keep(object) {
        if (!object) return 0
        const id = next++
        objects.set(id,object)
        return id
    }
    function drop(kind,id) {
        if (!id) return
        gl["delete"+kind](objects.get(id))
        objects.delete(id)
    }
    function stage(program,type,code) {
        const shader = gl.createShader(type)
        if (!shader) throw Error("cannot allocate shader")
        try {
            gl.shaderSource(shader,preamble+code)
            gl.compileShader(shader)
            if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) {
                const label = type === gl.VERTEX_SHADER ? "vertex" : "fragment"
                throw Error(label+": "+gl.getShaderInfoLog(shader))
            }
            gl.attachShader(program,shader)
        } finally { gl.deleteShader(shader) }
    }
    function upload(target,id,p,n) {
        gl.bindBuffer(target,objects.get(id))
        if (n) gl.bufferData(target,bytes(p,n),gl.STREAM_DRAW)
        else gl.bufferData(target,0,gl.STREAM_DRAW)
    }

    const env = {
        fwfx_compile(v,nv,f,nf,mesh,ptr,count,log,room) {
            const o = ids(ptr)
            try {
                const program = gl.createProgram()
                if (!program) throw Error("cannot allocate program")
                o[0] = keep(program)
                locations.set(o[0],[])
                stage(program,gl.VERTEX_SHADER,source(v,nv))
                stage(program,gl.FRAGMENT_SHADER,source(f,nf))
                gl.linkProgram(program)
                if (!gl.getProgramParameter(program,gl.LINK_STATUS))
                    throw Error("link: "+gl.getProgramInfoLog(program))
                if (gl.getFragDataLocation(program,"pixel")!==0)
                    throw Error("fragment: declare out vec4 pixel at location 0")
                o[1] = keep(gl.createVertexArray())
                const end = mesh ? 6 : 3
                for (let i=2;i<end;i++) o[i] = keep(gl.createBuffer())
                if (o.subarray(0,end).includes(0)) throw Error("cannot allocate mesh buffers")
                return 1
            } catch (error) {
                // Blood releases even a partially populated object array.
                encoder.encodeInto(error.message,bytes(log,room-1))
                return 0
            }
        },
        fwfx_free_program(ptr) {
            const o = ids(ptr)
            gl.useProgram(null)
            gl.bindVertexArray(null)
            current = undefined
            for (let i=2;i<6;i++) drop("Buffer",o[i])
            drop("VertexArray",o[1])
            drop("Program",o[0])
            locations.delete(o[0])
        },
        fwfx_input(id,attr,index,name,room,shape) {
            const program = objects.get(id)
            if (index>=gl.getProgramParameter(program,attr?gl.ACTIVE_ATTRIBUTES:gl.ACTIVE_UNIFORMS)) return 0
            const item = attr ? gl.getActiveAttrib(program,index) : gl.getActiveUniform(program,index)
            if (!item || item.name.length>=room-1) return -1
            const out = new Int32Array(memory().buffer,shape>>>0,3)
            out[0] = item.type
            out[1] = item.size
            if (attr) out[2] = gl.getAttribLocation(program,item.name)
            else {
                const loc = gl.getUniformLocation(program,item.name)
                if (loc === null) return -1
                out[2] = locations.get(id).push(loc)-1
            }
            return encoder.encodeInto(item.name,bytes(name,room)).written
        },
        fwfx_attribute(ptr,n,loc,slot,size,stride,offset,integer) {
            const o = ids(ptr)
            gl.bindVertexArray(objects.get(o[1]))
            gl.bindBuffer(gl.ARRAY_BUFFER,objects.get(o[slot]))
            gl.enableVertexAttribArray(loc)
            if (integer) gl.vertexAttribIPointer(loc,size,gl.UNSIGNED_INT,stride,offset)
            else gl.vertexAttribPointer(loc,size,gl.FLOAT,false,stride,offset)
        },
        fwfx_texture(w,h,depth,p,n) {
            const texture = gl.createTexture()
            if (!texture) return 0
            const t = gl.TEXTURE_2D
            gl.bindTexture(t,texture)
            gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.NEAREST)
            gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.NEAREST)
            gl.texParameteri(t,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE)
            gl.texParameteri(t,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE)
            gl.texImage2D(t,0,depth?gl.DEPTH_COMPONENT24:gl.RGBA8,w,h,0,
                          depth?gl.DEPTH_COMPONENT:gl.RGBA,depth?gl.UNSIGNED_INT:gl.UNSIGNED_BYTE,
                          n?bytes(p,n):null)
            gl.bindTexture(t,null)
            return keep(texture)
        },
        fwfx_target(colour,depth) {
            const target = gl.createFramebuffer()
            if (!target) return 0
            const fb = gl.FRAMEBUFFER
            gl.bindFramebuffer(fb,target)
            gl.framebufferTexture2D(fb,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,objects.get(colour),0)
            gl.framebufferTexture2D(fb,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,objects.get(depth),0)
            const status = gl.checkFramebufferStatus(fb)
            gl.bindFramebuffer(fb,null)
            if (status === gl.FRAMEBUFFER_COMPLETE) return keep(target)
            gl.deleteFramebuffer(target)
            return 0
        },
        fwfx_free_target(id) { drop("Framebuffer",id) },
        fwfx_free_texture(id) { drop("Texture",id) },
        fwfx_begin(id,w,h) {
            gl.bindFramebuffer(gl.FRAMEBUFFER,objects.get(id)??null)
            gl.viewport(0,0,w,h)
            gl.disable(gl.DITHER)
            gl.enable(gl.BLEND)
            gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA)
            gl.clearColor(0,0,0,1)
            gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
        },
        fwfx_bind(ptr,n,depth) {
            const o = ids(ptr)
            current = locations.get(o[0])
            gl.useProgram(objects.get(o[0]))
            gl.bindVertexArray(objects.get(o[1]))
            if (depth) gl.enable(gl.DEPTH_TEST)
            else gl.disable(gl.DEPTH_TEST)
        },
        fwfx_numbers(loc,kind,p,n) {
            const data = new Float32Array(memory().buffer,p>>>0,n)
            if (kind === gl.FLOAT) gl.uniform1f(current[loc],data[0])
            if (kind === gl.FLOAT_VEC4) gl.uniform4fv(current[loc],data)
            if (kind === gl.FLOAT_MAT4) gl.uniformMatrix4fv(current[loc],false,data)
        },
        fwfx_integer(loc,value) { gl.uniform1i(current[loc],value) },
        fwfx_sample(loc,unit,id) {
            gl.activeTexture(gl.TEXTURE0+unit)
            gl.bindTexture(gl.TEXTURE_2D,objects.get(id))
            gl.uniform1i(current[loc],unit)
        },
        fwfx_draw(ptr,n,vertices,v,count,uv,pairs,tags,nt,indices,ni) {
            const o = ids(ptr)
            upload(gl.ARRAY_BUFFER,o[2],v,count*4)
            if (o[3]) {
                upload(gl.ARRAY_BUFFER,o[3],uv,pairs*8)
                upload(gl.ARRAY_BUFFER,o[4],tags,nt*4)
                upload(gl.ELEMENT_ARRAY_BUFFER,o[5],indices,ni*4)
            }
            if (ni) gl.drawElements(gl.TRIANGLES,ni,gl.UNSIGNED_INT,0)
            else gl.drawArrays(gl.TRIANGLES,0,vertices)
        },
        fwfx_keep(words,count,indices,ni,ptr) {
            const stock = new Uint32Array(memory().buffer,ptr>>>0,2)
            stock[0] = keep(gl.createBuffer())
            stock[1] = keep(gl.createBuffer())
            if (!stock[0] || !stock[1]) return 0
            // WebGL fixes the kind of a buffer at its first use. Bind the
            // indices without a program, which would take them as its own.
            gl.bindVertexArray(null)
            gl.bindBuffer(gl.ARRAY_BUFFER,objects.get(stock[0]))
            gl.bufferData(gl.ARRAY_BUFFER,bytes(words,count*4),gl.STATIC_DRAW)
            gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,objects.get(stock[1]))
            gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,bytes(indices,ni*4),gl.STATIC_DRAW)
            return 1
        },
        fwfx_discard(ptr) { for (const id of new Uint32Array(memory().buffer,ptr>>>0,2)) drop("Buffer",id) },
        fwfx_rows(ptr,n,words,count) { upload(gl.ARRAY_BUFFER,ids(ptr)[2],words,count*4) },
        fwfx_copies(ptr,ns,program,n,list,nf,fresh,run) {
            const stock = new Uint32Array(memory().buffer,ptr>>>0,2), fields = new Int32Array(memory().buffer,list>>>0,nf)
            const [first,count,at,rows] = new Uint32Array(memory().buffer,run>>>0,4)
            for (const row of fresh ? [0,1] : [1]) {
                gl.bindBuffer(gl.ARRAY_BUFFER,objects.get(row ? ids(program)[2] : stock[0]))
                for (let i=0;i<nf;i+=4) {
                    if (fields[i+3] !== row) continue
                    gl.enableVertexAttribArray(fields[i])
                    gl.vertexAttribPointer(fields[i],fields[i+1],gl.FLOAT,false,row ? 64 : 40,fields[i+2]+(row ? at*64 : 0))
                    gl.vertexAttribDivisor(fields[i],row)
                }
            }
            if (fresh) gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,objects.get(stock[1]))
            gl.drawElementsInstanced(gl.TRIANGLES,count,gl.UNSIGNED_INT,first*4,rows)
        },
        fwfx_redraw(vertices) { gl.drawArrays(gl.TRIANGLES,0,vertices) },
        fwfx_error() { return gl.getError() }
    }
    return {env, lost() { objects.clear(); locations.clear(); current = undefined }}
}
