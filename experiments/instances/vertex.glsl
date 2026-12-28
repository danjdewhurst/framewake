layout(location=0) in vec2 local;
layout(location=1) in vec4 tile;
flat out vec2 identity;
void main() {
    // Fixed 1600 x 1600 viewport. Both inputs are in pixel coordinates.
    gl_Position = vec4((tile.xy + local) / 800.0 - 1.0, 0.0, 1.0);
    identity = tile.zw / 255.0;
}
