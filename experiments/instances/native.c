#define _POSIX_C_SOURCE 200809L
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <sys/resource.h>
#include "linux.h"
#include "tiles.h"
#include "shaders.h"

static float records[10000*4];
static uint8_t pixels[1600*1600*4];

static void require(int ok, const char *what) {
    if (!ok) {
        fprintf(stderr,"%s failed (SDL %s, Blood %d, GL %#x)\n",
                what,SDL_GetError(),blood_last_trap_code(),glGetError());
        exit(1);
    }
}

static void check_gl(const char *what) {
    U error = glGetError();
    if (error) {
        fprintf(stderr,"%s failed (GL %#x)\n",what,error);
        exit(1);
    }
}

static void print_identity(const uint8_t *text) {
    putchar('"');
    for (; *text; text++) {
        require(*text >= 32,"GL identity");
        if (*text == '"' || *text == '\\') putchar('\\');
        putchar(*text);
    }
    putchar('"');
}

static uint64_t now(void) {
    struct timespec t;
    require(!clock_gettime(CLOCK_MONOTONIC,&t),"clock");
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}

static void attach(U program, U type, const char *source) {
    U shader = glCreateShader(type);
    require(shader != 0,"create shader");
    glShaderSource(shader,1,&source,NULL);
    glCompileShader(shader);
    int ok = 0;
    glGetShaderiv(shader,COMPILED,&ok);
    check_gl("compile status");
    if (!ok) {
        char log[1024] = {0};
        glGetShaderInfoLog(shader,sizeof log,NULL,log);
        require(0,log);
    }
    glAttachShader(program,shader);
    glDeleteShader(shader);
}

static void setup(U program, U buffers[3]) {
    attach(program,VERTEX,vertex);
    attach(program,FRAGMENT,fragment);
    glLinkProgram(program);
    int ok = 0;
    glGetProgramiv(program,LINKED,&ok);
    check_gl("link status");
    if (!ok) {
        char log[1024] = {0};
        glGetProgramInfoLog(program,sizeof log,NULL,log);
        require(0,log);
    }
    glUseProgram(program);
    float xy[132];
    uint16_t indices[300];
    require(tiles_mesh(xy,132,indices,300),"mesh");
    glGenBuffers(3,buffers);
    glBindBuffer(ARRAY,buffers[0]);
    glBufferData(ARRAY,sizeof xy,xy,STATIC_DRAW);
    glEnableVertexAttribArray(0);
    glVertexAttribPointer(0,2,FLOAT,0,0,NULL);
    glBindBuffer(ELEMENTS,buffers[1]);
    glBufferData(ELEMENTS,sizeof indices,indices,STATIC_DRAW);
    glBindBuffer(ARRAY,buffers[2]);
    glBufferData(ARRAY,sizeof records,NULL,STREAM_DRAW);
    glVertexAttribPointer(1,4,FLOAT,0,0,NULL);
    glVertexAttribDivisor(1,1);
    glDisable(DITHER);
    glEnable(SCISSOR);
    glViewport(0,0,1600,1600);
    glClearColor(0,0,0,1);
    check_gl("setup");
}

static void sample(int n, int tick, int batch, U timer) {
    int w = n == 10 ? 160 : 1600, h = n*256/w;
    if (batch) glEnableVertexAttribArray(1);
    else glDisableVertexAttribArray(1);
    glScissor(0,0,w,h);
    glClear(COLOR);
    glFinish();

    uint64_t before[3], after[3];
    require(tiles_stats(before,3),"counters");
    uint64_t start = now();
    require(tiles_frame(n,tick,records,4*n),"frame");
    uint64_t build = now()-start;

    if (timer) glBeginQuery(TIME_ELAPSED,timer);
    start = now();
    if (batch) {
        glBufferSubData(ARRAY,0,n*16,records);
        glDrawElementsInstanced(TRIANGLES,300,UNSIGNED_SHORT,NULL,n);
    } else {
        for (int i = 0; i < n; i++) {
            glVertexAttrib4fv(1,records+4*i);
            glDrawElements(TRIANGLES,300,UNSIGNED_SHORT,NULL);
        }
    }
    uint64_t submit = now()-start;
    if (timer) glEndQuery(TIME_ELAPSED);
    glReadPixels(0,0,w,h,RGBA,UNSIGNED_BYTE,pixels);
    uint64_t read = now()-start;
    require(tiles_stats(after,3),"counters");
    check_gl("draw/readback");
    uint64_t gpu = 0;
    if (timer) {
        glGetQueryObjectui64v(timer,QUERY_RESULT,&gpu);
        check_gl("timer result");
    }
    require(tiles_verify(n,tick,pixels,n*1024),"pixel comparison");
    if (tick < 2) return;
    printf("{\"n\":%d,\"tick\":%d,\"draws\":%d,\"build_ns\":%" PRIu64
           ",\"submit_ns\":%" PRIu64 ",\"through_read_ns\":%" PRIu64 ",\"gpu_ns\":",n,tick,batch?1:n,build,submit,read);
    if (timer) printf("%" PRIu64,gpu);
    else printf("null");
    printf(",\"allocs\":%" PRIu64 ",\"bytes\":%" PRIu64 ",\"copies\":%" PRIu64 "}\n",
           after[0]-before[0],after[1]-before[1],after[2]-before[2]);
}

static void check_format(void) {
    int r,g,b,buffers,samples;
    require(!SDL_GL_GetAttribute(RED_SIZE,&r) && !SDL_GL_GetAttribute(GREEN_SIZE,&g) &&
            !SDL_GL_GetAttribute(BLUE_SIZE,&b) && !SDL_GL_GetAttribute(MULTISAMPLEBUFFERS,&buffers) &&
            !SDL_GL_GetAttribute(MULTISAMPLESAMPLES,&samples),"drawable format");
    check_gl("drawable attributes");
    require(r == 8 && g == 8 && b == 8 && !buffers && !samples,"RGB8 without multisampling");
}

int main(void) {
    require(!SDL_Init(VIDEO),"SDL video");
    require(!SDL_GL_SetAttribute(PROFILE,CORE) && !SDL_GL_SetAttribute(MAJOR,3) &&
            !SDL_GL_SetAttribute(MINOR,3) && !SDL_GL_SetAttribute(RED_SIZE,8) &&
            !SDL_GL_SetAttribute(GREEN_SIZE,8) && !SDL_GL_SetAttribute(BLUE_SIZE,8) &&
            !SDL_GL_SetAttribute(MULTISAMPLEBUFFERS,0) &&
            !SDL_GL_SetAttribute(MULTISAMPLESAMPLES,0),"GL attributes");
    void *window = SDL_CreateWindow("Instances",0,0,1600,1600,OPENGL|HIDDEN);
    require(window != NULL,"window");
    void *context = SDL_GL_CreateContext(window);
    require(context != NULL,"context");
    check_format();
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    require(w == 1600 && h == 1600,"drawable size");
    const uint8_t *renderer = glGetString(RENDERER), *version = glGetString(VERSION);
    require(renderer && version && !glGetError(),"GL identity");
    U vao = 0, buffers[3] = {0}, program = glCreateProgram(), timer = 0;
    require(program != 0,"create program");
    glGenVertexArrays(1,&vao);
    require(vao != 0,"create vertex array");
    glBindVertexArray(vao);
    setup(program,buffers);
    int bits = 0;
    glGetQueryiv(TIME_ELAPSED,COUNTER_BITS,&bits);
    check_gl("timer support");
    if (bits) {
        glGenQueries(1,&timer);
        require(timer && !glGetError(),"create timer");
    }

    uint64_t before[3], after[3];
    require(tiles_stats(before,3) && tiles_control(42) == 42 && tiles_stats(after,3) &&
            after[0] > before[0] && after[1] > before[1] && after[2] > before[2],"counter control");

    int sizes[] = {10,1000,10000};
    for (int i = 0; i < 3; i++)
        for (int tick = 0; tick < 7; tick++)
            for (int pass = 0; pass < 2; pass++)
                sample(sizes[i],tick,(tick+pass)%2,timer);

    struct rusage usage;
    require(!getrusage(RUSAGE_SELF,&usage),"memory");
    printf("{\"renderer\":");
    print_identity(renderer);
    printf(",\"gl_version\":");
    print_identity(version);
    printf(",\"format\":\"RGB8, no MSAA\",\"peak_rss_kib\":%ld}\n",usage.ru_maxrss);
    if (timer) glDeleteQueries(1,&timer);
    glDeleteBuffers(3,buffers);
    glDeleteVertexArrays(1,&vao);
    glDeleteProgram(program);
    SDL_GL_DeleteContext(context);
    SDL_DestroyWindow(window);
    SDL_Quit();
}
