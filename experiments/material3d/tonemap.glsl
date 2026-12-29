vec3 displayRGB(vec3 light) {
    light = max(light,vec3(0.0));
    // Keep low radiances linear and roll off the key light above middle grey.
    vec3 shoulder = max(vec3(0.0),light - 0.48);
    vec3 rgb = min(light,vec3(0.48)) + shoulder / (1.0 + shoulder/0.52);
    return mix(rgb * 12.92, 1.055 * pow(rgb,vec3(1.0/2.4)) - 0.055,greaterThan(rgb,vec3(0.0031308)));
}
