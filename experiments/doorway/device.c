// Test-only adapter for Gantry's native drawing path. The viewport changes
// inside one hidden 640-square framebuffer so no window events are needed.
#include "../gantry/platform.h"
#include "../gantry/scene_gl.h"

static void *window, *context;
static SceneGL scene;

void close_device(void) {
    if (context) {
        scene_end(&scene);
        SDL_GL_DeleteContext(context);
        context=NULL;
    }
    if (window) SDL_DestroyWindow(window);
    window=NULL;
    SDL_Quit();
}

int open_device(const char *vertex, const char *fragment) {
    if (SDL_Init(SDL_VIDEO) || SDL_GL_SetAttribute(GL_PROFILE,CORE) ||
        SDL_GL_SetAttribute(GL_MAJOR,3) || SDL_GL_SetAttribute(GL_MINOR,3) ||
        SDL_GL_SetAttribute(GL_RED_SIZE,8) || SDL_GL_SetAttribute(GL_GREEN_SIZE,8) ||
        SDL_GL_SetAttribute(GL_BLUE_SIZE,8) || SDL_GL_SetAttribute(GL_DEPTH_SIZE,24)) goto fail;
    enum { HIDDEN=8 };
    window=SDL_CreateWindow("Doorway",0,0,640,640,OPENGL|HIDDEN);
    if (!window) goto fail;
    context=SDL_GL_CreateContext(window);
    if (!context || !supported() || !scene_start(&scene,vertex,fragment)) goto fail;
    fprintf(stderr,"OpenGL %s\n",glGetString(RENDERER));
    return 1;
fail:
    fprintf(stderr,"Doorway device failed: %s\n",SDL_GetError());
    close_device();
    return 0;
}

int read_frame(const float *data, size_t words, int count, int width, int height,
               uint8_t *rgba, size_t bytes) {
    if (!context || width<1 || width>640 || height<1 || height>640 ||
        !rgba || bytes!=(size_t)width*height*4) return 0;
    glViewport(0,0,width,height);
    glClearColor(0.54f,0.79f,0.89f,1);
    glClear(COLOR|DEPTH);
    if (!scene_draw(&scene,data,words,count)) return 0;
    glReadPixels(0,0,width,height,RGBA,UNSIGNED_BYTE,rgba);
    return !glGetError();
}
