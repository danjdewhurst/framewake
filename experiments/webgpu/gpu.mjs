// The effects3d device contract on WebGPU. Blood keeps the pass graph, the
// bindings and the numeric names. This file maps each call to the device.
// It covers triangle streams. Meshes and copies need a WebGL 2 page.
//
// Three rules differ from WebGL 2:
// - The top row comes first, and depth goes from 0 to 1. `clip` changes a
//   position. Offscreen passes are drawn upside down, so a texture has its
//   bottom row first, as in GL.
// - Work needs an encoder. Call submit() after each frame.
// - The device reports faults later. Await settled() before you trust a frame.
export function webGPU(device, context, format, memory) {
    const text = new TextDecoder(), encoder = new TextEncoder()
    const bytes = (p,n) => new Uint8Array(memory().buffer,p>>>0,n)
    const ids = p => new Uint32Array(memory().buffer,p>>>0,6)
    const FLOAT = 0x1406, VEC2 = 0x8b50, VEC3 = 0x8b51, VEC4 = 0x8b52, MAT4 = 0x8b5c, UINT = 0x1405, SAMPLER = 0x8b5e
    const kinds = {f32:[FLOAT,"float32",4], vec2f:[VEC2,"float32x2",8], vec3f:[VEC3,"float32x3",12],
                   vec4f:[VEC4,"float32x4",16], u32:[UINT,"uint32",4], mat4x4f:[MAT4,"",64]}
    const clip = `override side = 1.0;
fn clip(p: vec4f) -> vec4f { return vec4f(p.x,side*p.y,0.5*(p.z+p.w),p.w); }
`
    const objects = new Map(), pending = new Set(), faults = []
    let alarm
    const counts = {buffers:0, textures:0, draws:0, submits:0}
    const near = device.createSampler()
    // One buffer holds the numbers of all draws in a submission.
    const room = 65536, step = 256
    const block = device.createBuffer({size:room,usage:GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST})
    const numbers = new ArrayBuffer(room)
    counts.buffers += room
    let next = 1, used = 0, commands, pass, target, program, deep, screen, dirty = new Set()

    // A fault waits for settled(), or goes to the one who listens. Never inside a call.
    function fault(text) { if (alarm) { const tell = alarm; queueMicrotask(() => tell(text)) } else faults.push(text) }
    const keep = object => { objects.set(next,object); return next++ }
    function watch(label, work) {
        device.pushErrorScope("validation")
        device.pushErrorScope("out-of-memory")
        try { return work() }
        finally {
            for (let i=0;i<2;i++) {
                const done = device.popErrorScope().then(e => { if (e) fault(label+": "+e.message) },() => {}).then(() => pending.delete(done))
                pending.add(done)
            }
        }
    }
    function flush() {
        if (!commands) return
        pass?.end()
        pass = undefined
        if (used) device.queue.writeBuffer(block,0,numbers,0,used)
        device.queue.submit([commands.finish()])
        counts.submits++
        commands = undefined
        used = 0
        dirty.clear()
    }
    function buffer(size, usage) {
        counts.buffers += size
        return device.createBuffer({size,usage:usage|GPUBufferUsage.COPY_DST})
    }
    function surface(w, h, form, more = 0) {
        counts.textures += w*h*4
        return device.createTexture({size:[w,h],format:form,
            usage:GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.TEXTURE_BINDING|more})
    }
    // Only the forms in shaders.blood are read here. An unknown one fails.
    function reflect(code) {
        const inputs = [], fields = []
        const list = code.match(/fn vertex\(([^]*?)\)\s*->/)?.[1] ?? ""
        for (const m of list.matchAll(/@location\((\d+)\)\s*(\w+):\s*(\w+)/g)) {
            const kind = kinds[m[3]]
            if (!kind) throw Error("unknown input type "+m[3])
            inputs.push({name:m[2],location:+m[1],type:kind[0],form:kind[1],size:1})
        }
        let size = 0
        for (const m of (code.match(/struct Args \{([^]*?)\}/)?.[1] ?? "").matchAll(/(\w+):\s*(?:array<(\w+),(\d+)>|(\w+)),/g)) {
            const kind = kinds[m[2]??m[4]], n = +(m[3]??1)
            if (!kind || kind[2]%16) throw Error("unknown number type for "+m[1])
            fields.push({name:m[1],type:kind[0],size:n,at:size/4})
            size += kind[2]*n
        }
        for (const m of code.matchAll(/@binding\((\d+)\) var (\w+): (texture_\w+)/g))
            fields.push({name:m[2],type:SAMPLER,size:1,slot:+m[1],depth:m[3] === "texture_depth_2d"})
        return {inputs,fields,size}
    }

    const env = {
        fwfx_compile(v,nv,f,nf,mesh,ptr,count,log,space) {
            try {
                if (mesh) throw Error("this WebGPU driver has no meshes")
                // effects3d adds a GLSL check of the output at the end.
                const code = text.decode(bytes(v,nv)), tail = text.decode(bytes(f,nf))
                if (!tail.startsWith(code)) throw Error("expected one WGSL module for both stages")
                const {inputs,fields,size} = reflect(code)
                const entries = [{binding:1,visibility:GPUShaderStage.FRAGMENT,sampler:{}}]
                if (size) entries.push({binding:0,visibility:GPUShaderStage.VERTEX|GPUShaderStage.FRAGMENT,
                    buffer:{hasDynamicOffset:true,minBindingSize:size}})
                for (const field of fields) if (field.slot) entries.push({binding:field.slot,
                    visibility:GPUShaderStage.FRAGMENT,texture:{sampleType:field.depth ? "depth" : "float"}})
                const made = watch("shader",() => {
                    const group = device.createBindGroupLayout({entries})
                    return {group, module:device.createShaderModule({code:clip+code}),
                            layout:device.createPipelineLayout({bindGroupLayouts:[group]})}
                })
                const o = ids(ptr)
                o[0] = keep({...made,inputs,fields,size,attributes:[],pipelines:new Map(),groups:new Map(),
                             values:new ArrayBuffer(size),views:[],unique:[]})
                o[1] = 0
                o[2] = keep({})
                return 1
            } catch (error) {
                encoder.encodeInto(error.message,bytes(log,space-1))
                return 0
            }
        },
        fwfx_free_program(ptr) {
            flush()
            const o = ids(ptr), b = objects.get(o[2])
            if (b?.data) { counts.buffers -= b.data.size; b.data.destroy() }
            objects.delete(o[2])
            objects.delete(o[0])
            program = undefined
        },
        fwfx_input(id,attribute,index,name,space,shape) {
            const p = objects.get(id), item = (attribute ? p.inputs : p.fields)[index]
            if (!item) return 0
            if (item.name.length >= space-1) return -1
            new Int32Array(memory().buffer,shape>>>0,3).set([item.type,item.size,attribute ? item.location : index])
            return encoder.encodeInto(item.name,bytes(name,space)).written
        },
        fwfx_attribute(ptr,n,location,slot,size,stride,offset) {
            const p = objects.get(ids(ptr)[0])
            p.stride = stride
            p.attributes.push({shaderLocation:location,offset,format:p.inputs.find(i => i.location === location).form})
        },
        fwfx_texture(w,h,depth,p,n) {
            return watch("texture",() => {
                const texture = surface(w,h,depth ? "depth24plus" : "rgba8unorm",n ? GPUTextureUsage.COPY_DST : 0)
                if (n) device.queue.writeTexture({texture},bytes(p,n),{bytesPerRow:w*4},[w,h])
                return keep({texture,view:texture.createView(),bytes:w*h*4})
            })
        },
        fwfx_target(colour,depth) { return keep({colour:objects.get(colour).view,depth:objects.get(depth).view}) },
        fwfx_free_target(id) { objects.delete(id) },
        fwfx_free_texture(id) {
            flush()
            const t = objects.get(id)
            if (!t) return
            counts.textures -= t.bytes
            t.texture.destroy()
            objects.delete(id)
        },
        fwfx_begin(id,w,h) {
            pass?.end()
            commands ??= device.createCommandEncoder()
            target = objects.get(id)
            if (!target) {
                // The canvas has no depth of its own.
                if (screen?.w !== w || screen.h !== h) {
                    if (screen) { counts.textures -= screen.w*screen.h*4; screen.texture.destroy() }
                    screen = {w,h,texture:surface(w,h,"depth24plus")}
                }
                target = {colour:context.getCurrentTexture().createView(),depth:screen.texture.createView(),screen:true}
            }
            pass = commands.beginRenderPass({
                colorAttachments:[{view:target.colour,loadOp:"clear",storeOp:"store",clearValue:[0,0,0,1]}],
                depthStencilAttachment:{view:target.depth,depthLoadOp:"clear",depthStoreOp:target.screen ? "discard" : "store",depthClearValue:1}
            })
        },
        fwfx_bind(ptr,n,depth) {
            const o = ids(ptr)
            program = objects.get(o[0])
            program.buffer = o[2]
            deep = !!depth
        },
        fwfx_numbers(index,kind,p,n) {
            new Float32Array(program.values).set(new Float32Array(memory().buffer,p>>>0,n),program.fields[index].at)
        },
        fwfx_integer() { fault("this WebGPU driver has no integer uniforms") },
        fwfx_sample(index,unit,id) { program.views[program.fields[index].slot] = id },
        fwfx_draw(ptr,n,vertices,v,count) {
            const b = objects.get(program.buffer), size = count*4
            if (!size) return
            // A buffer write happens before all work that is not submitted yet.
            if (dirty.has(b)) { fault("one draw wrote its vertices twice in a frame"); return }
            if (!b.data || b.data.size < size) {
                if (b.data) { counts.buffers -= b.data.size; b.data.destroy() }
                b.data = buffer(Math.ceil(size/65536)*65536,GPUBufferUsage.VERTEX)
            }
            device.queue.writeBuffer(b.data,0,memory().buffer,v>>>0,size)
            dirty.add(b)
            env.fwfx_redraw(vertices)
        },
        fwfx_redraw(vertices) {
            const p = program, key = (target.screen ? "s" : "o")+deep
            let pipeline = p.pipelines.get(key)
            if (!pipeline) {
                pipeline = watch("pipeline",() => device.createRenderPipeline({
                    layout:p.layout,
                    vertex:{module:p.module,entryPoint:"vertex",constants:{side:target.screen ? 1 : -1},
                            buffers:[{arrayStride:p.stride,attributes:p.attributes}]},
                    fragment:{module:p.module,entryPoint:"fragment",targets:[{format:target.screen ? format : "rgba8unorm",blend:{
                        color:{srcFactor:"one",dstFactor:"one-minus-src-alpha"},alpha:{srcFactor:"one",dstFactor:"one-minus-src-alpha"}}}]},
                    primitive:{topology:"triangle-list"},
                    depthStencil:{format:"depth24plus",depthWriteEnabled:deep,depthCompare:deep ? "less" : "always"}
                }))
                p.pipelines.set(key,pipeline)
            }
            const names = p.views.join()
            let group = p.groups.get(names)
            if (!group) {
                const entries = [{binding:1,resource:near}]
                if (p.size) entries.push({binding:0,resource:{buffer:block,size:p.size}})
                for (const field of p.fields) if (field.slot) entries.push({binding:field.slot,resource:objects.get(p.views[field.slot]).view})
                group = watch("bindings",() => device.createBindGroup({layout:p.group,entries}))
                p.groups.set(names,group)
            }
            if (p.size) {
                if (used+p.size > room) { fault("too many draws in one frame"); return }
                new Uint8Array(numbers).set(new Uint8Array(p.values),used)
            }
            pass.setPipeline(pipeline)
            pass.setBindGroup(0,group,p.size ? [used] : [])
            pass.setVertexBuffer(0,objects.get(p.buffer).data)
            pass.draw(vertices)
            used += Math.ceil(p.size/step)*step
            counts.draws++
        },
        fwfx_keep() { return 0 },
        fwfx_discard() {},
        fwfx_rows() {},
        fwfx_copies() { fault("this WebGPU driver has no copies") },
        fwfx_error() { return 0 }
    }
    device.addEventListener("uncapturederror",e => fault(e.error.message))
    return {
        env, counts, submit:flush,
        /// All faults since the last call. An empty list means that the device took everything.
        async settled() {
            while (pending.size) await Promise.all(pending)
            return faults.splice(0)
        },
        /// From now on each fault goes to `tell`, also one of a frame that is long gone.
        listen(tell) { alarm = tell; for (const text of faults.splice(0)) fault(text) },
        lost() { alarm = () => {}; objects.clear(); pending.clear(); faults.length = 0; commands = pass = program = screen = undefined; used = 0; dirty.clear() }
    }
}
