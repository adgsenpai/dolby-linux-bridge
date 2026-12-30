// Loaded only by the bridge's private PipeWire client. The Android DSP runs
// in a separate process. Each socket packet contains exactly 256 frames of PCM.
#include <ladspa.h>
#include <errno.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

enum { FRAMES = 256, INPUTS = 12, LATENCY = 14, PORTS = 15, DELAY = 2,
       EFFECT_DELAY = 768, MAX_PENDING = 14 };
typedef struct {
    float *ports[PORTS], input[FRAMES][INPUTS], output[FRAMES][2];
    unsigned pos, pending, underruns, blocks, delay;
    int fd;
} State;

static LADSPA_Handle create(const LADSPA_Descriptor *desc, unsigned long rate) {
    (void)desc;
    const char *number = getenv("ATMOS_BRIDGE_FD");
    if (!number || rate != 48000) return NULL;
    int fd = atoi(number), type;
    socklen_t size = sizeof(type);
    if (fd < 3 || getsockopt(fd, SOL_SOCKET, SO_TYPE, &type, &size)
        || type != SOCK_SEQPACKET) return NULL;
    State *s = calloc(1, sizeof(*s));
    if (s) { s->fd = fd; s->delay = DELAY; }
    return s;
}

static void connect_port(LADSPA_Handle handle, unsigned long port, float *data) {
    State *s = handle;
    if (port < PORTS) s->ports[port] = data;
}

// PipeWire reads the LADSPA latency output when it activates the graph.
// The effect term is the measured impulse peak on the reference DAX3 build.
static void report_latency(LADSPA_Handle handle) {
    State *s = handle;
    if (s->ports[LATENCY])
        *s->ports[LATENCY] = EFFECT_DELAY + (s->delay+1)*FRAMES;
}

static void exchange(State *s) {
    // One packet to fill, two packets for scheduling. Never wait on emulation
    // in PipeWire's processing thread. Discard late blocks when catching up.
    s->blocks++;
    memset(s->output, 0, sizeof(s->output));
    while (s->pending >= s->delay) {
        ssize_t n = recv(s->fd, s->output, sizeof(s->output), MSG_DONTWAIT);
        if (n < 0 && (errno == EAGAIN || errno == EINTR)) {
            s->underruns++;
            break;
        }
        if (n != sizeof(s->output)) goto failed;
        s->pending--;
    }
    if (s->pending >= MAX_PENDING ||
        send(s->fd, s->input, sizeof(s->input), MSG_NOSIGNAL | MSG_DONTWAIT)
            != sizeof(s->input)) goto failed;
    s->pending++;
    return;
failed:
    // EOF makes the supervisor tear down the entire private filter client.
    shutdown(s->fd, SHUT_RDWR);
    s->fd = -1;
    memset(s->output, 0, sizeof(s->output));
}

static void run(LADSPA_Handle handle, unsigned long n) {
    State *s = handle;
    // A graph can negotiate a larger quantum than the requested 256 frames.
    // Keep a scheduling margin and avoid changing the delay mid-stream.
    unsigned long needed = (n + FRAMES - 1) / FRAMES + 1;
    if (needed > s->delay && needed < MAX_PENDING) s->delay = needed;
    report_latency(s);
    for (unsigned long i = 0; i < n; i++) {
        for (int k = 0; k < INPUTS; k++) {
            float v = s->ports[k] ? s->ports[k][i] : 0;
            s->input[s->pos][k] = isfinite(v) ? v : 0;
        }
        for (int k = 0; k < 2; k++) {
            float v = s->output[s->pos][k];
            if (s->ports[INPUTS+k])
                s->ports[INPUTS+k][i] = !isfinite(v) ? 0 : v > 1 ? 1 : v < -1 ? -1 : v;
        }
        if (++s->pos == FRAMES) {
            s->pos = 0;
            if (s->fd >= 0) exchange(s);
        }
    }
}

static void cleanup(LADSPA_Handle handle) {
    State *s = handle;
    fprintf(stderr, "Galaxy filter: %u blocks, %u late reads, %u buffered frames\n",
            s->blocks, s->underruns, (s->delay+1)*FRAMES);
    free(s);
}

#define IN (LADSPA_PORT_INPUT | LADSPA_PORT_AUDIO)
#define OUT (LADSPA_PORT_OUTPUT | LADSPA_PORT_AUDIO)
static const LADSPA_PortDescriptor ports[PORTS] =
    { IN, IN, IN, IN, IN, IN, IN, IN, IN, IN, IN, IN, OUT, OUT, LADSPA_PORT_OUTPUT | LADSPA_PORT_CONTROL };
static const char *const names[PORTS] =
    { "FL","FR","FC","LFE","RL","RR","SL","SR","TFL","TFR","TRL","TRR","Left","Right","latency" };
static const LADSPA_PortRangeHint hints[PORTS] = {0};
static const LADSPA_Descriptor descriptor = {
    .UniqueID = 71448, .Label = "atmos_bridge_galaxy", .Name = "Atmos Bridge Galaxy",
    .Maker = "Ashlin Darius Govindasamy", .Copyright = "All rights reserved",
    .PortCount = PORTS, .PortDescriptors = ports, .PortNames = names,
    .PortRangeHints = hints, .instantiate = create, .connect_port = connect_port,
    .activate = report_latency, .run = run, .cleanup = cleanup, .Properties = LADSPA_PROPERTY_INPLACE_BROKEN
};

const LADSPA_Descriptor *ladspa_descriptor(unsigned long index) {
    return index == 0 ? &descriptor : NULL;
}
