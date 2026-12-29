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
#ifdef DECK_PACK
uniform bool uBackdrop;
#endif
#if defined(DECK_PACK) || defined(JUMP_SCENE)
out vec2 uv;
#endif

void main() {
    vec3 right = uData[3].xyz;
    vec3 up = cross(right,uData[2].xyz);
#ifdef DECK_PACK
    if (uBackdrop) {
        // Keep the grid behind the fitted unit sphere but below the clear
        // depth even when WebGL rounds to a 16-bit depth buffer.
        vec2 p = vec2(gl_VertexID == 1 ? 3.0 : -1.0,gl_VertexID == 2 ? 3.0 : -1.0);
        gl_Position = vec4(p,0.999,1.0);
        fromEye = uData[2].xyz + (p.x*uData[3].w*right+p.y*up)/uData[2].w;
        surface = 1;
        uv = p;
        tint = axis = vec3(0.0);
        return;
    }
#endif
#if defined(DECK_PACK) || defined(JUMP_SCENE)
    uv = colour.xy;
#endif
    surface = int(material);
    fromEye = position;
    tint = colour;
    axis = normal;
    if (surface == 1) {
#ifdef JUMP_SCENE
        // The paired cameras have no horizontal or vertical lens shift.
        fromEye = uData[2].xyz + (position.x*uData[3].w*right + position.y*up)/uData[2].w;
        gl_Position = vec4(position.xy,0.99998,1.0);
#else
        fromEye = uData[2].xyz + ((position.x+0.12)*uData[3].w*right + (position.y+0.34)*up)/uData[2].w;
        gl_Position = vec4(position.xy,0.999999,1.0);
#endif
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
