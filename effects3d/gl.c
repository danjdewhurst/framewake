// Linux x86-64 GL 3.3 core device. Use Gantry's libGL declarations.
// Blood owns the object names and the order of creation, use and deletion.
#include <stdbool.h>
#include <limits.h>
#include <string.h>
#include "platform.h"

enum { ACTIVE_ATTRIBUTES=0x8b89, ACTIVE_UNIFORMS=0x8b86, ELEMENTS=0x8893,
       DITHER=0xbd0, TEX0=0x84c0, TEX=0xde1, RGBA8=0x8058,
       DEPTH24=0x81a6, DEPTH_COMPONENT=0x1902, WRAP_S=0x2802, WRAP_T=0x2803,
       MIN_FILTER=0x2801, MAG_FILTER=0x2800, CLAMP_EDGE=0x812f, NEAREST=0x2600,
       COLOUR_ATTACHMENT=0x8ce0, DEPTH_ATTACHMENT=0x8d00, COMPLETE=0x8cd5,
       VEC4=0x8b52, MAT4=0x8b5c, STATIC_DRAW=0x88e4 };
void glGetActiveAttrib(U,U,int,int *,int *,U *,char *);
void glGetActiveUniform(U,U,int,int *,int *,U *,char *);
int glGetAttribLocation(U,const char *);
int glGetFragDataLocation(U,const char *);
void glGenTextures(int,U *);
void glBindTexture(U,U);
void glActiveTexture(U);
void glTexParameteri(U,U,int);
void glTexImage2D(U,int,int,int,int,int,U,U,const void *);
void glDeleteTextures(int,const U *);
void glGenFramebuffers(int,U *);
void glBindFramebuffer(U,U);
void glFramebufferTexture2D(U,U,U,U,int);
U glCheckFramebufferStatus(U);
void glDeleteFramebuffers(int,const U *);
void glUniform1f(int,float);
void glDrawElements(U,int,U,const void *);
void glDrawElementsInstanced(U,int,U,const void *,int);

static bool stage(U program,U kind,const uint8_t *code,size_t bytes,char *log,int room) {
    const char *text[]={"#version 330 core\n#line 1\n",(const char *)code};
    if (bytes>INT_MAX) return false;
    const int length[]={-1,(int)bytes};
    U shader=glCreateShader(kind);
    if (!shader) return false;
    glShaderSource(shader,2,text,length);
    glCompileShader(shader);
    int ok=0;
    glGetShaderiv(shader,COMPILED,&ok);
    if (ok) glAttachShader(program,shader);
    else {
        int n=snprintf(log,room,"%s: ",kind==VERTEX?"vertex":"fragment");
        if (n>0 && n<room) glGetShaderInfoLog(shader,room-n,NULL,log+n);
    }
    glDeleteShader(shader);
    return ok;
}

bool fwfx_compile(const uint8_t *vs,size_t nv,const uint8_t *fs,size_t nf,bool mesh,
                  U *o,size_t count,char *log,size_t room) {
    if (count!=6 || room<16 || room>INT_MAX) return false;
    o[0]=glCreateProgram();
    if (!o[0] || !stage(o[0],VERTEX,vs,nv,log,(int)room) ||
                 !stage(o[0],FRAGMENT,fs,nf,log,(int)room)) return false;
    int linked=0;
    glLinkProgram(o[0]);
    glGetProgramiv(o[0],LINKED,&linked);
    if (!linked) {
        memcpy(log,"link: ",6);
        glGetProgramInfoLog(o[0],(int)room-6,NULL,log+6);
        return false;
    }
    if (glGetFragDataLocation(o[0],"pixel")!=0) {
        snprintf(log,room,"fragment: declare out vec4 pixel at location 0");
        return false;
    }
    glGenVertexArrays(1,o+1);
    glGenBuffers(mesh?4:1,o+2);
    for (int i=1;i<(mesh?6:3);i++) if (!o[i]) return false;
    return true;
}

void fwfx_free_program(const U *o,size_t n) {
    if (n!=6) return;
    glUseProgram(0);
    glBindVertexArray(0);
    glDeleteBuffers(4,o+2);
    glDeleteVertexArrays(1,o+1);
    if (o[0]) glDeleteProgram(o[0]);
}

int fwfx_input(U program,bool attr,U i,char *name,size_t room,int *shape,size_t n) {
    if (room<2 || room>INT_MAX || n!=3) return -1;
    int count=0, length=0;
    U type=0;
    glGetProgramiv(program,attr?ACTIVE_ATTRIBUTES:ACTIVE_UNIFORMS,&count);
    if (i>=(U)count) return 0;
    if (attr) glGetActiveAttrib(program,i,(int)room,&length,shape+1,&type,name);
    else glGetActiveUniform(program,i,(int)room,&length,shape+1,&type,name);
    if (length<=0 || (size_t)length>=room-1) return -1;
    shape[0]=(int)type;
    shape[2]=attr?glGetAttribLocation(program,name):glGetUniformLocation(program,name);
    return length;
}

void fwfx_attribute(const U *o,size_t n,int loc,U slot,U size,U stride,U offset,bool integer) {
    if (n!=6 || slot>=6) return;
    glBindVertexArray(o[1]);
    glBindBuffer(ARRAY,o[slot]);
    glEnableVertexAttribArray(loc);
    const void *at=(const void *)(uintptr_t)offset;
    if (integer) glVertexAttribIPointer(loc,size,UNSIGNED_INT,stride,at);
    else glVertexAttribPointer(loc,size,FLOAT,0,stride,at);
}

U fwfx_texture(U w,U h,bool depth,const uint8_t *bytes,size_t len) {
    if (w>16384 || h>16384 || (len && (depth || len!=(size_t)w*h*4))) return 0;
    U texture=0;
    glGenTextures(1,&texture);
    if (!texture) return 0;
    glBindTexture(TEX,texture);
    glTexParameteri(TEX,MIN_FILTER,NEAREST);
    glTexParameteri(TEX,MAG_FILTER,NEAREST);
    glTexParameteri(TEX,WRAP_S,CLAMP_EDGE);
    glTexParameteri(TEX,WRAP_T,CLAMP_EDGE);
    glTexImage2D(TEX,0,depth?DEPTH24:RGBA8,w,h,0,depth?DEPTH_COMPONENT:RGBA,
                 depth?UNSIGNED_INT:UNSIGNED_BYTE,len?bytes:NULL);
    glBindTexture(TEX,0);
    return texture;
}

U fwfx_target(U colour,U depth) {
    U fbo=0;
    glGenFramebuffers(1,&fbo);
    if (!fbo) return 0;
    glBindFramebuffer(FRAMEBUFFER,fbo);
    glFramebufferTexture2D(FRAMEBUFFER,COLOUR_ATTACHMENT,TEX,colour,0);
    glFramebufferTexture2D(FRAMEBUFFER,DEPTH_ATTACHMENT,TEX,depth,0);
    U status=glCheckFramebufferStatus(FRAMEBUFFER);
    glBindFramebuffer(FRAMEBUFFER,0);
    if (status==COMPLETE) return fbo;
    glDeleteFramebuffers(1,&fbo);
    return 0;
}

void fwfx_free_target(U id) { glDeleteFramebuffers(1,&id); }
void fwfx_free_texture(U id) { glDeleteTextures(1,&id); }

void fwfx_begin(U id,U w,U h) {
    glBindFramebuffer(FRAMEBUFFER,id);
    glViewport(0,0,w,h);
    glDisable(DITHER);
    glEnable(BLEND);
    glBlendFunc(ONE,ONE_MINUS_SRC_ALPHA);
    glClearColor(0,0,0,1);
    glClear(COLOR|DEPTH);
}

void fwfx_bind(const U *o,size_t n,bool depth) {
    if (n!=6) return;
    glUseProgram(o[0]);
    glBindVertexArray(o[1]);
    if (depth) glEnable(DEPTH_TEST); else glDisable(DEPTH_TEST);
}

void fwfx_numbers(int loc,int kind,const float *v,size_t n) {
    if (kind==FLOAT && n==1) glUniform1f(loc,v[0]);
    if (kind==VEC4 && (n==4 || n==16)) glUniform4fv(loc,(int)n/4,v);
    if (kind==MAT4 && n==16) glUniformMatrix4fv(loc,1,0,v);
}

void fwfx_integer(int loc,int value) { glUniform1i(loc,value); }
void fwfx_sample(int loc,U unit,U texture) {
    glActiveTexture(TEX0+unit);
    glBindTexture(TEX,texture);
    glUniform1i(loc,(int)unit);
}

static void upload(U target,U id,const void *src,size_t bytes) {
    glBindBuffer(target,id);
    glBufferData(target,(ptrdiff_t)bytes,src,STREAM_DRAW);
}

void fwfx_draw(const U *o,size_t n,U vertices,const float *words,size_t count,const float *uv,size_t pairs,
               const U *tags,size_t nt,const U *indices,size_t ni) {
    if (n!=6) return;
    upload(ARRAY,o[2],words,count*4);
    if (o[3]) {
        upload(ARRAY,o[3],uv,pairs*8);
        upload(ARRAY,o[4],tags,nt*4);
        upload(ELEMENTS,o[5],indices,ni*4);
    }
    if (ni) glDrawElements(TRIANGLES,(int)ni,UNSIGNED_INT,NULL);
    else glDrawArrays(TRIANGLES,0,(int)vertices);
}

bool fwfx_keep(const float *words,size_t count,const U *indices,size_t ni,U *stock,size_t n) {
    if (n!=2) return false;
    glGenBuffers(2,stock);
    if (!stock[0] || !stock[1]) return false;
    // No program owns the index binding of a mesh that is only stored.
    glBindVertexArray(0);
    glBindBuffer(ARRAY,stock[0]);
    glBufferData(ARRAY,(ptrdiff_t)count*4,words,STATIC_DRAW);
    glBindBuffer(ARRAY,stock[1]);
    glBufferData(ARRAY,(ptrdiff_t)ni*4,indices,STATIC_DRAW);
    return true;
}
void fwfx_discard(const U *stock,size_t n) { if (n==2) glDeleteBuffers(2,stock); }
void fwfx_rows(const U *o,size_t n,const float *words,size_t count) { if (n==6) upload(ARRAY,o[2],words,count*4); }

// GL 3.3 and WebGL 2 have no first instance. Move the row pointers instead.
void fwfx_copies(const U *stock,size_t ns,const U *o,size_t n,const int *fields,size_t nf,bool fresh,const U *run,size_t nr) {
    if (ns!=2 || n!=6 || nr!=4) return;
    for (int row=0;row<2;row++) {
        if (!row && !fresh) continue;
        glBindBuffer(ARRAY,row?o[2]:stock[0]);
        for (size_t i=0;i+3<nf;i+=4) {
            const int *f=fields+i;
            if (f[3]!=row) continue;
            size_t at=(size_t)f[2]+(row?(size_t)run[2]*64:0);
            glEnableVertexAttribArray(f[0]);
            glVertexAttribPointer(f[0],f[1],FLOAT,0,row?64:40,(const void *)at);
            glVertexAttribDivisor(f[0],row);
        }
    }
    if (fresh) glBindBuffer(ELEMENTS,stock[1]);
    glDrawElementsInstanced(TRIANGLES,(int)run[1],UNSIGNED_INT,(const void *)((size_t)run[0]*4),(int)run[3]);
}

void fwfx_redraw(U vertices) { glDrawArrays(TRIANGLES,0,(int)vertices); }

U fwfx_error(void) { return glGetError(); }
