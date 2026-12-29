// One instanced draw for both panels and 5x7 type. Each instance carries
// eight bytes of row masks in little-endian order (Linux x86-64).
#include <stdarg.h>
#include <string.h>

static const uint8_t font[128][8] = {
    ['A']={14,17,17,31,17,17,17}, ['B']={30,17,17,30,17,17,30},
    ['C']={15,16,16,16,16,16,15}, ['D']={30,17,17,17,17,17,30},
    ['E']={31,16,16,30,16,16,31}, ['F']={31,16,16,30,16,16,16},
    ['G']={15,16,16,23,17,17,15}, ['H']={17,17,17,31,17,17,17},
    ['I']={14,4,4,4,4,4,14},      ['J']={7,2,2,2,2,18,12},
    ['K']={17,18,20,24,20,18,17}, ['L']={16,16,16,16,16,16,31},
    ['M']={17,27,21,21,17,17,17}, ['N']={17,25,25,21,19,19,17},
    ['O']={14,17,17,17,17,17,14}, ['P']={30,17,17,30,16,16,16},
    ['Q']={14,17,17,17,21,18,13}, ['R']={30,17,17,30,20,18,17},
    ['S']={15,16,16,14,1,1,30},   ['T']={31,4,4,4,4,4,4},
    ['U']={17,17,17,17,17,17,14}, ['V']={17,17,17,17,17,10,4},
    ['W']={17,17,17,21,21,21,10}, ['X']={17,17,10,4,10,17,17},
    ['Y']={17,17,10,4,4,4,4},     ['Z']={31,1,2,4,8,16,31},
    ['0']={14,17,19,21,25,17,14}, ['1']={4,12,4,4,4,4,14},
    ['2']={14,17,1,2,4,8,31},     ['3']={30,1,1,14,1,1,30},
    ['4']={2,6,10,18,31,2,2},     ['5']={31,16,16,30,1,1,30},
    ['6']={14,16,16,30,17,17,14}, ['7']={31,1,2,4,8,8,8},
    ['8']={14,17,17,14,17,17,14}, ['9']={14,17,17,15,1,1,14},
    ['{']={0,4,8,31,8,4,0},       ['}']={0,4,2,31,2,4,0},
    ['[']={14,8,8,8,8,8,14},      [']']={14,2,2,2,2,2,14},
    ['>']={0,8,4,2,4,8,0},        ['<']={0,2,4,8,4,2,0},
    ['/']={1,1,2,4,8,16,16},      ['+']={0,4,4,31,4,4,0},
    ['-']={0,0,0,31},             ['.']={0,0,0,0,0,6,6},
    [':']={0,4,4,0,4,4,0},        ['|']={4,4,4,4,4,4,4},
};

typedef struct { float box[4]; uint8_t rgba[4], rows[8]; } Quad;
static Quad quads[1024];
static int used;
static U overlay, hud_vao, hud_vbo;
static int screen;

static int create_hud(void) {
    overlay = compile(
        "#version 330 core\n"
        "layout(location=0) in vec4 box; layout(location=1) in vec4 tint;"
        "layout(location=2) in uvec2 mask; uniform vec4 screen;"
        "out vec2 uv; flat out uvec2 bits; flat out vec4 color;"
        "void main(){"
        "  int i=int[6](0,1,2,2,1,3)[gl_VertexID];"
        "  uv=vec2(i&1,i>>1); bits=mask; color=vec4(tint.rgb*tint.a,tint.a);"
        "  gl_Position=vec4((box.xy+uv*box.zw)*screen.xy+screen.zw,0,1);"
        "}",
        "#version 330 core\n"
        "in vec2 uv; flat in uvec2 bits; flat in vec4 color; out vec4 pixel;"
        "void main(){"
        "  ivec2 p=clamp(ivec2(uv*vec2(5,7)),ivec2(0),ivec2(4,6));"
        "  if((bits[p.y/4] & (1u << (8*(p.y%4)+4-p.x)))==0u) discard;"
        "  pixel=color;"
        "}");
    if (!overlay || (screen = glGetUniformLocation(overlay,"screen")) < 0) return 0;
    glGenVertexArrays(1,&hud_vao);
    glBindVertexArray(hud_vao);
    glGenBuffers(1,&hud_vbo);
    glBindBuffer(ARRAY,hud_vbo);
    glVertexAttribPointer(0,4,FLOAT,0,sizeof(Quad),NULL);
    glVertexAttribPointer(1,4,UNSIGNED_BYTE,1,sizeof(Quad),(void *)offsetof(Quad,rgba));
    glVertexAttribIPointer(2,2,UNSIGNED_INT,sizeof(Quad),(void *)offsetof(Quad,rows));
    for (U i=0; i<3; i++) {
        glEnableVertexAttribArray(i);
        glVertexAttribDivisor(i,1);
    }
    return !glGetError();
}

static void quad(int x, int y, int w, int h, U color, const uint8_t *mask) {
    if (used >= (int)(sizeof quads/sizeof *quads)) { used++; return; }
    Quad *q = &quads[used++];
    *q = (Quad){{x,y,w,h},{color>>24,color>>16,color>>8,color},{0}};
    if (mask) memcpy(q->rows,mask,8);
    else memset(q->rows,255,8);
}

static void rect(int x, int y, int w, int h, U color) {
    quad(x,y,w,h,color,NULL);
}

static void label(int x, int y, U color, const char *fmt, ...) {
    char buf[96];
    va_list args;
    va_start(args,fmt);
    vsnprintf(buf,sizeof buf,fmt,args);
    va_end(args);
    for (int i=0; buf[i]; i++) if (buf[i]!=' ')
        quad(x+i*6,y,5,7,color,font[(unsigned char)buf[i]]);
}

#define NAVY   0x0b1c31f5u
#define DARK   0x0b1c31ffu
#define LINE   0x385269ffu
#define IVORY  0xfffae8ffu
#define SOFT   0xb4cdddffu
#define TEAL   0x58ecd0ffu
#define LEMON  0xffdf62ffu
#define CORAL  0xff9277ffu

static int draw_hud(int width, int height, int scale) {
    if (used > (int)(sizeof quads/sizeof *quads)) return 0;
    glDisable(DEPTH_TEST);
    glUseProgram(overlay);
    glUniform4f(screen,2.f*scale/width,-2.f*scale/height,-1,1);
    glBindVertexArray(hud_vao);
    glBindBuffer(ARRAY,hud_vbo);
    glBufferData(ARRAY,used*sizeof(Quad),quads,STREAM_DRAW);
    glDrawArraysInstanced(TRIANGLES,0,6,used);
    return !glGetError();
}
