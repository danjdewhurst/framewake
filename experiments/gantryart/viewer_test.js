// Run against the shared renderer with a real WebGL2 context in Studio's offline test.
async source => {
    const url = URL.createObjectURL(new Blob([source], {type:"text/javascript"}))
    const {createRenderer} = await import(url)
    URL.revokeObjectURL(url)
    const canvas = document.createElement("canvas")
    const gl = canvas.getContext("webgl2")
    const vertex = "uniform mat4 uVP; uniform vec4 uData[4]; void main(){gl_Position=uVP*uData[0];}"
    const fragment = `uniform sampler2D uDeck, a, b, c; out vec4 colour;
        void main() {vec2 p=vec2(.5); colour=texture(uDeck,p)+texture(a,p)+texture(b,p)+texture(c,p);}`
    const make = maps => createRenderer(canvas,vertex,fragment,maps)
    const check = (ok,why) => { if (!ok) throw Error(why) }
    function reject(fn, reason) {
        try { fn() }
        catch (error) { if (error.message.includes(reason)) return; throw error }
        throw Error("Expected rejection: "+reason)
    }
    const live = new Set()
    const allocate = gl.createTexture.bind(gl), release = gl.deleteTexture.bind(gl)
    let created = 0
    gl.createTexture = () => {
        const texture = allocate()
        live.add(texture)
        created++
        return texture
    }
    gl.deleteTexture = texture => { check(live.delete(texture),"Double deletion"); release(texture) }
    const steel = ["a","b","c"].map(name=>({name,rgba:new Uint8Array(256*256*4)}))
    const odd = {name:"c",rgba:new Uint8Array(3*3*4)}
    reject(()=>make([...steel,odd]),"limit")
    check(!created,"Rejected mip chain allocated textures")
    const deck = new Uint8Array(4096)
    const full = make(steel)
    check(full.memory().materialBytes===1048572,"Mip count")
    reject(()=>full.upload(deck),"budget")
    full.destroy()
    const view = make([...steel.slice(0,2),odd])
    check(view.memory().textureBytes===699048+40,"Odd mip dimensions")
    view.upload(deck)
    const original = gl.getParameter(gl.TEXTURE_BINDING_2D)
    const cancel = view.stageTexture(deck)
    check(view.memory().stagedBytes===4096 && view.memory().textureBytes===707280,"Staged bytes")
    reject(()=>view.stageTexture(deck),"already staged")
    cancel(false)
    cancel(true)
    check(view.memory().peakTextureBytes===707280 && !view.memory().stagedBytes,"Rollback accounting")
    check(live.size===4 && gl.getParameter(gl.TEXTURE_BINDING_2D)===original,"Stale callback")
    const upload = gl.texImage2D
    gl.texImage2D = () => { throw Error("Injected failure") }
    reject(()=>view.upload(deck),"Injected failure")
    gl.texImage2D = upload
    check(live.size===4 && gl.getParameter(gl.TEXTURE_BINDING_2D)===original,"Failed upload")
    view.upload(deck)
    check(!live.has(original) && live.size===4,"Deck replacement")

    Object.defineProperties(canvas,{clientWidth:{value:301,configurable:true},clientHeight:{value:203,configurable:true}})
    view.resize(1.5,8192,8192,1024)
    check(view.memory().drawingPixels<=1024 && view.memory().deckBytes===4096,"Pixel limit")
    Object.defineProperties(canvas,{clientWidth:{value:4096},clientHeight:{value:1}})
    const aspect = view.resize(1,8192,8192,1024)
    check(Number.isFinite(aspect) && canvas.width===1024 && canvas.height===1,"Narrow canvas")
    const abandoned = view.stageTexture(deck)
    view.destroy()
    abandoned(true)
    check(!live.size && !view.memory().textureBytes && gl.getError()===gl.NO_ERROR,"Teardown")

    const prior = make(steel.slice(0,2))
    const saved = canvas.framewakeMemory
    const loss = gl.getExtension("WEBGL_lose_context")
    const restored = new Promise(resolve=>canvas.addEventListener("webglcontextrestored",resolve,{once:true}))
    canvas.addEventListener("webglcontextlost",event=>{
        event.preventDefault()
        setTimeout(()=>loss.restoreContext(),0)
    },{once:true})
    loss.loseContext()
    await restored
    reject(()=>make([...steel,odd]),"limit")
    check(!canvas.framewakeMemory && !saved().textureBytes && saved().disposed,"Failed recovery")
    const replacement = make([odd])
    prior.destroy()
    check(canvas.framewakeMemory().textureBytes===40 && !saved().textureBytes,"Stale memory hook")
    replacement.destroy()
}
