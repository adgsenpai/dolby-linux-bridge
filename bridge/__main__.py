import argparse
import json
from pathlib import Path
import subprocess
import sys
import tarfile

from bridge import VERSION, audio, deps, desktop, sink, galaxy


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
        ("global", "enable, disable or inspect the persistent desktop output"),
        ("sink", "start a temporary virtual headphone output for PCM applications"),
    ):
        p = commands.add_parser(name, help=description, description=description)
        if name in ("tracks", "inspect", "render", "play"):
            p.add_argument("file", type=Path)
        if name in ("inspect", "render", "play"):
            p.add_argument("--stream", type=int, help="absolute stream index from tracks")
        if name in ("render", "demo"):
            p.add_argument("output", type=Path, help="new .wav file")
        if name in ("doctor", "render", "play", "demo"):
            p.add_argument("--sofa", type=Path, default=deps.SOFA, help="SOFA impulse responses")
        if name == "global":
            p.add_argument("action", choices=("on", "off", "status", "serve"), metavar="{on,off,status}")
        if name in ("global", "sink"):
            p.add_argument("--sofa", type=Path, help="use SOFA, optionally before Galaxy processing")
            modes = p.add_mutually_exclusive_group()
            modes.add_argument("--spatialize", action="store_true", help="use SOFA on every channel")
            modes.add_argument("--surround", action="store_true",
                               help="preserve stereo, add surround and bass to Galaxy")
        if name in ("global", "sink", "render", "demo"):
            p.add_argument("--galaxy", nargs="?", const="dynamic", choices=list(galaxy.PROFILES),
                           help="use your private Galaxy DAX3 runtime (default profile dynamic)")
        if name in ("play", "sink", "global"):
            p.add_argument("--target", help="PipeWire output node name")
        if name in ("render", "play", "demo"):
            p.add_argument("--speakers", action="store_true",
                           help="discrete 7.1.4 instead of binaural stereo")
    args = parser.parse_args()
    if getattr(args, "galaxy", None) and getattr(args, "speakers", False):
        parser.error("--galaxy produces stereo, remove --speakers")
    if args.command in ("global", "sink") and (
            args.surround or args.spatialize or (args.command == "sink" and not args.galaxy)):
        args.sofa = args.sofa or deps.SOFA
    if getattr(args, "surround", False) and not args.galaxy:
        parser.error("--surround requires --galaxy")
    if args.command == "play" and not args.speakers and args.sofa == deps.SOFA:
        if args.target == desktop.INPUT or (not args.target and desktop.snapshot().default == desktop.INPUT):
            args.speakers = True
    if args.command == "setup":
        deps.setup()
    elif args.command == "doctor":
        return deps.doctor(args.sofa)
    elif args.command == "tracks":
        print(json.dumps(audio.tracks(args.file), indent=2))
    elif args.command == "inspect":
        print(json.dumps(audio.inspect(args.file, args.stream), indent=2))
    elif args.command == "sink":
        sink.start(args.sofa, args.target, args.galaxy, args.surround)
    elif args.command == "global":
        if args.action == "serve":
            desktop.serve()
        elif args.action == "on":
            desktop.on(args.target, args.sofa, args.galaxy, args.surround)
        elif args.action == "off":
            desktop.off()
        if args.action != "serve":
            desktop.status()
    else:
        audio.run(getattr(args, "file", None), getattr(args, "stream", None),
                  getattr(args, "output", None), args.speakers, args.sofa,
                  getattr(args, "target", None), getattr(args, "galaxy", None))


def cli():
    try:
        return main()
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as exc:
        print(f"atmos-bridge: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(cli())
