#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
typedef struct { size_t frames; float *samples; } buffer;
typedef struct iface **handle;
struct iface { int32_t (*process)(handle, buffer *, buffer *); };
static int32_t process(handle h, buffer *in, buffer *out) {
    if (!h || !in || !out || in->frames != out->frames) return -22;
    for (size_t i=0;i<in->frames*2;i++) out->samples[i]=in->samples[i]*0.5f;
    return 0;
}
static struct iface api={process};
static int32_t create(const void *uuid,int32_t session,int32_t io,handle *out) {
    (void)uuid;(void)session;(void)io;
    *out=malloc(sizeof **out);
    if (!*out) return -12;
    **out=&api; return 0;
}
static int32_t release(handle h) { free(h); return 0; }
struct library { uint32_t tag,version; const char *name,*author;
    int32_t (*create)(const void *,int32_t,int32_t,handle *);
    int32_t (*release)(handle);
};
struct library AELI={0x41454c54,0x30000,"Synthetic gain","ADGSTUDIOS",create,release};
