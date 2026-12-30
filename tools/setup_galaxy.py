"""Build a private runtime from readable files on one authorized Android device."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from bridge import galaxy

BIONIC = {"libc.so", "libm.so", "libdl.so", "libdl_android.so"}
I18N = {"libandroidicu.so", "libicuuc.so", "libicui18n.so"}


def library(name):
    if not re.fullmatch(r"[A-Za-z0-9._+-]+\.so", name):
        raise ValueError("Invalid dependency name")
    if name in BIONIC:
        return "/apex/com.android.runtime/lib64/bionic/" + name
    if name in I18N:
        return "/apex/com.android.i18n/lib64/" + name
    return "/system/lib64/" + name


def populate(root, source):
    def fetch(remote, local):
        dest = root / local
        dest.parent.mkdir(parents=True, exist_ok=True)
        if source:
            shutil.copyfile(source / local, dest)
        else:
            sp.run(["adb", "pull", remote, dest], check=True, stdout=sp.DEVNULL)
        return dest

    fetch("/apex/com.android.runtime/bin/linker64", "system/bin/linker64").chmod(0o700)
    tuning = "vendor/etc/dolby/dax-default.xml"
    fetch("/" + tuning, tuning)
    pending = {"libswdap_legacy.so", "libdl.so", "liblog.so", "libm.so", "libc.so"}
    while pending:
        name = pending.pop()
        remote = library(name)
        if (root / name).exists():
            continue
        binary = fetch(remote, name)
        data = sp.check_output(["readelf", "-d", binary], text=True, env={**os.environ, "LC_ALL": "C"})
        pending.update(re.findall(r"NEEDED.*?\[([^\]]+)\]", data))


def compile_worker(root, name, frames):
    sp.run([os.getenv("CLANG", "clang"), "--target=aarch64-linux-android34", "-fuse-ld=lld",
            "-fPIC", "-O2", "-nostdlib", "-ffreestanding", "-pie", "-Wl,-e,_start",
            "-Wl,--allow-shlib-undefined", f"-DFRAMES={frames}", REPO / "native/android.c",
            "-L", root, "-lc", "-llog", "-ldl", "-lm", "-o", root / name], check=True)


def build(root, existing=None):
    emulator = existing / "qemu-aarch64" if existing else (
        shutil.which("qemu-aarch64") or shutil.which("qemu-aarch64-static"))
    if not emulator:
        raise ValueError("Install qemu-user with AArch64 support")
    shutil.copy2(emulator, root / "qemu-aarch64")
    sp.run([os.getenv("CC", "cc"), "-std=c11", "-fPIC", "-shared", "-O2", "-Wall",
            "-Wextra", REPO / "native/galaxy.c", "-o", root / "host-256.so"], check=True)
    compile_worker(root, "worker-256", galaxy.LIVE_FRAMES)
    compile_worker(root, "worker", galaxy.FRAMES)
    for live, frames in ((False, galaxy.FRAMES), (True, galaxy.LIVE_FRAMES)):
        smoke = sp.run(galaxy.command("dynamic", root, live=live), input=bytes(frames * 48 * 32),
                       stdout=sp.PIPE, timeout=10, check=True)
        if len(smoke.stdout) != frames * 8 * 32:
            raise ValueError("Wrong sample count in startup test")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--upgrade", action="store_true",
                      help="rebuild the bridge from this account's installed runtime, no ADB")
    mode.add_argument("--from-dir", type=Path, help="existing trusted offline runtime layout")
    args = parser.parse_args()
    os.umask(0o077)
    target = galaxy.ROOT
    if args.upgrade:
        galaxy.command("dynamic", target)
    elif target.exists():
        raise ValueError(f"Already installed. Move {target} aside before rebuilding.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        root = Path(tmp) / "galaxy"
        root.mkdir(mode=0o700)
        existing = target if args.upgrade else None
        populate(root, existing or args.from_dir)
        build(root, existing)
        if existing:
            # Publish the adapter last. The existing libraries and v0.2 host stay intact.
            for name in ("worker", "worker-256", "host-256.so"):
                os.replace(root / name, target / name)
        else:
            root.rename(target)
    print(f"Private runtime installed in {target}")


if __name__ == "__main__":
    main()
