const level=new Int32Array(__LEVEL__)
const canvas=$("canvas")
const pane={canvas,renderer:createRenderer(canvas,vert,frag),lost:false}
let test
function camera(aspect) {
    const row=test.row
    return [Math.PI/2,.58,8,aspect,row[10]/36000+.25,row[11]/36000+.8,row[12]/36000+.25,0]
}
function sync() {
    const [tick,,status,count]=test.row
    $("score").textContent=count+"/2 relays · "+(tick/60).toFixed(1)+" s"
    $("run").disabled=pane.lost||!!status
    $("restart").disabled=pane.lost
    $("run").textContent=running?"Pause":tick?"Resume":"Play"
    const end=["","Lost at sea. Restart to try again.","Signal restored. Both relays are online.","Time limit reached."]
    const goal=["Step on the first gold plate.","Cross the bridge to plate 2.","Jump the gap to the green exit."]
    $("notice").textContent=pane.lost?"Graphics paused. Waiting for recovery.":end[status]||goal[count]
    if(!pane.lost) drawWorld(pane,test)
}
function restart() {
    const next=prepare(level)
    try { pane.renderer.upload(next.texture) } catch(e) { close(next);throw e }
    close(test)
    test=next
    pressed.clear()
    running=false
    sync()
}
function pump(jump=false) { if(running) advance(test,previous,jump) }
function pause() {
    pump()
    pressed.clear()
    running=false
    api.relay_pump(test.id,0n,-1)
}
function toggle() {
    if(running) pause()
    else if(!pane.lost&&!test.row[2]) {
        previous=Math.round(performance.now()*1e6)
        running=true
    }
    sync()
}
$("restart").onclick=safely(restart)
$("run").onclick=safely(toggle)
canvas.addEventListener("webglcontextlost",safely(e=>{
    e.preventDefault()
    pane.lost=true
    pane.renderer.destroy()
    pause()
    sync()
}))
canvas.addEventListener("webglcontextrestored",safely(()=>{
    pane.renderer=createRenderer(canvas,vert,frag)
    pane.renderer.upload(test.texture)
    pane.lost=false
    sync()
}))
restart()
connectInput()
new ResizeObserver(safely(sync)).observe(canvas)
animate()
