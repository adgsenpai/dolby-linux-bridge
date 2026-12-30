"""A transient PipeWire client. The server and its configuration stay intact."""
from contextlib import contextmanager, ExitStack
import json
import os
import threading
from pathlib import Path
import signal
import subprocess
import tempfile

from . import galaxy, hrtf
from .audio import BUS, POSITIONS


def graph(sofa):
    nodes = []
    links = []
    inputs = []
    outputs = []

    def mixer(name):
        nodes.append({"name": name, "type": "builtin", "label": "mixer"})

    def connect(source, dest, port):
        links.append({"output": source, "input": f"{dest}:In {port}"})

    for channel, (azimuth, elevation) in BUS.items():
        nodes.append({"name": channel, "type": "sofa", "label": "spatializer",
                      "config": {"filename": str(sofa), "gain": 0.25},
                      "control": {"Azimuth": azimuth, "Elevation": elevation, "Radius": 1.0}})
        inputs.append(f"{channel}:In")
    # PipeWire's mixer has eight input ports. Sum height channels separately.
    for ear in ("L", "R"):
        mixer("bed" + ear)
        mixer("sum" + ear)
        for i, channel in enumerate(BUS):
            dest, port = ("bed", i + 1) if i < 8 else ("sum", i - 7)
            connect(f"{channel}:Out {ear}", dest + ear, port)
        connect(f"bed{ear}:Out", "sum" + ear, 5)
        outputs.append(f"sum{ear}:Out")
    return {"nodes": nodes, "links": links, "inputs": inputs, "outputs": outputs}


def surround_graph(folder):
    # Keep front and centre untouched. Use separate impulse responses because
    # the SOFA plugin reports the full filter length as its scheduling delay.
    inputs = ["sumL:In 1", "sumR:In 1", "dax:FC", "bass:In"]
    nodes = [{"name": "bass", "type": "builtin", "label": "bq_lowpass",
              "control": {"Freq": 120.0, "Q": 0.70710678}}]
    links = []
    for ear in ("L", "R"):
        nodes.extend([{"name": "room"+ear, "type": "builtin", "label": "mixer"},
                      {"name": "sum"+ear, "type": "builtin", "label": "mixer",
                       "control": {"Gain 2": 0.31622777}}])
        links.extend([{"output": "bass:Out", "input": f"sum{ear}:In 2"},
                      {"output": f"room{ear}:Out", "input": f"sum{ear}:In 3"}])
    for index, channel in enumerate(hrtf.SURROUND, 1):
        inputs.append(f"{channel}:In")
        nodes.append({"name": channel, "type": "builtin", "label": "copy"})
        for ear in ("L", "R"):
            name = channel + ear
            nodes.append({"name": name, "type": "builtin", "label": "convolver",
                          "config": {"filename": str(folder / f"{name}.wav"), "gain": 0.5}})
            links.extend([{"output": f"{channel}:Out", "input": f"{name}:In"},
                          {"output": f"{name}:Out", "input": f"room{ear}:In {index}"}])
    return {"nodes": nodes, "links": links, "inputs": inputs, "outputs": ["sumL:Out", "sumR:Out"]}


def galaxy_graph(sofa=None, filters=None):
    if filters:
        result = surround_graph(filters)
    elif sofa:
        result = graph(sofa)
    else:
        result = {"nodes": [], "inputs": [f"dax:{ch}" for ch in POSITIONS]}
    result["nodes"].append({"type": "ladspa", "name": "dax", "label": "atmos_bridge_galaxy",
                            "plugin": str(galaxy.host())})
    if sofa or filters:
        for output, channel in zip(result["outputs"], ("FL", "FR")):
            result["links"].append({"output": output, "input": f"dax:{channel}"})
    result["outputs"] = ["dax:Left", "dax:Right"]
    return result


def config(sofa, target, profile=None, filters=None):
    if target in ("atmos_bridge.input", "atmos_bridge.output"):
        raise ValueError("Cannot route the bridge into itself")
    positions = POSITIONS
    playback = {"node.name": "atmos_bridge.output", "node.passive": True,
                "audio.position": ["FL", "FR"], "audio.channels": 2}
    if target:
        playback.update({"target.object": target, "node.dont-fallback": True, "node.dont-move": True})
    suffix = " + Surround" if filters else " + SOFA" if sofa and profile else ""
    params = {
        "node.description": f"Atmos Bridge • Galaxy DAX3 ({profile}){suffix}" if profile else "Atmos Bridge • Headphones",
        "filter.graph": galaxy_graph(sofa, filters) if profile else graph(sofa),
        "capture.props": {"node.name": "atmos_bridge.input", "media.class": "Audio/Sink",
                          "audio.position": positions, "audio.channels": len(positions),
                          "priority.session": 1},
        "playback.props": playback,
    }
    if profile:
        params["audio.rate"] = 48000
        for prop in ("capture.props", "playback.props"):
            params[prop].update({"node.latency": "256/48000", "audio.rate": 48000})
        params["capture.props"]["channelmix.upmix"] = False
    modules = [{"name": f"libpipewire-module-{name}"}
               for name in ("protocol-native", "client-node", "adapter")]
    modules.append({"name": "libpipewire-module-filter-chain", "args": params})
    return {"context.spa-libs": {"audio.convert.*": "audioconvert/libspa-audioconvert",
                                 "support.*": "support/libspa-support"},
            "context.modules": modules}


@contextmanager
def client(sofa, target, profile=None, surround=False):
    env = os.environ.copy()
    with ExitStack() as stack:
        fds = ()
        if profile:
            sock, worker = stack.enter_context(galaxy.session(profile))
            env["ATMOS_BRIDGE_FD"] = str(sock.fileno())
            fds = (sock.fileno(),)
        if sofa:
            sofa = sofa.resolve(strict=True)
        folder = stack.enter_context(tempfile.TemporaryDirectory())
        path = Path(folder) / "bridge.conf"
        filters = hrtf.prepare(sofa, folder) if surround else None
        settings = config(sofa, target, profile, filters)
        path.write_text("".join(f"{key} = {json.dumps(value, ensure_ascii=False, indent=2)}\n"
                                for key, value in settings.items()))
        with subprocess.Popen(["pipewire", "-c", str(path)], env=env, pass_fds=fds) as proc:
            if profile:
                sock.close()

                def supervise():
                    worker.wait()
                    if proc.poll() is None:
                        proc.terminate()

                threading.Thread(target=supervise, daemon=True).start()
            try:
                yield proc
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()


def start(sofa, target, profile=None, surround=False):
    def stop(*_):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        with client(sofa, target, profile, surround) as proc:
            print("Starting atmos_bridge.input • select it for your app. Ctrl-C removes it.", flush=True)
            if proc.wait():
                raise ValueError("PipeWire filter exited with an error")
    finally:
        signal.signal(signal.SIGTERM, previous)
