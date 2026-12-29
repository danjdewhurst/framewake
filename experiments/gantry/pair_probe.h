// Exercise the same SDL events as interactive playback. The caller
// compares the HUD report with yardcli and both saves with their inputs.
static int finish_import(int kind) {
    for (int n=0;n<=LIMIT/BUILD_BUDGET && building==kind;n++) CHECK(update());
    return building!=kind;
}

static int pair_probe(const char *prefix, const char *reject) {
    CHECK(replacement(STARTUP,load(open_path)) && finish_import(STARTUP));
    CHECK(building==COMPARING && !pair.active && !v[27]);
    int32_t before[64], course[207];
    memcpy(before,v,sizeof before);
    memcpy(course,tiles,sizeof course);
    CHECK(press(END) && press(K) && !v[0] && building==COMPARING);
    CHECK(!prefix || capture(prefix,"pending"));
    CHECK(finish_import(COMPARING) && pair.active && inspect && !playing);
    for (int i=0;i<12;i++) printf("%s%d",i?" ":"REPORT ",pair.report[i]);
    putchar('\n');
    for (int i=0;i<3;i++) printf("FIELD %s\n",pair.detail[i]);
    CHECK(press(F5) && notice && !strcmp(notice,"SAVED B VISIBLE"));
    CHECK(press(F6) && notice && !strcmp(notice,"SAVED A ORIGINAL"));
    CHECK(press(F5) && notice && strstr(notice,"FAILED"));
    CHECK(press(F6) && notice && strstr(notice,"FAILED"));
    CHECK(press(I) && !inspect && press(F) && inspect && pair.selected==1);
    CHECK(v[0]==(v[28]<0?0:v[28]));
    CHECK(press(HOME) && press(L) && v[0]==(v[30]<0?0:v[30]));
    CHECK(press(HOME) && press(J) && v[0]==(v[29]<0?0:v[29]));
    CHECK(press(END) && v[0]==v[24] && v[10]==(v[0]<=v[49]));
    const int blocked[]={R,C,G,M,H,K,KEY_Q,KEY_E,F9,F10,LBRACKET,RBRACKET};
    for (size_t i=0;i<sizeof blocked/sizeof *blocked;i++) {
        CHECK(press(blocked[i]) && pair.active && v[27] && !form.mask && !building);
        CHECK(!live && !playing && v[0]==v[24]);
    }
    const char *names[]={"input","courier","trace","collider"};
    for (int i=0;i<4;i++) {
        int prior=v[0], at=i?pair.report[7+i]:pair.report[3];
        CHECK(press(KEY_1+i) && pair.selected==i);
        CHECK(v[0]==(at<0?prior:at+(i==0)));
        CHECK(!prefix || capture(prefix,names[i]));
    }
    SDL_SetWindowSize(window,920,560);
    CHECK(capture(prefix,"small"));
    CHECK(press(HOME) && press(P));
    if (v[24]) {
        CHECK(playing && step() && v[0]==1);
        if (playing) CHECK(press(P));
    }
    CHECK(!playing && press(BACKSPACE) && !pair.active);
    CHECK(!memcmp(before,v,sizeof before) && !memcmp(course,tiles,sizeof course));
    CHECK(press(END) && v[0]==v[24]);
    memcpy(before,v,sizeof before);
    memcpy(course,tiles,sizeof course);
    CHECK(press(F10) && building==COMPARING);
    if (pair.report[0]>BUILD_BUDGET) CHECK(update() && completed==BUILD_BUDGET);
    CHECK(press(ESC) && !building && view());
    CHECK(!memcmp(before,v,sizeof before) && !memcmp(course,tiles,sizeof course));
    CHECK(press(F10) && finish_import(COMPARING) && pair.active);
    CHECK(v[0]==(v[24]<before[0]?v[24]:before[0]));
    CHECK(press(BACKSPACE) && !memcmp(before,v,sizeof before) && !memcmp(course,tiles,sizeof course));
    // A paused recorder owes a partial tick with a jump queued for it.
    // Playing or seeking B must not spend either part of that tick.
    int budget=8;
    CHECK(press(R) && press(F10) && playing && live && !building);
    CHECK(advance(last+10,&budget) && press(SPACE) && press(P) && debt==600 && jumps==1);
    if (reject) {
        const char *path=compare_path;
        compare_path=reject;
        memcpy(before,v,sizeof before);
        memcpy(course,tiles,sizeof course);
        CHECK(press(F10));
        int started=building==COMPARING;
        CHECK(finish_import(COMPARING) && !pair.active && !building && view());
        CHECK(notice && strstr(notice,"COMPARE FAILED") && live && !playing && debt==600 && jumps==1);
        CHECK(!memcmp(before,v,sizeof before) && !memcmp(course,tiles,sizeof course));
        printf("REJECTED after %d controls\n",started?completed:0);
        compare_path=path;
    }
    CHECK(press(F10) && finish_import(COMPARING) && pair.active && !jumps && !debt);
    CHECK(press(END));
    CHECK(send((Event){.mouse={.type=MOUSEDOWN,.button=1,.x=600,.y=465}}) && drag==SCRUB);
    CHECK(press(BACKSPACE) && live && !playing && jumps==1 && debt==600);
    CHECK(send((Event){.motion={.type=MOTION,.x=400,.y=465}}));
    CHECK(send((Event){.mouse={.type=MOUSEUP,.button=1}}));
    CHECK(live && !playing && jumps==1 && debt==600 && !v[0]);
    CHECK(press(P) && advance(last+7,&budget) && v[0]==1 && v[31]==16 && !jumps && debt==20);
    return 1;
}
