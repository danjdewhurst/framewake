#include "linux.h"
#include "deck.h"
#include "shaders.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static U program, vao, buffers[2], texture;
static int camera, model, tint, sun;
static int32_t state[3];
static int ortho, selected;
static int width, height;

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

static int attach(U type, const char *source) {
    const char *parts[] = {"#version 330 core\n", source};
    U shader = glCreateShader(type);
    if (!shader) return 0;
    glShaderSource(shader, 2, parts, NULL);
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

static int upload(void) {
    float vertices[384];
    uint16_t indices[114];
    static uint32_t pixels[256*256];
    if (!deck_mesh(vertices,384,indices,114) || !deck_texture(pixels,256*256)) return 0;
    program = glCreateProgram();
    if (!program || !attach(VERTEX,vertex) || !attach(FRAGMENT,fragment)) return 0;
    glLinkProgram(program);
    int ok = 0;
    glGetProgramiv(program, LINKED, &ok);
    if (!ok) {
        char log[1024] = {0};
        glGetProgramInfoLog(program, sizeof log, NULL, log);
        fprintf(stderr, "%s\n", log);
        return 0;
    }
    glUseProgram(program);
    camera = glGetUniformLocation(program,"camera");
    model = glGetUniformLocation(program,"model");
    tint = glGetUniformLocation(program,"tint");
    sun = glGetUniformLocation(program,"sun");
    if (camera < 0 || model < 0 || tint < 0 || sun < 0) return 0;
    glGenVertexArrays(1,&vao);
    glBindVertexArray(vao);
    glGenBuffers(2,buffers);
    glBindBuffer(ARRAY,buffers[0]);
    glBufferData(ARRAY,sizeof vertices,vertices,STATIC_DRAW);
    for (uintptr_t i = 0; i < 3; i++) {
        glEnableVertexAttribArray(i);
        glVertexAttribPointer(i,i == 2 ? 2 : 3,FLOAT,0,32,(void *)(12*i));
    }
    glBindBuffer(ELEMENTS,buffers[1]);
    glBufferData(ELEMENTS,sizeof indices,indices,STATIC_DRAW);
    glGenTextures(1,&texture);
    glBindTexture(TEXTURE,texture);
    glTexImage2D(TEXTURE,0,RGBA,256,256,0,RGBA,UNSIGNED_BYTE,pixels);
    glGenerateMipmap(TEXTURE);
    glEnable(DEPTH_TEST);
    glEnable(CULL_FACE);
    glPolygonOffset(1,1);
    return glGetError() == 0;
}

static void release(void) {
    glUseProgram(0);
    glBindVertexArray(0);
    glDeleteTextures(1,&texture);
    glDeleteVertexArrays(1,&vao);
    glDeleteBuffers(2,buffers);
    if (program) glDeleteProgram(program);
}

static int render(void) {
    float f[20+26*24];
    int count = deck_frame(state,3,width,height,ortho | (selected<<1),f,sizeof f/sizeof *f);
    if (!count) return 0;
    glViewport(0,0,width,height);
    glClearColor(224/255.f,235/255.f,246/255.f,1);
    glClear(COLOR | DEPTH);
    glUniformMatrix4fv(camera,1,0,f);
    glUniform3fv(sun,1,f+16);
    for (int i=0; i<count; i++) {
        const float *p = f+20+i*24;
        glUniformMatrix4fv(model,1,0,p);
        glUniform4fv(tint,1,p+16);
        glFrontFace(p[22]<0 ? CW : CCW);
        if (p[23]) glEnable(POLYGON_OFFSET_FILL);
        glDrawElements(TRIANGLES,(int)p[21],UNSIGNED_SHORT,(void *)(uintptr_t)(p[20]*2));
        if (p[23]) {
            glDisable(POLYGON_OFFSET_FILL);
            glUniform4f(tint,0.05f,0.13f,0.25f,-1);
            glDrawElements(LINES,48,UNSIGNED_SHORT,(void *)(66*2));
        }
    }
    return glGetError() == 0;
}

static int advance(int ms) {
    int target = deck_ticks(ms);
    if (target < state[0]) return 0;
    while (state[0] < target) if (!deck_step(state,3)) return 0;
    return 1;
}

typedef struct {
    uint64_t last, elapsed;
    int paused;
} Clock;

static void account(Clock *clock, uint64_t now) {
    if (!clock->paused) {
        uint64_t delta = now - clock->last;
        uint64_t left = INT32_MAX - clock->elapsed;
        clock->elapsed += delta < left ? delta : left;
    }
    clock->last = now;
}

static void toggle(Clock *clock, U timestamp, uint64_t now) {
    // SDL2 events carry the low 32 bits of the clock. Ignore time already
    // accounted for if an event predates the last frame or startup.
    U age = (U)now - timestamp;
    if (age < now - clock->last) account(clock, now - age);
    clock->paused ^= 1;
}

static int drawable(void *window) {
    SDL_GL_GetDrawableSize(window,&width,&height);
    return width > 0 && height > 0 && !(SDL_GetWindowFlags(window) & MINIMIZED);
}

static int poll_events(void *window, Clock *clock) {
    Event e;
    while (SDL_PollEvent(&e)) {
        if (e.type == QUIT) return 0;
        if (e.type == KEYDOWN && !e.key.repeat) {
            if (e.key.scan == ESC) return 0;
            if (e.key.scan == O) ortho ^= 1;
            if (e.key.scan == SPACE) toggle(clock,e.key.time,SDL_GetTicks64());
        }
        if (e.type == MOUSEDOWN && e.mouse.button == 1) {
            // Polling can apply a resize before this click. Sample both
            // coordinate spaces together, including on high-DPI displays.
            int w,h;
            SDL_GetWindowSize(window,&w,&h);
            if (w > 0 && h > 0 && drawable(window)) selected = deck_pick(state,3,width,height,ortho,
                (int64_t)e.mouse.x*width/w,(int64_t)e.mouse.y*height/h);
        }
    }
    return 1;
}

static int run(void *window) {
    Clock clock = {.last = SDL_GetTicks64()};
    while (poll_events(window,&clock)) {
        account(&clock,SDL_GetTicks64());
        if (!advance((int)clock.elapsed)) return 0;
        if (drawable(window)) {
            if (!render()) return 0;
            SDL_GL_SwapWindow(window);
        }
        if (clock.elapsed == INT32_MAX) {
            puts("Time limit reached. Restart to begin again.");
            return 1;
        }
        SDL_Delay(clock.paused ? 15 : 1);
    }
    return 1;
}

// Sample interior pixels only. Edge coverage differs between devices.
static int landmarks(void) {
    if (width != 960 || height != 640 || !render()) return 0;
    uint8_t cargo[4], front[4], mark[4], wing[4];
    glReadPixels(660,639-225,1,1,RGBA,UNSIGNED_BYTE,cargo);
    glReadPixels(695,639-255,1,1,RGBA,UNSIGNED_BYTE,front);
    glReadPixels(515,639-125,1,1,RGBA,UNSIGNED_BYTE,mark);
    glReadPixels(535,639-150,1,1,RGBA,UNSIGNED_BYTE,wing);
    if (glGetError()) return 0;
    return cargo[2] < 65 && front[2] > 180 && mark[1] > 210 && wing[0] > 230 &&
           deck_pick(state,3,width,height,0,660,225) && !deck_pick(state,3,width,height,0,695,255);
}

// A bounded offscreen probe. Emit the final framebuffer in top-down PPM.
static int probe(void *window, const char *path) {
    // Keep ten active milliseconds across a long pause, then process
    // three queued toggles in one poll batch before sampling the frame.
    Clock clock = {0};
    toggle(&clock,10,15);
    account(&clock,15);
    toggle(&clock,5010,5100);
    toggle(&clock,5017,5100);
    toggle(&clock,5098,5100);
    account(&clock,5100);
    if (clock.paused || clock.elapsed != 19 || deck_ticks(clock.elapsed) != 1) return 0;
    if (!landmarks()) return 0;
    // The click hits only with the new aspect ratio. Leave the cached
    // drawable at 960x640 until the resize and click are polled together.
    ortho = 1;
    SDL_SetWindowSize(window,480,640);
    Event click = {.mouse = {.type=MOUSEDOWN, .button=1, .x=364, .y=292}};
    if (deck_pick(state,3,960,640,1,728,292) || SDL_PushEvent(&click) != 1 ||
        !poll_events(window,&clock) || !selected || width != 480 || height != 640) return 0;
    SDL_SetWindowSize(window,960,640);
    ortho = selected = 0;
    if (!poll_events(window,&clock) || !drawable(window) || !landmarks()) return 0;
    // At 30 Hz the last frame can straddle the signed millisecond limit.
    Clock late = {.elapsed = 2147483633};
    state[0] = deck_ticks((int)late.elapsed);
    state[1] = state[0]%360;
    state[2] = state[0]%120;
    account(&late,33);
    if (late.elapsed != INT32_MAX || !advance((int)late.elapsed) || state[0] != 128849018 ||
        state[1] != state[0]%360 || state[2] != state[0]%120 || !render()) return 0;
    memset(state,0,sizeof state);
    int rates[] = {30,60,144};
    int32_t reference[61][3] = {{0}};
    for (int i=1; i<=60; i++) {
        memcpy(reference[i],reference[i-1],sizeof state);
        if (!deck_step(reference[i],3)) return 0;
    }
    for (int i=0; i<3; i++) {
        memset(state,0,sizeof state);
        for (int j=1; j<=rates[i]; j++) {
            int target = deck_ticks(j*1000/rates[i]);
            while (state[0] < target) {
                if (!deck_step(state,3) || state[0] < 1 || state[0] > 60 ||
                    memcmp(reference[state[0]],state,sizeof state)) return 0;
            }
            ortho = j%2;
            selected = j%3 == 0;
            if (!render() || memcmp(reference[target],state,sizeof state)) return 0;
        }
        if (state[0] != 60) return 0;
    }
    ortho = 0;
    selected = 1;
    if (!render()) return 0;
    size_t area = (size_t)width*height;
    uint8_t *rgba = malloc(area*4);
    if (!rgba) return 0;
    glReadPixels(0,0,width,height,RGBA,UNSIGNED_BYTE,rgba);
    if (glGetError()) { free(rgba); return 0; }
    FILE *out = fopen(path,"wb");
    if (!out) { free(rgba); return 0; }
    fprintf(out,"P6\n%d %d\n255\n",width,height);
    size_t changed = 0;
    for (int y=height-1; y>=0; y--) {
        for (int x=0; x<width; x++) {
            uint8_t *p = rgba+4*((size_t)y*width+x);
            changed += memcmp(p,rgba,3) != 0;
            fwrite(p,1,3,out);
        }
    }
    free(rgba);
    int ok = !ferror(out);
    return !fclose(out) && ok && changed > area/10;
}

// Fixed input workload. Include GPU completion but exclude startup,
// presentation and readback. This measures throughput, not frame latency.
static int workload(long frames) {
    for (int i=0; i<60; i++) if (!render()) return 0;
    glFinish();
    uint64_t start = SDL_GetPerformanceCounter();
    for (long i=0; i<frames; i++) {
        if (!deck_step(state,3) || !render()) return 0;
    }
    glFinish();
    uint64_t duration = SDL_GetPerformanceCounter()-start;
    if (state[0] != frames || state[1] != frames%360 || state[2] != frames%120) return 0;
    fprintf(stdout,"%dx%d %ld frames, %ld indexed draws, %.3f ms total, state %d/%d/%d\n",
            width,height,frames,26*frames,1000.0*duration/SDL_GetPerformanceFrequency(),
            state[0],state[1],state[2]);
    return glGetError() == 0;
}

int main(int argc, char **argv) {
    int test = argc == 3 && !strcmp(argv[1],"--probe");
    long frames = 0;
    if (argc == 3 && !strcmp(argv[1],"--frames")) {
        char *end;
        frames = strtol(argv[2],&end,10);
        if (*end || frames < 1 || frames > 100000) frames = 0;
    }
    if (argc != 1 && !test && !frames) {
        fprintf(stderr,"usage: hangar [--probe output.ppm | --frames 1..100000]\n");
        return 2;
    }
    void *window = NULL, *context = NULL;
    int ok = 0;
    if (SDL_Init(SDL_VIDEO) || SDL_GL_SetAttribute(GL_PROFILE,CORE) ||
        SDL_GL_SetAttribute(GL_MAJOR,3) || SDL_GL_SetAttribute(GL_MINOR,3) ||
        SDL_GL_SetAttribute(GL_RED_SIZE,8) || SDL_GL_SetAttribute(GL_GREEN_SIZE,8) ||
        SDL_GL_SetAttribute(GL_BLUE_SIZE,8) || SDL_GL_SetAttribute(GL_DEPTH_SIZE,24)) goto end;
    window = SDL_CreateWindow("Kestrel 07  |  O camera   Space pause   Click gold cube",CENTERED,CENTERED,
                              960,640,OPENGL | RESIZABLE | HIGHDPI);
    if (!window || !(context = SDL_GL_CreateContext(window))) goto end;
    fprintf(stderr,"GL renderer: %s\n",glGetString(RENDERER));
    if (!supported()) {
        fprintf(stderr,"Requires OpenGL 3.3+ core, normalized RGB8+ and 24+ depth bits.\n");
        goto end;
    }
    SDL_GL_SetSwapInterval(argc == 1);
    if ((test || frames) && !drawable(window)) goto end;
    if (upload()) {
        if (test) ok = probe(window,argv[2]);
        else if (frames) ok = workload(frames);
        else ok = run(window);
    }
    release();
    if (glGetError()) ok = 0;
end:
    if (!ok) fprintf(stderr,"Hangar failed. SDL: %s Blood: %d\n",SDL_GetError(),blood_last_trap_code());
    if (context) SDL_GL_DeleteContext(context);
    if (window) SDL_DestroyWindow(window);
    SDL_Quit();
    return !ok;
}
