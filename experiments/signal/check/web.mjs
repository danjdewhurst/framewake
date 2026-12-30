// This file runs only in the isolated browser check. It exercises the
// actual Wasm and WebGL device. Resource accounting lives outside Blood.
function expect(ok,label) {
    if (!ok) throw Error(label)
}

function observe(gl) {
    const live = new Set()
    const counts = {bytes:0,uploaded:0,refuse:"",skip:0,live}
    for (const kind of ["Shader","Program","VertexArray","Buffer","Texture","Framebuffer","Query"]) {
        const create = gl["create"+kind].bind(gl)
        const release = gl["delete"+kind].bind(gl)
        gl["create"+kind] = (...args) => {
            if (counts.refuse === kind && counts.skip-- === 0) {
                counts.refuse = ""
                return null
            }
            const item = create(...args)
            if (item) live.add(item)
            return item
        }
        gl["delete"+kind] = object => {
            expect(live.delete(object),"duplicate or foreign "+kind)
            release(object)
            if (kind!=="Shader") expect(!gl["is"+kind](object),"live "+kind)
        }
    }
    const status = gl.checkFramebufferStatus.bind(gl)
    gl.checkFramebufferStatus = target => {
        const code = status(target)
        if (counts.refuse!=="attachment") return code
        counts.refuse = ""
        return gl.FRAMEBUFFER_INCOMPLETE_ATTACHMENT
    }
    const upload = gl.bufferData.bind(gl)
    gl.bufferData = (target,src,usage) => {
        counts.uploaded += typeof src === "number" ? src : src.byteLength
        upload(target,src,usage)
    }
    const allocate = gl.texImage2D.bind(gl)
    gl.texImage2D = (...args) => {
        const [,level,format,w,h] = args
        expect(!level && (format===gl.RGBA8 || format===gl.DEPTH_COMPONENT24),"texture format")
        counts.bytes += w*h*(format===gl.RGBA8?4:3)
        allocate(...args)
    }
    return counts
}

const nextFrame = () => new Promise(requestAnimationFrame)
async function runCheck() {
    const canvas = document.querySelector("canvas")
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:false,preserveDrawingBuffer:true})
    expect(gl && gl.drawingBufferWidth===640 && gl.drawingBufferHeight===360 &&
           gl.getParameter(gl.DEPTH_BITS)>=24 && !gl.getParameter(gl.SAMPLES),"drawing buffer")
    const info = gl.getExtension("WEBGL_debug_renderer_info")
    const renderer = gl.getParameter(info?info.UNMASKED_RENDERER_WEBGL:gl.RENDERER)
    const record = observe(gl)
    const desk = await player(gl,encoded)
    const api = desk.api
    const scratch = api.blood_alloc(4096,16)>>>0
    expect(scratch,"check memory")
    function error() {
        const buf = new Uint8Array(api.memory.buffer,scratch,4096)
        return new TextDecoder().decode(buf.subarray(0,buf.indexOf(0)))
    }
    function counters(control=0) {
        expect(api.signal_counters(control,scratch,3),"counters")
        return Array.from(new BigUint64Array(api.memory.buffer,scratch,3),Number)
    }
    const empty = counters()
    expect(counters(1).every((n,i)=>n>empty[i]),"inert allocation counters")
    function pixels(w=640,h=360,out=new Uint8Array(w*h*4)) {
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,out)
        expect(!gl.getError() && !gl.isContextLost(),"readback")
        return out
    }
    function same(a,b,label) {
        expect(a.length===b.length && a.every((x,i)=>x===b[i]),label)
    }
    const report = {renderer,rows:[],images:{},traces:{},timers:[]}
    for (let game=0;game<2;game++) {
        const name = game ? "sky" : "yard"
        const base = game ? 263 : 30
        const end = game ? 351 : 1286
        const focus = game ? 5 : 6
        const views = [desk.open(game,640,360),desk.open(game,640,360)]
        for (const [mode,v] of views.entries()) {
            record.bytes = 0
            v.install(!!mode)
            expect(v.bytes()===record.bytes,"texture payload")
        }
        const history = new Int32Array((end+1)*280)
        for (let t=0;t<=end;t++) {
            for (const v of views) v.seek(t)
            const obs = views[0].read()
            expect(obs[0]===t && obs[1]===end,"selected boundary "+t)
            same(obs,views[1].read(),"state "+t)
            history.set(obs,t*280)
        }
        report.traces[name] = new Uint8Array(history.buffer).toBase64()
        const timer = displayTimer(gl,60)
        const rows = []
        const pair = views.map(() => new Uint8Array(640*360*4))
        for (let i=0;i<30;i++) {
            const tick = base+i
            for (let j=0;j<2;j++) {
                const mode = (j+i)%2
                const view = views[mode]
                view.seek(tick)
                const state = view.read()
                expect(state[0]===tick,"seek "+tick)
                const a = counters()
                record.uploaded = 0
                const start = performance.now()
                timer.begin()
                const bytes = view.draw(focus,0,game)
                timer.end()
                const submit = performance.now()
                pixels(640,360,pair[mode])
                const stop = performance.now()
                const diff = counters().map((n,k)=>n-a[k])
                expect(bytes===record.uploaded,"buffer upload "+tick)
                same(state,view.read(),"game changed during draw "+tick)
                rows.push([game,tick,mode,bytes,view.bytes(),...diff,
                           Math.round((submit-start)*1e6),Math.round((stop-start)*1e6)])
                await nextFrame()
                timer.poll()
            }
            let changed = 0
            for (let y=0,at=0;y<360;y++) for (let x=0;x<640;x++,at+=4) {
                const [a,b] = pair
                if (a[at]===b[at] && a[at+1]===b[at+1] && a[at+2]===b[at+2] && a[at+3]===b[at+3]) continue
                const dx=x+.5-(game?.035*640+.295*360:.965*640-.295*360),dy=y+.5-.51*360
                expect(dx*dx+dy*dy<.296*.296*360*360,"changed primary pixel outside monitor")
                changed++
            }
            expect(changed>30000,"second view at "+tick)
            if (i===12) {
                report.images[name+"-off"]=pair[0].toBase64()
                report.images[name+"-on"]=pair[1].toBase64()
            }
        }
        for (let i=0;i<8 && timer.pending;i++) { await nextFrame(); timer.poll() }
        const times = timer.finish()
        report.timers.push({available:timer.available,issued:timer.issued})
        rows.forEach((row,i) => {
            const ns = times[i]===null ? null : Math.round(times[i]*1e6)
            report.rows.push([...row,ns!==null && ns<=row[9]+1e6 ? ns : null])
        })

        views[0].close()
        const last = views[1]
        const count = record.live.size
        const frame = () => { last.draw(focus,0,game); return pixels() }
        const before = frame()
        for (const [i,label] of ["vertex","texCoord","placement","feedback","distanceMap",
                                 "palette","link","unused","mesh","focus","vec4[3]","location 0","fragment","fragment"].entries()) {
            expect(!api.signal_bad(last.id,i,scratch,4096) && error().includes(label),"bad "+label+" "+error())
            same(before,pixels(),"refusal cleared previous frame "+i)
            same(before,frame(),"failed edit "+i)
            expect(record.live.size===count,"shader leak "+i)
        }
        // Fail in the middle of a partially built bank as well as at the
        // first allocation. Texture 0 is the palette, 1 colour and 2 depth.
        for (const [kind,skip] of [["Program",0],["Shader",1],["VertexArray",2],
                                  ["Buffer",4],["Texture",0],["Texture",2],
                                  ["Framebuffer",0],["attachment",0]]) {
            record.refuse = kind
            record.skip = skip
            let caught = false
            try { last.install(true) } catch { caught = true }
            expect(caught && !record.refuse && record.live.size===count,"refusal "+kind)
            same(before,frame(),"allocation refusal "+kind)
        }
        record.refuse = "attachment"
        let reason = ""
        try { last.resize(320,180) } catch (error) { reason = error.message }
        expect(reason.includes("framebuffer") && !record.refuse && record.live.size===count,"resize refusal")
        same(before,frame(),"resize failure")
        last.resize(320,180)
        expect(last.bytes()===160*90*7+32 && record.live.size===count,"half size")
        frame()
        last.resize(640,360)
        same(before,frame(),"resize back")
        last.close()
        expect(!api.signal_seek(last.id,0) && !record.live.size,"disposal")
        for (const width of [160,256]) for (let mode=0;mode<3;mode++) {
            expect(api.signal_chart(game,width,mode,scratch,4096),"chart "+error())
            report.images["chart-"+game+"-"+width+"-"+mode] = pixels(width,256).toBase64()
            expect(!record.live.size,"chart cleanup")
        }
    }
    api.blood_free(scratch,4096)
    desk.close()
    return report
}
window.results = runCheck()
