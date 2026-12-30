in vec2 st;
in vec3 tint;
in float weight;
out vec4 pixel;

void main() {
    vec2 cell = 12.0 * st;
    vec2 edge = abs(fract(cell+0.5)-0.5) / max(fwidth(cell),vec2(0.0001));
    float thread = 1.0-smoothstep(0.35,1.1,min(edge.x,edge.y));
    vec2 margin = min(st,1.0-st);
    float rim = 1.0-smoothstep(0.005,0.012,min(margin.x,margin.y));
    float line = max(thread,rim);
    float alpha = mix(0.38+0.30*weight,0.94,line);
    vec3 net = mix(vec3(0.012,0.135,0.23),tint,max(line,0.85*weight));
    pixel = vec4(net*alpha,alpha);
}
