// A nonzero mask owns keyboard input until the user applies or cancels.
// Keep unfinished signs and empty values local to the form.
typedef struct {
    uint32_t mask;
    int deck, field, typing;
    char cm[3][10];
    const char *error;
} DeckForm;

static void cycle_deck(DeckForm *form, int direction) {
    do form->deck=(form->deck+direction+32)%32;
    while (!(form->mask & (1u<<form->deck)));
}

static DeckForm deck_form(uint32_t mask) {
    DeckForm form={.mask=mask,.cm={"-150","-50","0"}};
    if (mask) cycle_deck(&form,1);
    return form;
}

static void edit_field(DeckForm *form, int k) {
    if (k==UP || k==DOWN || k==TAB) {
        form->field=(form->field+(k==UP?3:1))%4;
        form->typing=0;
    } else if (!form->field) {
        if (k==LEFT || k==RIGHT) cycle_deck(form,k==LEFT?-1:1);
    } else if (k==BACKSPACE) {
        char *value=form->cm[form->field-1];
        size_t n=strlen(value);
        if (n) value[n-1]=0;
        form->typing=1;
        form->error=NULL;
    }
}

// SDL resolves layout and modifiers. A physical key position can mean
// minus on one keyboard and slash on another. Never drop invalid input.
static void edit_text(DeckForm *form, const char *text) {
    if (!form->field || !*text) return;
    char *value=form->cm[form->field-1];
    size_t n=form->typing?strlen(value):0;
    // Keep one extra character so a truncated value always fails offsets().
    while (*text && n<sizeof form->cm[0]-1) {
        char c=*text++;
        if (c==',') c='.';
        value[n++]=strchr("0123456789+-./",c)?c:'X';
    }
    value[n]=0;
    form->typing=1;
    form->error=NULL;
}

static int offsets(DeckForm *form, int32_t out[3]) {
    for (int i=0;i<3;i++) {
        char *end;
        long cm=strtol(form->cm[i],&end,10);
        if (end==form->cm[i] || *end || cm < -5965232 || cm > 5965232 ||
            strlen(form->cm[i]+strspn(form->cm[i],"+-"))>7) {
            form->field=i+1;
            form->typing=0;
            form->error="MAX 7 DIGITS / +/-5965232 CM";
            return 0;
        }
        out[i]=cm;
    }
    if (out[0] || out[1] || out[2]) return 1;
    form->error="MOVE AT LEAST 1 CM";
    return 0;
}
