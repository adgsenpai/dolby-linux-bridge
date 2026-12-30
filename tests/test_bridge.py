from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

from bridge import audio, deps, sink
from bridge.inspect import evidence, spatial_ids


class InspectorTest(unittest.TestCase):
    def test_truehd_requires_both_fields(self):
        frame = bytearray(40)
        frame[1] = 20
        frame[4:8] = bytes.fromhex("f8726fba")
        frame[20] = 0x43
        self.assertEqual(evidence("truehd", frame)["spatial_markers"], 0)
        frame[21] = 0xfc
        self.assertEqual(evidence("truehd", frame)["spatial_markers"], 1)
        self.assertEqual(evidence("truehd", frame[:-1])["complete_units"], 0)
        frame[20] = 0x33
        self.assertEqual(evidence("truehd", frame)["spatial_markers"], 0)

    def test_unaligned_emdf(self):
        def directory(ids):
            entries = "".join(f"{v:05b}" + "00001" + "000000010" + "10101010" for v in ids)
            bits = "00000" + entries + "00000" + "0000"
            length = (len(bits) + 7) // 8
            payload = "010" + f"{0x5838:016b}{length:016b}" + bits.ljust(length * 8, "0")
            return int(payload + "00000", 2).to_bytes(length + 5, "big")
        self.assertEqual(spatial_ids(directory([11, 14])), {11, 14})
        self.assertFalse(spatial_ids(directory([11])))
        self.assertFalse(spatial_ids(directory([11, 14])[:-1]))

    def test_malformed_prefix(self):
        for codec in ("truehd", "eac3"):
            for data in (bytes(50), b"\x0b\x77\x07\xff\xff\x80", b"\x58\x38\x00"):
                self.assertEqual(evidence(codec, data)["status"], "inconclusive")


class RoutingTest(unittest.TestCase):
    def test_tracks_require_absolute_index(self):
        streams = [{"index": 1, "codec_name": "aac"}, {"index": 3, "codec_name": "eac3"}]
        with patch.object(audio, "tracks", return_value=streams):
            for index in (None, 1, 0):
                with self.assertRaises(ValueError):
                    audio.select(None, index)
            self.assertEqual(audio.select(None, 3), streams[1])

    def test_filter_connections(self):
        graph = sink.graph("/example.sofa")
        self.assertEqual(len(graph["inputs"]), 12)
        self.assertEqual(len(graph["outputs"]), 2)
        self.assertEqual(len({link["input"] for link in graph["links"]}), 26)
        self.assertEqual(audio.POSITIONS, "FL FR FC LFE RL RR SL SR TFL TFR TRL TRR".split())
        self.assertTrue(all(int(x["input"].split()[-1]) <= 8 for x in graph["links"]))

    def test_upstream_failure(self):
        with self.assertRaisesRegex(ValueError, "status 9"):
            audio.pipeline([[sys.executable, "-c", "exit(9)"], ["cat"]])

    def test_preserve_existing(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "a.wav"
            with self.assertRaises(FileExistsError):
                with audio.output_file(path) as temp:
                    temp.write_bytes(bytes(256))
                    path.write_text("keep")
            self.assertEqual(path.read_text(), "keep")

    @unittest.skipUnless(shutil.which("ffmpeg") and deps.SOFA.exists(), "needs FFmpeg and SOFA")
    def test_headphone_demo(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "phones.wav"
            audio.run(None, None, path, False, deps.SOFA, None)
            with wave.open(str(path)) as file:
                self.assertEqual((file.getnchannels(), file.getframerate()), (2, 48000))
                self.assertAlmostEqual(file.getnframes(), 576000, delta=2)
                self.assertNotEqual(file.readframes(48000), bytes(48000 * 4))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
    def test_plain_surround_is_inconclusive(self):
        with tempfile.TemporaryDirectory() as td:
            for codec in ("eac3", "truehd"):
                path = Path(td) / ("plain." + codec)
                subprocess.run([*audio.FF, "-f", "lavfi", "-i", "anullsrc=r=48000:cl=5.1",
                                "-t", "0.20", "-c:a", codec, "-strict", "-2",
                                "-f", codec, path], check=True)
                report = audio.inspect(path, None)["evidence"]
                self.assertGreater(report["complete_units"], 0)
                self.assertEqual(report["status"], "inconclusive")
