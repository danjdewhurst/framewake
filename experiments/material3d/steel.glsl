// Albedo uses an sRGB texture. Detail is unorm data and must stay linear.
uniform highp sampler2D uAlbedo;
uniform highp sampler2D uDetail;

struct Finish {
    vec3 normal;
    vec3 base;
    float roughness;
    float metallic;
};

vec3 linearRGB(vec3 rgb) {
    return mix(rgb / 12.92, pow((rgb + 0.055) / 1.055,vec3(2.4)),greaterThan(rgb,vec3(0.04045)));
}

vec3 displayRGB(vec3 light) {
    light = max(light,vec3(0.0));
    // Keep low radiances linear and roll off the key light above middle grey.
    vec3 shoulder = max(vec3(0.0),light - 0.48);
    vec3 rgb = min(light,vec3(0.48)) + shoulder / (1.0 + shoulder/0.52);
    return mix(rgb * 12.92, 1.055 * pow(rgb,vec3(1.0/2.4)) - 0.055,greaterThan(rgb,vec3(0.0031308)));
}

// Tangents follow increasing U and V, which may form a mirrored basis.
Finish brushedSteel(vec2 uv, vec3 t, vec3 b, vec3 n, vec3 paint) {
    vec4 detail = texture(uDetail,uv);
    vec2 xy = (detail.rg * 255.0 - 128.0) / 127.0;
    vec3 normal = normalize(xy.x*t + xy.y*b + n*sqrt(max(0.0,1.0-dot(xy,xy))));
    vec3 base = linearRGB(paint) * texture(uAlbedo,uv).rgb / vec3(0.175,0.205,0.227);
    return Finish(normal,min(base,vec3(1.0)),max(0.18,detail.b),detail.a);
}

vec3 fresnel(vec3 f0, float cosine) {
    float edge = 1.0 - clamp(cosine,0.0,1.0);
    return mix(f0,vec3(1.0),edge*edge*edge*edge*edge);
}

// GGX distribution, height-correlated Smith visibility and Schlick Fresnel.
// Directions point away from the surface. Return scene-linear radiance.
vec3 directLight(Finish m, vec3 view, vec3 light, vec3 intensity) {
    float nl = dot(m.normal,light);
    float nv = dot(m.normal,view);
    if (nl <= 0.0 || nv <= 0.0) return vec3(0.0);
    vec3 h = normalize(view+light);
    float nh = max(0.0,dot(m.normal,h));
    float a = m.roughness * m.roughness;
    float a2 = a*a;
    float d = 1.0 + nh*nh*(a2-1.0);
    float distribution = a2 / (3.141593 * d*d);
    float smith = nl*sqrt(nv*nv*(1.0-a2)+a2) + nv*sqrt(nl*nl*(1.0-a2)+a2);
    vec3 f = fresnel(mix(vec3(0.04),m.base,m.metallic),dot(view,h));
    vec3 diffuse = m.base * (1.0-m.metallic) * (1.0-f) / 3.141593;
    return intensity * nl * (diffuse + f * distribution * (0.5/max(0.00001,smith)));
}
