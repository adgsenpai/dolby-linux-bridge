"""Reproduce the DAX3 measurements with a private local runtime and no media."""
from array import array
import json
import math
import subprocess
import sys

from bridge import audio, galaxy


def process(profile, samples, offline=False):
    cmd = galaxy.command(profile)
    if offline:
        cmd.append("render")
    output = subprocess.check_output(cmd, input=samples, timeout=60)
    if len(output) * 6 != len(samples):
        raise ValueError("Unexpected frame count")
    values = array("f", output)
    if not all(map(math.isfinite, values)):
        raise ValueError("Non-finite output")
    return values


def rms(values):
    return round(math.sqrt(sum(x*x for x in values) / len(values)), 7)


def measure():
    if sys.byteorder != "little":
        raise ValueError("This measurement needs little-endian float arrays")
    pulse = array("f", [0]) * (16000 * 12)
    pulse[12000 * 12] = 0.5
    result = {"rate_hz": 48000, "block_frames": galaxy.FRAMES, "input": "7.1.4",
              "output": "stereo", "impulse": {}, "rms_per_ear": {}}
    for profile in galaxy.PROFILES:
        values = process(profile, pulse.tobytes())
        left = values[::2]
        peak = max(map(abs, left))
        result["impulse"][profile] = {
            "peak": round(peak, 7), "delay_frames": max(range(len(left)),
                                                      key=lambda i: abs(left[i])) - 12000}
    tail = array("f", [0]) * (481 * 12)
    tail[-12] = 0.5
    values = process("dynamic", tail.tobytes(), offline=True)
    result["last_frame_peak_index"] = max(range(481), key=lambda i: abs(values[i*2]))
    sweep = b"".join(audio.demo_signal())
    for profile in ("dynamic", "movie"):
        values = process(profile, sweep, offline=True)
        result["rms_per_ear"][profile] = {
            name: [rms(values[i*96000+k:(i+1)*96000:2]) for k in (0, 1)]
            for i, name in enumerate(audio.SWEEP)}
    return result


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
