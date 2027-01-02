// The same steps as the check in host.c, in the browser. verify.py compares them.
window.check = async () => {
    const canvas = document.querySelector("canvas"), W = 640, H = 360
    const gl = canvas.getContext("webgl2",{alpha:false,antialias:false,preserveDrawingBuffer:true})
    const wasm = await player(gl,encoded), pixels = new Uint8Array(W*H*4)
    const need = (ok,what) => { if (!ok) throw Error(what+" failed") }
    const read = () => { gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,pixels); need(!gl.getError(),"Readback") }
    const text = () => { let s = ""; for (let i=0;i<pixels.length;i+=16384) s += String.fromCharCode(...pixels.subarray(i,i+16384)); return btoa(s) }
    const walls = [], sums = [], rows = [], layers = [], pictures = {}
    let view
    for (let game=0;game<2;game++) {
        view?.close()
        view = wasm.open(game,W,H)
        view.install(true)
        for (let limit=0;limit<2;limit++) {
            view.tune(view.values(limit+1))
            let full = -1
            for (let take=0;take<2;take++) {
                view.seek(take,0)
                const end = view.read()[2]
                for (let t=0;t<=end;t+=limit?7:1) {
                    view.seek(take,t)
                    if (full<0 && view.read()[4] === 16384) full = t
                    view.draw(.2,0)
                    const sum = wasm.api.cinders_sum(view.id)
                    need(sum,"Checksum")
                    sums.push(BigInt.asUintN(64,sum).toString(16).padStart(16,"0"))
                }
            }
            const at = limit && full>=0 ? full : view.first
            view.seek(0,at)
            const live = view.read()[4]
            for (let kind=0;kind<3;kind++) { view.draw(0,kind); read(); pictures[`picture-${game}-${limit}-${kind}`] = text() }
            const count = new Uint32Array(W*H)
            for (let k=0;k*128<live;k++) { view.draw(0,3+k); read(); for (let i=0;i<count.length;i++) count[i] += pixels[4*i] }
            layers.push({game,limit,layers:count.reduce((a,b) => a+b,0),most:count.reduce((a,b) => Math.max(a,b),0),pixels:count.filter(n => n).length})
            for (let pair=-6;pair<24;pair++) for (let half=0;half<2;half++) {
                const kind = (pair+half)&1, a = view.counters(), memory = wasm.api.memory.buffer.byteLength, t0 = performance.now()
                if (!kind) view.fill()
                const t1 = performance.now(), sent = view.draw(0,kind), t2 = performance.now(), b = view.counters()
                read()
                const t3 = performance.now()
                need(memory === wasm.api.memory.buffer.byteLength,"Steady memory")
                if (pair>=0) rows.push([game,limit,kind,at,live,sent,(t1-t0)*1e6,(t2-t1)*1e6,(t3-t0)*1e6,b[0]-a[0],b[1]-a[1],b[2]-a[2]])
            }
        }
        view.tune(view.values(1))
    }
    for (const parallel of [0,1]) for (const ahead of [1000,-1000,90,60,30]) {
        wasm.probe(parallel,ahead); read()
        const at = 4*(32*W+32)
        walls.push({parallel,ahead,red:pixels[at],blue:pixels[at+2]})
    }
    view.seek(0,view.first)
    view.draw(0,0); read()
    const before = text()
    view.install(false)
    need(view.read()[7] === 2,"Soft discs")
    view.draw(0,0); read()
    pictures["picture-missing"] = text()
    need(pictures["picture-missing"] !== before,"Soft discs look different")
    view.install(true)
    const end = {device:view.bytes(false),own:view.bytes(true),wasm:wasm.api.memory.buffer.byteLength}
    // The device goes and comes back with the same picture.
    const loss = gl.getExtension("WEBGL_lose_context"), event = name => new Promise(done => canvas.addEventListener(name,e => { e.preventDefault(); done() },{once:true}))
    const gone = event("webglcontextlost"), back = event("webglcontextrestored")
    loss.loseContext(); await gone
    view.lost()
    need(view.bytes(false) === 0,"Lost device")
    await new Promise(done => setTimeout(done,50))
    loss.restoreContext(); await back
    view.resize(W,H,true)
    view.draw(0,0); read()
    need(text() === before,"The same picture again")
    // A viewer that opens, draws and closes leaves the memory as it was.
    const turn = game => { const v = wasm.open(game,W,H); v.install(true); v.draw(0,0); need(v.close() && !v.close(),"Close"); return wasm.api.memory.buffer.byteLength }
    for (let i=0;i<6;i++) turn(i&1)
    const settled = turn(0)
    for (let i=0;i<20;i++) { const now = turn(i&1); need(now === settled,`Closed viewer ${i} gives ${settled} bytes back, but memory is ${now}. That`) }
    const wrong = gl.getError()
    need(!wrong,"Device error "+wrong+" after disposal. That")
    need(view.close(),"Close")
    const info = gl.getExtension("WEBGL_debug_renderer_info")
    return {walls,sums,rows,layers,pictures,end,renderer:String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER))}
}
