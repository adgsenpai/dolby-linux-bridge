import argparse
import json
import os
import re
import struct
import subprocess
from pathlib import Path


def read_prefix(path, address, segments):
    """Map a symbol virtual address into a file-backed LOAD, without dlopen."""
    with path.open("rb") as source:
        ident = source.read(6)
        if len(ident) < 6 or ident[5] not in (1, 2):
            return None
        for row in segments.splitlines():
            parts = row.split()
            if len(parts) < 6 or parts[0] != "LOAD":
                continue
            start, base, size = (int(parts[i], 16) for i in (1, 2, 4))
            delta = address - base
            if 0 <= delta <= size - 8 and start + delta + 8 <= path.stat().st_size:
                source.seek(start + delta)
                raw = source.read(8)
                if len(raw) != 8:
                    return None
                tag, version = struct.unpack("<II" if ident[5] == 1 else ">II", raw)
                return {"tag": f"0x{tag:08x}", "tag_matches": tag == 0x41454C54,
                        "api": f"{version >> 16}.{version & 65535}"}
    return None


def inspect(path):
    path = Path(path).resolve(strict=True)
    def read(*args):
        return subprocess.run(["readelf", *args, str(path)], check=True,
                              env={**os.environ, "LC_ALL": "C"},
                              capture_output=True, text=True, errors="replace").stdout
    header = read("-h")
    dynamic = read("-d")
    symbols = read("--dyn-syms", "--wide")
    def field(name):
        match = re.search(r"^\s*" + name + r":\s*(.+)$", header, re.M)
        return match.group(1).strip() if match else None
    needed = re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic)
    exports = []
    for line in symbols.splitlines():
        parts = line.split()
        if len(parts) >= 8 and parts[0].endswith(":") and parts[7].split("@")[0] == "AELI":
            exports.append(dict(size=int(parts[2], 0), type=parts[3], address=int(parts[1], 16),
                                binding=parts[4], visibility=parts[5], index=parts[6]))
    candidates = [e for e in exports if e["type"] == "OBJECT"
                  and e["binding"] in ("GLOBAL", "WEAK")
                  and e["visibility"] in ("DEFAULT", "PROTECTED")
                  and e["index"] not in ("UND", "ABS")]
    if candidates:
        segments = read("-lW")
        for candidate in candidates:
            if candidate["size"] >= 8:
                candidate["header"] = read_prefix(path, candidate["address"], segments)
    # Legacy library prefix through get_descriptor: 8 bytes + five pointers.
    minimum = {"ELF32": 28, "ELF64": 48}.get(field("Class"))
    return {"class": field("Class"), "machine": field("Machine"),
            "needed": needed, "aeli_symbols": exports,
            "legacy_effect_export": bool(candidates),
            "legacy_prefix_size_plausible": bool(minimum and any(
                e["size"] >= minimum for e in candidates)),
            "runtime_hint": ("glibc" if "libc.so.6" in needed else
                             "android-like" if "libc.so" in needed else "unknown")}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("library")
    print(json.dumps(inspect(parser.parse_args().library), indent=2))
