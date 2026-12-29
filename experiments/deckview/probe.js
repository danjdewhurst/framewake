// Installed by the offline test before opening the unmodified HTML.
// Take the readback inside the draw, before the browser swaps buffers.
(() => {
    const api = WebGL2RenderingContext.prototype
    const draw = api.drawArrays
    const viewport = api.viewport
    const image = api.texImage2D
    const instantiate = WebAssembly.instantiate.bind(WebAssembly)
    let pixels, frame, notify, times, start, draws, vertices
    const sample = new Uint8Array(4)
    const encode = bytes => {
        let s = ""
        for (let i=0; i<bytes.length; i+=16384) s += String.fromCharCode(...bytes.subarray(i,i+16384))
        return btoa(s)
    }
    window.probe = {
        frames:0, uploads:0, reject:false,
        rgb:() => encode(pixels),
        stream:() => encode(frame),
        after: n => new Promise((resolve,reject) => {
            if (probe.frames > n) return resolve()
            const timeout = setTimeout(() => reject(Error("No new frame")),7000)
            notify = () => { clearTimeout(timeout); resolve() }
        }),
        start: last => {
            pixels = frame = null
            times = {prepare:0,submit:0,read:0,frames:0,vertices,last}
        },
        stop: () => { const result = times; times = null; return result }
    }
    WebAssembly.instantiate = async (...args) => {
        const result = await instantiate(...args)
        const exports = {...result.instance.exports}
        const prepare = exports.deck_frame
        exports.deck_frame = (...args) => {
            draws = 0
            const before = times && performance.now()
            const n = prepare(...args)
            if (times) {
                times.prepare += performance.now()-before
                if (n !== times.vertices) throw Error("Changed submission size")
            }
            if (n > 0 && (!times || times.frames+1 === times.last)) {
                vertices = n
                frame = new Uint8Array(exports.memory.buffer,args[4],(32+10*n)*4).slice()
            }
            return n
        }
        return {instance:{exports}}
    }
    api.texImage2D = function(...args) {
        if (probe.reject) {
            probe.reject = false
            // INVALID_ENUM on a fresh staged texture.
            args[0] = 0
        }
        probe.uploads++
        return image.apply(this,args)
    }
    api.viewport = function(...args) {
        if (times) start = performance.now()
        return viewport.apply(this,args)
    }
    api.drawArrays = function(...args) {
        draw.apply(this,args)
        if (++draws !== 2) return
        if (args[2] !== 3) throw Error("Missing grid")
        if (times) {
            const submitted = performance.now()
            this.readPixels(0,0,1,1,this.RGBA,this.UNSIGNED_BYTE,sample)
            times.read += performance.now()-submitted
            times.submit += submitted-start
            times.frames++
            if (times.frames === times.last) readback(this)
        } else {
            readback(this)
        }
        probe.frames++
        notify?.()
        notify = null
    }
    function readback(gl) {
        const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight
        const data = new Uint8Array(w*h*4)
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,data)
        pixels = new Uint8Array(w*h*3)
        let i=0
        for (let y=h-1; y>=0; --y) {
            for (let x=4*y*w; x<4*(y+1)*w; x+=4) {
                pixels[i++] = data[x]
                pixels[i++] = data[x+1]
                pixels[i++] = data[x+2]
            }
        }
    }
})()
