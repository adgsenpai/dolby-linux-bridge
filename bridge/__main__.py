import argparse
import json
from pathlib import Path
import subprocess
import sys
import tarfile

from bridge import VERSION, audio, deps, sink


def main():
    parser = argparse.ArgumentParser(prog="atmos-bridge", description="Object audio on Linux")
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in (
        ("setup", "download and verify the pinned oadec release for this user"),
        ("doctor", "check programs, FFmpeg filters and SOFA data"),
        ("tracks", "list audio streams with their absolute indices"),
        ("inspect", "look for spatial markers in a prefix of one audio stream"),
        ("render", "render object audio to a new WAVE file"),
        ("play", "play object audio via PipeWire"),
        ("demo", "generate a 12-second channel test, no encoded input needed"),
        ("sink", "start a temporary virtual headphone output for PCM applications"),
    ):
        p = commands.add_parser(name, help=description, description=description)
        if name in ("tracks", "inspect", "render", "play"):
            p.add_argument("file", type=Path)
        if name in ("inspect", "render", "play"):
            p.add_argument("--stream", type=int, help="absolute stream index from tracks")
        if name in ("render", "demo"):
            p.add_argument("output", type=Path, help="new .wav file")
        if name in ("doctor", "render", "play", "demo", "sink"):
            p.add_argument("--sofa", type=Path, default=deps.SOFA, help="SOFA impulse responses")
        if name in ("play", "sink"):
            p.add_argument("--target", help="PipeWire output node name")
        if name in ("render", "play", "demo"):
            p.add_argument("--speakers", action="store_true",
                           help="discrete 7.1.4 instead of binaural stereo")
    args = parser.parse_args()
    if args.command == "setup":
        deps.setup()
    elif args.command == "doctor":
        return deps.doctor(args.sofa)
    elif args.command == "tracks":
        print(json.dumps(audio.tracks(args.file), indent=2))
    elif args.command == "inspect":
        print(json.dumps(audio.inspect(args.file, args.stream), indent=2))
    elif args.command == "sink":
        sink.start(args.sofa, args.target)
    else:
        audio.run(getattr(args, "file", None), getattr(args, "stream", None),
                  getattr(args, "output", None), args.speakers, args.sofa,
                  getattr(args, "target", None))


def cli():
    try:
        return main()
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        print(f"atmos-bridge: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(cli())
