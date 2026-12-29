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

// HUD units map to whole framebuffer pixels. The pointer uses this same
// layout, even between a resize event and presentation of the next frame.
typedef struct { int w,h,scale,left,right,base; } Layout;
static Layout layout(int width, int height) {
    int scale = width/460 < height/280 ? width/460 : height/280;
    if (scale < 1) scale = 1;
    int base=height/scale-58;
    return (Layout){width/scale,height/scale,scale,127,width/scale-21,base>0?base:1};
}

static const char *const result[] = {"PLAYABLE","FELL","VENT HIT","DELIVERED"};
static const char *const jump[] = {"NONE","LAUNCHED","BUFFER USED","REJECTED"};

static void inspector(int x, int y, const int *v, int can_hold) {
    rect(x,y,172,181,NAVY);
    rect(x,y,2,181,TEAL);
    x+=9;
    y+=6;
    label(x,y,TEAL,"INSPECT / BOUNDARY %05d",v[0]);
    rect(x,y+11,154,1,LINE);
    if (v[0]) {
        label(x,y+16,SOFT,"SUPPORT    %02d > %02d",v[34],v[15]);
        if (v[48]) label(x+116,y+16,CORAL,"OFF");
        label(x,y+26,IVORY,"INPUT %05d %c%c%c%c %s %s",v[0]-1,
              v[31]&1?'W':'-',v[31]&4?'A':'-',v[31]&2?'S':'-',v[31]&8?'D':'-',
              v[31]&32?"RUN":"---",v[31]&16?"JUMP":"----");
        label(x,y+36,v[33]==3?CORAL:TEAL,"JUMP  %s",jump[v[33]]);
        if (v[33]==3) label(x,y+46,CORAL,"NO SUPPORT / NO GRACE");
        else label(x,y+46,SOFT,"ELIGIBLE  %s",v[32]?"YES":"NO");
        label(x,y+56,IVORY,"GRACE %d>%d    BUFFER %d>%d",v[35],v[36],v[37],v[38]);
    } else {
        label(x,y+16,SOFT,"SUPPORT NOW %02d",v[15]);
        label(x,y+36,SOFT,"SPAWN / NO INPUT YET");
    }
    if (can_hold) {
        rect(x+113,y+14,41,11,LEMON);
        label(x+116,y+16,DARK,"H HOLD");
    }
    y+=5;
    rect(x,y+63,154,1,LINE);
    label(x,y+69,SOFT,"UNITS      X      Y     Z");
    label(x,y+80,IVORY,"WANT %6d %6d %5d",v[39],v[40],v[41]);
    label(x,y+91,IVORY,"MOVE %6d %6d %5d",v[42],v[43],v[44]);
    label(x,y+102,IVORY,"M/S  %6.2f %6.2f %5.2f",v[45]/36000.,v[46]/36000.,v[47]/36000.);
    label(x,y+113,SOFT,"HITS %02d/%02d  %02d/%02d %02d/%02d",v[53],v[54],v[55],v[56],v[57],v[58]);
    rect(x,y+125,154,1,LINE);
    label(x,y+131,TEAL,"BASE %d  %-9s %05d",v[50],result[v[59]],v[49]);
    if (v[27]) {
        label(x,y+142,LEMON,"TEST %d  %-9s %05d",v[26],result[v[60]],v[24]);
        if (v[28]>=0) label(x,y+153,IVORY,"F FIRST DIFFERENCE %05d",v[28]);
        else label(x,y+153,IVORY,"NO DIFFERENCE");
    } else {
        if (v[30]>=0) label(x,y+142,IVORY,"L LAST SUPPORT     %05d",v[30]);
        if (v[29]>=0) label(x,y+153,CORAL,"J REJECTED JUMP    %05d",v[29]);
        else label(x,y+153,IVORY,"NO REJECTED JUMP");
    }
}

static int mark(Layout s, int at, int end) {
    return s.left + (end ? ((int64_t)(s.right-s.left)*at+end/2)/end : 0);
}

static void transport(Layout s, const int *v, int playing, const char *job, int completed) {
    int y=s.base, end=v[24], at=mark(s,v[0],end);
    rect(0,y,s.w,s.h-y+1,DARK);
    rect(0,y,s.w,1,TEAL);
    rect(16,y+5,16,14,LEMON);
    if (playing) {
        rect(21,y+8,2,8,DARK);
        rect(25,y+8,2,8,DARK);
    } else for (int i=0; i<5; i++) rect(21+i,y+8+i,1,9-i*2,DARK);
    label(39,y+9,IVORY,"%05d / %05d",v[0],end);
    rect(s.left,y+10,s.right-s.left,3,LINE);
    rect(s.left,y+10,at-s.left,3,TEAL);
    for (int i=0; i<=20; i++) rect(mark(s,i,20),y+14,1,i%5?2:4,SOFT);
    int last=v[27]?v[52]:v[30], denied=v[27]?v[51]:v[29];
    if (last>=0 && last<=end) rect(mark(s,last,end)-1,y+6,3,7,TEAL);
    if (denied>=0 && denied<=end) rect(mark(s,denied,end)-1,y+6,3,7,CORAL);
    if (v[28]>=0 && v[28]<=end) rect(mark(s,v[28],end)-1,y+5,3,5,LEMON);
    rect(at-2,y+6,5,11,IVORY);
    rect(at-1,y+7,3,9,LEMON);
    if (job) {
        label(18,y+24,LEMON,"%s / %05d CONTROLS REPLAYED",job,completed);
        label(18,y+36,IVORY,"ESC CANCEL   SHOWING PREVIOUS SELECTION");
        return;
    }
    label(18,y+24,TEAL,"P PLAY/PAUSE   {} STEP   L SUPPORT   J MISS   F DIFF   I INSPECT");
    label(18,y+36,IVORY,v[27]?"K KEEP   BACKSPACE DISCARD   HOME/END SEEK   F5 SAVE":
        v[62]?"R NEW RUN   G DEMO   HOME/END SEEK   F5 SAVE   F9 OPEN":
        "R NEW RUN   C TAKE CONTROL   G DEMO   HOME/END SEEK   F5 SAVE   F9 OPEN");
}

static int hud(int width, int height, const int *v, int playing, int live,
               int inspect, const char *notice, const char *job, int completed,
               int can_hold, const uint32_t *hold) {
    Layout s=layout(width,height);
    used=0;
    rect(10,10,205,25,NAVY);
    for (int i=0;i<3;i++) rect(17+i*4,17,3,11-i*3,LEMON);
    label(35,19,IVORY,"GANTRY");
    rect(78,16,1,13,LINE);
    label(87,19,v[27]?LEMON:TEAL,"%s",v[27]?"TRIAL":live?"LIVE":"ORIGINAL");
    label(144,19,v[2]==1||v[2]==2?CORAL:IVORY,"%s",
          v[2]?result[v[2]]:playing?live?"RECORDING":"REPLAY":"PAUSED");
    rect(s.w-154,10,144,25,NAVY);
    int cells=0;
    for (int i=0;i<5;i++) {
        int x=s.w-146+13*i, on=v[1]&(1<<i);
        rect(x+2,16,5,2,on?LEMON:SOFT);
        rect(x,18,9,11,on?LEMON:SOFT);
        rect(x+1,19,7,9,DARK);
        if (on) { rect(x+2,20,5,7,LEMON); cells++; }
    }
    label(s.w-75,19,LEMON,"CELLS %d/5",cells);
    rect(10,39,205,18,NAVY);
    label(17,45,LEMON,"GRACE %d",v[26]);
    label(72,45,IVORY,job?"PLEASE WAIT":v[61]?"MANUAL TRIAL":"[ ] TRY A NEW RULE");
    if (inspect) inspector(s.w-182,39,v,can_hold);
    if (hold) {
        rect(10,61,205,19,NAVY);
        label(17,67,LEMON,"DECK %02u HELD / BOUNDARY %05u",hold[1],hold[0]);
    }
    if (notice) {
        int y=hold?84:61;
        rect(10,y,205,19,DARK);
        label(17,y+6,LEMON,"%s",notice);
    }
    if (v[62]) {
        rect(10,s.base-28,145,18,NAVY);
        label(17,s.base-22,TEAL,"GSCN SCENE / %02d BODIES",v[63]);
    } else if (!job) {
        rect(10,s.base-28,s.w>=560?218:176,18,NAVY);
        label(17,s.base-22,IVORY,s.w>=560?"WASD MOVE   SHIFT RUN   SPACE JUMP":
          "WASD  SHIFT RUN  SPACE JUMP");
    }
    transport(s,v,playing,job,completed);
    if (!job && s.w>=560) {
        rect(s.w-99,s.base+23,1,21,LINE);
        label(s.w-85,s.base+24,SOFT,"DRAG ORBIT");
        label(s.w-85,s.base+36,SOFT,"WHEEL ZOOM");
    }
    if (used > (int)(sizeof quads/sizeof *quads)) return 0;
    glDisable(DEPTH_TEST);
    glUseProgram(overlay);
    glUniform4f(screen,2.f*s.scale/width,-2.f*s.scale/height,-1,1);
    glBindVertexArray(hud_vao);
    glBindBuffer(ARRAY,hud_vbo);
    glBufferData(ARRAY,used*sizeof(Quad),quads,STREAM_DRAW);
    glDrawArraysInstanced(TRIANGLES,0,6,used);
    return !glGetError();
}
