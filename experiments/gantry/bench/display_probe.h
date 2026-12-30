// Included only in the opt-in Linux display probe.
#include <signal.h>

enum { MAX_FRAMES=32768, TIMER_COUNT=64, TAPE_SIZE=24+TICKS+4 };
typedef struct {
    int boundary, measured;
    uint64_t start, submitted, swapped, gpu_ns;
} DisplayFrame;
static DisplayFrame frames[MAX_FRAMES];
static int frame_count;
static int back_buffer, sample_count;
static double counter_ms;

static void display_timeout(int sig) {
    static const char message[]="Display probe exceeded 90 seconds\n";
    (void)sig;
    ssize_t ignored=write(STDERR_FILENO,message,sizeof message-1);
    (void)ignored;
    _exit(1);
}

// A loop check alone cannot bound a blocked swap.
static int display_deadline(void) {
    if (signal(SIGALRM,display_timeout)==SIG_ERR) {
        perror("Display probe deadline");
        return 0;
    }
    alarm(90);
    return 1;
}

typedef struct { int32_t info[64], layout[207]; } Snapshot;
static Snapshot reference[TICKS+1];
static int next_boundary;

static int build_reference(const uint8_t *demo) {
    uint64_t other=yard_new();
    if (!other) return 0;
    int ok=yard_open(other,demo,TAPE_SIZE);
    for (int i=0;ok && i<=TICKS;i++) {
        Snapshot *s=&reference[i];
        ok=yard_command(other,SEEK,i) && yard_view(other,s->info,64,s->layout,207)
            && s->info[0]==i;
    }
    yard_drop(other);
    return ok;
}

// Check inside step: a single frame may pay several ticks of debt.
static int verify_boundary(void) {
    if (next_boundary>TICKS || v[0]!=next_boundary ||
        memcmp(v,reference[next_boundary].info,sizeof v) ||
        memcmp(tiles,reference[next_boundary].layout,sizeof tiles)) {
        fprintf(stderr,"Display probe diverged at boundary %d\n",next_boundary);
        return 0;
    }
    next_boundary++;
    return 1;
}

static int display_ready(void *context) {
    Event e;
    while (SDL_PollEvent(&e)) {
        if (e.type==QUIT || (e.type==KEYDOWN && e.key.scan==ESC) ||
            (e.type==WINDOW && (e.window.event==WINDOW_CLOSE || e.window.event==FOCUS_LOST))) {
            fprintf(stderr,"Display probe cancelled\n");
            return 0;
        }
    }
    CHECK(SDL_GL_GetCurrentContext()==context);
    CHECK(drawable() && width==initial_width && height==initial_height);
    return 1;
}

// Revisit a query only after a full turn of the ring or at shutdown.
// A busy slot keeps its original owner and the new frame goes untimed.
static DisplayFrame *pending[TIMER_COUNT];
static U timers[TIMER_COUNT];
static U available_timer(int slot) {
    DisplayFrame *owner=pending[slot];
    if (owner) {
        int ready=0;
        glGetQueryObjectiv(timers[slot],QUERY_RESULT_AVAILABLE,&ready);
        if (!ready) return 0;
        glGetQueryObjectui64v(timers[slot],QUERY_RESULT,&owner->gpu_ns);
        // Some software drivers return a timestamp for the first query.
        // Elapsed time cannot exceed submission through collection.
        double age=(SDL_GetPerformanceCounter()-owner->start)*counter_ms;
        owner->measured=owner->gpu_ns/1e6<=age;
        pending[slot]=NULL;
    }
    return timers[slot];
}

// Pass zero is the original asynchronous display benchmark. The soak
// numbers complete deliveries starting at one, retaining the first reference.
static int display_probe(void *context, int soak_pass) {
    // Query objects are deleted after each delivery. An unresolved owner
    // must never receive a timer from a later pass through the same buffer.
    frame_count=next_boundary=0;
    memset(pending,0,sizeof pending);
    memset(timers,0,sizeof timers);
    uint8_t demo[TAPE_SIZE], saved[TAPE_SIZE];
    CHECK(glGetString(RENDERER) && glGetString(VERSION));
    glGetIntegerv(DOUBLEBUFFER,&back_buffer);
    glGetIntegerv(GL_SAMPLES,&sample_count);
    CHECK(yard_command(yard,DEMO,4) && view());
    CHECK(v[24]==TICKS && v[25]==TICKS && v[26]==4);
    CHECK(yard_save(yard,0,demo,sizeof demo)==TAPE_SIZE);
    _Static_assert(sizeof delivery == TAPE_SIZE, "incorrect win.gtry size");
    CHECK(!memcmp(demo,delivery,TAPE_SIZE));
    if (soak_pass<=1) CHECK(build_reference(delivery));
    CHECK(verify_boundary());
    int bits=0;
    glGetQueryiv(TIME_ELAPSED,QUERY_COUNTER_BITS,&bits);
    if (bits>=32) glGenQueries(TIMER_COUNT,timers);
    CHECK(!glGetError());
    uint64_t frequency=SDL_GetPerformanceFrequency();
    CHECK(frequency);
    counter_ms=1000./frequency;
    CHECK(display_ready(context) && toggle() && playing && !live);
    uint64_t origin=SDL_GetPerformanceCounter();
    last=SDL_GetTicks64();
    uint64_t started=last, after=SDL_GetPerformanceCounter();
    CHECK(after>=origin);
    while (playing) {
        CHECK(frame_count<MAX_FRAMES);
        DisplayFrame *row=&frames[frame_count];
        row->measured=0;
        row->start=SDL_GetPerformanceCounter();
        CHECK(row->start>=(frame_count?frames[frame_count-1].swapped:after));
        // Include the simulation clock sample in the first soak frame.
        // A preemption after sampling last must count toward active time.
        if (soak_pass && !frame_count) row->start=origin;
        CHECK(display_ready(context));
        uint64_t now=SDL_GetTicks64();
        uint64_t sampled=SDL_GetPerformanceCounter();
        CHECK(now>=last && sampled>=row->start);
        // Allow 1 ms of rounding per endpoint and preemption around either
        // clock read. Long real frames are valid and retain their tick debt.
        double elapsed=now-started;
        CHECK((row->start<=after || elapsed+2>=(row->start-after)*counter_ms) &&
              elapsed<=(sampled-origin)*counter_ms+2);
        int budget=8;
        CHECK(advance(now,&budget));
        row->boundary=v[0];
        int count=prepare();
        int slot=frame_count%TIMER_COUNT;
        U timer=available_timer(slot);
        if (timer) glBeginQuery(TIME_ELAPSED,timer);
        int drawn=draw(count);
        if (timer) {
            glEndQuery(TIME_ELAPSED);
            pending[slot]=row;
        }
        CHECK(drawn);
        SDL_ClearError();
        row->submitted=SDL_GetPerformanceCounter();
        SDL_GL_SwapWindow(window);
        // Even a reported swap interval of one can leave thousands of
        // frames queued on a single-buffer software driver. Bound the soak
        // to one in-flight frame and include the wait in its measurements.
        if (soak_pass) glFinish();
        row->swapped=SDL_GetPerformanceCounter();
        CHECK(!*SDL_GetError() && !glGetError());
        CHECK(row->submitted>=sampled && row->swapped>=row->submitted);
        frame_count++;
        if (playing) SDL_Delay(1);
    }
    CHECK(display_ready(context));
    for (int i=0;i<TIMER_COUNT;i++) available_timer(i);
    glDeleteQueries(TIMER_COUNT,timers);
    CHECK(!glGetError());
    CHECK(next_boundary==TICKS+1 && v[0]==TICKS && v[1]==31 && v[2]==3);
    CHECK(yard_save(yard,0,saved,sizeof saved)==TAPE_SIZE && !memcmp(saved,demo,sizeof demo));
    return 1;
}

static void json_string(const uint8_t *s) {
    putchar('"');
    for (;*s;s++) {
        if (*s=='"' || *s=='\\') putchar('\\');
        if (*s<32 || *s>=127) printf("\\u%04x",(unsigned)*s);
        else putchar(*s);
    }
    putchar('"');
}

static void display_identity(void) {
    printf("{\"version\":1,\"host\":\"linux\",\"renderer\":");
    json_string(glGetString(RENDERER));
    printf(",\"context\":");
    json_string(glGetString(VERSION));
    printf(",\"double_buffer\":%s,\"samples\":%d",back_buffer?"true":"false",sample_count);
    printf(",\"width\":%d,\"height\":%d,\"swap_interval\":",width,height);
    SDL_ClearError();
    int interval=SDL_GL_GetSwapInterval();
    if (*SDL_GetError()) printf("null");
    else printf("%d",interval);
}

static void display_report(void) {
    display_identity();
    printf(",\"verified_ticks\":%d,\"cells\":%d,\"status\":%d,\"frames\":[",
           next_boundary-1,v[1],v[2]);
    for (int i=0;i<frame_count;i++) {
        DisplayFrame *row=&frames[i];
        printf("%s[%d,",i?",":"",row->boundary);
        if (i) printf("%.6f",(row->start-frames[i-1].start)*counter_ms);
        else printf("null");
        printf(",%.6f,%.6f,",(row->submitted-row->start)*counter_ms,
               (row->swapped-row->submitted)*counter_ms);
        if (row->measured) printf("%.6f",row->gpu_ns/1e6);
        else printf("null");
        putchar(']');
    }
    puts("]}");
}
