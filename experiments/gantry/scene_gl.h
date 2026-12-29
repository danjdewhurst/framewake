// Include platform.h first. Start with a zeroed scene and end it before
// destroying the current context. The caller owns viewport, clears and textures.
typedef struct {
    U program, vao, buffer;
    int vp, data, backdrop;
} SceneGL;

static void scene_end(SceneGL *s) {
    if (s->program) glUseProgram(0);
    if (s->vao) glBindVertexArray(0);
    if (s->buffer) glDeleteBuffers(1,&s->buffer);
    if (s->vao) glDeleteVertexArrays(1,&s->vao);
    if (s->program) glDeleteProgram(s->program);
    *s=(SceneGL){0};
}

static int scene_start(SceneGL *s, const char *vert, const char *frag) {
    s->program=compile(vert,frag);
    if (!s->program) return 0;
    s->vp=glGetUniformLocation(s->program,"uVP");
    s->data=glGetUniformLocation(s->program,"uData[0]");
    s->backdrop=glGetUniformLocation(s->program,"uBackdrop");
    if (s->vp<0 || s->data<0) goto fail;
    glGenVertexArrays(1,&s->vao);
    if (!s->vao) goto fail;
    glBindVertexArray(s->vao);
    glGenBuffers(1,&s->buffer);
    if (!s->buffer) goto fail;
    glBindBuffer(ARRAY,s->buffer);
    for (uintptr_t i=0; i<4; i++) {
        glEnableVertexAttribArray(i);
        glVertexAttribPointer(i,i==3?1:3,FLOAT,0,40,(void *)(12*i));
    }
    glEnable(BLEND);
    glBlendFunc(ONE,ONE_MINUS_SRC_ALPHA);
    if (!glGetError()) return 1;
fail:
    scene_end(s);
    return 0;
}

// A mat4 and four vec4 uniforms precede ten floats per vertex.
static int scene_fits(size_t words, int count) {
    return count>0 && count<=65536 && count%3==0 && words>=32+10*(size_t)count;
}

static int scene_draw(const SceneGL *s, const float *frame, size_t words, int count) {
    if (!s->program || !frame || !scene_fits(words,count)) return 0;
    glEnable(DEPTH_TEST);
    glUseProgram(s->program);
    glUniformMatrix4fv(s->vp,1,0,frame);
    glUniform4fv(s->data,4,frame+16);
    glBindVertexArray(s->vao);
    glBindBuffer(ARRAY,s->buffer);
    glBufferData(ARRAY,count*40,frame+32,STREAM_DRAW);
    glDrawArrays(TRIANGLES,0,count);
    if (s->backdrop>=0) {
        glUniform1i(s->backdrop,1);
        glDrawArrays(TRIANGLES,0,3);
        glUniform1i(s->backdrop,0);
    }
    return 1;
}
