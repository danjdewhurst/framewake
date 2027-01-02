// Use the track in Wasm: a cart that drives and a person who falls and gets up. With a
// solver, play it again from many ticks, also while the parts of the person touch
// something, and compare it with what follows from the numbers of the cart. Without
// one, play the saved run and refuse damaged files. Write all numbers for verify.py.
import assert from "node:assert/strict"
import {readFileSync, writeFileSync} from "node:fs"
import {openSolver, work} from "./solver.mjs"
import {body, look, number, pack, same, sealed, sessions} from "./session.mjs"

const [,,game,person,saved,target,library] = process.argv
const open = await sessions(readFileSync(game)), walker = readFileSync(person), file = readFileSync(saved), recorded = JSON.parse(file)
const [LEFT,RIGHT,UP,DOWN,JUMP,,,SHOVE,,,GAS,BACK,BRAKE,STEER_LEFT,STEER_RIGHT,TRIP] = Array.from({length:16},(_,i)=>1<<i)
const M = 36000, END = recorded.keys.length, CART = 5, LIMB = 100, LIMBS = 11, RISING = 54
const [RESTS,,,,,,,,TRIPS,STRUCK,RISES,PASSES,PARKS] = Array.from({length:13},(_,i)=>i)
const run = (y,take,to,from = 0) => Array.from({length:to-from+1},(_,i)=>look(y,take,from+i))
const states = (y,take,to) => Array.from({length:to+1},(_,t)=>{ y.seek(take,t); return y.state().join() })
const end = y => y.row()[2], hypot = Math.hypot, apart = (p,q) => hypot(...[0,1,2].map(i=>p[i]-q[i]))
let seed = 430
const random = n => { seed = (Math.imul(seed,1664525)+1013904223)>>>0; return Math.floor(seed/2**32*n) }
const KINDS = [LEFT,RIGHT,UP,DOWN,JUMP,SHOVE,GAS,GAS,BACK,BRAKE,STEER_LEFT,STEER_RIGHT]
const any = () => KINDS.reduce((m,k)=>m|(random(4) ? 0 : k),0)|(random(7) ? 0 : TRIP)

// --- Without a solver ---------------------------------------------------------------
const alone = await open("",walker)
assert.equal(alone.a.hst_job(alone.id),0)
assert.equal(alone.load(file),"")
const first = run(alone,1,END), takes = [[file.toString(),first]]
assert(recorded.place === 1 && recorded.told.length>8 && recorded.checks.every(Boolean))
alone.seek(1,END)
const notes = alone.log(), when = what => notes.filter(n=>n[1] === what).map(n=>n[0])
const [[trip],[struck],rises,[parks]] = [when(TRIPS),when(STRUCK),when(RISES),when(PARKS)]
assert(when(TRIPS).length === 1 && when(STRUCK).length === 1 && rises.length === 2 && when(PASSES).length === 5 && trip<rises[0] && rises[0]<struck && struck<rises[1] && rises[1]<parks && parks<END)
// The person stands on the cart at the end, and it is a box of the file.
assert(alone.row()[8] === CART && alone.row()[6]>.5*M && alone.row()[31] === 6)
const again = JSON.parse(alone.file())
assert.deepEqual([again.keys,again.boxes,again.told],[recorded.keys,recorded.boxes,recorded.told])
console.log(`The recording of the track: trips at ${trip}, up at ${rises[0]}, hit by the cart at ${struck}, up at ${rises[1]}, parked at ${parks}.`)
// Other keys from some ticks on, also while the person lies there or gets up.
for (const from of [0,trip-1,trip,trip+40,rises[0]+5,struck,struck+10,parks+20]) {
    assert.equal(alone.load(file),"")
    alone.seek(1,from)
    let now = 0
    for (let t=0;t<400;t++) { if (t%19 === 0) now = any(); assert(alone.a.hst_press(alone.id,now)) }
    const rows = run(alone,1,from+400), text = alone.file()
    assert.equal(alone.load(text),"")
    same(run(alone,1,from+400),rows,"other keys")
    takes.push([text,rows])
}
// Nobody knows how long a person lies there without a solver. So it is a fixed time.
assert.equal(alone.load(file),"")
alone.seek(1,20)
for (let t=0;t<200;t++) assert(alone.a.hst_press(alone.id,t ? 0 : TRIP))
assert.deepEqual(alone.log().filter(n=>n[1] === TRIPS || n[1] === RISES).map(n=>n[0]),[21,111])
// A damaged file changes nothing.
const before = alone.file(), change = f => { const b = structuredClone(recorded); f(b); return JSON.stringify(sealed(b)) }
const told = (b,f) => b.told.find(f), big = [-(2**31),2**31-1]
const yard = await open("")
const bad = [change(b=>{ b.place = 2 }),change(b=>{ b.keys[3] = 32 }),change(b=>{ b.keys[3] = 65536 }),change(b=>{ b.told.reverse() }),change(b=>{ b.told[0].tick = 0 }),change(b=>{ b.told.at(-1).tick = END+1 }),
    change(b=>{ b.told.push({tick:END,struck:0,stage:true,rise:[]}) }),change(b=>{ told(b,t=>t.struck).struck = 40 }),change(b=>{ told(b,t=>t.struck).tick = trip+5; b.told.sort((p,q)=>p.tick-q.tick) }),
    change(b=>{ b.told.push({tick:trip,struck:CART,stage:false,rise:[]}); b.told.sort((p,q)=>p.tick-q.tick) }),change(b=>{ b.told.push({tick:rises[0]+5,struck:CART,stage:false,rise:[]}); b.told.sort((p,q)=>p.tick-q.tick) }),
    change(b=>{ told(b,t=>t.rise.length).tick = trip+44 }),change(b=>{ b.told.splice(b.told.findLastIndex(t=>t.rise.length),1) }),
    ...[[17,0],[0,10.5],[17.1,10.5],[17.1,-10.5],[-17.1,10.5],[-17.1,-10.5]].map(([x,z])=>change(b=>{ Object.assign(told(b,t=>t.rise.length),{rise:[Math.round(x*M),0,Math.round(z*M),1,0]}) })),
    ...[-1,-5*M,11*M].map(v=>change(b=>{ told(b,t=>t.rise.length).rise[1] = v })),
    change(b=>{ b.told.push({tick:10,struck:0,stage:false,rise:[0,0,0,1,0]}); b.told.sort((p,q)=>p.tick-q.tick) }),
    ...[0,1,2,3,4].flatMap(i=>big.map(v=>change(b=>{ told(b,t=>t.rise.length).rise[i] = v }))),change(b=>{ told(b,t=>t.rise.length).rise.pop() }),
    change(b=>{ Object.assign(told(b,t=>t.rise.length),{rise:[0,0,-M/2,1,0]}) }),change(b=>{ Object.assign(told(b,t=>t.rise.length),{rise:[0,0,0,0,0]}) }),
    JSON.stringify({...recorded,told:[]}),JSON.stringify({...recorded,place:0}),change(b=>{ b.place = 0 }),yard.file()]
for (const [i,b] of bad.entries()) { assert(alone.load(b),`file ${i} was not refused`); assert(alone.file() === before && end(alone) === 220) }
// The fence is low enough to jump over, but the person stays on the track. So every run
// opens again.
for (const way of [LEFT,RIGHT,UP,DOWN]) {
    assert.equal(alone.load(file),"")
    alone.seek(1,0)
    for (let t=0;t<900;t++) assert(alone.a.hst_press(alone.id,way|JUMP))
    for (let t=0;t<120;t++) assert(alone.a.hst_press(alone.id,t ? 0 : TRIP))
    const [x,height,z] = [5,6,7].map(i=>alone.row()[i]/M), text = alone.file()
    assert(Math.abs(x)<16.3 && Math.abs(z)<9.8 && height>=0 && height<1 && alone.load(text) === "",`${way}: ${x} ${height} ${z}`)
}
assert.equal(alone.load(before),"")
assert.equal(alone.load(yard.file()),"This is a run of the yard.")
assert.equal(yard.load(file),"This is a run of the track.")
assert(!yard.a.hst_press(yard.id,GAS) && !alone.a.hst_press(alone.id,32) && !yard.pose().length)
console.log(`Without a solver the saved run of the track is the same game. ${bad.length} damaged files were refused.`)
if (!library) {
    writeFileSync(target,pack("",takes))
    process.exit()
}

// --- With a solver ---------------------------------------------------------------------
const physics = readFileSync(library)
const fresh = async through => { const own = await openSolver(physics), y = await open(own.name,walker); y.solver = {...own,...through?.(own)}; assert(work(y.a,y.id,y.solver)); return y }
const press = (y,keys) => { assert(y.a.hst_press(y.id,keys)); assert(work(y.a,y.id,y.solver)) }
const y = await fresh()
const rows = run(y,0,END)
y.seek(0,0)
assert.equal(y.file(),file.toString().trim(),"track.json is out of date")
takes[0] = [file.toString(),rows]
takes.length = 1
// Nothing of the picture or the session is in this comparison, and all of the rest.
const keys = recorded.keys
const poses = (y,take,to) => Array.from({length:to+1},(_,t)=>{ y.seek(take,t); return Buffer.from(y.pose().buffer) })
const figures = poses(y,0,END)
const touching = t => { y.seek(0,t); const r = y.result(), from = 4+15*r[0]; return Array.from({length:r[1]},(_,i)=>[r[from+7*i],r[from+7*i+1]]).some(v=>v.some(n=>n>=LIMB && n<LIMB+LIMBS)) }
const contact = [trip+20,trip+60,struck+2,struck+20,struck+60]
assert(contact.every(touching),String(contact.map(touching)))
for (const tick of [-1,0,59,60,...contact,trip-1,trip,trip+1,rises[0]-1,rises[0],rises[0]+1,rises[0]+RISING,struck-1,struck,struck+1,rises[1]-1,rises[1],parks,END]) {
    y.seek(0,Math.max(tick,0))
    assert(y.a.hst_again(y.id,tick<0 ? 1 : 0) && work(y.a,y.id,y.solver))
    const v = y.row()
    assert(v[4] === 1 && v[21] === -1 && v[28] === END && !v[29] && v[19] === END-v[20],`${tick}: ${v.slice(18,30)}`)
}
same(run(y,0,END),rows,"the recording")
// A branch with the same keys is the same run, and one with others is the same again
// in a new world: bodies, parts, touches and the game.
for (const from of [0,...contact,rises[0],rises[1]-1,parks]) {
    y.seek(0,from)
    for (let t=from;t<END;t++) press(y,keys[t])
    same(run(y,1,END),rows,`a branch from ${from}`)
    same(poses(y,1,END),figures,`the figure of a branch from ${from}`)
}
async function afresh(say) {
    const last = end(y), own = run(y,1,last), text = y.file(), z = await fresh()
    assert(z.load(text) === "" && work(z.a,z.id,z.solver))
    assert(z.row()[22] === -1 && z.row()[4] === 1 && z.row()[18] === last)
    same(run(z,1,last),own,say)
    same(poses(z,1,last),poses(y,1,last),say)
    assert.equal(alone.load(text),"")
    assert.deepEqual(states(alone,1,last),states(y,1,last))
    takes.push([text,own])
}
for (const from of [1,trip+30,rises[0]+10,struck+8,struck+40]) {
    y.seek(0,from)
    for (let t=0,now=0;t<500;t++) { if (t%23 === 0) now = any(); press(y,now) }
    await afresh("a branch with other keys")
}
// The solver goes while the person lies there. They get up, and the file says so too.
{
    y.seek(0,struck+20)
    assert(y.a.hst_live(y.id,0))
    for (let t=0;t<200;t++) assert(y.a.hst_press(y.id,GAS) && y.a.hst_job(y.id) === 0)
    assert(y.row()[18] === struck+20 && y.log().filter(n=>n[1] === RISES).at(-1)[0] === struck+90)
    const text = y.file(), own = states(y,1,struck+220)
    assert(y.a.hst_live(y.id,1))
    for (const z of [y,alone]) { assert.equal(z.load(text),""); assert(work(z.a,z.id,y.solver)); assert.deepEqual(states(z,1,struck+220),own) }
}
// They walk away and trip again, still without a solver. Then the figure is where they
// are, and not where the parts of the fall before it were.
{
    y.seek(0,struck+20)
    assert(y.a.hst_live(y.id,0))
    for (let t=0;t<320;t++) assert(y.a.hst_press(y.id,t<150 ? 0 : t<280 ? RIGHT : t === 280 ? TRIP : 0))
    const feet = [5,6,7].map(i=>y.row()[i]/M), v = y.pose()
    assert(y.row()[35] === 1 && feet[0]>0,`${feet}`)
    for (let i=0;i<LIMBS;i++) assert(apart(v.slice(3*i,3*i+3),feet)<1.9,`a joint is ${v.slice(3*i,3*i+3)} and the person ${feet}`)
    assert(y.a.hst_live(y.id,1))
}
// A solver that gives other bits keeps what the file says: who was hit, where they got
// up and how far the cart was.
{
    let n = 0
    const z = await fresh(own=>({tick:(words,build)=>{ const out = own.tick(words,build); if (out && !build && ++n === END+struck+15) out[5] ^= 1; return out }}))
    assert(z.load(file) === "" && work(z.a,z.id,z.solver))
    assert(z.row()[22] === struck+15)
    assert.equal(alone.load(file),"")
    assert.deepEqual(states(z,1,END),states(alone,1,END))
}

// --- The person ------------------------------------------------------------------------
// From the clip to the parts, and back: no joint jumps. A joint that only falls or goes
// with the cart moves as fast as its part does.
const pose = (take,t) => { y.seek(take,t); const v = y.pose(); return Array.from({length:LIMBS},(_,i)=>v.slice(3*i,3*i+3)) }
const steps = Array.from({length:END},(_,t)=>{ const p = pose(0,t), q = pose(0,t+1); return Math.max(...p.map((v,i)=>apart(v,q[i]))) })
const at = (from,to) => Math.max(...steps.slice(from,to))
const jumps = {walk:at(rises[0]+RISING,struck-1),fall:steps[trip],hit:steps[struck],up:at(rises[0],rises[0]+RISING),again:at(rises[1],rises[1]+RISING)}
assert(steps[rises[0]-1]<.01 && steps[rises[1]-1]<.01 && jumps.up<.12 && jumps.again<.12 && jumps.fall<.09 && jumps.hit<.2,JSON.stringify(jumps))
// The parts begin where the clip has them: their joints are where the picture had them.
console.log(`The most that a joint goes in a tick: ${Object.entries(jumps).map(([k,v])=>`${k} ${(100*v).toFixed(1)} cm`).join(", ")}.`)
// Every part hangs on the one before it. A clip moves the shoulders, so each fall has
// its own places for the joints.
const axes = ([x,y,z,w]) => [[1-2*(y*y+z*z),2*(x*y+z*w),2*(x*z-y*w)],[2*(x*y-z*w),1-2*(x*x+z*z),2*(y*z+x*w)],[2*(x*z+y*w),2*(y*z-x*w),1-2*(x*x+y*y)]]
const UP_OF = [0,0,1,1,3,1,5,0,7,0,9]
const LONG = [0,19,2,13,2,9,5,5,11,14,11,4,8,24]
// Where each joint is for both of its parts, as the commands of a fall have it.
function hung(words) {
    const parts = [], points = []
    for (let i=0;i<words.length;i+=LONG[words[i]]) {
        const v = (k,n) => Array.from({length:n},(_,j)=>number(words,i+k+j))
        if (words[i] === 1 && words[i+1]>=LIMB) parts[words[i+1]-LIMB] = {at:v(9,3),turn:v(12,4)}
        if (words[i] === 13) points[words[i+4]-LIMB] = v(5,3)
    }
    return parts.length && parts.map((p,i)=>i && [locally(parts[UP_OF[i]],points[i]),locally(p,points[i])])
}
const locally = (p,at) => axes(p.turn).map(a=>a.reduce((s,v,k)=>s+v*(at[k]-p.at[k]),0))
const outside = (p,v) => { const a = axes(p.turn); return [0,1,2].map(k=>p.at[k]+a[0][k]*v[0]+a[1][k]*v[1]+a[2][k]*v[2]) }
const falls = []
{
    let t = 0
    await fresh(own=>({tick:(words,build)=>{ if (!build) { const h = hung(words); t++; if (h) falls.push([t,h]) } return own.tick(words,build) }}))
}
assert.deepEqual(falls.map(f=>f[0]),[trip+1,struck+1])
let drift = 0, seen = 0, calm = 0
for (let t=trip+1;t<=END;t++) {
    y.seek(0,t)
    const r = y.result(), parts = Array.from({length:LIMBS},(_,i)=>body(r,LIMB+i)), h = falls.findLast(f=>f[0]<=t)[1]
    if (parts.some(p=>!p)) continue
    seen++
    const far = Math.max(...Array.from({length:LIMBS-1},(_,i)=>apart(outside(parts[UP_OF[i+1]],h[i+1][0]),outside(parts[i+1],h[i+1][1]))))
    drift = Math.max(drift,far)
    // Once the parts lie still, the joints are tight.
    if ([rises[0],rises[1]].includes(t+1)) calm = Math.max(calm,far)
}
assert(seen>150 && drift<.06 && calm<.01,`${seen} ${drift} ${calm}`)
console.log(`In ${seen} ticks of a fall the two sides of a joint were at most ${(1000*drift).toFixed(0)} mm apart, and ${(1000*calm).toFixed(1)} mm when the parts lay still.`)
// In the air only gravity moves the middle of all parts, whatever the joints do.
{
    const z = await fresh()
    z.seek(0,0)
    press(z,JUMP)
    for (let t=0;t<9;t++) press(z,0)
    press(z,TRIP)
    press(z,0)
    press(z,0)
    const pill = (half,r) => Math.PI*r*r*(2*half+4/3*r)*1000
    const game = y => y.state().slice(-10*LIMBS)
    const mass = [.15*.11*.1*8000,.18*.17*.11*8000,4/3*Math.PI*.15**3*500,...[0,1].flatMap(()=>[pill(.075,.05),pill(.1,.045)]),...[0,1].flatMap(()=>[pill(.11,.075),pill(.13,.06)])], all = mass.reduce((a,b)=>a+b)
    const middle = () => { const r = z.result(); return [0,1,2].map(k=>mass.reduce((s,m,i)=>s+m*body(r,LIMB+i).at[k],0)/all) }
    const track = [middle()]
    // The parts go on as fast as the person was, and only gravity changes that. Joints
    // and muscles push two parts the opposite ways.
    z.seek(1,11)
    const given = [0,1,2].map(k=>mass.reduce((s,m,i)=>s+m*game(z)[10*i+7+k]/M,0)/all)
    z.seek(1,12)
    const gone = [0,1,2].map(k=>mass.reduce((s,m,i)=>s+m*body(z.result(),LIMB+i).speed[k],0)/all)
    assert(given[1]>1 && given[0]>.5 && apart(gone,[given[0],given[1]-9.81/60,given[2]])<.02,`${given} ${gone}`)
    z.seek(1,13)
    for (let t=0;t<12;t++) { press(z,0); track.push(middle()) }
    const r = z.result()
    assert(r[1] === 0 || !touchesOf(r).some(v=>v.some(n=>n>=LIMB)),"the parts met something in the air")
    const fast = k => (track[1][k]-track[0][k])*60
    let off = 0
    // Each tick adds g/60 to the speed first, and then goes that way.
    for (let n=2;n<track.length;n++) for (const k of [0,1,2]) off = Math.max(off,Math.abs(track[n][k]-track[0][k]-fast(k)*n/60+(k === 1 ? 9.81/3600*n*(n-1)/2 : 0)))
    assert(off<.002,`${off}`)
    console.log(`In the air the middle of the person is at most ${(1000*off).toFixed(2)} mm from a parabola.`)
}
function touchesOf(r) { const from = 4+15*r[0]; return Array.from({length:r[1]},(_,i)=>[r[from+7*i],r[from+7*i+1]]) }

// --- The cart ----------------------------------------------------------------------------
const cart = z => body(z.result(),CART), pace = c => hypot(...c.speed)
// It stands as high as its springs say: 0.04+0.22-0.08+0.28 m.
{
    const z = await fresh()
    z.seek(0,0)
    for (let t=0;t<120;t++) press(z,0)
    const c = cart(z)
    assert(c.asleep && Math.abs(c.at[1]-.46)<.002 && pace(c) === 0,`${c.at}`)
    // Each axle brakes with 4 m/s². But the weight goes to the front, and the hind
    // wheels slide at 0.95 of what is left on them: a = 4+0.95(g/2-a·0.46/1.4).
    const brake = (4+.95*9.81/2)/(1+.95*.46/1.4)
    z.seek(1,0)
    for (let t=0;t<110;t++) press(z,GAS)
    const from = cart(z), speed = pace(from)
    let to = from, ticks = 0
    while (pace(to)>.02 && ticks<200) { press(z,BRAKE); to = cart(z); ticks++ }
    const went = apart(from.at,to.at), should = speed*speed/2/brake
    assert(speed>4.5 && Math.abs(went/should-1)<.03 && Math.abs(to.at[2]-from.at[2])<.02,`${speed} ${went} ${should}`)
    console.log(`The cart stands ${c.at[1].toFixed(3)} m high, where its springs should have it at 0.460. From ${speed.toFixed(2)} m/s it stops in ${went.toFixed(2)} m, and with the weight on its front wheels that should be ${should.toFixed(2)} m.`)
}
// Slow and at full lock, its middle goes around a circle that its wheels give. There is
// room for that only to the left. Tyres slip, so the circle is a little wider.
{
    const z = await fresh()
    z.seek(0,0)
    for (let t=0;t<60;t++) press(z,(t ? pace(cart(z)) : 0)<1.2 ? GAS|STEER_LEFT : STEER_LEFT)
    let way = 0, turned = 0, was = cart(z)
    for (let t=0;t<300;t++) {
        press(z,pace(cart(z))<1.2 ? GAS|STEER_LEFT : STEER_LEFT)
        const c = cart(z), a = axes(was.turn)[0], b = axes(c.turn)[0]
        way += apart(c.at,was.at)
        turned += Math.atan2(a[0]*b[2]-a[2]*b[0],a[0]*b[0]+a[2]*b[2])
        was = c
    }
    const radius = way/Math.abs(turned), angle = 2*Math.atan(.28), should = hypot(1.4/Math.tan(angle),.7)
    assert(turned<-2 && radius/should>1 && radius/should<1.15,`${radius} ${should}`)
    console.log(`At full lock the cart goes around a circle of ${radius.toFixed(2)} m, and wheels that never slip would give ${should.toFixed(2)} m.`)
}
// On the boards a wheel goes up and the cart does not fall over or through the ground.
let low = 9, lean = 1, high = 0
for (let t=1;t<=END;t++) { y.seek(0,t); const c = cart(y); low = Math.min(low,c.at[1]); high = Math.max(high,c.at[1]); lean = Math.min(lean,axes(c.turn)[1][1]) }
assert(low>.33 && high>.47 && high<.7 && lean>.95,`${low} ${high} ${lean}`)
// It pushes what it meets, and the fence stops it. Who stood on it falls.
{
    const z = await fresh()
    z.seek(0,END)
    for (let t=0;t<200;t++) press(z,GAS)
    const after = z.log().filter(n=>n[0]>END).map(n=>[n[1],n[2]].join())
    assert(after.includes("1,5") && after.includes(`${STRUCK},5`) && cart(z).at[0]>-15.4 && cart(z).at[0]<-15.1,`${after} ${cart(z).at}`)
    z.seek(0,0)
    for (let t=0;t<300;t++) press(z,GAS)
    assert(z.log().some(n=>n[1] === 1 && n[2] === 63))
}

// One shove is one push. It does not go on when the key is up.
{
    let pushes = 0
    const z = await fresh(own=>({tick:(words,build)=>{ if (!build) for (let i=0;i<words.length;i+=LONG[words[i]]) pushes += words[i] === 6; return own.tick(words,build) }}))
    z.seek(0,0)
    for (let t=0;t<200 && z.row()[5]>-11.1*M;t++) press(z,LEFT)
    pushes = 0
    press(z,SHOVE)
    for (let t=0;t<60;t++) press(z,0)
    assert(pushes === 1 && z.log().some(n=>n[1] === 2 && n[2]),`${pushes} ${z.log().slice(-3)}`)
}

// --- For the other host --------------------------------------------------------------------
// A session keeps a state at each 60th tick. These are in the middle of both falls.
const kept = []
for (const from of [180,720,780]) {
    assert((from>trip && from<rises[0]) || (from>struck && from<rises[1]),`${from} is not in a fall`)
    const jobs = []
    let bytes, parts
    const z = await fresh(own=>({tick:(words,build)=>{ const out = own.tick(words,build); if (!build && jobs.push(words) === from) bytes = own.save(); return out }}))
    z.seek(0,from)
    const tick = z.solver.tick
    z.solver.tick = (words,build) => { if (build) parts = words; return tick(words,build) }
    const all = jobs.slice(from)
    assert(z.a.hst_again(z.id,0) && work(z.a,z.id,z.solver) && parts.length)
    kept.push([0,from,parts,bytes,all])
}
writeFileSync(target,pack(y.solver.name,takes,kept))
console.log(`The track plays again from ${contact.length} ticks in contact and ${takes.length-1} other runs are the same in a new world.`)
