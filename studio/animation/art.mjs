// Original art for Signal pier. All motion, including the positions of
// the scarf vertices, comes from the selected Blood observation.
function surface(w,h,scale = 2) {
    const canvas = document.createElement("canvas")
    canvas.width = w*scale
    canvas.height = h*scale
    const g = canvas.getContext("2d")
    g.scale(scale, scale)
    g.lineCap = "round"
    g.lineJoin = "round"
    return g
}

function tools(g) {
    const ink = "#15243b"
    function path(points) {
        g.beginPath()
        for (let i=0; i<points.length; i+=2) g.lineTo(points[i], points[i+1])
    }
    function fill(color, border) {
        g.fillStyle = color
        g.fill()
        if (border) {
            g.strokeStyle = ink
            g.lineWidth = border
            g.stroke()
        }
    }
    return {
        box(x,y,w,h,color,r=0,border=0) {
            g.beginPath()
            g.roundRect(x,y,w,h,r)
            fill(color,border)
        },
        oval(x,y,w,h,color,border=0) {
            g.beginPath()
            g.ellipse(x,y,w,h,0,0,Math.PI*2)
            fill(color,border)
        },
        poly(color,points,border=0) {
            path(points)
            g.closePath()
            fill(color,border)
        },
        line(color,width,...points) {
            path(points)
            g.lineWidth = width
            g.strokeStyle = color
            g.stroke()
        },
        gradient(y,h,...colors) {
            const paint=g.createLinearGradient(0,y,0,y+h)
            colors.forEach((color,i)=>paint.addColorStop(i/(colors.length-1),color))
            return paint
        }
    }
}

function pier() {
    const g=surface(640,330)
    const {box,oval,poly,line,gradient}=tools(g)
    let seed=613
    const rand = () => ((seed = (Math.imul(1664525,seed)+1013904223)>>>0) / 4294967296)
    box(0,0,640,178,gradient(0,178,"#344383","#9c74ad","#ff957e","#ffd595"))
    const halo=g.createRadialGradient(460,130,23,460,130,143)
    halo.addColorStop(0,"#ffb978c9")
    halo.addColorStop(1,"#ffaf7000")
    box(290,0,350,180,halo)
    for (let i=0;i<60;i++) oval(640*rand(),85*rand(),.7,.7,"#ffead2a0")
    for (const [x,y,w,h] of [[35,61,134,23],[578,76,110,20],[166,105,104,17],[405,57,58,9]]) {
        for (let i=0;i<7;i++) {
            const offset=(rand()-.5)*w, r=rand()*h
            box(x+offset-w*.26,y-r,w*.62,r+2,"#fda49b64",r/2)
        }
        line("#ffcc9c97",2,x-w*.6,y+3,x+w*.8,y+3)
    }
    oval(460,130,36,36,"#fff4be")
    for (const [x,y,w] of [[406,144,45],[479,122,54],[440,153,101],[417,149,37],[85,121,200]]) box(x,y,w,2,"#ffc18b")
    for (const [x,y,s] of [[368,82,1],[382,73,.68],[357,94,.63],[502,92,.8],[531,99,.56]]) {
        line("#582f60",1.5,x-6*s,y-3*s,x,y,x+5*s,y-4*s)
    }
    for (let i=0;i<2;i++) {
        const coast=[0,181]
        for (let x=0;x<=652;x+=12)
            coast.push(x,134+i*18+Math.sin(x*.018+i)*6+(rand()-.5)*14+21*Math.exp(-(((x-429)/83)**2)))
        poly(i?"#88577f":"#c77889",coast.concat(660,181))
    }
    for (let x=0;x<640;x+=14+rand()*7) {
        const y=150+rand()*22
        const dark=rand()<.5?"#534772":"#69507a"
        if(x>340 && x<488)continue
        box(x,y,21,180-y,dark)
        poly(dark,[x-2,y,x+10,y-8,x+22,y])
        box(x+3,y+4,3,4,"#ffbb82")
        if(rand()<.4) box(x+6,y-17,3,12,dark)
    }
    function crane(x,y,s) {
        g.save()
        g.translate(x,y);g.scale(s,s)
        const iron="#46436d"
        line(iron,5,0,0,-13,74,15,74,0,0)
        line(iron,2,-11,59,10,47,-9,34,6,25,-5,16,0,0)
        line(iron,2,-29,6,0,-17,63,2,0,6)
        line(iron,5,-30,5,63,4)
        line(iron,1,48,5,48,39,52,39,52,6)
        box(45,39,10,5,iron)
        box(-28,6,17,12,iron)
        g.restore()
    }
    crane(211,111,.76);crane(535,107,.94)
    const slate="#373962"
    poly(slate,[0,170,80,162,96,144,119,150,140,169,196,175,210,180,0,180])
    poly(slate,[91,155,107,79,121,79,132,162])
    poly("#f09183",[116,81,120,81,132,158,125,156])
    box(97,83,31,6,slate);box(103,67,20,16,slate)
    box(107,69,13,11,"#ffdd96")
    line(slate,1.5,114,71,114,80)
    poly(slate,[99,67,114,55,127,67]);line(slate,1.5,114,55,114,48)
    box(114,48,7,3,"#fba37f")
    for (let i=0;i<3;i++) box(109,97+i*17,4,7,"#fec881")
    box(0,176,640,82,gradient(176,82,"#b87694","#695b8b","#304977"))
    for (let i=0;i<280;i++) {
        const y=177+rand()*78
        box(640*rand(),y,4+rand()*30,rand()*1.8,rand()<.4?"#dec1de53":"#292e6146")
        if (i<80) box(451+(rand()-.5)*(24+(y-176)*1.4),y,rand()*34+4,1+rand(),"#ffdd9d9c")
    }
    for (const [x,y,s] of [[160,205,1],[494,194,.64]]) {
        g.save()
        g.translate(x,y); g.scale(s,s)
        poly("#3e3965",[-25,0,24,0,15,8,-18,8])
        line("#453a61",1.6,-3,-32,-3,0)
        poly("#ffb794",[-5,-29,-22,-3,-5,-3])
        poly("#734b73",[0,-24,15,-3,0,-3])
        g.restore()
    }
    // Foreground piles and a slack dock line frame the playable area.
    for (const x of [40,197,449,600]) {
        box(x-8,204,16,60,"#282843",4)
        box(x-8,204,6,60,"#473956",2)
        box(x-11,203,22,6,"#b2676b",2)
        for(let n=0;n<3;n++) line("#bd7c68",2,x-8,218+n*3,x+8,218+n*3)
        const end = x<300?x+157:x+151
        if (x===197) continue
        g.beginPath();g.moveTo(x,215);g.quadraticCurveTo((x+end)/2,267,end,215)
        g.lineWidth=3;g.strokeStyle="#302846";g.stroke()
    }
    box(0,252,640,78,"#191f39")
    for(let i=-1;i<11;i++) {
        const x=i*65
        poly(i%2?"#815064":"#985c68",[x,252,x+63,252,x+77,267,x-13,267])
        box(x+2,268,61,23,"#52334e",2)
        box(x+2,268,61,3,"#d58571")
        box(x+9,275,4,4,"#26243c")
        box(x+53,275,4,4,"#26243c")
        box(x+13,293,34,37,"#302644")
        line("#362740",8,x+52,297,x+84,327)
    }
    box(0,251,640,3,"#ec957a")
    box(0,287,640,3,"#302139")
    for (let i=0;i<42;i++) box(rand()*640,255+rand()*10,2+rand()*24,1,"#ffc78565")
    for (const x of [14,53,558,600]) {
        box(x,210,42,42,"#392b46",3,2)
        box(x+5,215,32,30,"#5d4154",2)
        line("#805266",4,x+6,216,x+36,244)
        line("#a56a72",3,x+36,216,x+6,245)
        line("#ca7971",3,x+1,210,x+40,210)
    }
    return g.canvas
}

// Four helmet cells share the silhouette and use different visor sprites.
function helmetSheet(sheet) {
    const g=sheet.getContext("2d")
    g.scale(2,2)
    const {box,oval,poly,line}=tools(g)
    const midnight="#132139",steel="#829bb3",gold="#ffb746"
    for (let i=0;i<4;i++) {
        g.save();g.translate(30+i*64,32)
        line(midnight,3,-15,-10,-21,-25)
        oval(-21,-25,3,3,gold,1)
        box(-24,-20,50,40,"#d8e3e2",15,2.5)
        box(-23,3,46,15,steel,7)
        box(-20,-19,41,12,"#fff1cc",10)
        box(-7,-18,8,7,gold,1.2)
        box(-13,-11,41,28,midnight,10,1.5)
        box(-10,-9,36,22,i===3?"#853850":"#15344a",9)
        poly("#446681",[-6,-8,14,-8,9,-4,-9,-4])
        const eye=i===2?gold:i===3?"#ffab84":"#71ffed"
        for(const x of [1,17]) {
            g.shadowColor=eye;g.shadowBlur=4
            if(i===0) box(x,0,4,9,eye,2)
            if(i===1) line(eye,2,x-1,6,x+5,6)
            if(i===2) line(eye,3,x-1,x===1?0:6,x+5,x===1?6:0)
            if(i===3) {
                line(eye,2,x-2,1,x+5,8)
                line(eye,2,x+5,1,x-2,8)
            }
            g.shadowBlur=0
        }
        box(-27,-6,11,17,"#42627c",4,2)
        oval(-22,2,4,5,gold,1.4)
        box(-20,-12,4,3,"#fff7da",1)
        g.restore()
    }
}

function pennant() {
    const g=surface(64,14)
    const {poly,line}=tools(g)
    poly("#b53e4b",[0,0,64,0,56,7,64,14,0,14])
    poly("#fb5b45",[0,1,60,1,54,7,6,10,0,9])
    line("#ffb572",1.3,0,2,57,2)
    line("#ffce71",3,44,2,46,12)
    line("#ffce71",1,48,2,50,12)
    return g.canvas
}

// Map each textured triangle using its two source edges as a basis.
// Degenerate triangles vanish at a fold. Shared points come from Blood.
function scarf(g,texture,vertices) {
    function triangle(a,b,c,u,v,s) {
        const x=(b.x-a.x)/s/16,y=(b.y-a.y)/s/16
        const z=(c.x-a.x)/s/14,w=(c.y-a.y)/s/14
        if(Math.abs(x*w-z*y)<1e-8)return
        g.save()
        g.beginPath()
        g.moveTo(a.x,a.y);g.lineTo(b.x,b.y);g.lineTo(c.x,c.y)
        g.closePath();g.clip()
        g.transform(x,y,z,w,a.x-x*u-z*v,a.y-y*u-w*v)
        g.drawImage(texture,0,0,64,14)
        g.restore()
    }
    for (let i=0;i<4;i++) {
        const [a,b,c,d]=vertices.slice(2*i,2*i+4)
        triangle(a,c,b,16*i,0,1)
        triangle(d,b,c,16*(i+1),14,-1)
    }
}

export function animatorArt(canvas,sheet) {
    const background=pier(), cloth=pennant()
    helmetSheet(sheet)
    const g=canvas.getContext("2d")
    const {box,oval,poly,line}=tools(g)
    const ink="#15243b",shell="#f9e8c7",iron="#344964",gold="#ffb44c"
    function at(shot,index,draw) {
        const j=shot.joints[index]
        g.save()
        g.translate(j.at.x,j.at.y)
        g.rotate(j.turn*Math.PI/180)
        draw()
        g.restore()
    }
    function boot(back) {
        box(-6,-4,12,37,iron,4,2)
        box(-9,9,18,21,back?"#63758d":"#dee2d8",4,2)
        box(-7,11,14,4,back?"#82585f":gold,1)
        box(-9,24,25,14,back?"#354662":"#58677e",5,2.5)
        line(ink,3,-8,36,16,36)
        box(7,27,6,4,"#bccbd5",1)
    }
    function body() {
        box(-23,-12,15,31,"#566380",4,2.4)
        box(-21,-8,9,12,gold,2)
        box(-15,-20,32,41,iron,7,2.5)
        poly(shell,[-14,-16,15,-16,19,-5,16,8,-10,12,-16,2],2)
        box(4,-9,11,12,ink,3)
        oval(9,-3,3,3,"#6dffdd")
        line("#fd6655",9,-15,-18,1,-15,16,-18)
        line("#ffb175",2,-14,-21,1,-18,14,-20)
    }
    function arm() {
        box(-7,-3,14,36,"#516783",6,2.5)
        box(-9,-7,18,21,shell,6,2.2)
        line("#ffae42",3,-6,9,6,9)
        oval(0,0,4,4,"#7792a4",1.5)
    }
    function wrist() {
        box(-6,1,12,20,iron,5,2)
        box(-9,5,18,15,gold,4,2)
        box(-8,18,17,11,iron,4,2)
        box(-2,20,11,5,"#8198a5",2)
        oval(0,0,6,6,iron,2)
        oval(0,0,2,2,"#a7c0c7")
    }
    return (shot, bones, showBones, selected) => {
        g.setTransform(2,0,0,2,0,0)
        g.lineCap="round";g.lineJoin="round"
        g.drawImage(background,0,0,640,330)
        g.save()
        g.translate(320,203)
        g.scale(1.46,1.46)
        // The shadow follows the hips along the pier, even when Tern lifts.
        oval(shot.joints[0].at.x,39,36,5,"#291e40a8")
        const ev=shot.decision.event
        if (ev===3) at(shot,2,()=>{
            // Sparks radiate from the visor in helmet space.
            for (let i=0;i<7;i++) {
                const angle=-1.25+i*.36
                const x=Math.cos(angle),y=Math.sin(angle),r=i%2===0?56:44
                line("#fff3bf",2.2,10+29*x,4+29*y,10+r*x,4+r*y)
            }
        })
        else if(ev===2) at(shot,4,()=>{
            // The fist points along the wrist's local positive Y axis.
            poly("#ffe7a4",[5,22,9,72,3,65,-1,87,-6,27])
            line("#fffadb",2,0,32,1,90)
        })
        at(shot,6,()=>boot(true))
        at(shot,0,()=>box(-16,-9,32,15,"#516884",4,2))
        at(shot,5,()=>boot(false))
        scarf(g,cloth,shot.scarf)
        at(shot,1,body)
        at(shot,2,()=>g.drawImage(sheet,shot.cell*128,0,128,120,-30,-32,64,60))
        at(shot,3,arm)
        at(shot,4,wrist)
        if(showBones) {
            for(const [i,j] of shot.joints.entries()) {
                const a=j.at,b=shot.joints[bones[i].parent].at
                line("#152033",3.2,a.x,a.y,b.x,b.y)
                line("#7bfbea",1.7,a.x,a.y,b.x,b.y)
            }
            for(const [i,{at:p}] of shot.joints.entries())
                oval(p.x,p.y,3.3,3.3,i===selected?gold:"#a9ffee",1.2)
            for(const v of shot.scarf) oval(v.x,v.y,1.7,1.7,gold,1)
        }
        g.restore()
    }
}
