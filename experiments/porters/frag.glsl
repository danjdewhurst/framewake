uniform vec4 uData[4];
in vec3 world;
in vec3 axis;
in vec3 albedo;
flat in int surface;
out vec4 pixel;

float grain(vec2 p) { return fract(sin(dot(floor(p),vec2(12.99,78.23)))*437.58); }
// The four feet, each as its place along and across the quay.
vec2 foot(int i) { vec4 pair = uData[1+i/2]; return i%2 == 0 ? pair.xy : pair.zw; }

void main() {
    vec3 n = normalize(axis);
    vec3 eye = uData[0].xyz;
    vec3 base = albedo*albedo;
    if (surface == 3) { pixel = vec4(albedo,1.0); return; }
    vec3 haze = vec3(0.60,0.70,0.74);
    float far = distance(eye,world);
    if (surface == 2) {
        // Long ripples that show the sky.
        float wave = sin(world.x*5.0+sin(world.z*2.3)+uData[0].w*1.1)*sin(world.z*7.0-uData[0].w*0.7);
        vec3 sky = mix(base,haze,0.35+0.25*wave*(1.0-smoothstep(6.0,26.0,far)));
        pixel = vec4(sqrt(mix(sky,haze,smoothstep(8.0,34.0,far))),1.0);
        return;
    }
    if (surface == 4) {
        // Planks lie across the quay. Each has its own shade and a dark gap.
        float near = 1.0-smoothstep(5.0,18.0,far);
        float w = max(fwidth(world.x)*5.0,0.0001), plank = floor(world.x*5.0);
        base *= 0.9+0.2*grain(vec2(plank,plank*3.0))+near*(0.10*grain(world.xz*vec2(61.0,9.0))-0.05);
        base *= 1.0-0.5*(1.0-smoothstep(0.5,1.5,(0.5-abs(fract(world.x*5.0)-0.5))/w))*near;
        if (n.y > 0.9) {
            float shade = 0.0;
            for (int i=0; i<4; i++) shade = max(shade,1.0-smoothstep(0.02,0.24,length((world.xz-foot(i))*vec2(1.0,1.15))));
            base *= 1.0-0.55*shade;
        }
    }
    vec3 sun = normalize(vec3(-0.45,0.72,0.55));
    float light = max(dot(n,sun),0.0);
    vec3 lit = surface == 6 ? base*1.5 : base*(mix(vec3(0.30,0.31,0.28),vec3(0.50,0.58,0.64),0.5+0.5*n.y)+light*vec3(1.25,1.08,0.82));
    lit = mix(lit,haze,smoothstep(7.0,34.0,far));
    pixel = vec4(sqrt(lit/(1.0+0.28*lit)),1.0);
}
