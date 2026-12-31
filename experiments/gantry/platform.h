// The SDL2 and libGL runtime subsets shared by the 3D hosts on Linux x86-64.
// Link by soname so that the isolated experiment needs no development SDK.
#include <stdio.h>
#include <stddef.h>
#include <stdint.h>

typedef unsigned U;
typedef union {
    uint64_t alignment;
    U type;
    struct { U type, time, id; uint8_t state, repeat, pad[2]; int scan; } key;
    struct { U type, time, id; char value[32]; } text;
    struct { U type, time, id, which; uint8_t button, state, clicks, pad; int x, y; } mouse;
    struct { U type, time, id; uint8_t event; } window;
    struct { U type, time, id, which, buttons; int x, y, dx, dy; } motion;
    struct { U type, time, id, which; int x, y; U flipped; } wheel;
    struct { U type, time; char *file; U id; } drop;
    uint8_t bytes[56];
} Event;
_Static_assert(sizeof(Event) == 56 && offsetof(Event,key.scan) == 16 && offsetof(Event,drop.file) == 8 &&
               offsetof(Event,text.value) == 12 && offsetof(Event,mouse.x) == 20 && offsetof(Event,motion.dx) == 28 &&
               offsetof(Event,wheel.y) == 20 && offsetof(Event,window.event) == 12, "unexpected SDL2 ABI");
enum { SDL_VIDEO=32, OPENGL=2, RESIZABLE=32, MINIMIZED=64, HIGHDPI=8192, CENTERED=0x2fff0000,
       GL_RED_SIZE=0, GL_GREEN_SIZE=1, GL_BLUE_SIZE=2, GL_DEPTH_SIZE=6,
       GL_MAJOR=17, GL_MINOR=18, GL_PROFILE=21, CORE=1,
       QUIT=256, WINDOW=512, FOCUS_LOST=13, KEYDOWN=768, KEYUP, TEXTINPUT=771, MOTION=1024,
       MOUSEDOWN, MOUSEUP, WHEEL };
enum { A=4, C=6, D, KEY_E=8, F=9, G, H, I=12, J, K, L, M, P=19, KEY_Q=20, R=21, S, W=26,
       KEY_1=30, KEY_2, KEY_3, KEY_4, ENTER=40, ESC, BACKSPACE, TAB, SPACE, LBRACKET=47, RBRACKET,
       F5=62, F6, F8=65, F9, F10,
       HOME=74, END=77, RIGHT=79, LEFT, DOWN, UP, KP_ENTER=88, LSHIFT=225, RSHIFT=229 };
int SDL_Init(U);
void SDL_StartTextInput(void);
int SDL_IsTextInputActive(void);
const char *SDL_GetError(void);
int SDL_GL_SetAttribute(int,int);
void *SDL_CreateWindow(const char *,int,int,int,int,U);
void *SDL_GL_CreateContext(void *);
void *SDL_GL_GetCurrentContext(void);
int SDL_GL_MakeCurrent(void *,void *);
void SDL_GL_GetDrawableSize(void *,int *,int *);
int SDL_GL_SetSwapInterval(int);
void SDL_GL_SwapWindow(void *);
U SDL_GetWindowFlags(void *);
void SDL_SetWindowMinimumSize(void *,int,int);
void SDL_SetWindowSize(void *,int,int);
int SDL_PushEvent(Event *);
void SDL_GetWindowSize(void *,int *,int *);
void SDL_GL_DeleteContext(void *);
void SDL_DestroyWindow(void *);
void SDL_Quit(void);
int SDL_PollEvent(Event *);
uint64_t SDL_GetTicks64(void);
uint64_t SDL_GetPerformanceCounter(void);
uint64_t SDL_GetPerformanceFrequency(void);
void SDL_Delay(U);

enum { VERTEX=0x8b31, FRAGMENT=0x8b30, COMPILED=0x8b81, LINKED=0x8b82,
       ARRAY=0x8892, STREAM_DRAW=0x88e0, FLOAT=0x1406,
       UNSIGNED_INT=0x1405, UNSIGNED_BYTE=0x1401, RGBA=0x1908,
       BLEND=0xbe2, ONE=1, ONE_MINUS_SRC_ALPHA=0x303, DEPTH_TEST=0xb71,
       TRIANGLES=4, COLOR=0x4000, DEPTH=0x100, RENDERER=0x1f01 };
enum { MAJOR_VERSION=0x821b, MINOR_VERSION=0x821c, PROFILE_MASK=0x9126, CORE_PROFILE_BIT=1,
       DOUBLEBUFFER=0x0c32, FRAMEBUFFER=0x8d40, FRONT_LEFT=0x400, BACK_LEFT=0x402,
       DEFAULT_DEPTH=0x1801, COMPONENT_TYPE=0x8211, UNSIGNED_NORMALIZED=0x8c17, RED_SIZE=0x8212,
       GREEN_SIZE=0x8213, BLUE_SIZE=0x8214, DEPTH_SIZE=0x8216 };
void glGetIntegerv(U,int *);
void glGetFramebufferAttachmentParameteriv(U,U,U,int *);
U glCreateShader(U);
void glShaderSource(U,int,const char *const *,const int *);
void glCompileShader(U);
void glGetShaderiv(U,U,int *);
void glGetShaderInfoLog(U,int,int *,char *);
void glDeleteShader(U);
U glCreateProgram(void);
void glAttachShader(U,U);
void glLinkProgram(U);
void glGetProgramiv(U,U,int *);
void glGetProgramInfoLog(U,int,int *,char *);
void glUseProgram(U);
int glGetUniformLocation(U,const char *);
void glDeleteProgram(U);
void glGenBuffers(int,U *);
void glBindBuffer(U,U);
void glBufferData(U,ptrdiff_t,const void *,U);
void glDeleteBuffers(int,const U *);
void glGenVertexArrays(int,U *);
void glBindVertexArray(U);
void glEnableVertexAttribArray(U);
void glVertexAttribPointer(U,int,U,uint8_t,int,const void *);
void glDeleteVertexArrays(int,const U *);
void glVertexAttribIPointer(U,int,U,int,const void *);
void glVertexAttribDivisor(U,U);
void glDrawArraysInstanced(U,int,int,int);
void glDrawArrays(U,int,int);
void glBlendFunc(U,U);
void glEnable(U);
void glDisable(U);
void glViewport(int,int,int,int);
void glClearColor(float,float,float,float);
void glClear(U);
void glUniformMatrix4fv(int,int,uint8_t,const float *);
void glUniform1i(int,int);
void glUniform4fv(int,int,const float *);
void glUniform4f(int,float,float,float,float);
void glReadPixels(int,int,int,int,U,U,void *);
const uint8_t *glGetString(U);
void glFinish(void);
U glGetError(void);

static int attachment(U buffer, U attribute) {
    int value = 0;
    glGetFramebufferAttachmentParameteriv(FRAMEBUFFER,buffer,attribute,&value);
    return value;
}

// SDL attributes are requests. Check the current context and the actual
// default framebuffer before compiling GLSL 330 or testing occlusion.
static int supported(void) {
    int major = 0, minor = 0, profile = 0, back = 0;
    glGetIntegerv(MAJOR_VERSION,&major);
    glGetIntegerv(MINOR_VERSION,&minor);
    glGetIntegerv(PROFILE_MASK,&profile);
    glGetIntegerv(DOUBLEBUFFER,&back);
    U color = back ? BACK_LEFT : FRONT_LEFT;
    int red = attachment(color,RED_SIZE), green = attachment(color,GREEN_SIZE);
    int blue = attachment(color,BLUE_SIZE), depth = attachment(DEFAULT_DEPTH,DEPTH_SIZE);
    int type = attachment(color,COMPONENT_TYPE);
    fprintf(stderr,"GL %d.%d profile %#x, RGB %d/%d/%d type %#x, depth %d, %s buffer\n",
            major,minor,profile,red,green,blue,type,depth,back ? "double" : "single");
    return !glGetError() && (major > 3 || (major == 3 && minor >= 3)) && (profile & CORE_PROFILE_BIT) &&
           type == UNSIGNED_NORMALIZED && red >= 8 && green >= 8 && blue >= 8 && depth >= 24;
}

static int attach(U program, U type, const char *source) {
    U shader = glCreateShader(type);
    if (!shader) return 0;
    glShaderSource(shader, 1, &source, NULL);
    glCompileShader(shader);
    int ok = 0;
    glGetShaderiv(shader, COMPILED, &ok);
    if (!ok) {
        char log[1024] = {0};
        glGetShaderInfoLog(shader, sizeof log, NULL, log);
        fprintf(stderr, "%s\n", log);
    } else glAttachShader(program, shader);
    glDeleteShader(shader);
    return ok;
}

static U compile(const char *vert, const char *frag) {
    U program = glCreateProgram();
    if (!program) return 0;
    if (attach(program, VERTEX, vert) && attach(program, FRAGMENT, frag)) {
        glLinkProgram(program);
        int ok = 0;
        glGetProgramiv(program, LINKED, &ok);
        if (ok) return program;
        char log[1024] = {0};
        glGetProgramInfoLog(program, sizeof log, NULL, log);
        fprintf(stderr, "%s\n", log);
    }
    glDeleteProgram(program);
    return 0;
}

enum { TIME_ELAPSED=0x88bf, QUERY_COUNTER_BITS=0x8864, QUERY_RESULT=0x8866 };
void glGetQueryiv(U,U,int *);
void glGenQueries(int,U *);
void glBeginQuery(U,U);
void glEndQuery(U);
void glGetQueryObjectui64v(U,U,uint64_t *);
void glDeleteQueries(int,const U *);

#ifdef GANTRY_DISPLAY_PROBE
enum { GL_VENDOR=0x1f00, VERSION=0x1f02, GL_SAMPLES=0x80a9, QUERY_RESULT_AVAILABLE=0x8867, WINDOW_CLOSE=14 };
const char *SDL_GetCurrentVideoDriver(void);
int SDL_GL_GetSwapInterval(void);
void SDL_ClearError(void);
void glGetQueryObjectiv(U,U,int *);
#endif
