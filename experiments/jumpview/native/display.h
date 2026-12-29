// HUD coordinates are whole multiples of framebuffer pixels.
enum { HEADER=26, FOOTER=118, RAIL=135, MARGIN=133 };
static const U panel=0x10253dffu;

static int scale_for(int width, int height) {
    int n=width/SMALL_W<height/SMALL_H?width/SMALL_W:height/SMALL_H;
    return n<1?1:n;
}

// Mouse events use window coordinates. The HUD uses scaled framebuffer
// pixels. Convert with the current drawable even between resize and paint.
static int scrub(int px, int py, int drag) {
    int width,height,ww,wh;
    SDL_GL_GetDrawableSize(window,&width,&height);
    SDL_GetWindowSize(window,&ww,&wh);
    if (ww<=0 || wh<=0 || width<SMALL_W || height<SMALL_H) return 0;
    int scale=scale_for(width,height);
    int length=width/scale-RAIL-MARGIN;
    double x=(double)px*width/ww/scale-RAIL;
    double y=(double)(wh-py)*height/wh/scale;
    if (!drag && (x< -4 || x>length+4 || y<31 || y>58)) return 0;
    seek(x<=0?0:x>=length?last():(int)round(x*last()/length));
    notice=NULL;
    return 1;
}

static void vector_line(int x, int y, const char *name, const int32_t *v, U color) {
    label(x,y,SOFT,"%s",name);
    label(x+80,y,color,"%d  %d  %d",v[0],v[1],v[2]);
}

static void trace_panel(int x, int w, int height, const int32_t *v, U accent) {
    int y=HEADER+(height-168)/2;
    rect(x,HEADER,w,height,DARK);
    x+=12;
    if (at) {
        label(x,y,accent,"INPUT %03d   MASK %d   CAN JUMP %s",at-1,v[9],v[39]?"YES":"NO");
        label(x,y+13,SOFT,"SUPPORT START %d   END %d",v[10],v[11]);
        vector_line(x,y+31,"REQUEST XYZ",v+12,IVORY);
        vector_line(x,y+43,"MOVED XYZ",v+15,IVORY);
        for (int i=0;i<3;i++)
            label(x,y+59+i*11,v[18+i*2] || v[19+i*2]?accent:SOFT,
                  "%c LOW/HIGH   %d / %d",'X'+i,v[18+i*2],v[19+i*2]);
    } else {
        label(x,y,accent,"SPAWN   SUPPORT %d",v[11]);
        label(x,y+13,SOFT,"NO INPUT OR CONTACT TRACE YET");
    }
    vector_line(x,y+97,"COURIER MIN",v+24,IVORY);
    vector_line(x,y+109,"COURIER MAX",v+27,IVORY);
    vector_line(x,y+121,"VELOCITY",v+30,IVORY);
    label(x,y+137,accent,at?"DECK %d":"PLANNED DECK %d",v[3]);
    vector_line(x,y+149,"DECK MIN",v+33,IVORY);
    vector_line(x,y+161,"DECK MAX",v+36,IVORY);
}

static int pane(Pane *p, Pane *other, int x, int w, int h, int scale) {
    const int32_t *v=p->row;
    U accent=p==&source?TEAL:LEMON;
    rect(x+11,6,14,14,accent);
    label(x+15,10,DARK,p==&source?"A":"B");
    const char *name=p->id?p->name:"NO REVISION";
    if (parked.id && p==&source) name="BEFORE / JUMP INPUT 0";
    label(x+32,10,IVORY,"%s",name);
    int y=h-FOOTER;
    if (p->id) label(x+w-64,10,SOFT,"%s %03d",v[2]==1?"FELL":"END",v[1]);
    if (!p->id || at>v[1]) {
        if (p->id) label(x+w/2-60,(HEADER+y)/2,SOFT,"NO FRAME AFTER %03d",v[1]);
        else label(x+w/2-75,(HEADER+y)/2,SOFT,"DROP A PACK OR PRESS 1-3");
        return 1;
    }
    if (!jump_view(p->id,at,p->row,LEN(p->row))) return 0;
    if (tracing) trace_panel(x,w,y-HEADER,v,accent);
    else {
        int height=(y-HEADER)*scale;
        camera[3]=(float)(w*scale)/height;
        int n=prepare(p,other->id,at);
        glBindTexture(TEX,p->texture);
        glViewport(x*scale,FOOTER*scale,w*scale,height);
        if (!scene_draw(&scene,frame,LEN(frame),n)) return 0;
    }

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
    if (trial.id) {
        const int32_t *v=trial.row;
        int through=source.row[1]<v[1]?source.row[1]:v[1];
        label(12,y-10,IVORY,"PAIRED 0-%d   UNPAIRED %d",through,last()-through);
        static const char *const marks[]={"4 BOX","5 ACTOR","6 TRACE","7 TOUCH","8 LIMIT"};
        for (int i=0;i<5;i++) {
            int t=v[4+i], x=w-365+73*i;
            label(x,y-10,SOFT,"%s",marks[i]);
            if (t<0) label(x+48,y-10,SOFT,"-");
            else label(x+48,y-10,t==at?CORAL:IVORY,"%d",t);
        }
    } else label(12,y-10,SOFT,"A ONLY / CHOOSE A REVISION TO COMPARE");
    label(12,y+8,SOFT,playing?"PLAYING":"PAUSED");
    label(12,y+19,IVORY,"BOUNDARY %03d / %03d",at,last());
    int left=RAIL, width=w-left-MARGIN;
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
    label(side,y+8,IVORY,"C %-6s  W %s",tracing?"TRACE":names[mode],wide?"WIDE":"FOLLOW");
    if (notice) label(side,y+20,CORAL,"%s",notice);
    else if (first()>=0) {
        const int32_t *v=trial.row;
        label(side,y+20,CORAL,"F %s %03d",
              v[8]>=0?"BLOCK":v[4]>=0?"COLLIDER":v[5]>=0?"ACTOR":v[6]>=0?"TRACE":"CONTACT",first());
    } else label(side,y+20,SOFT,trial.id?"NO MARKERS":"DROP ONE PACK");
    rect(0,y+34,w,1,LINE);
    label(12,y+40,IVORY,"{} STEP  SPACE PLAY HOME/END  DRAG ORBIT  WHEEL ZOOM  R RESET  T TRACE  F DIFF  S SAVE FJMP");
    label(12,y+51,SOFT,parked.id?
          "J UNDO  4-8 MARKS  DROP .FJMP  C VIEW  W RANGE  A/B SAVE BEFORE/LATER  ESC BACK  Q QUIT":
          "J LATER  1-3 SAMPLES  4-8 MARKS  DROP .PACK/.FJMP  C VIEW  W RANGE  A/B SAVE  ESC  Q QUIT");
}

static int render(int width, int height) {
    int scale=scale_for(width,height);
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
