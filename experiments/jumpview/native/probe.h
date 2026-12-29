// Test the real exports, event handlers and GL path without wall-clock input.
#define CHECK(expr) do { if (!(expr)) { fprintf(stderr,"Probe failed at %d: %s\n",__LINE__,#expr); return 0; } } while (0)
char *SDL_strdup(const char *);

static int key(int scan) {
    return handle(&(Event){.key={.type=KEYDOWN,.scan=scan}});
}

static int drop(const char *path, int count) {
    handle(&(Event){.type=DROPBEGIN});
    for (int i=0;i<count;i++) {
        char *file=SDL_strdup(path);
        if (!file) return 0;
        handle(&(Event){.drop={.type=DROPFILE,.file=file}});
    }
    return handle(&(Event){.type=DROPCOMPLETE});
}

static int capture(const char *path, int w, int h) {
    // Both RGB row widths are multiples of GL's default pack alignment.
    static uint8_t pixels[WIDTH*HEIGHT*3];
    CHECK(render(w,h));
    glReadPixels(0,0,w,h,RGB,UNSIGNED_BYTE,pixels);
    CHECK(!glGetError());
    FILE *file=fopen(path,"wbx");
    if (!file) { perror("Cannot create PPM"); return 0; }
    int ok=fprintf(file,"P6\n%d %d\n255\n",w,h)>0;
    for (int i=h-1; ok && i>=0; --i)
        ok=fwrite(pixels+i*w*3,w*3,1,file)==1;
    return !fclose(file) && ok;
}

static int probe(const char *path, const char *large, const char *small) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    CHECK(w==WIDTH && h==HEIGHT && capture(large,w,h));
    CHECK(at==59 && first()==59 && source.row[15]==2700 && trial.row[15]==1200);
    SDL_SetWindowSize(window,SMALL_W,SMALL_H);
    SDL_GL_GetDrawableSize(window,&w,&h);
    CHECK(w==SMALL_W && h==SMALL_H && capture(small,w,h));
    SDL_SetWindowSize(window,WIDTH,HEIGHT);
    SDL_GL_GetDrawableSize(window,&w,&h);
    CHECK(w==WIDTH && h==HEIGHT);
    CHECK(key(HOME) && key(SPACE));
    advance(16);
    CHECK(at==0 && key(SPACE));
    advance(500);
    CHECK(at==0 && key(SPACE));
    advance(984);
    CHECK(at==60 && key(LEFT) && !playing && at==59 && key(RIGHT) && at==60);
    CHECK(key(SPACE));
    advance(5000);
    CHECK(at==180 && !playing && at>trial.row[1] && render(w,h));
    CHECK(key(HOME) && render(w,h) && key(F) && at==59);
    for (int i=0;i<4;i++) {
        CHECK(key(C) && render(w,h) && key(W) && render(w,h) && key(W));
    }
    CHECK(mode==0 && !wide);
    handle(&(Event){.motion={.type=MOTION,.buttons=1,.dx=12,.dy=10}});
    handle(&(Event){.wheel={.type=WHEEL,.y=1}});
    CHECK(camera[0]>home[0] && camera[1]>home[1] && camera[2]>home[2]);
    CHECK(render(w,h));
    static uint8_t before[WIDTH*HEIGHT*3],after[WIDTH*HEIGHT*3];
    glReadPixels(0,0,w,h,RGB,UNSIGNED_BYTE,before);
    CHECK(!glGetError());
    Pane a=source,b=trial;
    float pose[4];
    memcpy(pose,camera,sizeof pose);
    CHECK(drop(path,2) && notice && drop("",1) && notice);
    CHECK(!install(original_words,LEN(original_words)-1,"TRUNCATED"));
    // With an empty unpack buffer the texture transfer itself must fail.
    enum { UNPACK_BUFFER=0x88ec };
    U empty=0;
    glGenBuffers(1,&empty);
    glBindBuffer(UNPACK_BUFFER,empty);
    CHECK(empty && !glGetError());
    int installed=install(visual_words,LEN(visual_words),"FAILED UPLOAD");
    glBindBuffer(UNPACK_BUFFER,0);
    glDeleteBuffers(1,&empty);
    CHECK(!installed);
    CHECK(source.id==a.id && source.texture==a.texture && trial.id==b.id &&
          trial.texture==b.texture && at==59 && !memcmp(camera,pose,sizeof pose));
    notice=NULL;
    CHECK(render(w,h));
    glReadPixels(0,0,w,h,RGB,UNSIGNED_BYTE,after);
    CHECK(!glGetError() && !memcmp(before,after,sizeof before));
    CHECK(key(R) && !memcmp(camera,home,sizeof home));
    CHECK(key(KEY1) && first()<0 && render(w,h) && key(KEY2) && first()<0 && render(w,h));
    CHECK(key(KEY3) && first()==59 && key(END) && at==180 && key(ESC) && !trial.id);
    CHECK(source.id==a.id && source.texture==a.texture && render(w,h));
    CHECK(drop(path,1) && !notice && trial.id && key(F) && at==59 && render(w,h));
    CHECK(key(ESC) && !key(ESC) && !key(Q));
    return 1;
}
