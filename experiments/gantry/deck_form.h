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
    } else {
        char *value=form->cm[form->field-1];
        size_t n=strlen(value);
        if (k==BACKSPACE) {
            if (n) value[n-1]=0;
        } else {
            char c;
            if (k>=KEY_1 && k<=KEY_0) c=k==KEY_0?'0':'1'+k-KEY_1;
            else if (k>=KP_1 && k<=KP_0) c=k==KP_0?'0':'1'+k-KP_1;
            // Preserve a separator so offsets() rejects fractional input.
            else if (k==PERIOD || k==COMMA || k==KP_PERIOD || k==KP_COMMA ||
                     k==THOUSANDS || k==DECIMAL || k==KP_DECIMAL) c='.';
            else if (k==MINUS || k==KP_MINUS) c='-';
            else if (k==EQUALS || k==KP_PLUS) c='+';
            else return;
            if (!form->typing || c=='-' || c=='+') n=0;
            // Keep an extra digit visible. Enter rejects overlong values
            // even with leading zeros, so it never applies a truncated edit.
            if (n==sizeof form->cm[0]-1) return;
            value[n]=c;
            value[n+1]=0;
        }
        form->typing=1;
        form->error=NULL;
    }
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
