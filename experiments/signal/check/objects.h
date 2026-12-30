// Linker wrappers for the Linux check only. Count live objects independently
// of the Blood renderer, verify deletions and refuse a complete framebuffer.
#define WATCH(kind,plural) \
    void __real_glGen##plural(int,U *); \
    void __real_glDelete##plural(int,const U *); \
    uint8_t glIs##kind(U); \
    void __wrap_glGen##plural(int n,U *ids) { \
        __real_glGen##plural(n,ids); \
        for (int i=0;i<n;i++) if (ids[i]) live++; \
    } \
    void __wrap_glDelete##plural(int n,const U *ids) { \
        __real_glDelete##plural(n,ids); \
        for (int i=0;i<n;i++) if (ids[i]) { \
            require(!glIs##kind(ids[i]),"delete " #kind); \
            live--; \
        } \
    }

static int live, refuse;
static uint64_t allocated, uploaded;
WATCH(VertexArray,VertexArrays)
WATCH(Buffer,Buffers)
WATCH(Texture,Textures)
WATCH(Framebuffer,Framebuffers)

U __real_glCreateShader(U);
void __real_glDeleteShader(U);
uint8_t glIsShader(U);
U __wrap_glCreateShader(U kind) {
    U id=__real_glCreateShader(kind);
    if (id) live++;
    return id;
}

void __wrap_glDeleteShader(U id) {
    __real_glDeleteShader(id);
    // Attached stages stay alive until the program is destroyed.
    if (glIsShader(id)) {
        int pending=0;
        glGetShaderiv(id,0x8b80,&pending);
        require(pending,"shader deletion");
    }
    if (id) live--;
}

void __real_glBufferData(U,ptrdiff_t,const void *,U);
void __wrap_glBufferData(U target,ptrdiff_t bytes,const void *data,U usage) {
    uploaded+=(uint64_t)bytes;
    __real_glBufferData(target,bytes,data,usage);
}

U __real_glCreateProgram(void);
void __real_glDeleteProgram(U);
uint8_t glIsProgram(U);
U __wrap_glCreateProgram(void) {
    U id=__real_glCreateProgram();
    if (id) live++;
    return id;
}

void __wrap_glDeleteProgram(U id) {
    __real_glDeleteProgram(id);
    require(!glIsProgram(id),"program deletion");
    if (id) live--;
}

U __real_glCheckFramebufferStatus(U);
U __wrap_glCheckFramebufferStatus(U fb) {
    U status=__real_glCheckFramebufferStatus(fb);
    if (refuse) { refuse=0; return 0x8cd6; }
    return status;
}

void glGetTexLevelParameteriv(U,int,U,int *);
void __real_glTexImage2D(U,int,int,int,int,int,U,U,const void *);
void __wrap_glTexImage2D(U t,int level,int format,int w,int h,int border,U pixels,U type,const void *data) {
    __real_glTexImage2D(t,level,format,w,h,border,pixels,type,data);
    // Width, height, component sizes including alpha, depth.
    const U queries[]={0x1000,0x1001,0x805c,0x805d,0x805e,0x805f,0x884a};
    int v[7]={0};
    for (int i=0;i<7;i++) glGetTexLevelParameteriv(t,level,queries[i],v+i);
    require(v[0]==w && v[1]==h && (format==0x81a6 ? v[6]==24 :
            (v[2]==8 && v[3]==8 && v[4]==8 && v[5]==8)),"texture storage");
    allocated+=(uint64_t)w*h*(v[2]+v[3]+v[4]+v[5]+v[6])/8;
}
