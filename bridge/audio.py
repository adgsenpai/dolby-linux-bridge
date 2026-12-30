"""One 7.1.4 bus, from compressed input to speakers or headphones."""
from array import array
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

from . import deps
from .inspect import evidence

# WAVE mask 0x2d63f, in increasing bit order. Angles in SOFA coordinates.
BUS = {
    "FL": (30, 0), "FR": (330, 0), "FC": (0, 0), "LFE": (0, 0),
    "BL": (150, 0), "BR": (210, 0), "SL": (90, 0), "SR": (270, 0),
    "TFL": (30, 45), "TFR": (330, 45), "TBL": (150, 45), "TBR": (210, 45),
}
PW_NAMES = {"BL": "RL", "BR": "RR", "TBL": "TRL", "TBR": "TRR"}
POSITIONS = [PW_NAMES.get(ch, ch) for ch in BUS]
FF = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
LOCAL = ["-protocol_whitelist", "file,pipe", "-format_whitelist",
         "eac3,truehd,matroska,webm,mov,mp4,m4a,3gp,3g2,mj2,mpegts"]
SWEEP = ("FL", "FC", "FR", "SR", "BR", "BL", "SL", "TFL", "TFR", "TBR", "TBL", "LFE")


def input_options(path):
    # Very short elementary TrueHD streams can fall below the probe score.
    with path.open("rb") as source:
        header = source.read(8)
    if header[4:8] == bytes.fromhex("f8726fba"):
        return [*LOCAL, "-f", "truehd"]
    return LOCAL


def tracks(path):
    source = path.resolve(strict=True)
    if not source.is_file():
        raise ValueError("Expected a local media file")
    cmd = ["ffprobe", "-v", "error", *input_options(source), "-select_streams", "a", "-show_entries",
           "stream=index,codec_name,profile,sample_rate,channels,channel_layout:stream_tags=language,title",
           "-of", "json", str(source)]
    streams = json.loads(sp.check_output(cmd))["streams"]
    if not streams:
        raise ValueError("No audio tracks found")
    return streams


def select(path, index):
    streams = tracks(path)
    if index is None and len(streams) > 1:
        raise ValueError("Multiple audio tracks. Use tracks FILE, then pass --stream INDEX.")
    for stream in streams:
        if index is None or stream["index"] == index:
            if stream["codec_name"] not in ("truehd", "eac3"):
                raise ValueError("Object playback requires E-AC-3 JOC or TrueHD Atmos.")
            return stream
    raise ValueError(f"No audio stream with index {index}")


def demux(path, stream):
    return [*FF, *input_options(path), "-i", str(path.resolve()), "-map", f"0:{stream['index']}",
            "-c:a", "copy", "-bsf:a", "setts=pts=N:dts=N", "-f", "data"]


def inspect(path, index):
    stream = select(path, index)
    data = sp.check_output([*demux(path, stream), "-frames:a", "256", "pipe:1"])
    return {"stream": stream, "prefix_packet_limit": 256,
            "evidence": evidence(stream["codec_name"], data)}


def demo_signal():
    """One quiet, windowed noise burst per position. No media required."""
    rng = random.Random(714)
    samples = array("f", [0]) * (48000 * len(BUS))
    for name in SWEEP:
        channel = list(BUS).index(name)
        block = samples[:]
        for i in range(28800):
            t = i / 48000
            pulse = math.sin(2 * math.pi * 65 * t) if name == "LFE" else rng.uniform(-1, 1)
            block[i * len(BUS) + channel] = 0.28 * pulse * math.sin(math.pi * t / 0.6)**2
        if sys.byteorder != "little":
            block.byteswap()
        yield block.tobytes()


@contextmanager
def output_file(path):
    """Publish the complete file without clobbering any concurrent writer."""
    if path is None:
        yield None
        return
    if path.suffix.lower() != ".wav":
        raise ValueError("Use a .wav output filename")
    if path.exists() or path.is_symlink():
        raise FileExistsError(f"Output exists: {path}")
    with tempfile.TemporaryDirectory(dir=path.resolve().parent) as folder:
        temp = Path(folder) / "render.wav"
        yield temp
        if temp.stat().st_size < 128:
            raise ValueError("Empty render")
        os.link(temp, path)


def pipeline(commands, generated=None):
    """Stream with backpressure, check every process, reap on Ctrl-C or error."""
    children = []
    try:
        for n, cmd in enumerate(commands):
            stdin = children[-1].stdout if n else (sp.PIPE if generated else sp.DEVNULL)
            proc = sp.Popen(cmd, stdin=stdin, stdout=sp.PIPE if n+1 < len(commands) else sp.DEVNULL)
            if n:
                stdin.close()
            children.append(proc)
        if generated:
            with children[0].stdin as writer:
                for block in generated:
                    writer.write(block)
        for child in reversed(children):
            if child.wait():
                raise ValueError(f"{Path(child.args[0]).name} exited with status {child.returncode}")
    finally:
        for child in children:
            for pipe in (child.stdin, child.stdout):
                if pipe:
                    pipe.close()
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=2)
            except sp.TimeoutExpired:
                child.kill()
                child.wait()


def run(path, index, output, speakers, sofa, target, profile=None):
    commands = []
    generated = None
    if path is None:
        generated = demo_signal()
        print("One second each:", " ".join(SWEEP), file=sys.stderr)
    else:
        stream = select(path, index)
        if stream.get("sample_rate") != "48000":
            raise ValueError("The raw object bus currently requires a 48 kHz source.")
        commands += [demux(path, stream) + ["pipe:1"],
                     [deps.decoder(), "decode", "-", "--render", "7.1.4",
                      "--format", "pcm", "-o", "/dev/stdout"]]
    with output_file(output) as dest, tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        pcm = [*FF, "-xerror", "-f", "f32le", "-ar", "48000", "-channel_layout",
               "+".join(BUS), "-i", "pipe:0"]
        if profile:
            from . import galaxy
            commands.append([*galaxy.command(profile), "render"])
            pcm = [*FF, "-xerror", "-f", "f32le", "-ar", "48000", "-ac", "2", "-i", "pipe:0"]
        elif not speakers:
            # Never interpolate a user path into FFmpeg's filter language.
            link = Path(tmp) / "hrtf.sofa"
            link.symlink_to(sofa.resolve(strict=True))
            # sofalizer attenuates 3 dB per input channel. Leave 10 dB headroom.
            filters = (f"sofalizer=sofa={link}:type=freq:gain=26,"
                       "aresample=48000,alimiter=limit=0.94:level=false:latency=true")
            pcm += ["-af", filters]
        if dest:
            pcm += ["-c:a", "pcm_f32le" if speakers else "pcm_s16le",
                    "-rf64", "auto", "-f", "wav", str(dest)]
            commands.append(pcm)
        else:
            if not speakers:
                commands.append(pcm + ["-f", "f32le", "pipe:1"])
            positions = POSITIONS if speakers else ["FL", "FR"]
            player = ["pw-play", "--rate", "48000", "--channels", str(len(positions)),
                      "--channel-map", ",".join(positions), "--format", "f32", "--volume", "0.5"]
            # Newer pw-play builds probe stdin as a file unless --raw is set.
            help_text = sp.run(["pw-play", "--help"], capture_output=True)
            if b"--raw" in help_text.stdout + help_text.stderr:
                player.append("--raw")
            if target:
                player += ["--target", target]
            commands.append(player + ["-"])
        pipeline(commands, generated)
