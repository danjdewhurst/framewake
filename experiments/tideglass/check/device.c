// Test device controls for the same Blood checks as the offline WebGL host.
#include <stdlib.h>
#include "platform.h"
#include "device.h"

static void *window, *context;
static int interrupt;
static uint8_t log_text[4096];

void tide_interrupt(void) { interrupt=1; }
void __real_fwfx_redraw(U vertices);
void __wrap_fwfx_redraw(U vertices) {
    if (interrupt) {
        interrupt=0;
        glDrawArrays(TRIANGLES,0,-1);
    } else __real_fwfx_redraw(vertices);
}

void tide_reset(void) {
    if (context) SDL_GL_DeleteContext(context);
    context=SDL_GL_CreateContext(window);
    if (!context || !supported()) exit(2);
}

void tide_sample(void) {
    uint8_t pixel[4];
    glReadPixels(16,16,1,1,RGBA,UNSIGNED_BYTE,pixel);
    if (glGetError() || fwrite(pixel,1,4,stdout)!=4) exit(3);
}

int main(void) {
    if (SDL_Init(SDL_VIDEO) || SDL_GL_SetAttribute(GL_MAJOR,3) || SDL_GL_SetAttribute(GL_MINOR,3) ||
        SDL_GL_SetAttribute(GL_PROFILE,CORE) || SDL_GL_SetAttribute(GL_DEPTH_SIZE,24)) return 1;
    window=SDL_CreateWindow("Device check",0,0,32,32,OPENGL|8);
    if (!window) return 1;
    tide_reset();
    int ok=tide_check(log_text,sizeof log_text) && !blood_last_trap_code() && !glGetError() && !interrupt;
    if (!ok) fprintf(stderr,"Device check failed. %s (Blood trap %d)\n",log_text,blood_last_trap_code());
    SDL_GL_DeleteContext(context);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return !ok;
}
