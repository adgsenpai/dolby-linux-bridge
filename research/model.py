"""Predict the desktop measurements from a linear operator model.

One scalar (the front-left gain) is fitted. Every other number is a prediction.
Needs NumPy, libmysofa and the SOFA file used by the bridge. No private runtime.
"""
import json
import math
import random
import struct
import tempfile
from pathlib import Path

import numpy as np

from bridge import audio, deps, hrtf

RATE = 48000
ROOT = Path(__file__).resolve().parents[1]


def bursts():
    rng = random.Random(301)
    window = [math.sin(math.pi*i/9600)**2 for i in range(9600)]
    noise = np.array([.12*rng.uniform(-1, 1)*w for w in window])
    bass = np.array([.12*math.sin(2*math.pi*65*i/RATE)*w for i, w in enumerate(window)])
    return noise, bass


def lowpass(x, freq=120., q=.70710678):
    """RBJ low-pass biquad, the recipe used by the PipeWire bq_lowpass builtin."""
    w = 2*math.pi*freq/RATE
    alpha, c = math.sin(w)/(2*q), math.cos(w)
    b0, a0 = (1-c)/2, 1+alpha
    b, a = np.array([b0, 2*b0, b0])/a0, np.array([-2*c, 1-alpha])/a0
    y = np.zeros(len(x)+2)
    x = np.concatenate([[0, 0], x])
    for n in range(2, len(x)):
        y[n] = b[0]*x[n]+b[1]*x[n-1]+b[2]*x[n-2]-a[0]*y[n-1]-a[1]*y[n-2]
    return y[2:]


def rms(x):
    return float(math.sqrt((x**2).mean()))


def latency(frames, quantum=256, effect=768):
    delta = max(2, math.ceil(quantum/frames)+1)
    return (delta+1)*frames+effect


def run():
    measured = json.loads((ROOT/"docs/desktop.json").read_text())
    noise, bass = bursts()
    out = {"latency_frames": {str(f): latency(f) for f in (256, 480)}}
    table = measured["surround"]["rms_per_ear"]
    gain = table["FL"][0]/rms(noise)
    out["fitted_front_gain"] = gain
    predicted, waves, arrivals, l1 = {}, {}, {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        hrtf.prepare(deps.SOFA, tmp)
        for name in hrtf.SURROUND:
            predicted[name], arrivals[name] = [], []
            for ear in "LR":
                raw = (Path(tmp)/f"{name}{ear}.wav").read_bytes()
                h = .5*np.frombuffer(raw[56:], "<f4").astype(float)
                y = np.convolve(noise, h)[:9600]*gain
                waves[name+ear] = y
                l1[name+ear] = float(abs(h).sum())
                predicted[name].append(rms(y))
                arrivals[name].append(int(abs(h).argmax()))
    low = lowpass(bass)*math.sqrt(.1)*gain
    predicted["LFE"] = [rms(low)]*2
    out["rms"] = {k: {"predicted": v, "measured": table[k],
                      "error_db": [20*math.log10(p/m) for p, m in zip(v, table[k])]}
                  for k, v in predicted.items()}
    out["max_abs_error_db"] = max(abs(e) for v in out["rms"].values() for e in v["error_db"])
    corr = lambda a, b: float(a@b/math.sqrt((a@a)*(b@b)))
    out["correlation"] = {
        "side_left_vs_top_front_left": [corr(waves["SLL"], waves["TFLL"]),
                                        measured["surround"]["side_left_vs_top_front_left"]],
        "top_front_left_vs_top_rear_left": [corr(waves["TFLL"], waves["TBLL"]),
                                            measured["surround"]["top_front_left_vs_top_rear_left"]]}
    out["peak_offset"] = {k: {"predicted": v, "measured": [p-measured["surround"]["delay_frames"] for p in
                                                        measured["surround"]["peak_frames_per_ear"][k]]}
                          for k, v in arrivals.items()}
    # Downmix operator, columns in bus order, from direct per-ear RMS ratios.
    direct = measured["direct"]["rms_per_ear"]
    d = np.array([[direct[c][e]/direct["FL"][0] for c in audio.BUS if c != "LFE"] for e in (0, 1)])
    s = np.linalg.svd(d, compute_uv=False)
    out["direct_matrix"] = {"channels": [c for c in audio.BUS if c != "LFE"], "values": d.round(5).tolist(),
                            "singular_values": s.tolist(), "rank": int(np.linalg.matrix_rank(d))}
    # Numerical rank of the eight surround responses stacked over both ears.
    stack = np.array([np.concatenate([waves[c+"L"], waves[c+"R"]]) for c in hrtf.SURROUND])
    stack /= np.linalg.norm(stack, axis=1, keepdims=True)
    s = np.linalg.svd(stack, compute_uv=False)
    out["surround_normalised_singular_values"] = s.tolist()
    out["surround_condition"] = float(s[0]/s[-1])
    out["l1_gain_per_ear"] = {e: 1+math.sqrt(.5)+sum(v for k, v in l1.items() if k[-1] == e) for e in "LR"}
    # Worst case leakage between the two analysis tones over a 4800-sample window.
    n = np.arange(4800)
    e = lambda f: np.exp(-2j*np.pi*f*n/RATE)
    out["tone_leakage"] = float(abs((e(880)*np.sin(2*np.pi*1320*n/RATE)).sum())/2400)
    return out


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
