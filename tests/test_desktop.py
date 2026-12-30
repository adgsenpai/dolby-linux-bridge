from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import unittest
from unittest.mock import patch

from bridge import audio, desktop, galaxy, sink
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
