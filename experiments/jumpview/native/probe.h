// Test the real exports, event handlers and GL path without wall-clock input.
#define CHECK(expr) do { if (!(expr)) { fprintf(stderr,"Probe failed at %d: %s\n",__LINE__,#expr); return 0; } } while (0)
char *SDL_strdup(const char *);
unsigned char glIsTexture(U);

enum { UNPACK_BUFFER=0x88ec };
static Pane staged[3];
static int uploads;

static int fail_last_upload(Pane *p, uint64_t partner) {
    CHECK(uploads<3);
    U empty=0;
    if (uploads==2) {
        glGenBuffers(1,&empty);
        glBindBuffer(UNPACK_BUFFER,empty);
        CHECK(empty && !glGetError());
    }
    int ok=stage(p,partner);
    staged[uploads++]=*p;
    if (empty) {
        glBindBuffer(UNPACK_BUFFER,0);
        glDeleteBuffers(1,&empty);
    }
    return ok;
}

static int key(int scan) {
    return handle(&(Event){.key={.type=KEYDOWN,.scan=scan}});
}

static int enqueue(int scan) {
    return SDL_PushEvent(&(Event){.key={.type=KEYDOWN,.scan=scan}})==1;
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

// Enter through the normal startup path before the first render. A misplaced
// seek to the first difference would change the saved selection.
static int probe_study(void) {
    CHECK(!playing && capture("opened.ppm",WIDTH,HEIGHT));
    CHECK(key(S) && notice && !strcmp(notice,"SAVED JUMP.FJMP"));
    if (parked.id) {
        int undo=parked_at;
        CHECK(key(J) && !parked.id && at==undo && capture("undo.ppm",WIDTH,HEIGHT));
    }
    return 1;
}

static int timing_probe(const char *path) {
    Pane a=source,b=trial;
    CHECK(key(SPACE) && playing && key(J) && !playing && !notice && at==59);
    CHECK(parked.id==a.id && parked.texture==a.texture &&
          source.id==b.id && source.texture==b.texture && trial.id && trial.id!=b.id);
    CHECK(source.row[1]==98 && trial.row[1]==180 && trial.row[4]==-1);
    CHECK(capture("later.ppm",WIDTH,HEIGHT));
    CHECK(source.row[15]==1200 && !source.row[11] && trial.row[15]==2700 && trial.row[11]==90);
    SDL_SetWindowSize(window,SMALL_W,SMALL_H);
    CHECK(capture("small-later.ppm",SMALL_W,SMALL_H));
    SDL_SetWindowSize(window,WIDTH,HEIGHT);

    uint64_t later=trial.id;
    CHECK(key(KEY1) && notice && key(KEY2) && notice && key(KEY3) && notice);
    CHECK(drop(path,1) && notice && trial.id==later && source.id==b.id && at==59);
    CHECK(key(A) && key(B));
    CHECK(key(A) && notice && !strcmp(notice,"FILE EXISTS"));
    CHECK(key(B) && notice && !strcmp(notice,"FILE EXISTS"));
    CHECK(key(KEY4) && notice && at==59 && key(KEY5) && at==1);
    CHECK(key(T) && tracing && render(WIDTH,HEIGHT) && source.row[9]==17 && trial.row[9]==1);
    CHECK(key(RIGHT) && render(WIDTH,HEIGHT) && source.row[9]==1 && trial.row[9]==17);
    CHECK(key(ESC) && !tracing && trial.id==later);
    seek(98);
    CHECK(render(WIDTH,HEIGHT) && source.row[0]==98 && trial.row[0]==98);
    CHECK(key(RIGHT) && render(WIDTH,HEIGHT) && source.row[0]==98 && trial.row[0]==99);
    CHECK(key(END) && at==180 && render(WIDTH,HEIGHT) && trial.row[11]==90);
    CHECK(key(ESC) && !parked.id && at==59 && first()==59 && render(WIDTH,HEIGHT));
    CHECK(source.id==a.id && source.texture==a.texture && trial.id==b.id && trial.texture==b.texture);
    CHECK(source.row[15]==2700 && trial.row[15]==1200 && trial.row[4]==1);
    for (int i=0;i<3;i++) {
        CHECK(key(END) && key(J) && parked.id==a.id && at==180);
        CHECK(key(HOME) && key(J) && !parked.id && source.id==a.id && trial.id==b.id && at==180);
    }
    // A higher deck defeats both timings. Clamp only the temporary pair.
    int32_t taller[LEN(trial_words)];
    memcpy(taller,trial_words,sizeof taller);
    taller[4]+=27000;
    taller[7]+=27000;
    CHECK(install(taller,LEN(taller),"TALL") && at==180);
    uint64_t high=trial.id;
    CHECK(key(J) && at==99 && last()==99 && render(WIDTH,HEIGHT));
    CHECK(source.id==high && source.row[1]==98 && source.row[2]==1);
    CHECK(trial.row[1]==99 && trial.row[2]==1);
    CHECK(key(ESC) && !parked.id && source.id==a.id && trial.id==high && at==180);
    CHECK(key(F) && at==59);
    return 1;
}

static int probe(const char *path) {
    int w,h;
    SDL_GL_GetDrawableSize(window,&w,&h);
    CHECK(w==WIDTH && h==HEIGHT && capture("large.ppm",w,h));
    CHECK(at==59 && first()==59 && source.row[15]==2700 && trial.row[15]==1200);
    CHECK(key(KEY4) && at==1 && key(KEY5) && at==59);
    for (int scan=KEY6;scan<=KEY8;scan++) CHECK(key(HOME) && key(scan) && at==59);
    CHECK(key(C) && render(w,h) && key(C) && render(w,h));
    CHECK(key(C) && capture("side.ppm",w,h) && key(C));
    CHECK(key(T) && tracing && capture("trace.ppm",w,h));
    CHECK(key(A) && key(B));
    CHECK(!save(&source,"revision.gscn") && !strcmp(notice,"FILE EXISTS"));
    CHECK(key(ESC) && !tracing && trial.id);
    CHECK(!scrub(RAIL*2,0,0) && at==59);
    CHECK(scrub(RAIL*2,h-96,0) && !at);
    CHECK(scrub(w-2*MARGIN,h-96,0) && at==180);
    CHECK(key(F) && at==59);
    CHECK(key(SPACE) && handle(&(Event){.window={.type=WINDOW,.event=FOCUS_LOST}}));
    CHECK(!playing && !scrubbing);
    SDL_SetWindowSize(window,SMALL_W,SMALL_H);
    SDL_GL_GetDrawableSize(window,&w,&h);
    CHECK(w==SMALL_W && h==SMALL_H && capture("small.ppm",w,h));
    CHECK(key(T) && capture("small-trace.ppm",w,h));
    CHECK(handle(&(Event){.mouse={.type=MOUSEDOWN,.button=1,.x=281,.y=h-48}}));
    CHECK(scrubbing && at==90 && !playing);
    CHECK(handle(&(Event){.motion={.type=MOTION,.buttons=1,.x=w-1}}));
    CHECK(at==180 && capture("unpaired.ppm",w,h));
    CHECK(handle(&(Event){.mouse={.type=MOUSEUP,.button=1}}) && !scrubbing);
    CHECK(key(HOME) && render(w,h) && key(T) && !tracing);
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
    // Save a timing tail with a different undo boundary and nondefault view.
    CHECK(key(J) && key(END) && key(C) && key(C) && key(C) && key(W));
    CHECK(key(S) && notice && !strcmp(notice,"SAVED JUMP.FJMP"));
    CHECK(key(J) && at==59 && key(C) && key(W) && !wide && !mode);
    CHECK(key(S) && notice && !strcmp(notice,"FILE EXISTS"));
    notice=NULL;
    CHECK(render(w,h));
    static uint8_t before[WIDTH*HEIGHT*3],after[WIDTH*HEIGHT*3];
    glReadPixels(0,0,w,h,RGB,UNSIGNED_BYTE,before);
    CHECK(!glGetError());
    Pane a=source,b=trial;
    float pose[4];
    memcpy(pose,camera,sizeof pose);
    CHECK(drop(path,2) && notice && drop("",1) && notice);
    CHECK(!install(original_words,LEN(original_words)-1,"TRUNCATED"));
    CHECK(!link("original.gscn","bad.fjmp"));
    CHECK(drop("bad.fjmp",1) && notice && !strcmp(notice,"STUDY REJECTED"));
    CHECK(!unlink("bad.fjmp") && drop("jump.fjmp",2) && notice);
    // With an empty unpack buffer the texture transfer itself must fail.
    U empty=0;
    glGenBuffers(1,&empty);
    glBindBuffer(UNPACK_BUFFER,empty);
    CHECK(empty && !glGetError());
    int installed=install(visual_words,LEN(visual_words),"FAILED UPLOAD");
    CHECK(key(J) && notice && !strcmp(notice,"TIMING REJECTED") && !parked.id);
    CHECK(drop("jump.fjmp",1) && notice && !strcmp(notice,"STUDY UPLOAD FAILED"));
    glBindBuffer(UNPACK_BUFFER,0);
    glDeleteBuffers(1,&empty);
    CHECK(!installed && !parked.id && !mode && !wide);
    CHECK(source.id==a.id && source.texture==a.texture && trial.id==b.id &&
          trial.texture==b.texture && at==59 && !memcmp(camera,pose,sizeof pose));
    notice=NULL;
    CHECK(render(w,h));
    glReadPixels(0,0,w,h,RGB,UNSIGNED_BYTE,after);
    CHECK(!glGetError() && !memcmp(before,after,sizeof before));
    CHECK(key(J) && parked.id && !memcmp(camera,pose,sizeof pose));
    // The failed drop left the study bytes in the file buffer. Retry with
    // two successful uploads, a live timing pair and distinct cursors.
    struct stat file;
    CHECK(!stat("jump.fjmp",&file) && file.st_size>0 && (size_t)file.st_size<=sizeof study);
    Pane c=trial;
    CHECK(key(LEFT) && at==58 && !restore((size_t)file.st_size,fail_last_upload));
    CHECK(uploads==3 && notice && !strcmp(notice,"STUDY UPLOAD FAILED"));
    int32_t row[40];
    for (int i=0;i<3;i++) {
        CHECK(staged[i].texture && !glIsTexture(staged[i].texture));
        CHECK(staged[i].id && !jump_view(staged[i].id,0,row,LEN(row)));
    }
    CHECK(parked.id==a.id && parked.texture==a.texture && glIsTexture(a.texture));
    CHECK(source.id==b.id && source.texture==b.texture && glIsTexture(b.texture));
    CHECK(trial.id==c.id && trial.texture==c.texture && glIsTexture(c.texture));
    CHECK(at==58 && parked_at==59 && !mode && !wide && !memcmp(camera,pose,sizeof pose));
    CHECK(render(w,h) && key(J) && !parked.id && at==59 && !memcmp(camera,pose,sizeof pose));
    CHECK(render(w,h));
    glReadPixels(0,0,w,h,RGB,UNSIGNED_BYTE,after);
    CHECK(!glGetError() && !memcmp(before,after,sizeof before));
    CHECK(key(R) && !memcmp(camera,home,sizeof home));
    CHECK(timing_probe(path));
    CHECK(key(KEY1) && first()<0 && render(w,h) && key(KEY2) && first()<0 && render(w,h));
    CHECK(key(KEY8) && notice && at==59);
    CHECK(key(KEY3) && first()==59 && key(END) && at==180 && key(ESC) && !trial.id);
    CHECK(source.id==a.id && source.texture==a.texture && render(w,h));
    CHECK(key(J) && notice && !strcmp(notice,"NO REVISION") && !parked.id && !trial.id);
    CHECK(drop(path,1) && !notice && trial.id && key(F) && at==59 && render(w,h));
    CHECK(key(ESC) && !save(&trial,"empty.gscn") && access("empty.gscn",F_OK));
    CHECK(!key(ESC) && !key(Q));
    // Replace an active timing trial. Undo must recover the saved pair,
    // including the hidden original, even though the live trial started at 0.
    CHECK(key(KEY3) && key(HOME) && key(J) && parked.id && !parked_at);
    CHECK(key(T) && key(SPACE) && tracing && playing);
    CHECK(drop("jump.fjmp",1) && parked.id && at==180 && parked_at==59);
    CHECK(!tracing && !playing && mode==3 && wide==2 && !memcmp(camera,pose,3*sizeof(float)));
    CHECK(render(w,h) && source.row[1]==98 && trial.row[0]==180 && trial.row[11]==90);
    CHECK(key(J) && !parked.id && at==59 && key(C) && key(R) && render(w,h));
    CHECK(source.row[15]==2700 && trial.row[15]==1200 && first()==59);
    release(&trial);
    // A can also be the shorter run. Never reuse its last row past the fall.
    release(&source);
    CHECK(load(path) && source.row[1]==98 && key(KEY1) && trial.row[1]==180);
    CHECK(key(F) && at==59 && render(w,h) && source.row[15]==1200 && trial.row[15]==2700);
    CHECK(key(END) && at==180 && capture("reverse.ppm",w,h));
    CHECK(key(T) && render(w,h) && key(ESC) && key(ESC) && at==98 && !trial.id);
    CHECK(enqueue(KEY1) && enqueue(F) && enqueue(RIGHT) && enqueue(Q) && interactive());
    CHECK(at==60 && trial.id && render(w,h) && trial.row[11]==90 && !source.row[11]);
    release(&trial);
    release(&source);
    int32_t custom[LEN(original_words)];
    memcpy(custom,original_words,sizeof custom);
    custom[2]=INT32_MAX;
    CHECK(install(custom,LEN(custom),"LOCAL ORIGINAL") && install(custom,LEN(custom),"LOCAL REVISION"));
    uint64_t live=trial.id;
    CHECK(key(KEY3) && notice && trial.id==live && at==60);
    CHECK(key(END) && key(T) && render(w,h) && trial.row[11]==INT32_MAX);
    puts("Native jump inspector playback, trace, seek, drop, rollback, reversal, timing and saves passed");
    return 1;
}
