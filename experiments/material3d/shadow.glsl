#ifdef LAMP
uniform highp sampler2DShadow uDepth;
uniform mat4 uLampVP;
uniform vec4 uLamp[2];

// xy is the direction on the square projection. The 43-degree cone leaves
// room for all four bilinear comparison taps inside the texture.
float beam(vec3 point) {
    vec3 delta = point - uLamp[0].xyz;
    vec4 clip = uLampVP * vec4(delta,1.0);
    if (clip.w<=0.0 || any(greaterThan(abs(clip.xyz),vec3(clip.w)))) return 0.0;
    float cone = smoothstep(0.731354,0.848048,dot(normalize(delta),uLamp[1].xyz));
    if (cone<=0.0) return 0.0;
    vec3 q = 0.5 + 0.5 * clip.xyz / clip.w;
    // Bias is applied in the depth pass according to the caster slope.
    vec2 d = vec2(0.75,-0.75)/vec2(textureSize(uDepth,0));
    float sum = texture(uDepth,vec3(q.xy+d.xx,q.z))
              + texture(uDepth,vec3(q.xy+d.xy,q.z))
              + texture(uDepth,vec3(q.xy+d.yx,q.z))
              + texture(uDepth,vec3(q.xy+d.yy,q.z));
    return cone * 0.25 * sum;
}
#endif

vec3 spotlight(Finish finish, vec3 point, vec3 eyeRay) {
#ifdef LAMP
    float visibility = beam(point);
    if (visibility>0.0) {
        vec3 light = uLamp[0].xyz-point;
        vec3 intensity = vec3(360.0,640.0,840.0) / max(1.0,dot(light,light));
        return visibility * directLight(finish,-eyeRay,normalize(light),intensity);
    }
#endif
    return vec3(0.0);
}
