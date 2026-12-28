// The SDL2 and libGL runtime subsets used by the Linux x86-64 probe.
// Link by soname so that the isolated experiment needs no development SDK.
#include <stddef.h>
#include <stdint.h>

typedef unsigned U;
typedef union {
    uint64_t alignment;
    U type;
    struct { U type, time, id; uint8_t state, repeat, pad[2]; int scan; } key;
    struct { U type, time, id, which; uint8_t button, state, clicks, pad; int x, y; } mouse;
    uint8_t bytes[56];
} Event;
_Static_assert(sizeof(Event) == 56 && offsetof(Event,key.scan) == 16 &&
               offsetof(Event,mouse.x) == 20, "unexpected SDL2 ABI");
enum { SDL_VIDEO=32, OPENGL=2, RESIZABLE=32, MINIMIZED=64, HIGHDPI=8192, CENTERED=0x2fff0000,
       GL_RED_SIZE=0, GL_GREEN_SIZE=1, GL_BLUE_SIZE=2, GL_DEPTH_SIZE=6,
       GL_MAJOR=17, GL_MINOR=18, GL_PROFILE=21, CORE=1,
       QUIT=256, KEYDOWN=768, MOUSEDOWN=1025, ESC=41, SPACE=44, O=18 };
int SDL_Init(U);
const char *SDL_GetError(void);
int SDL_GL_SetAttribute(int,int);
void *SDL_CreateWindow(const char *,int,int,int,int,U);
void *SDL_GL_CreateContext(void *);
void SDL_GL_GetDrawableSize(void *,int *,int *);
int SDL_GL_SetSwapInterval(int);
void SDL_GL_SwapWindow(void *);
U SDL_GetWindowFlags(void *);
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
       ARRAY=0x8892, ELEMENTS=0x8893, STATIC_DRAW=0x88e4, FLOAT=0x1406,
       UNSIGNED_SHORT=0x1403, UNSIGNED_BYTE=0x1401, TEXTURE=0xde1, RGBA=0x1908,
       CULL_FACE=0xb44, DEPTH_TEST=0xb71, POLYGON_OFFSET_FILL=0x8037, CCW=0x901,
       CW=0x900, TRIANGLES=4, LINES=1, COLOR=0x4000, DEPTH=0x100, RENDERER=0x1f01 };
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
void glGenTextures(int,U *);
void glBindTexture(U,U);
void glTexImage2D(U,int,int,int,int,int,U,U,const void *);
void glGenerateMipmap(U);
void glDeleteTextures(int,const U *);
void glEnable(U);
void glDisable(U);
void glFrontFace(U);
void glPolygonOffset(float,float);
void glViewport(int,int,int,int);
void glClearColor(float,float,float,float);
void glClear(U);
void glUniformMatrix4fv(int,int,uint8_t,const float *);
void glUniform4fv(int,int,const float *);
void glUniform3fv(int,int,const float *);
void glUniform4f(int,float,float,float,float);
void glDrawElements(U,int,U,const void *);
void glReadPixels(int,int,int,int,U,U,void *);
const uint8_t *glGetString(U);
void glFinish(void);
U glGetError(void);
