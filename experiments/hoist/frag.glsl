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

void main() {
    if (surface == 3) { pixel = vec4(albedo,1.0); return; }
    vec3 n = normalize(axis);
    vec3 base = albedo*albedo;
    vec3 haze = vec3(0.73,0.78,0.80);
    float far = distance(uData[0].xyz,world), near = 1.0-smoothstep(9.0,24.0,far);
    if (surface == 1 || surface == 2) {
        // Slabs of concrete, two metres wide.
        vec2 slab = world.xz*0.5+0.5;
        vec2 f = abs(fract(slab)-0.5);
        base *= 0.86+0.10*grain(slab)+0.13*cloud(world.xz*0.9)+near*0.07*(grain(world.xz*42.0)-0.5);
        base *= 1.0-0.30*smoothstep(0.488,0.497,max(f.x,f.y));
        // Around the stack the ground has old tyre marks.
        float ring = abs(length(world.xz-vec2(1.5,-9.0))-9.4);
        base *= 1.0-0.13*(1.0-smoothstep(0.10,0.24,abs(ring-0.75)))*cloud(world.xz*3.0);
    }
    if (surface == 5) base *= 0.94+0.10*cloud(vec2(world.x+world.z,world.y)*2.6);
    if (surface == 4) base *= 0.88+0.22*cloud(vec2(world.x+world.z,world.y)*3.3);
    if (surface == 6 && abs(n.y) < 0.5) {
        float row = floor(world.y*5.0+0.001), along = world.x*abs(n.z)+world.z*abs(n.x)+0.25*mod(row,2.0);
        vec2 f = abs(fract(vec2(along*2.0,world.y*5.0))-0.5);
        base *= 0.86+0.22*grain(vec2(floor(along*2.0),row));
        base *= 1.0-0.30*near*max(smoothstep(0.46,0.5,f.x),smoothstep(0.43,0.5,f.y));
    }
    vec3 sun = normalize(vec3(-0.42,1.0,-0.50));
    float light = surface == 2 ? 0.0 : max(dot(n,sun),0.0);
    vec3 lit = base*(mix(vec3(0.34,0.32,0.29),vec3(0.52,0.58,0.66),0.5+0.5*n.y)+light*vec3(1.22,1.10,0.90));
    if (surface == 5) {
        vec3 h = normalize(sun+normalize(uData[0].xyz-world));
        lit += light*0.16*pow(max(dot(n,h),0.0),24.0);
    }
    // The yard itself is always clear.
    lit = mix(lit,haze,smoothstep(14.0,52.0,length(world.xz)));
    pixel = vec4(sqrt(lit/(1.0+0.28*lit)),1.0);
}
