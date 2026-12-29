// The report belongs to the two recordings. Moving the cursor never
// changes it. Read the labels once, when Blood publishes the pair.
typedef struct {
    int active, selected;
    int32_t report[12];
    char detail[3][65];
    int source_live, source_jumps;
    uint64_t source_debt;
} Pair;

static int pair_boundary(const Pair *pair, int group) {
    if (group) return pair->report[7+group];
    int input=pair->report[3];
    return input<0 ? -1 : input+1;
}

static int read_pair(uint64_t yard, Pair *pair) {
    *pair=(Pair){0};
    if (!yard_comparison(yard,pair->report,12)) return 0;
    for (int group=1;group<=3;group++) {
        if (pair_boundary(pair,group)<0) continue;
        if (pair_boundary(pair,pair->selected)<0) pair->selected=group;
        char *label=pair->detail[group-1];
        int n=yard_comparison_change(yard,group,(uint8_t *)label,64);
        if (n<=0 || n>64) return 0;
        // The HUD font has capitals and a hyphen but no underscore.
        for (int i=0;i<n;i++) {
            if (label[i]>='a' && label[i]<='z') label[i]+='A'-'a';
            if (label[i]=='_') label[i]='-';
        }
    }
    pair->active=1;
    return 1;
}
