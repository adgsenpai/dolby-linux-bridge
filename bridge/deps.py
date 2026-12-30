"""Opt-in, versioned installation of an external decoder."""
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import tempfile
from urllib.request import urlopen

VERSION = "0.22.0"
ARCHIVES = {
    "x86_64": ("x64", "609c23100bc0c725bb62e7ce2a43b8d4f969eb297a5d41ddb3946ac64c5b186d"),
    "aarch64": ("arm64", "4bc3df70058b7b8891baea31d247ebef8a1e63b4e376b578fbde4b69efe13bf2"),
}
CACHE = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
BINARY = CACHE / "atmos-bridge" / VERSION / "oadec"
SOFA = Path("/usr/share/libmysofa/default.sofa")


def decoder():
    path = str(BINARY) if BINARY.is_file() else shutil.which("oadec")
    if not path:
        raise ValueError("Missing oadec. Run the setup command or install oadec on PATH.")
    actual = subprocess.check_output([path, "--version"], text=True).strip()
    if actual != f"oadec {VERSION}":
        raise ValueError(f"Found {actual}. Run setup for oadec {VERSION}.")
    return path


def download(url, expected, file, maximum):
    digest = hashlib.sha256()
    with urlopen(url, timeout=45) as response:
        while chunk := response.read(65536):
            maximum -= len(chunk)
            if maximum < 0:
                raise ValueError("Download exceeds expected size")
            digest.update(chunk)
            file.write(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {url}")


def setup():
    if platform.system() != "Linux" or platform.machine() not in ARCHIVES:
        raise ValueError("Build oadec for this platform and put it on PATH.")
    arch, expected = ARCHIVES[platform.machine()]
    stem = f"oadec-v{VERSION}-linux-{arch}"
    url = f"https://github.com/blast1see/oadec/releases/download/v{VERSION}/{stem}.tar.gz"
    print(f"Downloading {url}")
    BINARY.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BINARY.parent) as temp:
        binary = Path(temp) / "oadec"
        with tempfile.TemporaryFile() as file:
            download(url, expected, file, 64 << 20)
            file.seek(0)
            with tarfile.open(fileobj=file, mode="r:gz") as archive:
                member = archive.getmember(f"{stem}/oadec")
                if not member.isfile() or member.size > 150 << 20:
                    raise ValueError("Unexpected decoder archive")
                with archive.extractfile(member) as src, binary.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
        binary.chmod(0o755)
        subprocess.run([binary, "--version"], check=True)
        binary.replace(BINARY)
    print(f"Verified archive SHA-256 {expected}\nInstalled {BINARY}")


def doctor(sofa):
    ok = True
    for name in ("ffmpeg", "ffprobe", "pw-play", "pipewire"):
        path = shutil.which(name)
        print(f"{name:12} {path or 'missing'}")
        ok &= bool(path)
    if shutil.which("ffmpeg"):
        filters = subprocess.check_output(["ffmpeg", "-hide_banner", "-filters"], text=True)
        for name in ("sofalizer", "alimiter"):
            found = f" {name} " in filters
            print(f"{name:12} {'available' if found else 'missing'}")
            ok &= found
    print(f"{'SOFA':12} {sofa if sofa.is_file() else 'missing, pass --sofa PATH'}")
    try:
        print(f"{'oadec':12} {decoder()} ({VERSION})")
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(exc)
        ok = False
    return 0 if ok and sofa.is_file() else 1
