"""Reproduce the two synthetic scenes. Run from root with python3 -m research.measure."""
import argparse
from array import array
import cmath
import json
import math
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import wave

from bridge import audio, deps
from bridge.inspect import evidence

BASE = ("https://raw.githubusercontent.com/blast1see/oadec/"
        "8f47ba17708561dd12dd1b47a92db77ca38af2b2/crates/oadec-cli/tests/fixtures/")
FIXTURES = {
    "eac3": ("authored-scene.ec3", "c4481f2599328b3c21c98b9f8390bca7ec448077937bf41f74f834ce89f9efe8"),
    "truehd": ("authored-scene.mlp", "d782d604093578e8c73a190e37ef7a6f7a4b5b7421cfaa274f9bfd406b026061"),
}


def tone_power(samples, channels, hz, start):
    # 100 ms window contains an integer number of cycles for all test tones.
    signal = samples[start*channels:(start+4800)*channels]
    basis = [cmath.exp(-2j*math.pi*hz*i/48000) for i in range(4800)]
    return [abs(sum(x*y for x, y in zip(signal[c::channels], basis)))**2
            for c in range(channels)]


def motion(samples, channels, starts=(4800, 86400)):
    left, right = ([0], [1]) if channels == 2 else ([0, 4, 6, 8, 10], [1, 5, 7, 9, 11])
    result = []
    for start in starts:
        power = tone_power(samples, channels, 1320, start)
        ratio = sum(power[i] for i in left) / sum(power[i] for i in right)
        result.append(round(10 * math.log10(ratio), 2))
    return result


def measure(folder):
    paths = []
    results = {}
    for codec, (name, digest) in FIXTURES.items():
        path = folder / name
        with path.open("wb") as file:
            deps.download(BASE + name, digest, file, 1 << 20)
        paths.append(path)
        results[codec] = {"fixture_sha256": digest, "full_scan": evidence(codec, path.read_bytes())}
    both = folder / "two tracks.mka"
    sp.run([*audio.FF, "-i", paths[0], "-i", paths[1], "-map", "0:a", "-map", "1:a",
            "-c:a", "copy", both], check=True)
    for index, (codec, result) in enumerate(results.items()):
        stream = audio.select(both, index)
        assert sp.check_output(audio.demux(both, stream) + ["pipe:1"]) == paths[index].read_bytes()
        assert audio.inspect(both, index)["evidence"]["status"] == "candidate"
        result["core_channels"] = stream["channels"]
        speakers = folder / f"{codec}-714.wav"
        phones = folder / f"{codec}-ears.wav"
        for output in (speakers, phones):
            audio.run(both, index, output, output == speakers, deps.SOFA, None)
        meta = json.loads(sp.check_output(["ffprobe", "-v", "error", "-show_entries",
                                          "stream=channels,sample_rate", "-of", "json", speakers]))
        assert meta["streams"][0] == {"channels": 12, "sample_rate": "48000"}
        raw = sp.check_output([*audio.FF, "-i", speakers, "-f", "f32le", "-"])
        data = array("f", raw)
        if sys.byteorder != "little":
            data.byteswap()
        result["speaker_frames"] = len(data) // 12
        result["speaker_left_over_right_db"] = motion(data, 12)
        overhead = tone_power(data, 12, 880, 4800)
        result["height_tone_top_fraction"] = round(sum(overhead[8:]) / sum(overhead), 5)
        with wave.open(str(phones)) as wav:
            assert (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) == (2, 48000, 2)
            result["headphone_frames"] = wav.getnframes()
            stereo = array("h", wav.readframes(wav.getnframes()))
            if sys.byteorder != "little":
                stereo.byteswap()
        result["headphone_left_over_right_db"] = motion(stereo, 2)
        result["headphone_db_per_100ms"] = motion(stereo, 2, range(0, 96000, 4800))
        result["headphone_peak"] = max(map(abs, stereo))
        assert 0 < result["headphone_peak"] < 32767
        assert abs(result["headphone_frames"] - result["speaker_frames"]) <= 2
        assert result["speaker_frames"] == (96512 if codec == "eac3" else 96000)
        assert result["height_tone_top_fraction"] > 0.5
        for field in ("speaker_left_over_right_db", "headphone_left_over_right_db"):
            early, late = result[field]
            assert early > 0 and late < 0, result
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", required=True,
                        help="fetch the two hash-pinned oadec test vectors")
    parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        print(json.dumps(measure(Path(temp)), indent=2))
