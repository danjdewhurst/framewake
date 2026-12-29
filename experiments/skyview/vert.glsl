layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec3 colour;
layout(location=3) in float material;
uniform mat4 uVP;
uniform vec4 uData[4];

out vec3 relative;
flat out vec3 axis;
flat out vec3 tint;
flat out int surface;

void main() {
    surface = int(material);
    tint = colour;
    axis = normalize(normal);
    if (surface == 1) {
        vec3 right = uData[3].xyz;
        vec3 up = cross(right,uData[2].xyz);
        relative = uData[2].xyz + (right * position.x * uData[3].w + up * position.y) / uData[2].w;
        gl_Position = vec4(position.xy,0.99996,1.0);
    } else {
        relative = position;
        gl_Position = uVP * vec4(position,1.0);
    }
}
