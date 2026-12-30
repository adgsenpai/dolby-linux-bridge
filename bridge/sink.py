"""A transient PipeWire client. The server and its configuration stay intact."""
import json
from pathlib import Path
import signal
import subprocess
import tempfile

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


def config(sofa, target):
    playback = {"node.name": "atmos_bridge.output", "node.passive": True,
                "audio.position": ["FL", "FR"], "audio.channels": 2}
    if target:
        playback.update({"target.object": target, "node.dont-fallback": True})
    params = {
        "node.description": "Atmos Bridge • Headphones",
        "filter.graph": graph(sofa),
        "capture.props": {"node.name": "atmos_bridge.input", "media.class": "Audio/Sink",
                          "audio.position": POSITIONS, "audio.channels": len(BUS),
                          "priority.session": 1},
        "playback.props": playback,
    }
    modules = [{"name": f"libpipewire-module-{name}"}
               for name in ("protocol-native", "client-node", "adapter")]
    modules.append({"name": "libpipewire-module-filter-chain", "args": params})
    return {"context.spa-libs": {"audio.convert.*": "audioconvert/libspa-audioconvert",
                                 "support.*": "support/libspa-support"},
            "context.modules": modules}


def start(sofa, target):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "bridge.conf"
        settings = config(sofa.resolve(strict=True), target)
        path.write_text("".join(f"{key} = {json.dumps(value, ensure_ascii=False, indent=2)}\n"
                                for key, value in settings.items()))
        print("Starting atmos_bridge.input • select it for your app. Ctrl-C removes it.", flush=True)
        # Supervisors can send SIGTERM to this process without signalling
        # the whole foreground process group. Always reap the client too.
        def stop(*_):
            raise KeyboardInterrupt

        previous = signal.signal(signal.SIGTERM, stop)
        try:
            subprocess.run(["pipewire", "-c", str(path)], check=True)
        finally:
            signal.signal(signal.SIGTERM, previous)
