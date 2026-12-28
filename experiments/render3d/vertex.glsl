layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec2 texcoord;
uniform mat4 camera, model;
out vec3 n;
out vec2 uv;
void main() {
    gl_Position = camera * model * vec4(position, 1.0);
    n = transpose(inverse(mat3(model))) * normal;
    uv = texcoord;
}
