// World coordinates are metres. The eight coloured solids and sensors
// come from the selected simulation boundary. The skyline is decoration.
function harbour(canvas) {
    const gl = canvas.getContext("webgl2", {alpha:false, antialias:true})
    if (!gl) throw Error("This player needs WebGL 2.")
    const program = gl.createProgram()
    function attach(type, source) {
        const shader = gl.createShader(type)
        gl.shaderSource(shader, "#version 300 es\nprecision highp float;\n" + source)
        gl.compileShader(shader)
        if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader))
        gl.attachShader(program,shader)
    }
    attach(gl.VERTEX_SHADER, `
        layout(location=0) in vec3 vertex;
        layout(location=1) in vec3 normal;
        layout(location=2) in vec3 centre;
        layout(location=3) in vec3 size;
        layout(location=4) in vec3 colour;
        layout(location=5) in float angle;
        uniform vec3 eye;
        uniform vec2 scale;
        out vec3 ray, tint;
        void main() {
            // Rotate about Z for the relay rings and turbine blades.
            mat2 spin = mat2(cos(angle),sin(angle),-sin(angle),cos(angle));
            vec3 d = vertex * size;
            d.xy = spin * d.xy;
            vec3 n = vec3(spin * normal.xy,normal.z);
            ray = centre + d - eye;
            float depth = -ray.z*.94 - ray.y*.3412;
            vec2 p = vec2(ray.x,ray.y*.94 - ray.z*.3412);
            gl_Position = vec4(p*scale,depth*1.001-.08,depth);
            float light = .73 + .27*n.y + .14*n.x + .08*n.z;
            tint = colour * light + vec3(.05,.01,0.)*max(0.,n.y);
        }
    `)
    attach(gl.FRAGMENT_SHADER, `
        in vec3 ray, tint;
        out vec4 frag;
        void main() {
            vec3 dir = normalize(ray);
            vec3 horizon = vec3(1.,.77,.55);
            float sun = distance(dir,normalize(vec3(.41,.135,-1.)));
            vec3 sky = mix(horizon,vec3(.39,.65,.82),smoothstep(.0,.50,dir.y));
            sky += vec3(.46,.36,.21)*exp(-sun*6.);
            sky = mix(sky,vec3(1.,1.,.87),1.-smoothstep(.065,.067,sun));
            vec3 col = mix(tint,horizon,smoothstep(3.,72.,length(ray)));
            if (tint.r < 0.) col = sky;
            if (tint.g < 0.) {
                float wave = sin(ray.z*16.+sin(ray.x*23.))+sin(ray.z*7.+ray.x*3.);
                float stripe = exp(-abs(dir.x-.375)*7.);
                col = mix(vec3(.07,.32,.43),horizon,smoothstep(4.,55.,length(ray)));
                col += (.11+.09*wave)*vec3(1.,.8,.68)*(.4+3.*stripe);
            }
            frag = vec4(col,1.);
        }
    `)
    gl.linkProgram(program)
    if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program))
    gl.useProgram(program)
    const eye = gl.getUniformLocation(program,"eye"), scale = gl.getUniformLocation(program,"scale")
    const cube = []
    for (let axis=0;axis<3;axis++) for (const sign of [-1,1]) {
        for (const i of [0,1,2,1,2,3]) {
            const v=[0,0,0], n=[0,0,0]
            n[axis]=sign
            v[axis]=sign/2
            v[(axis+1)%3]=(i&1)-.5
            v[(axis+2)%3]=(i>>1)-.5
            cube.push(...v,...n)
        }
    }
    function attribute(i,count,stride,start,instance) {
        gl.enableVertexAttribArray(i)
        gl.vertexAttribPointer(i,count,gl.FLOAT,false,stride*4,start*4)
        gl.vertexAttribDivisor(i,instance)
    }
    gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(cube),gl.STATIC_DRAW)
    attribute(0,3,6,0,0)
    attribute(1,3,6,3,0)
    const boxes = new Float32Array(2048*10)
    gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER,boxes.byteLength,gl.DYNAMIC_DRAW)
    for(let i=0;i<4;i++) attribute(i+2,i===3?1:3,10,i*3,1)
    gl.enable(gl.DEPTH_TEST)
    let cursor=0
    const slate=0x253b50, steel=0x506779, ivory=0xffecd1, gold=0xffaf35, red=0xfd5634, mint=0x52ffda
    function box(x,y,z,w,h,d,c,a=0) {
        if (cursor===boxes.length) throw Error("Scene capacity exceeded")
        boxes[cursor++]=x; boxes[cursor++]=y; boxes[cursor++]=z
        boxes[cursor++]=w; boxes[cursor++]=h; boxes[cursor++]=d
        boxes[cursor++]=c===-1?-1:(c>>16)/255
        boxes[cursor++]=c===-2?-1:((c>>8)&255)/255
        boxes[cursor++]=(c&255)/255; boxes[cursor++]=a
    }
    box(0,0,-55,300,170,.1,-1)
    box(0,-5,-25,200,.1,130,-2)
    // Rows of offshore masts, painted service buildings and antenna lights.
    for(let i=0;i<54;i++) {
        const x=(i%2?1:-1)*(10+(i*17)%32), z=5-i*1.1, h=6+(i*7)%16
        box(x,h/2-6,z,3,h,3,slate)
        box(x,h-6,z,3.15,.35,3.15,steel)
        box(x,h-5,z,.09,2,.09,slate)
        box(x,h-4,z,.2,.2,.2,red)
        for(let j=0;j<5;j++) box(x,h-7-j,z+1.51,2,.15,.05,j%3?steel:gold)
    }
    for(const side of [-1,1]) for(const z of [-5,-15,-21,-28]) {
        const x=side*4.45
        box(x,-1.7,z,.82,9,.9,slate)
        box(x,1.2,z,.84,3,.94,ivory)
        box(x,1.8,z,.88,.45,.98,red)
        box(x,3,z,.4,.5,.4,gold)
        box(x,4.3,z,.07,2.4,.07,slate)
    }
    const fixed=cursor
    function floor(x,y,z,w,d,bridge) {
        box(x,y-.56,z,w,.88,d,slate)
        box(x,y-.09,z,w,.11,d,bridge?gold:steel)
        for(let i=0;i<w;i++) for(let j=0;j<d;j++) {
            box(x-w/2+.5+i,y-.03,z-d/2+.5+j,.977,.06,.977,
                bridge ? slate : (i+j)%3 ? 0xc8c7bd : 0xc1c0b8)
        }
        for(const s of [-1,1]) {
            box(x+s*(w/2-.14),y+.012,z,.21,.02,d,bridge?mint:red)
            box(x+s*(w/2-.32),y+.012,z,.04,.02,d,slate)
            for(let k=0;k<d;k+=2) box(x+s*.23,y+.012,z-d/2+k+.45,.08,.024,.6,ivory)
        }
    }
    return function draw(state) {
        const ratio=Math.min(devicePixelRatio,1.5)
        const width=Math.round(canvas.clientWidth*ratio), height=Math.round(canvas.clientHeight*ratio)
        if(canvas.width!==width || canvas.height!==height) {
            canvas.width=width; canvas.height=height
        }
        gl.viewport(0,0,width,height)
        gl.clearColor(1,.75,.56,1)
        gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
        const focal=Math.min(1.47,1.12*width/height)
        gl.uniform2f(scale,focal*height/width,focal)
        gl.uniform3f(eye,state[10]/36000+.25,state[11]/36000+1.55,state[12]/36000+.25)
        cursor=fixed
        for(let i=0;i<8;i++) {
            const [l,b,f,r,t,k]=Array.from(state.subarray(24+i*6,30+i*6), n=>n/36000)
            const x=(l+r)/2,z=(f+k)/2
            if(i<4) floor(x,t,z,r-l,k-f,i===1)
            if(i===4) {
                box(x,(b+t)/2,z,r-l,t-b,k-f,slate)
                for(let j=-3;j<=3;j++) box(j,b+2,k+.03,.93,3.7,.06,red)
                box(0,b+.32,k+.08,7.9,.18,.04,gold)
            }
            if(i===5 || i===6) {
                const active=state[3]>=i-4, colour=active?mint:gold
                box(x,b+.025,z,r-l,.05,k-f,slate)
                box(x,b+.055,z,r-l-.18,.04,k-f-.18,colour)
                box(x,b+.09,z,r-l-.36,.04,k-f-.36,slate)
                if(!active) {
                    for(let j=0;j<12;j++) {
                        const a=j*Math.PI/6
                        box(x+.43*Math.cos(a),.88+.43*Math.sin(a),z,.085,.205,.11,gold,a)
                    }
                    box(x,.88,z,.25,.25,.25,ivory,state[0]*.04)
                }
            }
            if(i===7) {
                for(let j=0;j<3;j++) box(0,.025,k-.55-j,7.8,.048,.4,mint)
            }
        }
        for(let i=-7;i<=7;i++) box(i*.48,.025,-21.76,.26,.05,.4,gold)
        for(const x of [-8,8]) {
            box(x,-1,-12,.46,12,.46,ivory)
            for(let i=0;i<3;i++) {
                const a=state[0]*.012+i*2*Math.PI/3
                box(x+2*Math.cos(a),5+2*Math.sin(a),-11.6,4,.31,.12,ivory,a)
                box(x+3.7*Math.cos(a),5+3.7*Math.sin(a),-11.6,.6,.32,.13,red,a)
            }
            box(x,5,-11.5,.7,.7,.6,red)
        }
        gl.bufferSubData(gl.ARRAY_BUFFER,0,boxes,0,cursor)
        gl.drawArraysInstanced(gl.TRIANGLES,0,36,cursor/10)
    }
}
