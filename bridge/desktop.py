"""Persistent default output for one systemd user and PipeWire session."""
import json
import os
from pathlib import Path
import signal
import subprocess as sp
import sys
import tempfile
import time

from . import sink, deps, galaxy

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
STATE = CONFIG / "atmos-bridge/desktop.json"
UNIT = CONFIG / "systemd/user/atmos-bridge.service"
INPUT = "atmos_bridge.input"
OUTPUT = "atmos_bridge.output"
SIGNATURE = "# Managed by atmos-bridge global"


class Graph:
    def __init__(self, objects):
        self.nodes = {}
        self.sinks = {}
        self.links = []
        self.defaults = {}
        for item in objects:
            info = item.get("info") or {}
            props = info.get("props", {})
            kind = item["type"].split(":")[-1]
            if kind == "Metadata" and item.get("props", {}).get("metadata.name") == "default":
                for entry in item.get("metadata", []):
                    if entry["subject"] == 0 and isinstance(entry.get("value"), dict):
                        self.defaults[entry["key"]] = entry["value"].get("name")
            if kind == "Node" and (name := props.get("node.name")):
                self.nodes[name] = item["id"]
                if props.get("media.class") == "Audio/Sink":
                    self.sinks[name] = item["id"]
            if kind == "Link" and info.get("state") in ("active", "paused"):
                self.links.append((info["output-node-id"], info["input-node-id"]))
        self.default = self.defaults.get("default.audio.sink")
        self.configured = self.defaults.get("default.configured.audio.sink")

    def linked(self, target):
        pair = self.nodes.get(OUTPUT), self.sinks.get(target)
        return INPUT in self.sinks and self.links.count(pair) >= 2


def snapshot():
    return Graph(json.loads(sp.check_output(["pw-dump"], timeout=5)))


def systemctl(*args):
    sp.run(["systemctl", "--user", *args], check=True, timeout=30)


def unit_text():
    # Restart from the installed zipapp or the source checkout used for 'on'.
    archive = getattr(sys.modules[__name__].__loader__, "archive", None)
    base = Path(archive).resolve().parent if archive else Path(__file__).resolve().parents[1]

    def quote(value):
        return json.dumps(str(value).replace("%", "%%"), ensure_ascii=False)
    launch = quote(Path(archive).resolve()) if archive else "-m bridge"
    return f"""{SIGNATURE}
[Unit]
Description=Atmos Bridge desktop audio
After=pipewire.service wireplumber.service
Wants=pipewire.service wireplumber.service
PartOf=pipewire.service

[Service]
Type=simple
WorkingDirectory={str(base).replace('%', '%%')}
ExecStart={quote(sys.executable)} {launch} global serve
Restart=on-failure
RestartSec=4
NoNewPrivileges=yes
TimeoutStopSec=5

[Install]
WantedBy=default.target
"""


def restore(state, graph):
    # Respect an output selected by the user while the bridge was active.
    if graph.configured != INPUT and graph.default != INPUT:
        return
    old = state["previous"]
    if old and old in graph.sinks:
        sp.run(["wpctl", "set-default", str(graph.sinks[old])], check=True)
    elif old:
        sp.run(["pw-metadata", "-n", "default", "0", "default.configured.audio.sink",
                json.dumps({"name": old}), "Spa:String:JSON"], check=True)
    else:
        sp.run(["pw-metadata", "-n", "default", "-d", "0", "default.configured.audio.sink"],
               check=True)


def load():
    return json.loads(STATE.read_text()) if STATE.is_file() else None


def status():
    graph = snapshot()
    state = load()
    target = state["target"] if state else None
    spatializer = None
    if state and state["sofa"]:
        spatializer = "SOFA surround" if state.get("surround") else "SOFA"
    print(json.dumps({"profile": state["profile"] if state else None,
                      "enabled": bool(state), "default": graph.default,
                      "spatializer": spatializer,
                      "live_block_frames": galaxy.live_frames() if state and state["profile"] else None,
                      "active": graph.default == INPUT and graph.linked(target),
                      "engine": ("Galaxy DAX3" if state["profile"] else "SOFA") if state else None,
                      "target": target, "previous": state["previous"] if state else None,
                      "linked": graph.linked(target),
                      "connected_streams": len({a for a, b in graph.links
                                                if b == graph.sinks.get(INPUT)})}, indent=2))


def managed():
    if UNIT.is_symlink() or (UNIT.exists() and not UNIT.read_text().startswith(SIGNATURE + "\n")):
        raise ValueError(f"Unmanaged unit at {UNIT}, leaving it unchanged")


def off():
    managed()
    state = load()
    if state:
        restore(state, snapshot())
    if UNIT.exists():
        systemctl("disable", "--now", UNIT.name)
        UNIT.unlink()
        systemctl("daemon-reload")
    STATE.unlink(missing_ok=True)


def select_bridge(target):
    for _ in range(65):
        graph = snapshot()
        if graph.linked(target):
            if graph.default == INPUT and graph.configured == INPUT:
                return
            sp.run(["wpctl", "set-default", str(graph.sinks[INPUT])], check=True)
        time.sleep(0.12)
    raise ValueError("No working stereo output link. Check journalctl --user -u atmos-bridge.")


def replace_state(state):
    with tempfile.TemporaryDirectory(dir=STATE.parent) as folder:
        path = Path(folder) / "desktop.json"
        path.write_text(json.dumps(state))
        path.replace(STATE)


def switch(previous, new):
    # Keep the original hardware selection across profile and device changes.
    replace_state(new)
    try:
        systemctl("restart", UNIT.name)
        select_bridge(new["target"])
    except (Exception, KeyboardInterrupt):
        replace_state(previous)
        systemctl("restart", UNIT.name)
        select_bridge(previous["target"])
        raise


def on(target, sofa, profile, surround=False):
    managed()
    graph = snapshot()
    previous = load()
    if previous and not (profile or sofa):
        profile = previous["profile"]
        sofa = Path(previous["sofa"]) if previous["sofa"] else None
        surround = previous.get("surround", False)
    target = target or (previous["target"] if previous else graph.default)
    if not previous and (INPUT in graph.nodes or OUTPUT in graph.nodes):
        raise ValueError("Stop the temporary bridge before enabling global output.")
    if not target or target not in graph.sinks or target.startswith("atmos_bridge."):
        raise ValueError("Select a working physical output or specify --target NODE_NAME.")
    if profile:
        galaxy.command(profile)
    if not profile or sofa:
        sofa = (sofa or deps.SOFA).resolve(strict=True)
    state = {"target": target, "previous": previous["previous"] if previous else graph.configured,
             "surround": surround, "sofa": str(sofa) if sofa else None, "profile": profile}
    if previous:
        if state != previous:
            switch(previous, state)
        else:
            systemctl("start", UNIT.name)
            select_bridge(target)
        return
    STATE.parent.mkdir(parents=True, exist_ok=True)
    UNIT.parent.mkdir(parents=True, exist_ok=True)
    with STATE.open("x") as file:
        json.dump(state, file)
    try:
        UNIT.write_text(unit_text())
        systemctl("daemon-reload")
        systemctl("enable", "--now", UNIT.name)
        select_bridge(target)
    except (Exception, KeyboardInterrupt):
        off()
        raise


def serve():
    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    state = load()
    if state is None:
        raise ValueError("No desktop configuration. Use global on.")
    target = state["target"]
    # Keep the default physical route available whenever the device is absent.
    while target not in snapshot().sinks:
        time.sleep(3)
    profile = state["profile"]
    sofa = Path(state["sofa"]) if state["sofa"] else None
    with sink.client(sofa, target, profile, state.get("surround", False)) as proc:
        for _ in range(50):
            if proc.poll() is not None:
                raise ValueError("PipeWire filter failed to start")
            if snapshot().linked(target):
                break
            time.sleep(0.15)
        else:
            raise ValueError("Could not link the physical output")
        # WirePlumber restores the chosen default on login. Never override a
        # user's manual device switch. Remove the sink if its output disappears.
        while proc.poll() is None:
            time.sleep(4)
            if not snapshot().linked(target):
                raise ValueError("Output disconnected, waiting for it to return")
        raise ValueError("PipeWire filter exited")
