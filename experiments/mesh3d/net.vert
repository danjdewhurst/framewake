layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec3 colour;
layout(location=3) in float pressure;
layout(location=4) in vec2 uv;
layout(location=5) in uint stripe;
uniform mat4 uVP;
uniform vec4 uEye;
out vec2 st;
out vec3 tint;
out float weight;

void main() {
    float light = 0.52 + 0.48 * max(dot(normalize(normal), normalize(vec3(-0.6,1.0,0.4))),0.0);
    tint = mix(colour, vec3(1.0,0.71,0.18), smoothstep(0.04,0.62,pressure)) * light;
    if (stripe == 0x81000001u) tint *= 0.86;
    weight = pressure;
    st = uv;
    gl_Position = uVP * vec4(position-uEye.xyz,1.0);
}
