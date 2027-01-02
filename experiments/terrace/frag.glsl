uniform vec4 uData[4];
in vec3 world;
in vec3 axis;
in vec3 albedo;
flat in int surface;
out vec4 pixel;

float grain(vec2 p) { return fract(sin(dot(floor(p),vec2(12.99,78.23)))*437.58); }
// Smooth noise from the same numbers.
float cloud(vec2 p) {
    vec2 f = fract(p), k = f*f*(3.0-2.0*f);
    return mix(mix(grain(p),grain(p+vec2(1.0,0.0)),k.x),mix(grain(p+vec2(0.0,1.0)),grain(p+vec2(1.0,1.0)),k.x),k.y);
}
// The five places, each along X and Z.
vec2 foot(int i) { vec4 pair = uData[1+i/2]; return i%2 == 0 ? pair.xy : pair.zw; }

void main() {
    if (surface == 3 || surface == 10) { pixel = vec4(albedo,1.0); return; }
    if (surface == 9) {
        if (fract((world.x+world.z)*7.0) < 0.42) discard;
        pixel = vec4(albedo,1.0);
        return;
    }
    vec3 n = normalize(axis);
    vec3 base = albedo*albedo;
    vec3 haze = vec3(0.66,0.76,0.72);
    float far = distance(uData[0].xyz,world), near = 1.0-smoothstep(10.0,26.0,far);
    if (surface == 6) {
        float wave = sin(world.x*6.0+sin(world.z*3.1)+uData[0].w*1.1)*sin(world.z*5.0-uData[0].w*0.7);
        pixel = vec4(sqrt(mix(base,haze,0.28+0.10*wave)),1.0);
        return;
    }
    if (surface == 1) base *= 0.88+0.22*cloud(world.xz*1.7)+near*0.14*(grain(world.xz*26.0)-0.5);
    if (surface == 7) base *= 0.90+near*0.24*(grain(world.xz*22.0)-0.5)+0.10*cloud(world.xz*3.0);
    if (surface == 5) base *= 0.72+0.5*cloud((world.xz+world.yy*vec2(1.3,0.7))*9.0)+near*0.25*(grain((world.xz+world.yx)*17.0)-0.5);
    if (surface == 4) {
        vec2 p = abs(n.y) > 0.5 ? world.xz : vec2(world.x+world.z,world.y);
        float plank = floor(p.y*6.0);
        base *= 0.86+0.22*grain(vec2(plank,plank*3.0))+near*0.10*(grain(p*vec2(9.0,60.0))-0.5);
        base *= 1.0-0.35*near*smoothstep(0.42,0.5,abs(fract(p.y*6.0)-0.5));
    }
    if (surface == 2 || surface == 8) {
        // Courses of stone on a wall. A tread is plain on top.
        if (abs(n.y) < 0.5) {
            float row = floor(world.y*5.0+0.001), along = world.x*abs(n.z)+world.z*abs(n.x)+0.37*mod(row,2.0);
            vec2 cell = vec2(floor(along*2.6),row), f = abs(fract(vec2(along*2.6,world.y*5.0))-0.5);
            base *= 0.78+0.34*grain(cell);
            base *= 1.0-0.35*near*max(smoothstep(0.45,0.5,f.x),smoothstep(0.42,0.5,f.y));
        } else base *= 0.95+near*0.12*(grain(world.xz*20.0)-0.5);
    }
    if (n.y > 0.5 && surface != 5) {
        float shade = 0.0;
        for (int i=0; i<5; i++) shade = max(shade,1.0-smoothstep(0.08,0.34,length(world.xz-foot(i))));
        base *= 1.0-0.45*shade;
    }
    vec3 sun = normalize(vec3(-0.55,0.75,0.42));
    float light = max(dot(n,sun),0.0);
    vec3 lit = base*(mix(vec3(0.30,0.30,0.26),vec3(0.50,0.57,0.60),0.5+0.5*n.y)+light*vec3(1.18,1.04,0.80));
    // The garden itself is always clear.
    lit = mix(lit,haze,smoothstep(12.0,46.0,length(world.xz-vec2(9.0,6.0))));
    pixel = vec4(sqrt(lit/(1.0+0.28*lit)),1.0);
}
