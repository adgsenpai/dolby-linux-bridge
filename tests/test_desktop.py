from pathlib import Path
import struct
import shutil
import subprocess as sp
import tempfile
import unittest
from unittest.mock import patch

from bridge import audio, deps, desktop, galaxy, hrtf, sink
from tools import setup_galaxy


def snapshot(default=desktop.INPUT, links=2):
    nodes = []
    for i, name in enumerate(("hdmi", desktop.INPUT, desktop.OUTPUT, "headphones"), 1):
        nodes.append({"id": i, "type": "PipeWire:Interface:Node",
                      "info": {"props": {"node.name": name,
                                         "media.class": "Audio/Sink" if i != 3 else "Stream"}}})
    edges = [{"type": "Link", "info": {"state": "paused", "output-node-id": 3,
                                       "input-node-id": 1}} for _ in range(links)]
    metadata = {"type": "Metadata", "props": {"metadata.name": "default"},
                "metadata": [{"subject": 0, "key": "default.audio.sink", "value": {"name": default}}]}
    return desktop.Graph([*nodes, *edges, metadata])


class DesktopTests(unittest.TestCase):
    def test_both_output_channels(self):
        self.assertTrue(snapshot().linked("hdmi"))
        self.assertFalse(snapshot().linked("headphones"))
        self.assertFalse(snapshot(links=1).linked("hdmi"))

    def test_rollback(self):
        with patch.object(sp, "run") as run:
            desktop.restore({"previous": "hdmi"}, snapshot("headphones"))
            run.assert_not_called()
            desktop.restore({"previous": "hdmi"}, snapshot())
            run.assert_called_once_with(["wpctl", "set-default", "1"], check=True)

    def test_unmanaged_unit(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(desktop, "UNIT", Path(tmp)/"unit"):
            desktop.UNIT.write_text("custom")
            with self.assertRaises(ValueError):
                desktop.off()
            self.assertEqual(desktop.UNIT.read_text(), "custom")

    def test_no_self_link(self):
        for target in (desktop.INPUT, desktop.OUTPUT):
            with self.assertRaises(ValueError):
                sink.config(None, target, "movie")

    def test_direct_and_combined(self):
        direct = sink.galaxy_graph()
        self.assertEqual(direct["inputs"], ["dax:" + name for name in audio.POSITIONS])
        combined = sink.galaxy_graph("/a.sofa")
        self.assertEqual([link["input"] for link in combined["links"][-2:]], ["dax:FL", "dax:FR"])
        self.assertEqual(combined["outputs"], ["dax:Left", "dax:Right"])
        props = sink.config(None, "hdmi", "dynamic")["context.modules"][-1]["args"]
        self.assertEqual(props["audio.rate"], 48000)
        self.assertTrue(props["playback.props"]["node.dont-fallback"])

    def test_keep_front_stage_and_fold_bass(self):
        graph = sink.galaxy_graph(filters=Path("/ir"))
        self.assertEqual(graph["inputs"][:4], ["sumL:In 1", "sumR:In 1", "dax:FC", "bass:In"])
        self.assertEqual(graph["inputs"][4:], [f"{ch}:In" for ch in list(audio.BUS)[4:]])
        responses = [n for n in graph["nodes"] if n["label"] == "convolver"]
        self.assertEqual(len(responses), 16)
        self.assertEqual(len({n["config"]["filename"] for n in responses}), 16)
        self.assertEqual(sum(link["output"] == "bass:Out" for link in graph["links"]), 2)
        destinations = graph["inputs"] + [link["input"] for link in graph["links"]]
        self.assertEqual(len(destinations), len(set(destinations)))

    def test_ir_wave(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ir.wav"
            hrtf.write_ir(path, [0.5, -0.5], 2/48000)
            raw = path.read_bytes()
            self.assertEqual(struct.unpack("<I", raw[4:8])[0], len(raw)-8)
            self.assertEqual(struct.unpack("<4f", raw[-16:]), (0, 0, 0.5, -0.5))
            for values, delay in (([float("nan")], 0), ([1], -1), ([0], 2)):
                with self.assertRaises(ValueError):
                    hrtf.write_ir(path, values, delay)

    @unittest.skipUnless(deps.SOFA.is_file(), "needs libmysofa data")
    def test_real_ear_filters(self):
        with tempfile.TemporaryDirectory() as folder:
            path = hrtf.prepare(deps.SOFA, folder)
            self.assertEqual(len(list(path.glob("*.wav"))), 16)
            top_left = (path/"TFLL.wav").read_bytes()
            self.assertNotEqual(top_left, (path/"TFLR.wav").read_bytes())
            self.assertNotEqual(top_left, (path/"TBLL.wav").read_bytes())

    def test_transport_pair(self):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base)
            (root/"worker-256").touch()
            self.assertEqual(galaxy.live_frames(root), 480)
            self.assertEqual(galaxy.host(root), root/"host.so")
            (root/"host-256.so").touch()
            self.assertEqual(galaxy.live_frames(root), 256)
            self.assertEqual(galaxy.host(root), root/"host-256.so")

    def test_failed_profile_switch_restores_state(self):
        previous = {"target":"hdmi", "profile":"dynamic", "previous":"hdmi"}
        new = {**previous, "profile":"movie"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(desktop, "STATE", Path(tmp)/"state"), \
                patch.object(desktop, "systemctl") as systemctl, \
                patch.object(desktop, "select_bridge", side_effect=[ValueError("failed"), None]):
            with self.assertRaisesRegex(ValueError, "failed"):
                desktop.switch(previous, new)
            self.assertEqual(desktop.load(), previous)
            self.assertEqual(systemctl.call_count, 2)

    def test_switch_keeps_original_sink(self):
        state = {"target":"hdmi", "previous":"hdmi", "profile":"dynamic", "sofa": None}
        with patch.object(desktop, "managed"), patch.object(desktop, "load", return_value=state), \
                patch.object(desktop, "snapshot", return_value=snapshot()), \
                patch.object(desktop, "switch") as switch, patch.object(galaxy, "command"):
            desktop.on("headphones", None, "movie")
            new = switch.call_args.args[1]
            self.assertEqual((new["previous"], new["profile"], new["target"]),
                             ("hdmi", "movie", "headphones"))

    def test_private_runtime_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "Missing Galaxy"):
                galaxy.command("dynamic", Path(tmp))
        for bad in ("../../escape.so", "/tmp/tool.so", "no extension", "opt;run.so"):
            with self.assertRaises(ValueError):
                setup_galaxy.library(bad)

    @unittest.skipUnless(shutil.which("cc"), "needs a host C compiler")
    def test_host_blocks(self):
        if sp.run(["cc", "-E", "-x", "c", "-"], input=b"#include <ladspa.h>\n",
                  capture_output=True).returncode:
            self.skipTest("ladspa-sdk headers unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "host-test"
            sp.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    Path(__file__).with_name("host.c"), "-o", exe], check=True)
            sp.run([exe], check=True, timeout=5)
