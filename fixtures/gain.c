#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
/* Fixture-only implementation UUID, in native ABI byte order. */
static const uint8_t fixture_uuid[16] = {0};
typedef struct { size_t frames; float *samples; } buffer;
typedef struct iface **handle;
struct iface {
    int32_t (*process)(handle, buffer *, buffer *);
    int32_t (*command)(handle, uint32_t, uint32_t, void *, uint32_t *, void *);
};
struct instance { struct iface *api; int initialized, enabled; };
static int32_t command(handle h, uint32_t code, uint32_t size, void *data,
                       uint32_t *reply_size, void *reply) {
    (void)data;
    if (!h || size || !reply_size || *reply_size < sizeof(int32_t) || !reply) return -22;
    struct instance *i=(struct instance *)h;
    int32_t status=0;
    switch(code) {
        case 0: i->initialized=1; i->enabled=0; break;
        case 3: if (!i->initialized) status=-22; else i->enabled=1; break;
        case 4: i->enabled=0; break;
        default: return -22;
    }
    *(int32_t *)reply=status;
    *reply_size=sizeof(status);
    return 0;
}
static int32_t process(handle h, buffer *in, buffer *out) {
    if (!h || !in || !out || in->frames != out->frames ||
        in->frames > SIZE_MAX / (2 * sizeof(float)) ||
        (in->frames && (!in->samples || !out->samples))) return -22;
    if (!((struct instance *)h)->enabled) return -61;
    for (size_t i=0;i<in->frames*2;i++) out->samples[i]=in->samples[i]*0.5f;
    return 0;
}
static struct iface api={process,command};
static int32_t create(const void *uuid,int32_t session,int32_t io,handle *out) {
    (void)session;(void)io;
    if (!out) return -EINVAL;
    *out=NULL;
    if (!uuid || memcmp(uuid, fixture_uuid, sizeof fixture_uuid)) return -EINVAL;
    *out=calloc(1,sizeof(struct instance));
    if (!*out) return -12;
    **out=&api; return 0;
}
static int32_t release(handle h) { free(h); return 0; }
struct library { uint32_t tag,version; const char *name,*author;
    int32_t (*create)(const void *,int32_t,int32_t,handle *);
    int32_t (*release)(handle);
};
struct library AELI={0x41454c54,0x30000,"Synthetic gain","ADGSTUDIOS",create,release};
