// HUD coordinates are whole multiples of framebuffer pixels.
enum { HEADER=26, FOOTER=104 };
static const U panel=0x10253dffu;

static int pane(Pane *p, Pane *other, int x, int w, int h, int scale) {
    const int32_t *v=p->row;
    U accent=p==&source?TEAL:LEMON;
    rect(x+11,6,14,14,accent);
    label(x+15,10,DARK,p==&source?"A":"B");
    label(x+32,10,IVORY,"%s",p->id?p->name:"NO REVISION");
    int y=h-FOOTER;
    if (p->id) label(x+w-64,10,SOFT,"%s %03d",v[2]==1?"FELL":"END",v[1]);
    if (!p->id || at>v[1]) {
        if (p->id) label(x+w/2-60,(HEADER+y)/2,SOFT,"NO FRAME AFTER %03d",v[1]);
        else label(x+w/2-75,(HEADER+y)/2,SOFT,"DROP A PACK OR PRESS 1-3");
        return 1;
    }
    if (!jump_view(p->id,at,p->row,LEN(p->row))) return 0;
    int height=(y-HEADER)*scale;
    camera[3]=(float)(w*scale)/height;
    int n=prepare(p,other->id,at);
    glBindTexture(TEX,p->texture);
    glViewport(x*scale,FOOTER*scale,w*scale,height);
    if (!scene_draw(&scene,frame,LEN(frame),n)) return 0;

    rect(x,y,w,42,panel);
    if (!at) {
        label(x+12,y+17,SOFT,"SPAWN / NO MOVEMENT YET");
        return 1;
    }
    int blocked=v[19]==v[3] && v[12]!=v[15];
    label(x+12,y+7,SOFT,"AXIS   REQUEST   MOVED    M/S");
    for (int i=0;i<2;i++) {
        int line=y+18+i*11;
        label(x+18,line,accent,i?"Y":"X");
        label(x+42,line,IVORY,"%9d",v[12+i]);
        label(x+108,line,!i && blocked?CORAL:IVORY,"%5d",v[15+i]);
        label(x+150,line,IVORY,"%6.2f",v[30+i]/36000.);
    }
    int right=x+w-79;
    rect(right-7,y+7,1,28,LINE);
    if (blocked) {
        label(right,y+12,CORAL,"BLOCKED X");
        label(right,y+23,SOFT,"ID %u",(U)v[19]);
    } else if (v[11]) {
        label(right,y+12,TEAL,"SUPPORTED");
        label(right,y+23,SOFT,"ID %u",(U)v[11]);
    } else label(right,y+17,accent,"AIRBORNE");
    return 1;
}

static void controls(int w, int h) {
    static const char *const names[]={"ART","BOUNDS","SOLIDS","SIDE"};
    int y=h-62;
    rect(0,y,w,1,LINE);
    label(12,y+8,SOFT,playing?"PLAYING":"PAUSED");
    label(12,y+19,IVORY,"BOUNDARY %03d / %03d",at,last());
    int left=135, width=w-left-133;
    for (int i=0;i<2;i++) {
        Pane *p=i?&trial:&source;
        int line=y+10+i*10;
        label(left-10,line,i?LEMON:TEAL,i?"B":"A");
        rect(left,line+2,width,3,LINE);
        if (p->id) rect(left,line+2,width*p->row[1]/last(),3,i?LEMON:TEAL);
    }
    int cursor=left+width*at/last();
    rect(cursor-2,y+6,5,3,IVORY);
    rect(cursor-1,y+9,3,21,IVORY);
    int side=w-118;
    label(side,y+8,IVORY,"C %-6s  W %s",names[mode],wide?"WIDE":"FOLLOW");
    if (notice) label(side,y+20,CORAL,"%s",notice);
    else if (first()>=0) {
        const int32_t *v=trial.row;
        label(side,y+20,CORAL,"F %s %03d",
              v[8]>=0?"BLOCK":v[7]>=0?"CONTACT":v[5]>=0?"ACTOR":"COLLIDER",first());
    } else label(side,y+20,SOFT,trial.id?"NO MARKERS":"DROP ONE PACK");
    rect(0,y+34,w,1,LINE);
    label(12,y+40,IVORY,"{} STEP   SPACE PLAY/PAUSE   HOME/END SEEK   DRAG ORBIT   WHEEL ZOOM   R RESET");
    label(12,y+51,SOFT,"1 ORIGINAL   2 ART ONLY   3 RAISED   DROP .PACK   C VIEW   W RANGE   ESC CLEAR   Q QUIT");
}

static int render(int width, int height) {
    int scale=width/SMALL_W<height/SMALL_H?width/SMALL_W:height/SMALL_H;
    if (scale<1) scale=1;
    int w=width/scale, h=height/scale, half=w/2;
    if (w<SMALL_W || h<SMALL_H) return 1;
    glClearColor(11/255.f,28/255.f,49/255.f,1);
    glClear(COLOR|DEPTH);
    used=0;
    if (!pane(&source,&trial,0,half,h,scale) ||
        !pane(&trial,&source,w-half,half,h,scale)) return 0;
    rect(half-1,0,w-2*half+2,h-62,DARK);
    controls(w,h);
    glViewport(0,0,width,h*scale);
    return draw_hud(width,h*scale,scale);
}
