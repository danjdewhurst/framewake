in vec3 relative;
flat in vec3 axis;
flat in vec3 tint;
flat in int surface;

uniform vec4 uData[4];
uniform int uGun;
out vec4 fragColor;

const vec3 sun = normalize(vec3(1.0, 0.375, -0.24));

// Signed distance in the units of the feature being drawn.
float ink(float d) {
    float w = max(0.00001, 0.55 * fwidth(d));
    return 1.0 - smoothstep(-w, w, d);
}

float streak(vec2 p, vec2 centre, vec2 size) {
    vec2 q = (p - centre) / size;
    return ink(abs(q.y) + max(0.0, abs(q.x) - 0.45) * 1.8 - 1.0);
}

vec3 sunset(vec3 ray) {
    float h = ray.y;
    vec3 sky = mix(vec3(1.0,0.62,0.22), vec3(0.98,0.20,0.09), smoothstep(0.08,0.46,h));
    sky = mix(sky, vec3(0.17,0.075,0.20), smoothstep(0.4,0.92,h));

    // Long banks of smoke with thin, sunlit lower edges.
    vec2 p = vec2(ray.z, h);
    float smoke = max(streak(p,vec2(0.53,0.434),vec2(0.46,0.024)),
                      streak(p,vec2(0.42,0.461),vec2(0.22,0.015)));
    smoke = max(smoke, streak(p,vec2(-0.85,0.34),vec2(0.43,0.018)));
    sky = mix(sky, vec3(0.62,0.095,0.12), 0.52 * smoke);
    float fire = max(streak(p,vec2(0.32,0.408),vec2(0.31,0.005)),
                     streak(p,vec2(-0.63,0.32),vec2(0.26,0.004)));
    fire = max(fire, streak(p,vec2(0.19,0.29),vec2(0.34,0.008)));
    sky += vec3(0.24,0.16,0.045) * fire;

    float r = length(ray - sun);
    sky += vec3(0.23,0.30,0.04) * (1.0 - smoothstep(0.05,0.39,r));
    float y = h - sun.y;
    float gap = abs(fract((y + 0.003) / 0.024) - 0.5) * 0.024;
    float bands = ink(0.001 - 0.052*y - gap);
    vec3 disc = mix(vec3(1.0,0.73,0.18),vec3(1.0,1.0,0.81),smoothstep(-0.13,0.065,y));
    return mix(sky, disc, ink(r - 0.132) * bands);
}

float grain(vec2 cell) {
    vec3 v = fract(vec3(cell.xyx) * vec3(0.1031,0.1137,0.1379));
    v += dot(v, v.yzx + 19.19);
    return fract((v.x + v.y) * v.z);
}

vec3 yard(vec2 p, vec3 ray) {
    vec2 edge = vec2(15.0,13.0) - abs(p);
    float wall = min(edge.x,edge.y);
    vec2 grid = p + vec2(0.0,1.25);
    vec2 tile = floor(grid / 2.5);
    vec2 seam = abs(mod(grid + 1.25,2.5) - 1.25);
    float joint = ink(min(seam.x,seam.y) - 0.015);
    float grit = grain(floor(p * vec2(13.0,29.0)));
    float detail = 1.0 - smoothstep(0.035,0.15,length(fwidth(p)));
    vec3 slab = vec3(0.20,0.275,0.305);
    slab *= 0.94 + 0.12 * grain(tile) + detail * (grit - 0.5) * 0.12;
    slab *= 1.0 - 0.42 * joint;

    float z = abs(p.y);
    float rail = ink(abs(z - 3.35) - 0.115);
    float dash = ink(abs(mod(p.x + 1.5,3.0) - 1.5) - 0.81);
    float line = max(rail, dash * ink(z - 0.085));
    float wear = mix(0.90, smoothstep(0.02,0.17,grit), detail);
    slab = mix(slab, vec3(1.0,0.63,0.125), line * wear * (1.0 - 0.55 * joint));

    // A diagonal pool of sunlight stops short of the gate's shadow.
    float light = smoothstep(-0.15,0.15,3.0 - p.x - 0.38*p.y);
    slab *= mix(vec3(0.68,0.79,0.89),vec3(1.30,1.06,0.94),light);
    float shine = max(dot(reflect(ray,vec3(0,1,0)),sun),0.0);
    slab += vec3(0.30,0.115,0.03) * pow(shine,32.0) * (0.35 + 0.65*light);
    slab *= 0.53 + 0.47 * smoothstep(0.0,2.4,wall);
    vec2 offset = (p - uData[1].xz) * vec2(1.18,0.86);
    float shadow = 1.0 - smoothstep(0.07,1.32,dot(offset,offset));
    return slab * (1.0 - 0.58 * uData[1].w * shadow);
}

vec3 metal(vec3 p, vec3 ray, bool gun) {
    vec3 paint = tint;
    vec2 plane = abs(axis.y) > 0.7 ? p.xz : vec2(abs(axis.x) > 0.7 ? p.z : p.x,p.y);
    if (surface == 3) {
        float phase = (plane.x - plane.y) / (gun ? 0.022 : 0.63);
        float stripe = ink(abs(fract(phase) - 0.5) - 0.235);
        paint = mix(vec3(0.055,0.073,0.083),vec3(1.0,0.69,0.115),stripe);
    } else if (surface == 5) {
        vec2 panel = plane / (gun ? vec2(0.064,0.083) : vec2(2.5,1.35));
        vec2 border = abs(fract(panel + 0.5) - 0.5);
        float d = min(border.x,border.y);
        paint *= 1.0 + 0.21 * ink(d - 0.031) - 0.66 * ink(d - 0.017);
    }

    vec3 key = gun ? normalize(vec3(-0.42,0.81,-0.45)) : sun;
    float lit = max(0.0,dot(axis,key));
    float up = max(axis.y,0.0);
    vec3 fill = vec3(0.68,0.81,0.90) + 0.20*up + 0.10*axis.z;
    if (gun) fill += 0.09;
    vec3 c = paint * (fill + vec3(0.73,0.36,0.09)*lit);
    c += vec3(0.14,0.068,0.018) * lit;
    float rim = 1.0 - abs(dot(axis,ray));
    c += vec3(0.23,0.11,0.034) * rim*rim * (up + lit);
    if (!gun) c *= 0.61 + 0.39*smoothstep(0.0,0.95,p.y);
    return c;
}

void main() {
    vec3 ray = normalize(relative);
    bool gun = uGun == 1;
    vec3 p = gun ? relative : relative + uData[0].xyz;
    vec3 c;
    if (surface == 1) {
        c = sunset(ray);
    } else if (surface == 2) {
        c = tint * 1.24 + vec3(0.065,0.042,0.015);
    } else {
        c = surface == 4 ? yard(p.xz,ray) : metal(p,ray,gun);
        if (!gun) {
            float haze = smoothstep(5.0,46.0,length(relative));
            vec3 copper = mix(vec3(0.50,0.195,0.15),vec3(1.0,0.45,0.14),
                              smoothstep(0.65,1.0,dot(ray,sun)));
            c = mix(c,copper,0.38*haze);
        }
    }
    fragColor = vec4(c,1.0);
}
