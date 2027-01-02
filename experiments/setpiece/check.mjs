// The pictures of a project on the web, for verify.py. host.c does the same.
const canvas = document.querySelector("canvas"), W = canvas.width, H = canvas.height
const gl = canvas.getContext("webgl2",{alpha:false,antialias:false,preserveDrawingBuffer:true})
const wasm = await load(gl)
window.pictures = (game,text) => {
    const view = wasm.open(game,text,W,H), out = []
    view.install(W,H)
    const shot = () => { view.draw(); const p = new Uint8Array(W*H*4); gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,p); return p }
    for (let k = 0; k < 8; k++) {
        view.stop()
        view.look(8+4*(k%3),1,2*(k%2),.4+.8*k,.25+.1*(k%4),16+3*k)
        view.show(1)
        const edited = shot(), wrong = view.play()
        if (wrong.length) throw Error(wrong[0].text)
        const played = shot()
        if (edited.some((x,i) => x !== played[i])) throw Error("The game shows something else than the studio in view "+k)
        let s = ""
        for (let i = 0; i < played.length; i += 32768) s += String.fromCharCode(...played.subarray(i,i+32768))
        out.push(btoa(s))
    }
    view.close()
    return out
}
