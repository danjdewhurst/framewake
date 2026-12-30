static int type_text(const char *s) {
    Event e={.type=TEXTINPUT};
    CHECK(strlen(s)<sizeof e.text.value);
    strcpy(e.text.value,s);
    return send(e);
}

// Apply the catch at input 32, first as a reversible experiment and
// then as a saved scene. Driving from 32 must still execute the edit.
static int deck_probe(const char *prefix) {
    int32_t shift[5], before[64], bodies[207];
    const int32_t expected[]={32,2,-150,-50,0};
    uint8_t original[MAX_FILE], bytes[MAX_FILE];
    CHECK(press(I) && press(L) && v[0]==32);
    memcpy(before,v,sizeof before);
    memcpy(bodies,tiles,sizeof bodies);
    int size=yard_save(yard,0,original,sizeof original);
    CHECK(size>0 && press(P) && press(M) && playing && !form.mask && press(P));
    CHECK(send((Event){.key={.type=KEYDOWN,.scan=W}}) && held[W]);
    CHECK(SDL_IsTextInputActive());
    CHECK(press(M) && form.mask && form.deck==2 && capture(prefix,"deck-form"));
    CHECK(send((Event){.mouse={.type=MOUSEDOWN,.button=1,.x=600,.y=300}}) && drag==ORBIT);
    CHECK(send((Event){.window={.type=WINDOW,.event=FOCUS_LOST}}) && !drag && !held[W]);
    CHECK(press(RIGHT) && form.deck==3 && press(RIGHT) && form.deck==5);
    CHECK(press(LEFT) && press(LEFT) && form.deck==2);
    CHECK(press(P) && press(R) && press(F9) && press(SPACE) && !playing && !jumps);
    CHECK(send((Event){.mouse={.type=MOUSEDOWN,.button=1,.x=700,.y=630}}));
    CHECK(!drag && v[0]==32 && press(TAB) && type_text("-") && press(ENTER));
    CHECK(form.mask && form.error && !building && type_text("10000000"));
    CHECK(press(ENTER) && form.error && !building && type_text("0") && press(TAB) && type_text("0"));
    CHECK(press(ENTER) && form.mask && form.error && !building && press(ESC) && !form.mask && !quit);
    const char *invalid[]={"1.5","1,5","1/2","1-2"," 4","1e2","0000000000000001","−150"};
    CHECK(SDL_IsTextInputActive() && press(M) && press(TAB));
    for (size_t i=0;i<sizeof invalid/sizeof *invalid;i++) {
        CHECK(type_text(invalid[i]) && press(ENTER));
        CHECK(form.mask && form.field==1 && form.error && !building);
    }
    CHECK(press(ESC) && view() && !memcmp(before,v,sizeof before) && !memcmp(bodies,tiles,sizeof bodies));
    CHECK(yard_save(yard,0,bytes,sizeof bytes)==size && !memcmp(bytes,original,size));
    SDL_SetWindowSize(window,920,560);
    // Scancode 56 produces a minus on the German layout. Only text edits the field.
    CHECK(press(M) && press(DOWN) && press(56) && !form.typing && type_text("-") && type_text("150"));
    CHECK(press(TAB) && type_text("-50") && press(TAB) && type_text("+1"));
    CHECK(press(BACKSPACE) && type_text("0"));
    int32_t entered[3];
    CHECK(offsets(&form,entered) && !memcmp(entered,expected+2,sizeof entered));
    CHECK(capture(prefix,"deck-small") && press(ENTER) && building==MOVING_DECK && SDL_IsTextInputActive());
    CHECK(update() && completed==480 && press(M) && !form.mask && press(ESC));
    CHECK(!building && view() && !memcmp(before,v,sizeof before) && !memcmp(bodies,tiles,sizeof bodies));
    SDL_SetWindowSize(window,1280,720);
    CHECK(press(M) && press(ENTER) && update() && update() && update() && !building);
    CHECK(v[27] && v[0]==32 && v[28]==50 && v[24]==1286 && v[60]==3);
    CHECK(yard_trial_deck(yard,shift,5) && !memcmp(shift,expected,sizeof shift));
    CHECK(press(F) && v[0]==50 && !v[34] && v[15]==2 && v[55]==2 && capture(prefix,"deck-trial"));
    CHECK(recovery_probe());
    CHECK(press(M) && !form.mask && press(RBRACKET) && update() && update() && update());
    CHECK(v[26]==4 && press(J) && v[0]==37 && press(KEY_Q) && building==MOVING_JUMP);
    CHECK(update() && update() && update() && !building && v[26]==4);
    CHECK(yard_trial_deck(yard,shift,5) && !memcmp(shift,expected,sizeof shift));
    CHECK(press(BACKSPACE) && !memcmp(before,v,sizeof before) && !memcmp(bodies,tiles,sizeof bodies));
    CHECK(yard_save(yard,0,bytes,sizeof bytes)==size && !memcmp(bytes,original,size));
    CHECK(press(M) && press(ENTER) && update() && update() && update() && press(K));
    CHECK(!v[27] && v[62] && !yard_trial_deck(yard,shift,5));
    int n=yard_save(yard,0,bytes,sizeof bytes);
    CHECK(n>0 && press(G) && replacement(OPENING,yard_prepare(yard,bytes,n)));
    CHECK(update() && update() && update() && !building && v[62] && change(SEEK,32));
    CHECK(press(C) && live && send((Event){.key={.type=KEYDOWN,.scan=W}}));
    for (int at=32;at<50;at++) {
        if (at==36) CHECK(press(SPACE));
        CHECK(step() && v[0]==at+1 && v[31]==(at==36?17:1));
    }
    CHECK(send((Event){.key={.type=KEYUP,.scan=W}}) && !v[34] && v[15]==2 && v[55]==2);
    CHECK(press(BACKSPACE) && v[0]==32 && press(G) && press(I) && !inspect);
    puts("Deck form, staged catch, grace, timing, discard, keep, reopen and drive passed");
    return 1;
}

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

static int drive_probe(const char *prefix, const uint8_t *original, int size) {
    uint8_t bytes[MAX_FILE], driven[MAX_FILE];
    CHECK(press(END) && v[2] && press(C) && !playing && !live && !v[27]);
    CHECK(change(SEEK,12) && press(C) && playing && live && v[61] && v[62]);
    CHECK(v[24]==12 && v[25]==12 && tiles[1]==1);
    CHECK(yard_save(yard,0,bytes,sizeof bytes)==32+12 && !bytes[24]);
    CHECK(send((Event){.key={.type=KEYDOWN,.scan=W}}));
    CHECK(press(SPACE) && send((Event){.key={.type=KEYDOWN,.scan=SPACE,.repeat=1}}));
    CHECK(step() && v[0]==13 && v[31]==17 && !jumps && !tiles[1] && tiles[7]==-3600);
    CHECK(v[10] && v[28]==13 && capture(prefix,"scene-drive"));
    CHECK(press(P) && press(KEY_Q) && press(KEY_E) && press(RBRACKET) && press(H));
    CHECK(!building && v[61] && v[26]==3 && !jump_targets());
    CHECK(press(LEFT) && !live && tiles[1]==1 && v[0]==12);
    // Force an append away from the tip to exercise a refused live tick.
    CHECK(press(END) && press(P) && yard_command(yard,SEEK,12) && view());
    int budget=8;
    CHECK(press(SPACE) && advance(last+100,&budget) && budget==7);
    CHECK(!playing && !jumps && !debt && view() && v[0]==12 && v[24]==13);
    CHECK(press(END) && !tiles[1] && press(P) && live && step() && v[31]==1);
    CHECK(send((Event){.key={.type=KEYUP,.scan=W}}));
    CHECK(press(HOME) && !live && !v[0]);
    // The saved path is equivalent to --drive held.gscn 12 with bytes
    // 17, 1. Check the controls and both edits, even when rewound.
    int n=yard_save(yard,0,driven,sizeof driven);
    CHECK(n==32+14+76 && size==32+1286+76 && driven[16]==14);
    CHECK(!memcmp(driven,original,16) && !memcmp(driven+20,original+20,8));
    CHECK(!memcmp(driven+28,original+28,12) && driven[40]==17 && driven[41]==1);
    CHECK(!memcmp(driven+28+14,original+28+1286,76));
    CHECK(yard_save(yard,1,bytes,sizeof bytes)==size && !memcmp(bytes,original,size));
    CHECK(press(END) && press(K) && !playing && !live && !v[27] && !v[61] && v[62]);
    CHECK(v[0]==14 && v[24]==14 && yard_save(yard,0,bytes,sizeof bytes)==n && !memcmp(bytes,driven,n));
    CHECK(replacement(OPENING,yard_prepare(yard,driven,n)) && update() && !building);
    CHECK(press(END) && v[0]==14 && !tiles[1] && v[31]==1);

    // Keep before the hold. A new branch must not inherit the pending edit.
    CHECK(change(SEEK,12) && press(C) && press(K) && v[62] && !playing && v[24]==12);
    CHECK(press(C) && step() && tiles[1]==1 && tiles[7]==-3900 && press(BACKSPACE));
    CHECK(press(F9) && update() && !building && v[24]==92);
    CHECK(change(SEEK,12) && press(C));
    for (int t=13;t<=93;t++) CHECK(step() && v[0]==t && v[10]==(t<=92));
    CHECK(press(BACKSPACE) && v[0]==12 && !v[27] && !playing && tiles[1]==1);
    CHECK(yard_save(yard,0,bytes,sizeof bytes)==size && !memcmp(bytes,original,size));
    return 1;
}

// Fixture: yardcli --record-scene 12 3. Exercise the real event and update
// paths so a synchronous rebuild or a second pump in one frame fails here.
static int scene_probe(const char *prefix) {
    uint8_t recorded[MAX_FILE], imported[MAX_FILE];
    CHECK(deck_probe(prefix));
    int size=hold_probe(prefix,recorded);
    CHECK(size>0);
    CHECK(open_path && save_path && destination()==save_path);
    CHECK(replacement(STARTUP,load(open_path)) && building==STARTUP);
    CHECK(!v[62] && update() && !building && v[62] && v[63]==23);
    CHECK(!v[0] && v[24]==92 && v[25]==1286 && v[26]==3);
    CHECK(yard_save(yard,0,imported,sizeof imported)==size && !memcmp(imported,recorded,size));
    CHECK(press(I) && drive_probe(prefix,recorded,size) && tiles[1]==1 && tiles[7]==-3600);
    CHECK(press(RIGHT) && v[0]==13 && tiles[1]==0 && tiles[7]==-3600);
    CHECK(v[15]==1 && v[5]==-3600 && capture(prefix,"held"));
    CHECK(press(H) && !building && !v[27] && v[0]==13);
    CHECK(press(J) && v[0]==37 && v[33]==3);
    SDL_SetWindowSize(window,920,560);
    CHECK(jump_probe(prefix) && width==920 && height==560);
    SDL_SetWindowSize(window,1280,720);
    int32_t miss[64], before[207];
    memcpy(miss,v,sizeof miss);
    memcpy(before,tiles,sizeof before);
    CHECK(press(P));
    CHECK(advance(last+10,&(int){8}));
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
    CHECK(press(BACKSPACE) && debt==600 && !memcmp(miss,v,sizeof miss) && !memcmp(before,tiles,sizeof before));
    CHECK(press(RBRACKET) && update() && update() && update() && press(K));
    CHECK(!v[27] && v[0]==37 && v[26]==4 && press(F5) && open_path==save_path);
    CHECK(!save(save_path) && press(R) && !v[62] && press(SPACE) && jumps==1);
    CHECK(press(P) && press(M) && !form.mask && press(H) && !building && live && jumps==1 && press(P));
    CHECK(advance(last+10,&(int){8}));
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
