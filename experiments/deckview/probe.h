// Read before swap. RGB rows are multiples of GL's four-byte pack alignment.
typedef uint8_t Pixels[HEIGHT][WIDTH*3];
static Pixels pixels, reference;

static int capture(Pixels image) {
    glReadPixels(0,0,WIDTH,HEIGHT,RGB,UNSIGNED_BYTE,image);
    return !glGetError();
}

static int key(int scan) {
    return handle(&(Event){.key={.type=KEYDOWN,.scan=scan}});
}

char *SDL_strdup(const char *);

static int drop_file(const char *path) {
    char *owned=SDL_strdup(path);
    if (!owned) return 0;
    return handle(&(Event){.drop={.type=DROPFILE,.file=owned}});
}

static int drop(const char *first, const char *second) {
    return handle(&(Event){.type=DROPBEGIN}) && drop_file(first) &&
           (!second || drop_file(second)) && handle(&(Event){.type=DROPCOMPLETE});
}

static int resize(int width, int height) {
    SDL_SetWindowSize(window,width,height);
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    return w==width && h==height && submit(w,h,prepare(w,h)) && frame[31]==(float)w/h;
}

static int controls(const char *path) {
    if (!key(KEY1) || words!=LEN(beacon_words) || !key(KEY2) || words!=LEN(parcel_words)) return 0;
    key(RIGHT);
    key(UP);
    key(PLUS);
    if (camera[0]<=2.1f || camera[1]<=.56f || camera[2]<=1) return 0;
    key(R);
    if (camera[0]!=2.1f || camera[1]!=.56f || camera[2]!=1) return 0;
    handle(&(Event){.motion={.type=MOTION,.buttons=1,.dx=10,.dy=10}});
    handle(&(Event){.wheel={.type=WHEEL,.y=1}});
    if (camera[0]<=2.1f || camera[1]<=.56f || camera[2]<=1) return 0;
    move(3,2,20);
    if (camera[0]>=0 || camera[1]!=1.52f || camera[2]!=4) return 0;
    move(0,-4,-40);
    if (camera[1]!=-1.52f || camera[2]!=.25f) return 0;
    key(R);
    key(LEFT);
    key(DOWN);
    key(MINUS);
    if (camera[0]>=2.1f || camera[1]>=.56f || camera[2]>=1 ||
        !submit(WIDTH,HEIGHT,prepare(WIDTH,HEIGHT)) || !capture(reference)) return 0;
    U saved=texture;
    float pose[4];
    memcpy(pose,camera,sizeof pose);
    return resize(390,844) && resize(WIDTH,HEIGHT) &&
           drop("",NULL) && drop(path,"") && drop("",path) && drop(path,path) &&
           !install(beacon_words,LEN(beacon_words)-1,"Truncated") &&
           texture==saved && !memcmp(camera,pose,sizeof pose) &&
           submit(WIDTH,HEIGHT,prepare(WIDTH,HEIGHT)) && capture(pixels) &&
           !memcmp(pixels,reference,sizeof pixels) && drop(path,NULL) && texture!=saved &&
           camera[2]==1 && !key(ESC);
}

static int save(const char *path) {
    FILE *file=fopen(path,"wbx");
    if (!file) { perror("Cannot create PPM"); return 0; }
    int ok=fprintf(file,"P6\n%d %d\n255\n",WIDTH,HEIGHT)>0;
    for (int i=HEIGHT-1; ok && i>=0; --i)
        ok=fwrite(pixels[i],sizeof pixels[i],1,file)==1;
    return !fclose(file) && ok;
}

static int probe(const char *path) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    if (w!=WIDTH || h!=HEIGHT) return 0;
    int vertices=prepare(w,h);
    if (!submit(w,h,vertices) || !capture(pixels)) return 0;
    if (path) return save(path);

    enum { WARM=4, RUNS=32 };
    uint64_t prep=0, draw=0, finish=0;
    for (int i=-WARM; i<RUNS; ++i) {
        uint64_t a=SDL_GetPerformanceCounter();
        int count=prepare(w,h);
        uint64_t b=SDL_GetPerformanceCounter();
        if (count!=vertices || !submit(w,h,count)) return 0;
        uint64_t c=SDL_GetPerformanceCounter();
        glFinish();
        uint64_t d=SDL_GetPerformanceCounter();
        if (glGetError()) return 0;
        if (i>=0) { prep+=b-a; draw+=c-b; finish+=d-c; }
    }
    if (!capture(reference) || memcmp(pixels,reference,sizeof pixels)) return 0;
    double us=1e6/SDL_GetPerformanceFrequency()/RUNS;
    printf("%s %dx%d %d vertices, %d warmups, %d frames, mean us: prepare %.2f submit %.2f finish %.2f\n",
           glGetString(RENDERER),w,h,vertices,WARM,RUNS,prep*us,draw*us,finish*us);
    return 1;
}
