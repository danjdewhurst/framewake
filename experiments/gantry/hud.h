#include "hud_gl.h"

// HUD units map to whole framebuffer pixels. The pointer uses this same
// layout, even between a resize event and presentation of the next frame.
typedef struct { int w,h,scale,left,right,base; } Layout;
static Layout layout(int width, int height) {
    int scale = width/460 < height/280 ? width/460 : height/280;
    if (scale < 1) scale = 1;
    int base=height/scale-58;
    return (Layout){width/scale,height/scale,scale,127,width/scale-21,base>0?base:1};
}

static const char *const result[] = {"PLAYABLE","FELL","VENT HIT","DELIVERED"};
static const char *const jump[] = {"NONE","LAUNCHED","BUFFER USED","REJECTED"};

static void inspector(int x, int y, const int *v, int can_hold, int comparing) {
    rect(x,y,172,181,NAVY);
    rect(x,y,2,181,TEAL);
    x+=9;
    y+=6;
    label(x,y,TEAL,"INSPECT / BOUNDARY %05d",v[0]);
    rect(x,y+11,154,1,LINE);
    if (v[0]) {
        label(x,y+16,SOFT,"SUPPORT    %02d > %02d",v[34],v[15]);
        if (v[48]) label(x+116,y+16,CORAL,"OFF");
        label(x,y+26,IVORY,"INPUT %05d %c%c%c%c %s %s",v[0]-1,
              v[31]&1?'W':'-',v[31]&4?'A':'-',v[31]&2?'S':'-',v[31]&8?'D':'-',
              v[31]&32?"RUN":"---",v[31]&16?"JUMP":"----");
        label(x,y+36,v[33]==3?CORAL:TEAL,"JUMP  %s",jump[v[33]]);
        if (v[33]==3) label(x,y+46,CORAL,"NO SUPPORT / NO GRACE");
        else label(x,y+46,SOFT,"ELIGIBLE  %s",v[32]?"YES":"NO");
        label(x,y+56,IVORY,"GRACE %d>%d    BUFFER %d>%d",v[35],v[36],v[37],v[38]);
    } else {
        label(x,y+16,SOFT,"SUPPORT NOW %02d",v[15]);
        label(x,y+36,SOFT,"SPAWN / NO INPUT YET");
    }
    if (can_hold) {
        rect(x+113,y+14,41,11,LEMON);
        label(x+116,y+16,DARK,"H HOLD");
    }
    y+=5;
    rect(x,y+63,154,1,LINE);
    label(x,y+69,SOFT,"UNITS      X      Y     Z");
    label(x,y+80,IVORY,"WANT %6d %6d %5d",v[39],v[40],v[41]);
    label(x,y+91,IVORY,"MOVE %6d %6d %5d",v[42],v[43],v[44]);
    label(x,y+102,IVORY,"M/S  %6.2f %6.2f %5.2f",v[45]/36000.,v[46]/36000.,v[47]/36000.);
    label(x,y+113,SOFT,"HITS %02d/%02d  %02d/%02d %02d/%02d",v[53],v[54],v[55],v[56],v[57],v[58]);
    rect(x,y+125,154,1,LINE);
    if (comparing) {
        label(x,y+129,TEAL,"A ORIGINAL %-9s %05d",result[v[59]],v[49]);
        label(x,y+139,LEMON,"B VISIBLE  %-9s %05d",result[v[60]],v[24]);
        label(x,y+149,SOFT,"GRACE      A %d       B %d",v[50],v[26]);
        label(x,y+159,TEAL,v[10]?"A GHOST ON":"A ENDED / NO GHOST");
        return;
    }
    label(x,y+131,TEAL,"BASE %d  %-9s %05d",v[50],result[v[59]],v[49]);
    if (v[27]) {
        label(x,y+142,LEMON,"TEST %d  %-9s %05d",v[26],result[v[60]],v[24]);
        if (v[28]>=0) label(x,y+153,IVORY,"F FIRST DIFFERENCE %05d",v[28]);
        else label(x,y+153,IVORY,"NO DIFFERENCE");
    } else {
        if (v[30]>=0) label(x,y+142,IVORY,"L LAST SUPPORT     %05d",v[30]);
        if (v[29]>=0) label(x,y+153,CORAL,"J REJECTED JUMP    %05d",v[29]);
        else label(x,y+153,IVORY,"NO REJECTED JUMP");
    }
}

static void pair_panel(const Pair *pair, const int *v) {
    static const char *const groups[]={"INPUT","COURIER","TRACE","COLLIDER"};
    const int32_t *r=pair->report;
    rect(10,39,172,181,NAVY);
    rect(10,39,2,181,LEMON);
    label(19,45,LEMON,"SHARED INPUTS       %05d",r[0]);
    rect(19,56,154,1,LINE);
    label(19,61,SOFT,"FIRST CHANGE");
    label(129,61,SOFT,"A > B");
    for (int i=0;i<4;i++) {
        int y=75+i*14, selected=pair->selected==i;
        int at=i?pair_boundary(pair,i):r[3];
        U ink=selected?DARK:at<0?SOFT:IVORY;
        if (selected) rect(17,y-3,158,13,LEMON);
        label(20,y,ink,"%d %s",i+1,groups[i]);
        if (at<0) label(90,y,ink,!r[0] && (i==0 || i==2)?"NO STEPS":"NONE");
        else {
            label(90,y,ink,"%05d",at);
            if (!i) label(129,y,ink,"%02d > %02d",r[6],r[7]);
            if (i==3) label(129,y,ink,"ID %02d",r[11]);
        }
    }
    rect(19,131,154,1,LINE);
    int group=pair->selected, at=pair_boundary(pair,group);
    if (!r[0] && (group==0 || group==2)) {
        label(19,137,IVORY,"NO SHARED STEPS");
        label(19,148,SOFT,"ONLY THE START IS SHARED");
    } else if (at<0) {
        label(19,137,IVORY,"NO %s CHANGE",groups[group]);
        label(19,148,SOFT,"IN THE SHARED INTERVAL");
    } else if (!group) {
        label(19,137,IVORY,"%05d CHANGED / LAST %05d",r[5],r[4]);
        label(19,148,SOFT,"SEE BOUNDARY %05d",at);
    } else {
        const char *field=pair->detail[group-1];
        const char *values=strchr(field,' ');
        if (values) {
            label(19,137,IVORY,"%.*s",(int)(values-field),field);
            label(19,148,TEAL,"%s",values+1);
        } else label(19,137,SOFT,"FIELD UNAVAILABLE");
    }
    rect(19,160,154,1,LINE);
    label(19,166,SOFT,"TAILS");
    label(90,166,TEAL,"A");
    label(138,166,LEMON,"B");
    label(19,178,IVORY,"UNMATCHED");
    label(90,178,IVORY,"%05d   %05d",v[49]-r[0],v[24]-r[0]);
    label(19,190,IVORY,"UNUSED");
    label(90,190,IVORY,"%05d   %05d",r[1],r[2]);
    label(19,206,SOFT,"1 INPUT / 2-4 BOUNDARIES");
}

static int mark(Layout s, int at, int end) {
    return s.left + (end ? ((int64_t)(s.right-s.left)*at+end/2)/end : 0);
}

static void move_panel(const DeckForm *form, int at) {
    rect(10,39,205,137,NAVY);
    rect(10,39,2,137,LEMON);
    label(19,46,LEMON,"MOVE DECK");
    label(141,46,SOFT,"INPUT %05d",at);
    rect(19,58,187,1,LINE);
    for (int i=0;i<4;i++) {
        int y=64+i*17, selected=i==form->field;
        U ink=selected?DARK:IVORY;
        rect(19,y,187,15,selected?LEMON:LINE);
        if (!i) {
            label(24,y+4,ink,"FIXED DECK");
            label(165,y+4,ink,"< %02d >",form->deck);
        } else {
            label(24,y+4,ink,"%c OFFSET",'X'+i-1);
            label(123,y+4,ink,"%9s CM",form->cm[i-1]);
            if (selected && form->typing) rect(177,y+3,1,9,DARK);
        }
    }
    label(19,138,form->error?CORAL:TEAL,"%s",form->error?form->error:
          form->field?"+/- AND DIGITS   BKSP ERASE":"LEFT / RIGHT   CHANGE DECK");
    rect(19,152,187,1,LINE);
    label(19,160,IVORY,"ENTER APPLY");
    label(147,160,SOFT,"ESC CANCEL");
}

static void transport(Layout s, const int *v, int playing, const char *job, int completed, int editing,
                      int comparing, const char *notice) {
    int y=s.base, end=v[24], at=mark(s,v[0],end);
    rect(0,y,s.w,s.h-y+1,DARK);
    rect(0,y,s.w,1,TEAL);
    rect(16,y+5,16,14,LEMON);
    if (playing) {
        rect(21,y+8,2,8,DARK);
        rect(25,y+8,2,8,DARK);
    } else for (int i=0; i<5; i++) rect(21+i,y+8+i,1,9-i*2,DARK);
    label(39,y+9,IVORY,"%05d / %05d",v[0],end);
    rect(s.left,y+10,s.right-s.left,3,LINE);
    rect(s.left,y+10,at-s.left,3,TEAL);
    for (int i=0; i<=20; i++) rect(mark(s,i,20),y+14,1,i%5?2:4,SOFT);
    int original=v[27] && !comparing;
    int last=original?v[52]:v[30], denied=original?v[51]:v[29];
    if (last>=0 && last<=end) rect(mark(s,last,end)-1,y+6,3,7,TEAL);
    if (denied>=0 && denied<=end) rect(mark(s,denied,end)-1,y+6,3,7,CORAL);
    if (v[28]>=0 && v[28]<=end) rect(mark(s,v[28],end)-1,y+5,3,5,LEMON);
    rect(at-2,y+6,5,11,IVORY);
    rect(at-1,y+7,3,9,LEMON);
    if (editing) {
        label(18,y+24,TEAL,"TAB OR UP/DOWN   SELECT FIELD");
        label(18,y+36,IVORY,"OFFSETS IN WHOLE CENTIMETRES   Y IS UP");
        return;
    }
    if (job) {
        label(18,y+24,LEMON,"%s / %05d CONTROLS REPLAYED",job,completed);
        label(18,y+36,IVORY,"ESC CANCEL   SHOWING PREVIOUS SELECTION");
        return;
    }
    if (comparing) {
        label(18,y+24,TEAL,"P PLAY/PAUSE   {} STEP   1-4 FIRST CHANGE   I INSPECT   HOME/END SEEK");
        label(18,y+36,IVORY,"F5 SAVE B VISIBLE   F6 SAVE A ORIGINAL   BACKSPACE RETURN TO A");
        if (notice) label(18,y+47,LEMON,"%s",notice);
        return;
    }
    label(18,y+24,TEAL,"P PLAY/PAUSE   {} STEP   L SUPPORT   J MISS   F DIFF   I INSPECT");
    label(18,y+36,IVORY,v[27]?"K KEEP   BACKSPACE DISCARD   HOME/END SEEK   F5 SAVE":
        "R NEW RUN   C TAKE CONTROL   G DEMO   HOME/END SEEK   F5 SAVE   F9 OPEN");
}

static int hud(int width, int height, const int *v, int playing, int live,
               int inspect, const char *notice, const char *job, int completed,
               int can_hold, const uint32_t *hold, uint32_t targets, const uint32_t *moved,
               int can_move, const DeckForm *form, const int32_t *shift, const Pair *pair) {
    Layout s=layout(width,height);
    used=0;
    rect(10,10,205,25,NAVY);
    for (int i=0;i<3;i++) rect(17+i*4,17,3,11-i*3,LEMON);
    label(35,19,IVORY,"GANTRY");
    rect(78,16,1,13,LINE);
    label(87,19,v[27]?LEMON:TEAL,"%s",pair?"COMPARE":v[27]?"TRIAL":live?"LIVE":"ORIGINAL");
    label(144,19,v[2]==1||v[2]==2?CORAL:IVORY,"%s",
          v[2]?result[v[2]]:playing?live?"RECORDING":"REPLAY":"PAUSED");
    rect(s.w-154,10,144,25,NAVY);
    int cells=0;
    for (int i=0;i<5;i++) {
        int x=s.w-146+13*i, on=v[1]&(1<<i);
        rect(x+2,16,5,2,on?LEMON:SOFT);
        rect(x,18,9,11,on?LEMON:SOFT);
        rect(x+1,19,7,9,DARK);
        if (on) { rect(x+2,20,5,7,LEMON); cells++; }
    }
    label(s.w-75,19,LEMON,"CELLS %d/5",cells);
    if (inspect) inspector(s.w-182,39,v,can_hold && !form->mask,pair!=NULL);
    if (pair) {
        if (inspect) pair_panel(pair,v);
    } else if (form->mask) {
        move_panel(form,v[0]);
    } else {
        rect(10,39,205,18,NAVY);
        label(17,45,LEMON,"GRACE %d",v[26]);
        label(72,45,IVORY,job?"PLEASE WAIT":moved?"KEEP OR DISCARD FIRST":
              v[61]?"MANUAL TRIAL":"[ ] TRY A NEW RULE");
        int y=61;
        if (shift) {
            rect(10,y,205,32,NAVY);
            label(17,y+6,LEMON,"DECK %02d MOVED / INPUT %05d",shift[1],shift[0]);
            label(17,y+18,IVORY,"X%+d Y%+d Z%+d CM",shift[2],shift[3],shift[4]);
            y+=36;
        } else if (can_move) {
            rect(10,y,205,19,NAVY);
            rect(17,y+4,11,11,LEMON);
            label(20,y+6,DARK,"M");
            label(35,y+6,IVORY,"MOVE DECK");
            label(141,y+6,SOFT,"INPUT %05d",v[0]);
            y+=23;
        }
        if (hold) {
            rect(10,y,205,19,NAVY);
            label(17,y+6,LEMON,"DECK %02u HELD / BOUNDARY %05u",hold[1],hold[0]);
            y+=23;
        }
        if (moved || targets) {
            rect(10,y,205,19,NAVY);
            if (moved) label(17,y+6,LEMON,"PRESS %u > %u",moved[0],moved[1]);
            else label(17,y+6,LEMON,"PRESS %d  %s%s",v[0]-1,
                       targets&1?"Q EARLIER  ":"",targets&2?"E LATER":"");
            y+=23;
        }
        if (notice) {
            rect(10,y,205,19,DARK);
            label(17,y+6,LEMON,"%s",notice);
        }
    }
    if (!pair && v[62]) {
        int y=s.base-(v[61]?50:28);
        rect(10,y,145,18,NAVY);
        label(17,y+6,TEAL,"GSCN SCENE / %02d BODIES",v[63]);
    }
    if (!pair && !form->mask && !job && (!v[62] || v[61])) {
        rect(10,s.base-28,s.w>=560?218:176,18,NAVY);
        label(17,s.base-22,IVORY,s.w>=560?"WASD MOVE   SHIFT RUN   SPACE JUMP":
          "WASD  SHIFT RUN  SPACE JUMP");
    }
    transport(s,v,playing,job,completed,form->mask!=0,pair!=NULL,notice);
    if (!job && s.w>=560) {
        rect(s.w-99,s.base+23,1,21,LINE);
        label(s.w-85,s.base+24,SOFT,"DRAG ORBIT");
        label(s.w-85,s.base+36,SOFT,"WHEEL ZOOM");
    }
    return draw_hud(width,height,s.scale);
}
