// Use the original players' integer snapshots as the oracle. Inspect the
// final triangle stream, independently of Lookout's transforms and bounds.
import assert from "node:assert/strict"

const axes = [0,1,2]
const cube = 36
function metres(words,at) {
    return axes.map(i=>words[at+i]/36000)
}
function offset(p,x,y,z) {
    return [p[0]+x,p[1]+y,p[2]+z]
}

export function checkScene(source,words,frame,aspect,parallel,pick) {
    const tick=words[0]
    const freight=source===1
    const eye=frame.subarray(16,19)
    function near(got,want,label) {
        assert(Math.abs(got-want)<.00002,`${label} at ${tick}: ${got} vs ${want}`)
    }
    function box(first,centre,size,label) {
        for (const k of axes) {
            let low=Infinity, high=-Infinity
            for (let i=first;i<first+cube;i++) {
                const x=frame[32+10*i+k]+eye[k]
                low=Math.min(low,x)
                high=Math.max(high,x)
            }
            near((low+high)/2,centre[k],label+" centre")
            near(high-low,size[k],label+" size")
        }
    }
    const feet=offset(metres(words,freight?4:11),.3,0,.3)
    const torso=offset(feet,0,.88,0)
    box(8*cube,torso,[.61,.75,.76],"player")
    for (const k of axes) near(frame[24+k],feet[k],"player shadow")
    const wave=Math.sin(.14*tick)
    const tip=offset(feet,-.85,2+.13*wave,.23*wave)
    for (const i of [2,4]) for (const k of axes)
        near(frame[32+10*(14*cube+i)+k]+eye[k],tip[k],"indexed flag tip")
    let first=14*cube+6
    if (freight) {
        for (let j=64;j<64+207;j+=9) {
            const id=words[j], kind=words[j+1]
            if (kind===2 && (words[1] & (1<<words[j+2]))) continue
            const lo=metres(words,j+3), hi=metres(words,j+6)
            const centre=axes.map(i=>(lo[i]+hi[i])/2)
            const size=kind===2 ? [.66,.83,.66] : axes.map(i=>hi[i]-lo[i])
            box(first,centre,size,"course body "+id)
            first+=cube*(kind<2 ? 6 : kind===2 ? 3 : 1)
        }
    } else {
        first+=4*cube
        assert.equal(frame[31],Number(words[16]>0))
        if (words[16]>0) {
            const drone=metres(words,17)
            box(first,drone,[.78,.76,.94],"drone")
            for (const k of axes) near(frame[28+k],drone[k],"drone shadow")
            first+=8*cube
        }
        first+=10*5*cube
    }
    assert.equal(32+first*10,frame.length,"unexpected active parts at "+tick)

    // Project the original torso using the declared orbit, independently
    // of the submitted matrix. Check its actual clip position and selection.
    const dx=freight ? -2.2 : -5.5, dy=.88-(freight ? .32 : .5)
    const half=(freight ? 8.8 : 10.5)/Math.min(1.4,aspect)
    const distance=2.22*half
    const depth=distance+dx*Math.cos(.96)*Math.cos(.56)-dy*Math.sin(.56)
    const scale=parallel ? 1/half : 2.22/depth
    const x=scale*dx*Math.sin(.96)/aspect
    const y=scale*(dx*Math.cos(.96)*Math.sin(.56)+dy*Math.cos(.56))
    const row = i => frame[i+12]+axes.reduce((n,k)=>n+frame[i+k*4]*(torso[k]-eye[k]),0)
    near(row(0)/row(3),x,"projected x")
    near(row(1)/row(3),y,"projected y")
    assert(Math.abs(row(2)/row(3))<=1,"clipped torso at "+tick)
    const hit=pick(x,y)
    assert(hit>=2 && hit<=16,`expected player for game ${source} at ${tick}, got ${hit}`)
}
