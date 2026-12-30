// Linux measurement device. Gantry's GL adapter still draws both game
// streams. Two independent indexed buffers keep a full upload from
// silently repairing an incorrect partial upload.
#define _POSIX_C_SOURCE 200809L
#include <inttypes.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "platform.h"
#include "scene_gl.h"
#include "mesh.h"
#include "shaders.h"

enum { ELEMENTS=0x8893, DITHER=0x0bd0, HIDDEN=8, WIDTH=640, HEIGHT=360,
       WORDS=32+65536*10, POINTS=49*49, INDICES=48*48*6, RECORD=13 };
void glBufferSubData(U,ptrdiff_t,ptrdiff_t,const void *);
void glDrawElements(U,int,U,const void *);
uint8_t glIsBuffer(U);
uint8_t glIsProgram(U);
uint8_t glIsVertexArray(U);

typedef struct { U vao, vbo, ebo; } Net;
typedef struct {
    float frame[WORDS];
    uint32_t data[POINTS*RECORD], indices[INDICES], span[3];
} Upload;
// Keep both the staging arrays and the actual device buffers independent.
static Upload staged[2];
static int boundary = -1;
static uint8_t image[2][WIDTH*HEIGHT*4];
static U program;
static int vp, eye;

static void require(int ok, const char *label) {
    if (!ok) {
        fprintf(stderr,"%s failed at boundary %d (SDL %s, GL %#x, Blood %d)\n",label,boundary,SDL_GetError(),
                glGetError(),blood_last_trap_code());
        exit(1);
    }
}

static uint64_t now(void) {
    struct timespec t;
    require(!clock_gettime(CLOCK_MONOTONIC,&t),"clock");
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}

static void start(Net *n) {
    glGenVertexArrays(1,&n->vao);
    glGenBuffers(1,&n->vbo);
    glGenBuffers(1,&n->ebo);
    require(n->vao && n->vbo && n->ebo,"net buffers");
    glBindVertexArray(n->vao);
    glBindBuffer(ARRAY,n->vbo);
    glBufferData(ARRAY,sizeof staged[0].data,NULL,STREAM_DRAW);
    glBindBuffer(ELEMENTS,n->ebo);
    glBufferData(ELEMENTS,sizeof staged[0].indices,NULL,STREAM_DRAW);
    const int sizes[]={3,3,3,1,2};
    uintptr_t offset=0;
    for (U i=0;i<5;i++) {
        glEnableVertexAttribArray(i);
        glVertexAttribPointer(i,sizes[i],FLOAT,0,RECORD*4,(void *)offset);
        offset+=sizes[i]*4;
    }
    glEnableVertexAttribArray(5);
    glVertexAttribIPointer(5,1,UNSIGNED_INT,RECORD*4,(void *)offset);
    require(!glGetError(),"net setup");
}

static U draw(const Net *n, const Upload *src) {
    const uint32_t *span=src->span;
    require(span[0]<=POINTS && span[1]<=POINTS-span[0] && span[2]<=INDICES,"span");
    glUseProgram(program);
    glUniformMatrix4fv(vp,1,0,src->frame);
    glUniform4fv(eye,1,src->frame+16);
    glBindVertexArray(n->vao);
    glBindBuffer(ARRAY,n->vbo);
    U first=span[0]*RECORD, size=span[1]*RECORD*4;
    if (size) glBufferSubData(ARRAY,first*4,size,src->data+first);
    if (span[2]) glBufferSubData(ELEMENTS,0,span[2]*4,src->indices);
    glDrawElements(TRIANGLES,INDICES,UNSIGNED_INT,NULL);
    return size+span[2]*4;
}

static void save(const char *path, const uint8_t *pixels) {
    FILE *f=fopen(path,"wbx");
    require(f && fwrite(pixels,1,sizeof image[0],f)==sizeof image[0] && !fclose(f),"capture");
}

static void probe(uint64_t id, int game, const Net net[2]) {
    SceneGL scene={0};
    require(scene_start(&scene,game?sky_vert:yard_vert,game?sky_frag:yard_frag),"scene");
    for (int i=0;i<28;i++) {
        int32_t obs[4], count=0;
        int tick=(game?260:24)+i, first=0;
        boundary=tick;
        require(mesh_select(id,game,tick,obs,4) && obs[0]==tick,"selection");
        for (int pass=0;pass<2;pass++) {
            int mode=(i+pass)%2;
            Upload *src=&staged[mode];
            uint32_t *span=src->span;
            uint64_t before[3], after[3];
            require(mesh_stats(before,3),"counters");
            uint64_t begin=now();
            count=mesh_frame(id,mode,src->frame,WORDS,src->data,POINTS*RECORD,src->indices,INDICES,span,3);
            uint64_t built=now();
            glClear(COLOR|DEPTH);
            require(scene_draw(&scene,src->frame,WORDS,count),"game draw");
            U grid=game?draw(&net[mode],src):0;
            glReadPixels(0,0,WIDTH,HEIGHT,RGBA,UNSIGNED_BYTE,image[mode]);
            uint64_t end=now();
            require(mesh_stats(after,3) && !glGetError(),"readback");
            size_t bytes=(32+10*(size_t)count)*sizeof(float);
            if (!pass) first=count;
            else require(first==count && !memcmp(staged[0].frame,staged[1].frame,bytes),"game stream");
            printf("[%d,%d,%d,%d,%d,%d,%d,%u,%u,%u,%d,%u,%"PRIu64",%"PRIu64
                   ",%"PRIu64",%"PRIu64",%"PRIu64"]\n",
                   game,tick,mode,obs[1],obs[2],obs[3],count,span[0],span[1],span[2],count*40,grid,
                   built-begin,end-begin,after[0]-before[0],after[1]-before[1],after[2]-before[2]);
        }
        if (game) {
            require(!memcmp(staged[0].indices,staged[1].indices,sizeof staged[0].indices),"packed indices");
            require(!memcmp(staged[0].data,staged[1].data,sizeof staged[0].data),"packed attributes");
        }
        const float *frame=staged[1].frame;
        require(mesh_verify(id,frame,32+10*(size_t)count),"rejected edit or mesh comparison");
        require(!memcmp(image[0],image[1],sizeof image[0]),"reference image");
        if (i==12) {
            save(game?"sky-reference.rgba":"yard-reference.rgba",image[0]);
            save(game?"sky-after.rgba":"yard-after.rgba",image[1]);
            if (game) {
                glClear(COLOR|DEPTH);
                require(scene_draw(&scene,frame,WORDS,count),"original scene");
                glReadPixels(0,0,WIDTH,HEIGHT,RGBA,UNSIGNED_BYTE,image[0]);
                require(!glGetError() && memcmp(image[0],image[1],sizeof image[0]),"visible net");
                save("sky-before.rgba",image[0]);
            }
        }
    }
    SceneGL old=scene;
    scene_end(&scene);
    require(!glIsBuffer(old.buffer) && !glIsVertexArray(old.vao) && !glIsProgram(old.program),
            "scene disposal");
}

int main(void) {
    require(!SDL_Init(SDL_VIDEO) && !SDL_GL_SetAttribute(GL_PROFILE,CORE) &&
            !SDL_GL_SetAttribute(GL_MAJOR,3) && !SDL_GL_SetAttribute(GL_MINOR,3) &&
            !SDL_GL_SetAttribute(GL_DEPTH_SIZE,24),"SDL2");
    void *window=SDL_CreateWindow("Mesh check",0,0,WIDTH,HEIGHT,OPENGL|HIDDEN);
    require(window!=NULL,"window");
    void *context=SDL_GL_CreateContext(window);
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    require(context && supported() && w==WIDTH && h==HEIGHT,"GL context");
    fprintf(stderr,"Renderer %s\n",glGetString(RENDERER));
    glViewport(0,0,w,h);
    glDisable(DITHER);
    glClearColor(0,0,0,1);
    program=compile(net_vert,net_frag);
    require(program && (vp=glGetUniformLocation(program,"uVP"))>=0 &&
            (eye=glGetUniformLocation(program,"uEye"))>=0,"net shaders");
    Net net[2];
    start(&net[0]);
    start(&net[1]);
    uint64_t a[3], b[3];
    require(mesh_stats(a,3) && mesh_control(19)==19 && mesh_stats(b,3) &&
            b[0]>a[0] && b[1]>a[1] && b[2]>a[2],"counter control");
    uint64_t id=mesh_open();
    require(id!=0,"open");
    for (int game=0;game<2;game++) probe(id,game,net);
    require(mesh_close(id) && !mesh_close(id) && !blood_last_trap_code(),"dispose mesh");
    uint64_t fresh=mesh_open();
    int32_t obs[4];
    require(fresh && fresh!=id && !mesh_select(id,0,36,obs,4) && !blood_last_trap_code() &&
            mesh_close(fresh),"stale handle");
    for (int i=0;i<2;i++) {
        glDeleteVertexArrays(1,&net[i].vao);
        glDeleteBuffers(1,&net[i].vbo);
        glDeleteBuffers(1,&net[i].ebo);
        require(!glIsVertexArray(net[i].vao) && !glIsBuffer(net[i].ebo) && !glIsBuffer(net[i].vbo),
                "net disposal");
    }
    glDeleteProgram(program);
    require(!glIsProgram(program) && !glGetError(),"program disposal");
    SDL_GL_DeleteContext(context);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}
