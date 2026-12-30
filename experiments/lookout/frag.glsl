uniform vec4 uData[4];
in vec3 world;
in vec3 axis;
in vec3 albedo;
flat in int surface;
out vec4 pixel;

float contact(vec3 lightBlocker) {
    vec3 gap = lightBlocker - world;
    if (gap.y < -0.05) return 0.0;
    float radius = 0.68 + 0.16 * gap.y;
    float fade = 1.0 - smoothstep(0.0, 3.8, gap.y);
    return (1.0 - smoothstep(0.12, radius, length(gap.xz))) * fade;
}

void main() {
    vec3 n = normalize(axis);
    vec3 eye = uData[0].xyz;
    vec3 base = albedo;
    if (surface == 2 && n.y > 0.9) {
        // A metre grid with fainter subdivisions. Fade distant lines.
        vec2 p = world.xz;
        vec2 width = max(fwidth(p), vec2(0.0001));
        vec2 d = abs(fract(p + 0.5) - 0.5) / width;
        float line = 1.0 - smoothstep(0.2, 1.0, min(d.x,d.y));
        base *= 1.0 - 0.22 * line * (1.0-smoothstep(0.1,0.4,max(width.x,width.y)));
        base += 0.045 * smoothstep(0.46,0.5,abs(fract(p.x*2.0)-0.5));
        float shade = contact(uData[2].xyz);
        if (uData[3].w > 0.5) shade = max(shade,contact(uData[3].xyz));
        base *= 1.0 - 0.67 * shade;
    }
    float key = max(dot(n, normalize(vec3(-0.48,0.78,0.4))), 0.0);
    float sky = 0.48 + 0.12 * n.y + 0.07 * n.z;
    vec3 lit = base * (sky + key * vec3(0.71,0.64,0.49));
    if (surface == 1) lit = base;
    vec3 deep = vec3(0.064,0.102,0.15);
    lit = mix(lit,deep,0.76*smoothstep(26.0,80.0,distance(eye,world)));
    lit = mix(lit,deep,0.92*smoothstep(0.5,7.0,-world.y));
    if (uData[1].w > 0.5) {
        float r = length(world.xz-uData[1].xz);
        float pulse = 1.0-smoothstep(0.04,0.095,abs(r-0.84));
        lit = mix(lit,vec3(0.74,1.0,0.35),max(pulse,0.46*(1.0-smoothstep(0.5,1.6,r))));
    }
    pixel = vec4(lit,1.0);
}
