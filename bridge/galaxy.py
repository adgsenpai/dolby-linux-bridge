"""Private Galaxy runtime. No Android binaries are included in this package."""
from contextlib import contextmanager
import socket
import subprocess as sp

from . import deps

ROOT = deps.CACHE / "atmos-bridge/galaxy"
PROFILES = {"dynamic": "0", "movie": "1", "music": "2", "voice": "3", "game": "4"}
FRAMES = 480  # offline measurement block and the v0.2.0 live transport
LIVE_FRAMES = 256


def live_frames(root=None):
    base = root or ROOT
    return LIVE_FRAMES if all((base / name).is_file() for name in
                              ("host-256.so", "worker-256")) else FRAMES


def host(root=None):
    base = root or ROOT
    return base / ("host-256.so" if live_frames(base) == LIVE_FRAMES else "host.so")


def command(profile, root=None, live=False):
    root = (root or ROOT).resolve()
    worker = "worker-256" if live and live_frames(root) == LIVE_FRAMES else "worker"
    for name in (host(root).name, worker, "qemu-aarch64", "system/bin/linker64",
                 "libswdap_legacy.so", "vendor/etc/dolby/dax-default.xml"):
        if not (root / name).is_file():
            raise ValueError(f"Missing Galaxy runtime component {name}. See docs/galaxy.md.")
    return [root / "qemu-aarch64", "-L", root, "-E", f"LD_LIBRARY_PATH={root}",
            root / worker, PROFILES[profile]]


@contextmanager
def session(profile):
    # SOCK_SEQPACKET preserves block boundaries, even on a late read.
    frames = live_frames()
    host, guest = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with host, guest, sp.Popen(command(profile, live=True), stdin=guest, stdout=guest) as proc:
        guest.close()
        try:
            host.settimeout(5)
            for _ in range((7200 + frames - 1) // frames):
                host.sendall(bytes(frames * 12 * 4))
                if len(host.recv(frames * 8 + 1)) != frames * 8:
                    raise ValueError("Galaxy worker failed its silent startup test")
            host.setblocking(False)
            yield host, proc
        finally:
            host.close()
            try:
                proc.wait(timeout=1)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
