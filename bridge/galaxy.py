"""Private Galaxy runtime. No Android binaries are included in this package."""
from contextlib import contextmanager
import socket
import subprocess as sp

from . import deps

ROOT = deps.CACHE / "atmos-bridge/galaxy"
PROFILES = {"dynamic": "0", "movie": "1", "music": "2", "voice": "3", "game": "4"}
FRAMES = 480


def command(profile, root=None):
    root = (root or ROOT).resolve()
    for name in ("host.so", "worker", "qemu-aarch64", "system/bin/linker64",
                 "libswdap_legacy.so", "vendor/etc/dolby/dax-default.xml"):
        if not (root / name).is_file():
            raise ValueError(f"Missing Galaxy runtime component {name}. See docs/galaxy.md.")
    return [root / "qemu-aarch64", "-L", root, "-E", f"LD_LIBRARY_PATH={root}",
            root / "worker", PROFILES[profile]]


@contextmanager
def session(profile):
    # SOCK_SEQPACKET preserves block boundaries, even on a late read.
    host, guest = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with host, guest, sp.Popen(command(profile), stdin=guest, stdout=guest) as proc:
        guest.close()
        try:
            host.settimeout(5)
            for _ in range(15):
                host.sendall(bytes(FRAMES * 12 * 4))
                if len(host.recv(FRAMES * 8 + 1)) != FRAMES * 8:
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
