// Start on the unedited demo. The short hold can finish in one update,
// so cancel once before pumping and once during the longer grace retry.
static int hold_probe(const char *prefix, uint8_t *recorded) {
    uint32_t hold[2];
    int32_t paused[64], layout_before[207];
    CHECK(press(I) && change(SEEK,12) && yard_moving_support(yard)==1);
    memcpy(paused,v,sizeof paused);
    memcpy(layout_before,tiles,sizeof layout_before);
    CHECK(capture(prefix,"hold-ready") && press(P) && press(H) && playing && !building);
    CHECK(press(P) && press(H) && building==HOLDING && !completed);
    CHECK(press(ESC) && !building && !quit && view() && !memcmp(paused,v,sizeof paused));
    CHECK(press(H) && building==HOLDING && update() && !building);
    CHECK(v[27] && v[62] && v[0]==12 && v[28]==13 && v[24]==92);
    CHECK(yard_trial_hold(yard,hold,2) && hold[0]==12 && hold[1]==1);
    int size=yard_save(yard,0,recorded,MAX_FILE);
    CHECK(size>0 && size<=MAX_FILE);
    CHECK(press(LEFT) && press(H) && !building && press(F) && v[0]==13);
    CHECK(!tiles[1] && tiles[7]==-3600 && v[10] && v[5]!=v[12] && capture(prefix,"hold-trial"));
    CHECK(press(RBRACKET) && update() && building==RETRYING && completed==480);
    CHECK(yard_trial_hold(yard,hold,2) && hold[0]==12 && hold[1]==1);
    CHECK(press(ESC) && !building && view() && v[26]==3 && v[0]==13 && v[27]);
    CHECK(press(RBRACKET) && update() && update() && update() && !building);
    CHECK(v[26]==4 && v[28]==13 && v[24]==1286 && yard_trial_hold(yard,hold,2));
    CHECK(hold[0]==12 && hold[1]==1 && capture(prefix,"hold-grace"));
    uint32_t moved[2];
    CHECK(press(J) && v[0]==37 && press(KEY_Q) && building==MOVING_JUMP);
    CHECK(update() && update() && update() && !building && v[26]==4 && v[28]==13);
    CHECK(yard_trial_jump(yard,moved,2) && moved[0]==36 && moved[1]==35);
    CHECK(yard_trial_hold(yard,hold,2) && hold[0]==12 && hold[1]==1);
    CHECK(press(F) && v[0]==13 && capture(prefix,"hold-jump"));
    CHECK(press(BACKSPACE) && !memcmp(paused,v,sizeof paused) && !memcmp(layout_before,tiles,sizeof tiles));
    CHECK(!yard_trial_hold(yard,hold,2) && press(I) && !inspect);
    return size;
}

// Fixture: yardcli --record-scene 12 3. Exercise the real event and update
// paths so a synchronous rebuild or a second pump in one frame fails here.
static int scene_probe(const char *prefix) {
    uint8_t recorded[MAX_FILE], imported[MAX_FILE];
    int size=hold_probe(prefix,recorded);
    CHECK(size>0);
    CHECK(open_path && save_path && destination()==save_path);
    CHECK(replacement(STARTUP,load(open_path)) && building==STARTUP);
    CHECK(!v[62] && update() && !building && v[62] && v[63]==23);
    CHECK(!v[0] && v[24]==92 && v[25]==1286 && v[26]==3);
    CHECK(yard_save(yard,0,imported,sizeof imported)==size && !memcmp(imported,recorded,size));
    CHECK(press(I) && change(SEEK,12) && tiles[1]==1 && tiles[7]==-3600);
    CHECK(press(RIGHT) && v[0]==13 && tiles[1]==0 && tiles[7]==-3600);
    CHECK(v[15]==1 && v[5]==-3600 && capture(prefix,"held"));
    CHECK(press(H) && !building && !v[27] && v[0]==13);
    CHECK(press(C) && press(SPACE) && !live && !playing && !jumps && !v[61]);
    CHECK(press(J) && v[0]==37 && v[33]==3);
    SDL_SetWindowSize(window,920,560);
    CHECK(jump_probe(prefix) && width==920 && height==560);
    SDL_SetWindowSize(window,1280,720);
    int32_t miss[64], before[207];
    memcpy(miss,v,sizeof miss);
    memcpy(before,tiles,sizeof before);
    CHECK(press(P));
    debt=600;
    CHECK(press(RBRACKET) && building==RETRYING && !playing && debt==600);
    CHECK(update() && building && completed==480 && capture(prefix,"progress"));
    CHECK(press(P) && press(LEFT) && press(R) && press(G) && press(C) && press(F9));
    CHECK(send((Event){.mouse={.type=MOUSEDOWN,.button=1,.x=700,.y=630}}));
    CHECK(!drag && !playing && update() && building && completed==960);
    CHECK(press(ESC) && !building && !quit && debt==600 && view());
    CHECK(!memcmp(miss,v,sizeof miss) && !memcmp(before,tiles,sizeof before));

    CHECK(press(RBRACKET) && update() && update() && building && update() && !building);
    CHECK(!debt && v[0]==37 && v[27] && v[26]==4 && v[28]==33 && v[33]==1);
    CHECK(v[10] && v[12]==miss[5] && v[5]>miss[5] && capture(prefix,"scene-trial"));
    CHECK(press(F) && v[0]==33 && change(SEEK,52) && capture(prefix,"ghost"));
    CHECK(press(RBRACKET) && update() && building && press(BACKSPACE) && press(K));
    CHECK(press(ESC) && view() && v[27] && v[26]==4 && v[0]==52);
    CHECK(change(SEEK,92) && v[10]);
    CHECK(press(P) && step() && !live && v[0]==93 && !v[10]);
    CHECK(press(END) && v[0]==1286 && v[2]==3 && v[1]==31);
    CHECK(press(BACKSPACE) && !memcmp(miss,v,sizeof miss) && !memcmp(before,tiles,sizeof before));
    CHECK(press(RBRACKET) && update() && update() && update() && press(K));
    CHECK(!v[27] && v[0]==37 && v[26]==4 && press(F5) && open_path==save_path);
    CHECK(!save(save_path) && press(R) && !v[62] && press(SPACE) && jumps==1);
    CHECK(press(P) && press(H) && !building && live && jumps==1 && press(P));
    debt=600;
    open_path="";
    int budget=8;
    CHECK(press(F9) && !building && !playing && live && advance(last+100,&budget));
    CHECK(v[0]==0 && debt==600 && jumps==1 && press(P));
    open_path=save_path;
    CHECK(press(F9) && building==OPENING && update() && completed==480 && !v[62]);
    CHECK(press(ESC) && !v[62] && !playing && live && debt==600 && jumps==1);
    CHECK(press(P) && advance(last+7,&budget) && v[0]==1 && (v[31]&16) && debt==20 && !jumps);
    CHECK(press(F9) && update() && update() && update() && !building);
    CHECK(!debt && !live && v[62] && v[26]==4 && !v[0] && press(END) && v[0]==1286 && v[2]==3);
    SDL_SetWindowSize(window,920,560);
    CHECK(capture(prefix,"small") && width==920 && height==560);
    // A winning demo takes three updates. Cancel a partially replayed
    // hold, then keep it and verify the recording can replace it again.
    CHECK(press(G) && press(RBRACKET) && press(K) && change(SEEK,12));
    CHECK(press(H) && update() && building==HOLDING && completed==480 && !v[62]);
    CHECK(capture(prefix,"hold-progress") && press(ESC) && !building && !quit && view());
    CHECK(v[0]==12 && !v[27] && !v[62] && yard_moving_support(yard)==1);
    CHECK(press(H) && update() && update() && update() && !building && v[27]);
    CHECK(press(F9) && !building && v[27] && press(K) && !v[27] && v[62]);
    CHECK(press(F9) && building==OPENING && update() && update() && update() && !building);
    CHECK(!v[0] && v[62] && v[26]==4);
    CHECK(press(R) && !v[62] && live && playing && step() && v[0]==1);
    puts("Held lift, cancellation, grace trial, ghost, discard, keep and reopen passed");
    return 1;
}
