// The same steps as the check in host.c, in the browser. verify.py compares them.
window.check = async () => {
    const canvas = document.querySelector("canvas"), W = 640, H = 360
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:false,preserveDrawingBuffer:true})
    const wasm = await player(gl), pixels = new Uint8Array(W*H*4)
    const need = (ok,what) => { if (!ok) throw Error(what+" failed") }
    const read = () => { gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,pixels); need(!gl.getError(),"Readback") }
    const text = () => { let s = ""; for (let i=0;i<pixels.length;i+=16384) s += String.fromCharCode(...pixels.subarray(i,i+16384)); return btoa(s) }
    const map = await unpack(FILES.map), take = await unpack(FILES.take), packs = await Promise.all(FILES.packs.map(unpack))
    const settle = v => { v.plan(); for (let i;(i=v.ask())>=0;v.plan()) need(v.give(i,packs[i]) === 1,"Region") }
    const go = (v,tick) => { v.seek(tick); v.run(400); settle(v); v.run(400); settle(v); need(v.read()[0] === tick,"Tick "+tick) }
    const pictures = {}, views = [], cold = [], frames = [], loads = []
    let view = wasm.open(map,take,W,H)
    view.install(W,H)
    const end = view.read()[2]
    for (let route=0;route<4;route++) for (let k=0;k<16;k++) {
        const tick = Math.trunc(end*(2*k+1)/32)
        view.look(route,0,0,7,1000)
        go(view,tick)
        view.draw(); read()
        const first = pixels.slice(), now = view.read(), row = {route,tick,draws:now[11],triangles:now[12]}
        need(now[15] === 0,"No holes")
        if (k%4 === 1) pictures[`view-${route}-${k}`] = text()
        for (const [name,options] of [["batch",6],["cull",5],["levels",3],["none",0]]) {
            view.look(route,0,0,options,1000)
            view.draw(); read()
            let sum = 0, far = 0, differ = 0
            for (let i=0;i<pixels.length;i+=4) {
                let most = 0
                for (let c=0;c<3;c++) { const d = Math.abs(pixels[i+c]-first[i+c]); sum += d; most = Math.max(most,d) }
                differ += most > 0
                far += most > 24
            }
            row[name] = [...view.read().slice(11,13),differ,far,sum]
        }
        views.push(row)
    }
    need(view.close(),"Close")
    for (let i=0;i<12;i++) {
        const t0 = performance.now()
        const again = await Promise.all([unpack(FILES.map),unpack(FILES.take)])
        view = wasm.open(...again,W,H)
        view.install(W,H)
        view.look(0,0,0,7,1000)
        const t1 = performance.now()
        view.plan()
        for (let i;(i=view.ask())>=0;view.plan()) view.give(i,await unpack(FILES.packs[i]))
        const t2 = performance.now()
        view.draw(); read()
        cold.push({cold:[t1-t0,t2-t1,performance.now()-t2],regions:view.read()[6]})
        if (i<11) need(view.close(),"Close")
    }
    for (let route=0;route<2;route++) for (let i=-4;i<60;i++) {
        view.look(route,0,0,7,1000)
        go(view,3000+30*Math.max(0,i))
        const memory = wasm.api.memory.buffer.byteLength
        for (let o=0;o<5;o++) {
            const options = [7,6,5,3,0][(o+i+60)%5]
            view.look(route,0,0,options,1000)
            const a = view.counters(), t = performance.now()
            view.write()
            const t0 = performance.now()
            view.draw()
            const t1 = performance.now(), b = view.counters()
            read()
            const t2 = performance.now(), now = view.read()
            if (i>=0) frames.push([route,options,t1-t0,t2-t0,now[11],now[12],now[17],b[0]-a[0],b[2]-a[2],t0-t])
        }
        need(memory === wasm.api.memory.buffer.byteLength,"Steady memory")
    }
    for (let i=0;i<40;i++) {
        go(view,600+i*400)
        view.seek(600+i*400+400); view.run(400); view.plan()
        let n = 0, time = 0
        for (let k;(k=view.ask())>=0;n++) { const t = performance.now(); view.give(k,packs[k]); time += performance.now()-t }
        if (n) loads.push({load:time/n,count:n})
    }
    view.look(0,0,0,7,1000)
    go(view,3000)
    const memory = {device:view.bytes(),packs:view.read()[7],wasm:wasm.api.memory.buffer.byteLength}
    // The device goes, and comes back with the same picture.
    view.draw(); read()
    const before = text(), loss = gl.getExtension("WEBGL_lose_context")
    const event = name => new Promise(done => canvas.addEventListener(name,e => { e.preventDefault(); done() },{once:true}))
    const gone = event("webglcontextlost"), back = event("webglcontextrestored")
    loss.loseContext(); await gone
    view.lost()
    need(view.bytes() === 0,"Lost device")
    await new Promise(done => setTimeout(done,50))
    loss.restoreContext(); await back
    view.install(W,H)
    view.draw(); read()
    need(text() === before,"The same picture again")
    need(view.close() && !view.close(),"Close")
    // A level that opens, loads and closes leaves the memory as it was.
    const turn = () => { const v = wasm.open(map,take,W,H); v.install(W,H); settle(v); v.draw(); v.close(); return wasm.api.memory.buffer.byteLength }
    for (let i=0;i<4;i++) turn()
    const settled = turn()
    for (let i=0;i<12;i++) need(turn() === settled,"Memory after level "+i)
    need(!gl.getError(),"Device after disposal")
    const info = gl.getExtension("WEBGL_debug_renderer_info")
    return {views,pictures,cold,frames,loads,memory,renderer:String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER))}
}
