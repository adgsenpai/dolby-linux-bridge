"""Measure the desktop path with synthetic signals and private PipeWire monitors."""
from array import array
from contextlib import ExitStack, contextmanager
import json
import math
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile
import time

from bridge import audio, desktop, galaxy

RATE = 48000
STEP = 19200
START = 12000
LENGTH = START + STEP * len(audio.SWEEP) + 12000
CAPTURE = 7 * RATE


def stimulus():
    samples = array("f", [0]) * (LENGTH * 12)
    rng = random.Random(301)
    burst = [0.12 * rng.uniform(-1, 1) * math.sin(math.pi*i / 9600)**2 for i in range(9600)]
    for n, name in enumerate(audio.SWEEP):
        offset = START + n * STEP
        channel = list(audio.BUS).index(name)
        samples[offset*12 + channel] = 0.25
        for i, value in enumerate(burst):
            if name == "LFE":
                value = 0.12*math.sin(2*math.pi*65*i/RATE)*math.sin(math.pi*i/9600)**2
            samples[(offset + 2400 + i)*12 + channel] = value
    samples[(START + len(audio.SWEEP)*STEP)*12] = 0.25
    return samples.tobytes()


def peak_index(data, start, end):
    return max(range(start, end), key=lambda i: abs(data[i]))


def measure(raw):
    floats = array("f", raw)
    if len(floats) != CAPTURE*4 or not all(map(math.isfinite, floats)):
        raise ValueError(f"Invalid monitor capture ({len(floats)} samples)")
    left, right, out_l, out_r = (floats[i::4] for i in range(4))
    first = next(i for i, x in enumerate(left) if abs(x) > 0.15)
    last = first + STEP*len(audio.SWEEP)
    if last + 4800 > CAPTURE or abs(left[last]) < 0.15 or abs(right[first+2*STEP]) < 0.15:
        raise ValueError("Input reference markers missing or discontinuous")
    lag = [peak_index(out_l, i, i+4800)-i for i in (first, last)]
    if lag[0] != lag[1] or abs(out_l[first+lag[0]]) < 0.05:
        raise ValueError(f"Unstable reference delays {lag}")
    rms = {}
    arrivals = {}
    for n, name in enumerate(audio.SWEEP):
        origin = first + STEP*n
        arrivals[name] = []
        for ear in (out_l, out_r):
            i = peak_index(ear, origin, origin + 3600)
            arrivals[name].append(i - origin if abs(ear[i]) > 1e-5 else None)
        offset = first + lag[0] + STEP*n + 2400
        rms[name] = [round(math.sqrt(sum(x*x for x in ear[offset:offset+9600])/9600), 7)
                     for ear in (out_l, out_r)]
    # Identical side and height bursts make a normalized waveform comparison possible.
    def compare(one, two):
        def window(name):
            a = first + lag[0] + STEP*audio.SWEEP.index(name) + 2400
            return out_l[a:a+9600]
        a, b = window(one), window(two)
        return round(sum(x*y for x,y in zip(a,b)) /
                     math.sqrt(sum(x*x for x in a)*sum(y*y for y in b)), 6)
    return {"delay_frames": lag[0], "delay_ms": round(lag[0]*1000/RATE, 3),
            "side_left_vs_top_front_left": compare("SL", "TFL"),
            "top_front_left_vs_top_rear_left": compare("TFL", "TBL"),
            "peak_frames_per_ear": arrivals, "rms_per_ear": rms}


@contextmanager
def child(*cmd, **options):
    with sp.Popen(cmd, **options) as proc:
        try:
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except sp.TimeoutExpired:
                    proc.kill()


def capture(folder, data, flags):
    with ExitStack() as stack:
        bridge = stack.enter_context(child(sys.executable, "-m", "bridge", "sink", "--target",
                                          "null_sink", "--galaxy", "dynamic", *flags,
                                          stdout=sp.DEVNULL))
        for _ in range(80):
            if bridge.poll() is not None:
                raise ValueError("Filter failed to start")
            if desktop.snapshot().linked("null_sink"):
                break
            time.sleep(0.1)
        else:
            raise ValueError("No output link")
        tmp = stack.enter_context(tempfile.TemporaryFile(dir=folder))
        rec = stack.enter_context(child("pw-record", "--target", "0", "--channels", "4",
                                        "--rate", str(RATE), "--format", "f32", "--raw",
                                        "--channel-map", "FL,FR,RL,RR", "--sample-count",
                                        str(CAPTURE), "-", stdout=tmp))
        time.sleep(0.3)
        for node, targets in (("atmos_bridge.input", ("FL","FR")), ("null_sink", ("RL","RR"))):
            for ear, target in zip(("FL", "FR"), targets):
                sp.run(["pw-link", f"{node}:monitor_{ear}", f"pw-record:input_{target}"], check=True)
        sp.run(["pw-play", "--raw", "--channels", "12", "--rate", str(RATE),
                "--format", "f32", "--channel-map", ",".join(audio.POSITIONS),
                "--target", "atmos_bridge.input", "-"], input=data, check=True, timeout=12)
        rec.wait(timeout=6)
        tmp.seek(0)
        return measure(tmp.read())


def run():
    if sys.byteorder != "little":
        raise ValueError("Requires little-endian float arrays")
    data = stimulus()
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        os.environ.update(XDG_RUNTIME_DIR=tmp, PIPEWIRE_RUNTIME_DIR=tmp, XDG_CONFIG_HOME=tmp+"/config",
                          XDG_STATE_HOME=tmp+"/state", PIPEWIRE_REMOTE="pipewire-0")
        server = stack.enter_context(child("pipewire", stdout=sp.DEVNULL))
        time.sleep(0.5)
        if server.poll() is not None or not Path(tmp, "pipewire-0").is_socket():
            raise ValueError("Private server unavailable")
        stack.enter_context(child("wireplumber", "-p", "policy", stdout=sp.DEVNULL))
        time.sleep(0.6)
        sp.run(["pw-cli", "create-node", "adapter",
                "{ factory.name=support.null-audio-sink node.name=null_sink media.class=Audio/Sink "
                "object.linger=true audio.position=[ FL FR ] }"], check=True, stdout=sp.DEVNULL)
        time.sleep(0.3)
        if set(desktop.snapshot().sinks) != {"null_sink"}:
            raise ValueError("Expected a private server with only the test sink")
        return {"rate_hz": RATE, "block_frames": galaxy.live_frames(),
                "direct": capture(tmp, data, []), "surround": capture(tmp, data, ["--surround"])}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
