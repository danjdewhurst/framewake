// Fixture: yardcli --record-scene 12 3. Exercise the real event and update
// paths so a synchronous rebuild or a second pump in one frame fails here.
static int scene_probe(const char *prefix) {
    CHECK(open_path && save_path && destination()==save_path);
    CHECK(replacement(STARTUP,load(open_path)) && building==STARTUP);
    CHECK(!v[62] && update() && !building && v[62] && v[63]==23);
    CHECK(!v[0] && v[24]==92 && v[25]==1286 && v[26]==3);
    CHECK(press(I) && change(SEEK,12) && tiles[1]==1 && tiles[7]==-3600);
    CHECK(press(RIGHT) && v[0]==13 && tiles[1]==0 && tiles[7]==-3600);
    CHECK(v[15]==1 && v[5]==-3600 && capture(prefix,"held"));
    CHECK(press(C) && press(SPACE) && !live && !playing && !jumps && !v[61]);
    CHECK(press(J) && v[0]==37 && v[33]==3);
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
    CHECK(press(R) && !v[62] && live && playing && step() && v[0]==1);
    puts("Held lift, cancellation, grace trial, ghost, discard, keep and reopen passed");
    return 1;
}
