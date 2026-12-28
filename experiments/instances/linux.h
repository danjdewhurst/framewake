// Linux runtime ABI for the hidden SDL2 window and OpenGL 3.3 core.
#include <stddef.h>
#include <stdint.h>

typedef unsigned U;
enum { VIDEO=32, OPENGL=2, HIDDEN=8, MAJOR=17, MINOR=18, PROFILE=21, CORE=1,
       RED_SIZE=0, GREEN_SIZE=1, BLUE_SIZE=2, MULTISAMPLEBUFFERS=13, MULTISAMPLESAMPLES=14 };
int SDL_Init(U);
int SDL_GL_SetAttribute(int,int);
int SDL_GL_GetAttribute(int,int *);
void *SDL_CreateWindow(const char *,int,int,int,int,U);
void *SDL_GL_CreateContext(void *);
void SDL_GL_GetDrawableSize(void *,int *,int *);
const char *SDL_GetError(void);
void SDL_GL_DeleteContext(void *);
void SDL_DestroyWindow(void *);
void SDL_Quit(void);

enum { VERTEX=0x8b31, FRAGMENT=0x8b30, COMPILED=0x8b81, LINKED=0x8b82,
       ARRAY=0x8892, ELEMENTS=0x8893, STATIC_DRAW=0x88e4, STREAM_DRAW=0x88e0,
       FLOAT=0x1406, UNSIGNED_SHORT=0x1403, UNSIGNED_BYTE=0x1401, RGBA=0x1908,
       TRIANGLES=4, COLOR=0x4000, RENDERER=0x1f01, VERSION=0x1f02,
       DITHER=0xbd0, SCISSOR=0xc11, TIME_ELAPSED=0x88bf,
       QUERY_RESULT=0x8866, COUNTER_BITS=0x8864 };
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
void glDeleteProgram(U);
void glGenBuffers(int,U *);
void glBindBuffer(U,U);
void glBufferData(U,ptrdiff_t,const void *,U);
void glBufferSubData(U,ptrdiff_t,ptrdiff_t,const void *);
void glDeleteBuffers(int,const U *);
void glGenVertexArrays(int,U *);
void glBindVertexArray(U);
void glEnableVertexAttribArray(U);
void glDisableVertexAttribArray(U);
void glVertexAttribPointer(U,int,U,uint8_t,int,const void *);
void glVertexAttribDivisor(U,U);
void glVertexAttrib4fv(U,const float *);
void glDeleteVertexArrays(int,const U *);
void glEnable(U);
void glDisable(U);
void glViewport(int,int,int,int);
void glScissor(int,int,int,int);
void glClearColor(float,float,float,float);
void glClear(U);
void glDrawElements(U,int,U,const void *);
void glDrawElementsInstanced(U,int,U,const void *,int);
void glReadPixels(int,int,int,int,U,U,void *);
const uint8_t *glGetString(U);
void glFinish(void);
U glGetError(void);
void glGenQueries(int,U *);
void glGetQueryiv(U,U,int *);
void glBeginQuery(U,U);
void glEndQuery(U);
void glGetQueryObjectui64v(U,U,uint64_t *);
void glDeleteQueries(int,const U *);
