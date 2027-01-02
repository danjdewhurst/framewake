layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec3 colour;
layout(location=3) in float material;
uniform mat4 uVP;
uniform vec4 uData[4];
out vec3 world;
out vec3 axis;
out vec3 albedo;
flat out int surface;

void main() {
    world = position + uData[0].xyz;
    axis = normal;
    surface = int(material);
    albedo = colour;
    gl_Position = uVP * vec4(position, 1.0);
    // Sockets show through the body, in the right order among themselves.
    if (surface == 3) gl_Position.z = 0.02*gl_Position.z - 0.98*gl_Position.w;
}
