// Linux host instrumentation. One player, context and delivery reference
// survive the entire run. Only one delivery of frame samples stays live.
#include <sys/resource.h>
#include <inttypes.h>

static int deliveries, total_frames, total_late, total_stalls;
static long peak_kib;
static uint64_t soak_start, previous_start;
static double playback_ms, intervals[MAX_FRAMES];

static long resident_kib(void) {
    FILE *file=fopen("/proc/self/statm","r");
    if (!file) return -1;
    long pages, size=sysconf(_SC_PAGESIZE);
    int ok=fscanf(file,"%*s%ld",&pages)==1;
    if (fclose(file) || !ok || size<=0) return -1;
    long rss=pages*(size/1024);
    if (rss>peak_kib) peak_kib=rss;
    return rss;
}

static int soak_delivery(void) {
    int n=0, late=0, stalls=0, measured=0;
    double longest=0;
    for (int i=0;i<frame_count;i++) {
        DisplayFrame *row=&frames[i];
        if (deliveries || i) {
            CHECK(row->start>=previous_start);
            double ms=(row->start-previous_start)*counter_ms;
            intervals[n++]=ms;
            late+=ms>1000./60;
            stalls+=ms>=100;
        }
        previous_start=row->start;
        longest=fmax(longest,(row->swapped-row->start)*counter_ms);
        measured+=row->measured;
    }
    CHECK(n>0);
    qsort(intervals,n,sizeof *intervals,compare_time);
    double active=(frames[frame_count-1].swapped-frames[0].start)*counter_ms;
    CHECK(active>=21000 && active<=90000);
    playback_ms+=active;
    total_frames+=frame_count;
    total_late+=late;
    total_stalls+=stalls;
    long rss=resident_kib();
    CHECK(rss>0);
    printf("%s{\"frames\":%d,\"verified_ticks\":%d,\"rss_kib\":%ld,\"active_ms\":%.3f,"
           "\"intervals\":%d,\"p95_interval_ms\":%.6f,\"max_interval_ms\":%.6f,"
           "\"over_budget\":%d,\"stalls_100ms\":%d,\"max_through_finish_ms\":%.6f,\"gpu_samples\":%d}",
           deliveries?",\n":"\n",frame_count,next_boundary-1,rss,active,n,
           intervals[(95*n-1)/100],intervals[n-1],late,stalls,longest,measured);
    deliveries++;
    return !fflush(stdout) && !ferror(stdout);
}

static int soak_probe(void *context, int seconds) {
    const char *driver=SDL_GetCurrentVideoDriver();
    const uint8_t *vendor=glGetString(GL_VENDOR);
    const char *renderer=(const char *)glGetString(RENDERER);
    long initial=resident_kib();
    CHECK(driver && vendor && renderer && initial>0);
    int software=strstr(renderer,"llvmpipe") || strstr(renderer,"softpipe") ||
                 strstr(renderer,"SwiftShader") || strstr(renderer,"Software Rasterizer");
    soak_start=SDL_GetTicks64();
    do {
        // The blocked-swap deadline limits each delivery independently.
        // The minimum validated duration also bounds the number of passes.
        alarm(90);
        CHECK(display_probe(context,deliveries+1));
        if (!deliveries) {
            display_identity();
            printf(",\"kind\":\"soak\",\"finish_each_frame\":true,\"requested_seconds\":%d,\"initial_rss_kib\":%ld,"
                   "\"hardware_qualified\":false,\"renderer_class\":\"%s\",\"video_driver\":",
                   seconds,initial,software?"software":"unverified");
            json_string((const uint8_t *)driver);
            printf(",\"vendor\":");
            json_string(vendor);
            printf(",\"deliveries\":[");
        }
        CHECK(soak_delivery());
    } while (deliveries<2 || playback_ms<seconds*1000.);
    return 1;
}

static void soak_finish(void) {
    struct rusage usage;
    printf("\n],\"completed_deliveries\":%d,\"verified_ticks\":%d,\"frames\":%d,"
           "\"active_ms\":%.3f,\"elapsed_ms\":%" PRIu64 ",\"over_budget\":%d,"
           "\"stalls_100ms\":%d,\"peak_rss_kib\":",deliveries,TICKS*deliveries,total_frames,
           playback_ms,SDL_GetTicks64()-soak_start,total_late,total_stalls);
    // Linux's two RSS estimates can disagree. Retain the larger observation.
    if (!getrusage(RUSAGE_SELF,&usage) && usage.ru_maxrss>peak_kib) peak_kib=usage.ru_maxrss;
    printf("%ld}\n",peak_kib);
}
