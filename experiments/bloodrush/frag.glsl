in vec3 relative;
flat in vec3 axis;
flat in vec3 tint;
flat in int surface;

uniform vec4 uData[4];
uniform int uGun;
out vec4 fragColor;

const vec3 sun = normalize(vec3(1.0, 0.375, -0.24));

// The optional floating-point capture keeps the steel radiance, converts
// painted colours to linear and applies the display curve after both draws.
#ifdef RUSH_LINEAR
vec3 steelColour(vec3 light) { return clamp(light,vec3(0),vec3(65504)); }
vec3 painted(vec3 srgb) { return linearRGB(max(srgb,vec3(0))); }
#else
vec3 steelColour(vec3 light) { return displayRGB(light); }
vec3 painted(vec3 srgb) { return srgb; }
#endif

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

// The open roof reflects a cool sky above warm light from the smelters.
// Blur the horizon and lose specular energy as the surface gets rougher.
vec3 foundryLight(Finish m, vec3 ray, float visibility) {
    vec3 r = reflect(ray,m.normal);
    vec3 f0 = mix(vec3(0.04),m.base,m.metallic);
    float nv = max(dot(-ray,m.normal),0.0);
    float blur = 0.12 + 0.60*m.roughness;
    float roof = smoothstep(-blur,blur,r.y);
    vec3 sky = mix(vec3(0.10,0.13,0.17),vec3(0.61,0.85,1.20),roof);
    float glint = 1.0 - smoothstep(0.0,0.06+blur,abs(r.y-0.18));
    sky += vec3(0.50,0.18,0.042)*glint*(0.32+0.68*max(0.0,r.x));
    // The factory walls occlude most of the sky at grazing angles.
    sky *= mix(1.0,0.13+0.65*smoothstep(0.07,0.9,r.y),max(0.0,m.normal.y));
    vec3 specular = sky * fresnel(f0,nv) * (1.0 - 0.78*m.roughness);
    vec3 fill = m.base * (1.0 - m.metallic) * vec3(0.61,0.78,1.01);
    return fill + specular + visibility * directLight(m,-ray,sun,vec3(3.4,1.45,0.48));
}

#ifdef RUSH_COATED
// Same horizontal basis as live_drone and Writer.rotate. At coincident
// XZ the pilot can look down on the craft, so a zero vector is valid.
vec2 droneFacing() {
    vec2 toEye = uData[0].xz - uData[1].xz;
    return dot(toEye,toEye) < 1e-12 ? vec2(-1,0) : normalize(toEye);
}

// Small downward lamps. Fold the source cosine and the receiving
// floor cosine into inverse-square attenuation. A broad reflected lobe
// approximates the finite width of a jet on the rough brushed finish.
float jetLight(vec3 delta, vec3 reflected) {
    float d2 = dot(delta,delta);
    float projected = delta.y*delta.y/(d2*d2);
    float glint = max(0.0,dot(delta,reflected))*inversesqrt(d2);
    glint *= glint;
    glint *= glint;
    return projected * (1.0-smoothstep(5.0,16.0,d2)) * (0.14+glint*glint);
}
#endif

vec3 yard(vec2 p, vec3 ray) {
    vec2 edge = vec2(15.0,13.0) - abs(p);
    float wall = min(edge.x,edge.y);
    vec2 grid = p + vec2(0.0,1.25);
    vec2 tile = floor(grid / 2.5);
    vec2 seam = abs(mod(grid + 1.25,2.5) - 1.25);
    float joint = ink(min(seam.x,seam.y) - 0.015);
    float grit = grain(floor(p * vec2(13.0,29.0)));
    float detail = 1.0 - smoothstep(0.035,0.15,length(fwidth(p)));
    vec3 slab = vec3(0.21,0.278,0.317)*(0.94+0.12*grain(tile));
    Finish floorMat = brushedSteel(p*0.54,vec3(1,0,0),vec3(0,0,1),vec3(0,1,0),slab);

    float z = abs(p.y);
    float rail = ink(abs(z - 3.35) - 0.115);
    float dash = ink(abs(mod(p.x + 1.5,3.0) - 1.5) - 0.81);
    float line = max(rail, dash * ink(z - 0.085));
    float wear = mix(0.90, smoothstep(0.02,0.17,grit), detail);
    float paint = line * wear;
    floorMat.base = mix(floorMat.base,vec3(1.0,0.38,0.015),paint);
    floorMat.metallic *= 0.81 * (1.0-paint);
    floorMat.roughness = mix(floorMat.roughness,0.74,paint);

    float light = smoothstep(-0.15,0.15,3.0 - p.x - 0.38*p.y);
    vec3 c = foundryLight(floorMat,ray,light);
    c += spotlight(floorMat,vec3(p.x,0.0,p.y),ray);
    c *= (1.0-0.70*joint) * (0.35+0.65*smoothstep(0.0,2.4,wall));
    vec2 offset = (p - uData[1].xz) * vec2(1.18,0.86);
    float shadow = 1.0 - smoothstep(0.07,1.32,dot(offset,offset));
    c *= 1.0 - 0.80*uData[1].w*shadow;
#ifdef RUSH_COATED
    vec2 delta = uData[1].xz-p;
    if (uData[1].w>0.0 && dot(delta,delta)<21.0) {
        vec2 forward = droneFacing();
        vec3 hub = vec3(delta.x,uData[1].y,delta.y) - vec3(0.051*forward.x,0.172,0.051*forward.y);
        vec3 wing = vec3(-forward.y,0.0,forward.x)*0.508;
        vec3 r = reflect(ray,floorMat.normal);
        float flux = jetLight(hub+wing,r) + jetLight(hub-wing,r);
        c += vec3(0.004,0.56,0.89) * flux * (1.0-0.70*joint) * (1.0-0.77*paint);
    }
#endif
    return steelColour(c);
}

vec3 plate(vec3 p, vec3 ray) {
    vec3 t = abs(axis.x)>0.7 ? vec3(0,0,1) : vec3(1,0,0);
    vec3 b = abs(axis.y)>0.7 ? vec3(0,0,1) : vec3(0,1,0);
    vec2 plane = vec2(dot(t,p),dot(b,p));
    vec2 size = vec2(2.5,1.35);
    vec2 seam = (fract(plane/size+0.5)-0.5)*size;
    float d = min(abs(seam.x),abs(seam.y));
    float joint = ink(d-0.013);
    float lip = ink(d-0.028)-joint;
    vec2 bolt = vec2(mod(plane.x,0.625)-0.3125, seam.y-sign(seam.y)*0.090);
    float ring = length(bolt);
    float socket = ink(ring-0.032);
    vec2 hex = abs(bolt);
    float head = ink(max(hex.y,dot(hex,vec2(0.866,0.5)))-0.021);
    Finish steel = brushedSteel(plane*0.86,t,b,axis,tint);
    vec3 tilt = abs(seam.x)<abs(seam.y) ? -sign(seam.x)*t : -sign(seam.y)*b;
    steel.normal = normalize(steel.normal + tilt*lip*0.54
                           + head*(t*bolt.x+b*bolt.y)*25.0);
    steel.roughness = mix(steel.roughness,0.31,head);
    steel.base *= 1.0+0.70*lip+0.75*head;
    vec3 c = foundryLight(steel,ray,1.0);
    c += spotlight(steel,p,ray);
    float core = ink(ring-0.008);
    c *= (1.0-0.86*joint)*(1.0-0.89*(socket-head+core));
    c *= 1.0-0.42*(1.0-smoothstep(0.0,0.14,d));
    c *= 0.28+0.72*smoothstep(0.0,1.0,p.y);
    return steelColour(c);
}

#ifdef RUSH_COATED
// Coated armour keeps a dielectric highlight over the painted base.
// A broad skylight and the warm horizon reflect in the chamfers. The
// first-person weapon is lit in its own camera space.
vec3 armour(vec3 paint, vec3 p, vec3 ray, bool gun) {
    Finish finish = Finish(axis,linearRGB(paint),0.39,0.10);
    vec3 light = gun ? normalize(vec3(-0.42,0.81,-0.45)) : sun;
    vec3 r = reflect(ray,axis);
    float sky = smoothstep(-0.1,0.6,r.y);
    vec3 environment = mix(vec3(0.023,0.045,0.072),vec3(0.58,0.91,1.33),sky);
    environment += vec3(1.35,0.33,0.035)*(1.0-smoothstep(0.0,0.09,abs(r.y-0.32)));
    vec3 f = fresnel(vec3(0.04),dot(axis,-ray));
    vec3 c = mix(finish.base*vec3(0.65,0.76,0.91)*(1.0+0.52*axis.y),environment,f);
    c += directLight(finish,-ray,light,vec3(4.6,2.4,1.08));
    // Below the roof line the yard occludes most of the reflected sky.
    c *= 0.64+0.36*smoothstep(-0.29,0.42,r.y);
    if (!gun) {
        vec2 facing = droneFacing();
        vec3 offset = p-uData[1].xyz;
        vec3 local = vec3(dot(offset.xz,facing),offset.y,dot(offset.xz,vec2(-facing.y,facing.x)));
        // Finite lens and jet radii bound the falloff on adjacent panels.
        vec3 eye = local-vec3(0.376,0.052,0.0);
        vec3 jet = vec3(local.xy,abs(local.z))-vec3(-0.051,-0.122,0.508);
        float eyeD = dot(eye,eye);
        // A machined groove surrounds the lens on the dark mask.
        float groove = length(eye.yz);
        float ring = ink(abs(groove-0.110)-0.004);
        c *= 1.0-0.57*ring*smoothstep(0.29,0.36,local.x);
        c += (1.0-smoothstep(0.02,0.12,eyeD))*vec3(0.009,0.00014,0.000025)/(0.002+eyeD);
        float jetD = dot(jet,jet);
        c += (1.0-smoothstep(0.01,0.06,jetD))*vec3(0.00005,0.0048,0.0064)/(0.003+jetD);
    }
    return steelColour(c);
}
#endif

vec3 metal(vec3 p, vec3 ray, bool gun) {
    if (surface == 5 && !gun) return plate(p,ray);
    vec3 paint = tint;
    vec2 plane = abs(axis.y) > 0.7 ? p.xz : vec2(abs(axis.x) > 0.7 ? p.z : p.x,p.y);
    if (surface == 3) {
        float phase = (plane.x - plane.y) / (gun ? 0.022 : 0.63);
        float stripe = ink(abs(fract(phase) - 0.5) - 0.235);
        paint = mix(vec3(0.055,0.073,0.083),vec3(1.0,0.69,0.115),stripe);
    } else if (surface == 5) {
        vec2 panel = plane / vec2(0.064,0.083);
        vec2 border = abs(fract(panel + 0.5) - 0.5);
        float d = min(border.x,border.y);
        paint *= 1.0 + 0.21 * ink(d - 0.031) - 0.66 * ink(d - 0.017);
    }

#ifdef RUSH_COATED
    // The live drone is the only solid within this radius above the
    // floor. Explosions use their own materials after it disappears.
    vec3 offset = p-uData[1].xyz;
    if (gun || (uData[1].w>0.0 && dot(offset,offset)<0.90)) return armour(paint,p,ray,gun);
#endif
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
    return painted(c);
}

void main() {
    vec3 ray = normalize(relative);
    bool gun = uGun == 1;
    vec3 p = gun ? relative : relative + uData[0].xyz;
    vec3 c;
    if (surface == 1) {
        c = painted(sunset(ray));
    } else if (surface == 2) {
        c = painted(tint * 1.24 + vec3(0.065,0.042,0.015));
    } else {
        c = surface == 4 ? yard(p.xz,ray) : metal(p,ray,gun);
        if (!gun) {
            float haze = smoothstep(5.0,46.0,length(relative));
            vec3 copper = mix(vec3(0.50,0.195,0.15),vec3(1.0,0.45,0.14),
                              smoothstep(0.65,1.0,dot(ray,sun)));
            c = mix(c,painted(copper),0.38*haze);
        }
    }
    fragColor = vec4(c,1.0);
}
