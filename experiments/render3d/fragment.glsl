in vec3 n;
in vec2 uv;
uniform sampler2D runway;
uniform vec4 tint;
uniform vec3 sun;
out vec4 pixel;

void main() {
    vec3 colour = tint.rgb;
    if (tint.a > 0.5) colour *= texture(runway, uv).rgb;
    // Linear diffuse lighting with blue ambient fill. The page and window
    // both expect display RGB in an ordinary non-sRGB colour buffer.
    float d = max(dot(normalize(n), normalize(sun)), 0.0);
    vec3 light = vec3(0.37, 0.43, 0.58) + vec3(0.82, 0.73, 0.60) * d;
    pixel = vec4(tint.a < 0.0 ? colour : colour * sqrt(light), 1.0);
}
