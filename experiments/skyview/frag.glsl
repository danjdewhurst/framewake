uniform vec4 uData[4];
in vec3 relative;
flat in vec3 axis;
flat in vec3 tint;
flat in int surface;
out vec4 pixel;

float hash21(vec2 cell) {
    vec3 p = fract(vec3(cell.xyx) * vec3(0.1031,0.1030,0.0973));
    p += dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}

float noise2(vec2 pos) {
    vec2 a = floor(pos), k = fract(pos);
    k = k*k*(3.0-2.0*k);
    return mix(mix(hash21(a),hash21(a+vec2(1,0)),k.x),
               mix(hash21(a+vec2(0,1)),hash21(a+1.0),k.x), k.y);
}

vec3 sky(vec3 ray) {
    vec3 air = mix(vec3(0.99,0.915,0.77),vec3(0.39,0.72,0.95),smoothstep(-0.03,0.27,ray.y));
    if (ray.y >= -0.02) return air;
    // Two layers of sunlit cloud far below the platforms.
    vec2 p = (uData[0].xz + ray.xz*((uData[0].y+12.0)/-ray.y))*vec2(0.092,0.138);
    p.x += uData[0].w*0.048;
    float shape = noise2(p)*0.64 + noise2(p*2.7+7.3)*0.25 + noise2(p*6.6)*0.11;
    vec3 sea = mix(vec3(0.054,0.464,0.651),vec3(0.38,0.78,0.87),smoothstep(0.04,0.60,shape));
    vec3 cloud = mix(vec3(0.59,0.83,0.91),vec3(0.97,0.986,0.945),smoothstep(0.58,0.72,shape));
    vec3 below = mix(sea,cloud,smoothstep(0.53,0.64,shape));
    return mix(air,below,smoothstep(0.03,0.49,-ray.y));
}

float seam(float x) {
    float w = max(fwidth(x),0.001);
    return (1.0-smoothstep(0.0,w+0.014,abs(fract(x+0.5)-0.5)))*clamp(0.035/w,0.0,1.0);
}

void main() {
    vec3 ray = normalize(relative);
    if (surface == 1) {
        pixel = vec4(sky(ray),1.0);
        return;
    }
    vec3 pos = relative + uData[0].xyz;
    vec3 sun = normalize(vec3(-0.56,0.92,0.25));
    vec3 base = tint;
    if (surface == 4 && axis.y > 0.9) {
        vec2 grid = pos.xz;
        float edge = abs(grid.y);
        if (edge < 0.99) {
            float gap = max(seam(2.0*grid.x),seam(1.5*grid.y));
            base = mix(vec3(0.97,0.566,0.126),vec3(0.72,0.358,0.107),gap*0.7);
        } else if (edge < 1.127) {
            float stripe = smoothstep(0.40,0.54,fract(grid.x*3.2+grid.y*2.5));
            base = mix(vec3(0.123,0.174,0.206),vec3(1.0,0.783,0.132),stripe);
        }
    } else if (surface == 5 && axis.y > 0.9) {
        float gap = max(seam(2.0*pos.x),seam(2.0*pos.z));
        base = mix(vec3(0.196,0.432,0.497),vec3(0.125,0.281,0.355),gap*0.8);
        float edge = abs(pos.x-uData[1].w);
        if (edge > 0.815) base = edge < 0.916 ? vec3(0.434,0.951,0.782) : vec3(0.059,0.22,0.27);
    }
    vec3 ambient = mix(vec3(0.31,0.57,0.69),vec3(0.762,0.85,0.93),axis.y*0.5+0.5);
    float light = max(0.0,dot(axis,sun));
    vec3 colour = base * (ambient + light*vec3(0.42,0.288,0.138));
    colour += vec3(0.026,0.060,0.079)*(1.0-light);
    if (surface == 2) colour = base;
    if (surface == 3) {
        vec3 reflectDir = reflect(ray,axis);
        colour = mix(vec3(0.017,0.108,0.17),vec3(0.16,0.63,0.75),smoothstep(0.1,0.8,reflectDir.y));
    }
    if (surface == 4 || surface == 5) {
        vec3 foot = uData[1].xyz-pos;
        vec2 shadow = foot.xz - sun.xz*foot.y/sun.y;
        float d = length(shadow*vec2(0.89,1.12));
        float weight = (1.0-smoothstep(0.08,0.29+abs(foot.y)*0.16,d));
        colour *= 1.0 - 0.37 * weight * smoothstep(-0.04,0.025,foot.y+0.021)
                  * (1.0-smoothstep(0.1,2.0,foot.y)) * max(axis.y,0.0);
    }
    float fog = smoothstep(1.0,9.3,-pos.y);
    if (surface == 7) fog = 0.37+0.63*max(fog,smoothstep(8.0,28.0,length(pos.xz)));
    if (fog > 0.0) colour = mix(colour,sky(ray),fog);
    pixel = vec4(colour,1.0);
}
