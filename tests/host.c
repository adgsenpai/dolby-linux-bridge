// A packet-level test for the Linux adapter. No Android code or DSP required.
#include <assert.h>
#include "../native/galaxy.c"

int main(void) {
    int pair[2];
    assert(!socketpair(AF_UNIX, SOCK_SEQPACKET, 0, pair));
    char fd[32];
    snprintf(fd,sizeof fd,"%d",pair[0]);
    setenv("ATMOS_BRIDGE_FD",fd,1);
    const LADSPA_Descriptor *d=ladspa_descriptor(0);
    assert(!ladspa_descriptor(1) && !d->instantiate(d,44100));
    State *s=d->instantiate(d,48000);
    assert(s);
    float data[PORTS][FRAMES]={0}, req[FRAMES][INPUTS], reply[FRAMES][2]={0};
    for (unsigned k=0;k<PORTS;k++) d->connect_port(s,k,data[k]);
    d->activate(s);
    assert(data[LATENCY][0]==1536);
    for (int i=0;i<FRAMES;i++) {
        data[8][i]=0.25f;
        data[9][i]=NAN;
        reply[i][0]=-0.25f;
        reply[i][1]=2.0f;
    }
    for(int n=0;n<4;n++) {
        d->run(s,128);
        d->run(s,FRAMES-128);
        assert(recv(pair[1],req,sizeof(req),MSG_DONTWAIT)==sizeof(req));
        assert(req[40][8]==0.25f && req[40][9]==0);
        assert(send(pair[1],reply,sizeof(reply),0)==sizeof(reply));
        assert(data[12][0]==(n==3 ? -0.25f : 0));
        assert(data[13][0]==(n==3 ? 1.0f : 0));
    }
    // A 512-frame callback needs one extra scheduling block.
    float large[PORTS][2*FRAMES]={0};
    for (unsigned k=0;k<PORTS;k++) d->connect_port(s,k,large[k]);
    d->run(s,2*FRAMES);
    assert(large[LATENCY][0]==1792);
    close(pair[1]);
    d->run(s,FRAMES);
    assert(s->fd==-1);
    close(pair[0]);
    d->cleanup(s);
    return 0;
}
