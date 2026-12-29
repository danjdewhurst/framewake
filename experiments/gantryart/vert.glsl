layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec3 colour;
layout(location=3) in float material;
uniform mat4 uVP;
uniform vec4 uData[4];

out vec3 fromEye;
flat out vec3 tint;
out vec3 axis;
flat out int surface;

void main() {
    vec3 right = uData[3].xyz;
    vec3 up = cross(right,uData[2].xyz);
    surface = int(material);
    fromEye = position;
    tint = colour;
    axis = normal;
    if (surface == 1) {
        fromEye = uData[2].xyz + ((position.x+0.12)*uData[3].w*right + (position.y+0.34)*up)/uData[2].w;
        gl_Position = vec4(position.xy,0.999999,1.0);
    } else {
        if (surface == 5) {
            axis = position-normal;
            fromEye = normal + right*axis.x + up*axis.y;
        } else if (surface != 3) {
            axis = normalize(normal);
        }
        gl_Position = uVP*vec4(fromEye,1.0);
    }
}
