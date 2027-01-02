// The calls of the Wasm module, for the studio, the player and the check.
async function unpack(encoded) {
    const bytes = Uint8Array.from(atob(encoded),c => c.charCodeAt(0))
    return new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer())
}
async function load(gl) {
    let a
    const device = webGL(gl,() => a.memory)
    a = (await WebAssembly.instantiate(await unpack(MODULE),{env:device.env})).instance.exports
    a.__wasm_call_ctors()
    const LOG = 1024, log = a.blood_alloc(LOG,16)>>>0
    let room = 1<<16, data = a.blood_alloc(room,16)>>>0
    if (!log || !data) throw Error("There is no memory for this page.")
    const reason = () => {
        const all = new Uint8Array(a.memory.buffer,log,LOG), why = new TextDecoder().decode(all.subarray(0,all.indexOf(0)))
        all[0] = 0
        return why
    }
    const check = ok => { if (!ok) throw Error(reason() || "That did not work."); return ok }
    // Read a text from a call that says how long it is.
    function read(call) {
        let n = call(data,room)
        if (n > room) {
            a.blood_free(data,room)
            room = 2*n
            data = a.blood_alloc(room,16)>>>0
            if (!data) throw Error("There is no memory for this page.")
            n = call(data,room)
        }
        return new TextDecoder().decode(new Uint8Array(a.memory.buffer,data,n))
    }
    function lend(text,call) {
        const bytes = new TextEncoder().encode(text), size = Math.max(1,bytes.length), at = a.blood_alloc(size,16)>>>0
        if (!at) throw Error("There is no memory for this file.")
        new Uint8Array(a.memory.buffer,at,bytes.length).set(bytes)
        try { return call(at,bytes.length) } finally { a.blood_free(at,size) }
    }
    return {
        device, memory: () => a.memory.buffer.byteLength,
        /// No text opens the example of the game.
        open(game,text,w,h) {
            const id = check(lend(text,(p,n) => a.piece_open(game,p,n,w,h,log,LOG)))
            return {
                install: (w,h) => check(a.piece_install(id,w,h,log,LOG)),
                resize: (w,h) => check(a.piece_resize(id,w,h,log,LOG)),
                draw: () => check(a.piece_draw(id,log,LOG)),
                /// An action on the revision that the page shows.
                act: (at,action) => check(lend(JSON.stringify({at,action}),(p,n) => a.piece_act(id,p,n,log,LOG))),
                panel: () => JSON.parse(read((p,n) => a.piece_panel(id,p,n))),
                /// All that the game has, as numbers.
                state: () => read((p,n) => a.piece_state(id,p,n)),
                text: () => read((p,n) => a.piece_text(id,p,n)),
                saved: text => Boolean(lend(text,(p,n) => a.piece_saved(id,p,n))),
                tool: (which,world,steps) => check(a.piece_tool(id,which,world,...steps)),
                camera: (yaw,pitch,x=0,y=0,zoom=1) => check(a.piece_camera(id,yaw,pitch,x,y,zoom)),
                look: (x,y,z,yaw,pitch,far) => check(a.piece_look(id,x,y,z,yaw,pitch,far)),
                frame: all => Boolean(a.piece_frame(id,all)),
                /// 0 for the studio, 1 for just the scene, 2 for the camera of the player.
                show: what => check(a.piece_show(id,what)),
                hover: (x,y,radius) => a.piece_hover(id,x,y,radius),
                press: (x,y,radius) => Boolean(a.piece_press(id,x,y,radius)),
                pull: (x,y,free) => a.piece_pull(id,x,y,free,log,LOG) ? "" : reason(),
                release: keep => check(a.piece_release(id,keep,log,LOG)),
                choose: (x,y) => Boolean(a.piece_choose(id,x,y)),
                nudge: (right,ahead,up) => check(a.piece_nudge(id,right,ahead,up,log,LOG)),
                play: () => JSON.parse(read((p,n) => a.piece_play(id,p,n))),
                stop: () => check(a.piece_stop(id)),
                tick: (right,ahead,jump) => Boolean(a.piece_tick(id,right,ahead,jump)),
                score: () => JSON.parse(read((p,n) => a.piece_score(id,p,n))),
                lost() { device.lost(); a.piece_lost(id) },
                close: () => Boolean(a.piece_close(id))
            }
        }
    }
}
