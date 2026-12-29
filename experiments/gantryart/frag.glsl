uniform vec4 uData[4];
in vec3 fromEye;
flat in vec3 tint;
in vec3 axis;
flat in int surface;
out vec4 pixel;

const vec3 haze = vec3(0.80,0.905,0.94);
const vec3 sun = vec3(-0.48,0.80,0.36);

#if defined(DECK_PACK) || defined(JUMP_SCENE)
uniform sampler2D uDeck;
in vec2 uv;
#endif

#ifdef DECK_PACK
// A visual reference plane. It has no depth or collision relationship
// to the support. Fade it out below the model and at grazing angles.
vec3 backdrop() {
    vec3 eye = uData[0].xyz;
    vec3 extent = uData[1].xyz;
    float h = eye.y+extent.y+0.035;
    vec2 pos = eye.xz+fromEye.xz*h/max(-fromEye.y,0.02);
    vec2 p = pos*5.0;
    vec2 footprint = max(fwidth(p),vec2(0.0001));
    vec2 dist = abs(fract(p+0.5)-0.5)/footprint;
    float grid = (1.0-smoothstep(0.0,1.0,min(dist.x,dist.y)))*
                 (1.0-smoothstep(0.20,0.55,max(footprint.x,footprint.y)));
    float floorFade = smoothstep(0.0,0.38,h)*smoothstep(0.03,0.33,-fromEye.y);
    float edge = length(uv*vec2(0.75,0.87));
    vec3 base = mix(vec3(0.86,0.94,0.93),vec3(0.63,0.78,0.80),smoothstep(0.0,1.4,edge));
    float lines = grid*(1.0-smoothstep(0.8,2.9,length(pos)));
    vec2 q = max(abs(pos)-extent.xz*0.85,vec2(0.0));
    float shade = exp(-32.0*dot(q,q));
    return base-(lines*vec3(0.087,0.080,0.078)+shade*vec3(0.21,0.18,0.16))*floorFade;
}
#endif

float cloud(vec2 pos) {
    vec2 p = vec2(fract(pos.x)-0.5,pos.y);
    float a = length((p-vec2(-0.12,0.0))*vec2(1.0,0.94))-0.102;
    float b = length((p-vec2(0.02,0.023))*vec2(1.0,0.94))-0.134;
    float c = length(p-vec2(0.14,0.016))-0.08;
    float d = length((p-vec2(0.21,-0.020))*vec2(0.70,1.25))-0.055;
    return max(min(min(a,b),min(c,d)),-0.047-p.y);
}

vec3 sky(vec3 ray) {
    float h = ray.y;
    vec3 base = mix(haze,vec3(0.38,0.70,0.93),smoothstep(-0.07,0.41,h));

    float angle = atan(ray.z,ray.x)*0.159155;
    float a = cloud(vec2(angle*5.0+0.31,h*1.7-0.225));
    float b = cloud(vec2(angle*8.0-0.03,h*2.1-0.169));
    float c = cloud(vec2(angle*3.0+0.77,h*1.7-0.452));
    float d = min(a,min(b,c));
    float shade = cloud(vec2(angle*5.0+0.34,h*1.7-0.26));
    shade = min(shade,cloud(vec2(angle*8.0+0.006,h*2.1-0.22)));
    shade = min(shade,cloud(vec2(angle*3.0+0.81,h*1.7-0.49)));
    vec3 cream = mix(vec3(1.0,0.99,0.93),vec3(0.88,0.945,0.966),smoothstep(-0.015,0.002,shade));
    return mix(base,cream,0.93*(1.0-smoothstep(-0.002,0.002,d)));
}

float line(float distanceToLine, float radius) {
    float w = max(0.0005,fwidth(distanceToLine)*0.6);
    return 1.0-smoothstep(radius-w,radius+w,abs(distanceToLine));
}

// A stencilled deck ID matches the inspector's support number.
float numeral(vec2 p, int id) {
    const int masks[10] = int[10](119,36,93,109,46,107,123,37,127,111);
    int mask = masks[id];
    int bit = abs(p.y)<0.48 ? 3 : (p.y>0.0 ? 0 : 6);
    float stroke = max(abs(p.x)-0.48,abs(p.y-round(p.y)));
    if ((mask & (1<<bit)) == 0) stroke = 1.0;
    bit = (p.x>0.0 ? 2 : 1) + (p.y>0.0 ? 0 : 3);
    if ((mask & (1<<bit)) != 0)
        stroke = min(stroke,max(abs(abs(p.x)-0.48),abs(abs(p.y)-0.50)-0.46));
    return 1.0-smoothstep(0.075,0.135,stroke);
}

vec3 deck() {
    vec2 p = fromEye.xz-axis.xz;
    vec2 extent = tint.xz;
    vec2 edge = extent-abs(p);
    float d = min(edge.x,edge.y);
    vec3 steel = vec3(0.10,0.25,0.28);
    vec3 amber = vec3(1.0,0.68,0.07);
    vec3 green = vec3(0.10,0.53,0.49);
    vec3 rail = tint.y<0.0 ? amber : green;
    vec2 panels = (extent-0.29)/max(round(extent/1.22),vec2(1.0));
    vec2 seam = abs(fract(p/panels+0.5)-0.5)*panels;
    float groove = min(seam.x,seam.y);
    float bolt = length(seam-0.078);
    vec3 paint = vec3(0.905,0.887,0.815);
    paint *= 1.0-0.28*line(groove,0.009)-0.44*line(bolt,0.021);
    paint *= 1.0-0.09*line(groove,0.03);
    vec2 dir = vec2(sqrt(max(0.0,1.0-axis.y*axis.y)),axis.y);
    vec2 q = p-vec2(extent.x-0.88,axis.y*(extent.y-1.08));
    vec2 arrow = vec2(dot(q,dir),dot(q,vec2(-dir.y,dir.x)));
    float chevron = line(abs(arrow.x+abs(arrow.y)*0.66)-0.172,0.078);
    if (abs(arrow.y)<0.52 && abs(tint.y)<15.0) paint = mix(paint,green,chevron);
    vec2 label = (p+extent-vec2(0.80,0.82)).yx*5.2;
    if (max(abs(label.y),abs(label.x))<1.6) {
        int id = int(abs(tint.y)+0.5);
        float ink = label.x<0.0 ? numeral(label+vec2(0.74,0.0),id/10) : numeral(label-vec2(0.74,0.0),id%10);
        paint = mix(paint,steel,ink*0.78);
    }
    float stripe = step(0.5,fract((p.x+p.y)*2.06));
    vec3 trim = max(edge.x,edge.y)<0.85 ? amber : rail;
    if (edge.x<0.25 && abs(p.y)<0.84) trim = mix(steel,amber,stripe);
    if (d<0.29) paint = d<0.24 ? trim : steel;
    if (d<0.041) paint = rail*1.18;
    if (length(edge-0.145)<0.057) paint = steel;
    // A vertical landing mark stays under the feet during flight. The
    // sun casts the body shadow away from this point, onto this deck only.
    vec3 rel = fromEye-uData[1].xyz;
    float height = -rel.y;
    if (height>=-0.02) {
        float contact = (1.0-smoothstep(0.22,0.60,length(rel.xz)))*0.36;
        vec2 delta = rel.xz + sun.xz*height/sun.y;
        float along = clamp(-dot(delta,sun.xz)/dot(sun.xz,sun.xz),0.0,1.79);
        float shadow = 1.0-smoothstep(0.23,0.39+height*0.055,length(delta+along*sun.xz));
        paint = mix(paint,paint*vec3(0.48,0.60,0.70),shadow*max(0.0,1.0-height*0.19));
        paint *= 1.0-contact;
    }
    return paint;
}

void main() {
    if (surface == 1) {
#ifdef JUMP_SCENE
        if (uData[1].w < 0.0) {
            float fade = clamp(length(fromEye)-1.0,0.0,1.0);
            pixel = vec4(mix(vec3(0.12,0.18,0.245),vec3(0.06,0.092,0.146),fade),1.0);
            return;
        }
#endif
#ifdef DECK_PACK
        pixel = vec4(backdrop(),1.0);
#else
        pixel = vec4(sky(normalize(fromEye)),1.0);
#endif
        return;
    }
    // Anchor the fog and procedural textures to the course. Positions
    // in the camera and contact calculations stay relative to the eye.
    vec3 world = fromEye+uData[0].xyz;
    vec3 view = -fromEye;
    float distanceToEye = length(view);
    vec3 n = surface == 3 ? vec3(0.0,1.0,0.0) : axis;
    vec3 col = tint;
#ifdef JUMP_SCENE
    if (surface == 11) {
        // Quarter-metre grid on the two varying axes of a solid face.
        vec3 a = abs(n);
        vec2 p = 4.0*(a.x>0.5 ? world.zy : a.y>0.5 ? world.xz : world.xy);
        vec2 footprint = max(fwidth(p),vec2(0.0001));
        vec2 d = abs(fract(p+0.5)-0.5)/footprint;
        float stripe = (1.0-smoothstep(0.2,0.9,min(d.x,d.y)))*
                       (1.0-smoothstep(0.18,0.50,max(footprint.x,footprint.y)));
        vec3 face = col*(0.66+0.36*n.y-0.18*n.x);
        pixel = vec4(mix(face,vec3(1.0),0.16*stripe),1.0);
        return;
    }
#endif
#if defined(DECK_PACK) || defined(JUMP_SCENE)
    if (surface == 10) col = texture(uDeck,uv).rgb;
#endif
    if (surface == 3) col = deck();
    if (surface == 4) {
        float rib = fract((world.x+world.z)*1.66);
        float band = fract(world.y/4.0);
        if (rib<0.37) col *= 0.68;
        if (band<0.074) col = vec3(0.05,0.12,0.17);
        if (band<0.022) col = vec3(0.32,0.56,0.57);
    }
    if (surface == 9) {
        float x = world.x+world.z;
        float h = fract(world.y/2.8);
        float pane = fract(x/1.35);
        if (h<0.38 && pane<0.89) col *= vec3(0.46,0.57,0.71);
        if (h<0.06) col *= 1.38;
        if (fract(x/5.4)<0.037) col *= 0.56;
    }
    if (surface == 6 && fract(2.3*(world.x+world.y+world.z))<0.45) col = vec3(0.095,0.12,0.17);
    float light = max(dot(n,sun),0.0);
    vec3 fill = vec3(0.57,0.68,0.79)+n.y*0.12;
    col *= fill+light*vec3(0.48,0.36,0.16);
    if (surface == 2) col = tint;
    if (surface == 7) {
        col *= vec3(1.23,1.15,1.07);
        if (tint.b>0.97) col = tint;
    }
    if (surface == 8) {
        float fresnel = 1.0-abs(dot(n,view/distanceToEye));
        float glow = min(1.0,0.65*fresnel+0.95*col.r+0.19*n.y);
        col = mix(vec3(0.285,0.16,0.78),vec3(0.15,1.0,1.0),glow);
        if (fract(world.y*13.0+uData[0].w*1.3)>0.90) col += 0.14;
    }
    if (surface == 5) {
        float r = length(axis.xy);
        float flare = max(0.0,1.0-r);
        pixel = vec4(tint*0.84*flare*flare*(1.0-smoothstep(22.0,58.0,distanceToEye)),0.0);
        return;
    }
    float fog = max(0.0,distanceToEye-12.0)*0.0155;
    if (surface == 9) fog += 0.13;
    fog += max(-world.y-2.0,0.0)*0.078;
    pixel = vec4(mix(col,haze,1.0-exp(-fog*fog*1.56)),1.0);
}
