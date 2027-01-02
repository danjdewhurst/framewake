uniform vec4 uData[4];
in vec3 world;
in vec3 axis;
in vec3 albedo;
flat in int surface;
out vec4 pixel;

// A foot darkens the ground below it until it is a hand above.
float contact(vec3 foot) {
    float gap = max(foot.y - 0.08 - world.y, 0.0);
    float d = length((world.xz-foot.xz)*vec2(0.8,1.25));
    return (1.0-smoothstep(0.02,0.16+0.5*gap,d))*(1.0-smoothstep(0.0,0.45,gap));
}

void main() {
    vec3 n = normalize(axis);
    vec3 eye = uData[0].xyz;
    vec3 base = albedo*albedo;
    if (surface == 1 || surface == 3) { pixel = vec4(albedo,1.0); return; }
    if (surface == 4) { pixel = vec4(sqrt(base+0.03),1.0); return; }
    float gloss = 0.0;
    if (surface == 2) {
        gloss = 1.0;
        n = normalize(n+0.1*vec3(sin(world.z*9.0+uData[0].w*1.7),0.0,cos(world.z*13.0-uData[0].w*1.3)));
    } else if (n.y > 0.9 && world.y < 0.05) {
        // Stones, half a metre by a quarter, every other row moved.
        vec2 p = world.xz*vec2(2.0,4.0);
        p.x += 0.5*mod(floor(p.y),2.0);
        vec2 width = max(fwidth(world.xz)*vec2(2.0,4.0),vec2(0.0001));
        vec2 d = (0.5-abs(fract(p)-0.5))/width;
        float joint = 1.0-smoothstep(0.6,2.0,min(d.x,d.y));
        float tone = fract(sin(dot(floor(p),vec2(12.99,78.23)))*437.58);
        base *= (0.88+0.2*tone)*(1.0-0.38*joint*(1.0-smoothstep(0.1,0.5,max(width.x,width.y))));
        float shade = max(contact(uData[2].xyz),contact(uData[3].xyz));
        vec2 middle = world.xz-0.5*(uData[2].xz+uData[3].xz);
        shade = max(shade,0.45*(1.0-smoothstep(0.05,0.5,length(middle*vec2(1.0,1.5)))));
        base *= 1.0-0.72*shade;
    }
    vec3 moon = normalize(vec3(-0.35,0.62,0.7));
    vec3 lit = base*(vec3(0.17,0.21,0.3)*(0.75+0.25*n.y)+max(dot(n,moon),0.0)*vec3(0.36,0.42,0.56));
    for (int i=0; i<4; i++) {
        // The same places as LAMPS in street.blood.
        vec3 way = vec3(-7.5+5.0*float(i),2.55,-0.95)-world;
        float far = dot(way,way);
        vec3 l = way/sqrt(far);
        float wrap = max((dot(n,l)+0.25)/1.25,0.0);
        vec3 warm = uData[1][i]*vec3(1.0,0.58,0.22)*4.4/(0.6+far);
        lit += base*warm*wrap;
        if (gloss > 0.0) lit += warm*0.5*pow(max(dot(reflect(-l,n),normalize(eye-world)),0.0),24.0);
    }
    lit = mix(lit,vec3(0.011,0.02,0.045),smoothstep(7.0,22.0,distance(eye,world)));
    pixel = vec4(sqrt(lit/(1.0+0.35*lit)),1.0);
}
