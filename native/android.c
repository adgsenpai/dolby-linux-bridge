// Linux-side QEMU guest. Android legacy effect ABI, arm64, 48 kHz PCM float.
// The small freestanding entry point only depends on the device Bionic runtime.
typedef unsigned int u32;
typedef unsigned long size_t;
extern int dprintf(int, const char *, ...);
extern long read(int, void *, size_t);
extern long write(int, const void *, size_t);
extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern const char *dlerror(void);
extern void _exit(int) __attribute__((noreturn));
extern int atoi(const char *);
#define logmsg(...) dprintf(2, __VA_ARGS__)
typedef struct { size_t frames; float *data; } buffer;
typedef struct { buffer buf; u32 rate, channels; void *providers[3];
    unsigned char format, access; unsigned short mask; } config;
typedef struct { unsigned char type[16], uuid[16]; u32 api,flags; unsigned short cpu,memory; char name[64],author[64]; } descriptor;
typedef struct interface **handle;
struct interface {
    int (*process)(handle, buffer *, buffer *);
    int (*command)(handle, u32, u32, void *, u32 *, void *);
    int (*describe)(handle, descriptor *);
    void *reverse;
};
struct library {
    u32 tag,version;
    const char *name,*author;
    int (*create)(const void *,int,int,handle *);
    int (*release)(handle);
    int (*describe)(const void *,descriptor *);
};
static int command(handle h, u32 code, unsigned size, void *data) {
    int result = 0;
    u32 length = 4;
    int err = (*h)->command(h,code,size,data,&length,&result);
    if (err || result) logmsg("cmd %u -> %d reply %d (%u bytes)\n",code,err,result,length);
    return err ? err : result;
}

#ifndef FRAMES
#define FRAMES 480
#endif
static float input[FRAMES*12],output[FRAMES*12];
static int param(handle h, u32 key, u32 value) {
    u32 data[] = {0,4,4,key,value};
    return command(h,5,sizeof(data),data);
}
static int process(handle h, int profile, int offline) {
    // AUDIO_CHANNEL_OUT_7POINT1POINT4, AUDIO_CHANNEL_OUT_STEREO.
    // PCM float, read input, overwrite output, no buffer provider.
    config conf[2] = {
        {{FRAMES,0},48000,0x2d63f,{0},5,1,31},
        {{FRAMES,0},48000,3,{0},5,0,31}
    };
    u32 device=8;  // wired headphone endpoint
    if (command(h,0,0,0) || command(h,1,sizeof conf,conf) ||
        command(h,9,4,&device) || command(h,3,0,0)) return 4;
    // DAX3 profile, enable and content processing. Check each SET_PARAM reply.
    if (param(h,0,profile) || param(h,19,1) || param(h,21,1)) return 4;
    buffer in={FRAMES,input}, out={FRAMES,output};
    // In the tested build the steady-state impulse peaks 768 samples late.
    // On file exports, warm up on silence, trim the delay, and flush the tail.
    size_t skip=offline ? 768 : 0, total=0, written=0;
    if (offline) {
        for (int i=0;i<15;i++) if ((*h)->process(h,&in,&out)) return 6;
    }
    int eof=0;
    while (!eof || written<total) {
        size_t got=0;
        while (!eof && got<sizeof(input)) {
            long count=read(0,(char*)input+got,sizeof(input)-got);
            if (count<0) return 5;
            if (!count) { eof=1; break; }
            got+=count;
        }
        if (got % (12*sizeof(float))) return 5;
        total+=got/(12*sizeof(float));
        if (eof && written==total) break;
        for(size_t i=got/sizeof(float);i<FRAMES*12;i++) input[i]=0;
        int err=(*h)->process(h,&in,&out);
        if (err || out.frames!=FRAMES) {
            logmsg("process failed: %d, frames %lu\n",err,out.frames);
            return 6;
        }
        size_t start=skip>FRAMES ? FRAMES : skip;
        skip-=start;
        size_t samples=FRAMES-start;
        if (samples>total-written) samples=total-written;
        size_t bytes=samples*2*sizeof(float);
        for (size_t n=0;n<bytes;) {
            long count=write(1,(char*)(output+start*2)+n,bytes-n);
            if(count<=0) return 7;
            n+=count;
        }
        written+=samples;
    }
    logmsg("processed %lu samples/channel\n",total);
    return command(h,4,0,0);
}
extern void __android_log_set_logger(void (*)(void*));
extern void __android_log_stderr_logger(void *);
extern int __android_log_set_minimum_priority(int);
static int worker(int argc, char **argv) {
    if (argc>2 && argv[2][0]=='l') {
        __android_log_set_logger(__android_log_stderr_logger);
        __android_log_set_minimum_priority(3);
    }
    int profile=argc>1 ? atoi(argv[1]) : 0;
    if(profile<0 || profile>4) return 1;
    const char *so="libswdap_legacy.so";
    void *lib=dlopen(so,2);
    if (!lib) { logmsg("%s\n",dlerror()); return 1; }
    struct library *api=dlsym(lib,"AELI");
    descriptor *desc=dlsym(lib,"_ZN5dolby9DlbEffect11kDescriptorE");
    if (!api || !desc || api->tag!=0x41454c54 || (api->version>>16)!=3) return 2;
    logmsg("library %s version %x, effect %.64s by %.64s\n",api->name,api->version,desc->name,desc->author);
    handle h=0;
    int err=api->create(desc->uuid,0,1,&h);
    if (err || !h) return 3;
    int ret=process(h,profile,argc>2 && argv[2][0]=='r');
    api->release(h);
    return ret;
}

__asm__(".global _start\n_start:\nmov x0, sp\nb boot\n");
void boot(size_t *stack) { _exit(worker(*stack,(char **)(stack+1))); }
