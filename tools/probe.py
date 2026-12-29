import argparse
import json
import re
import subprocess
from pathlib import Path

def inspect(path):
    path = Path(path).resolve(strict=True)
    def read(*args):
        return subprocess.run(["readelf", *args, str(path)], check=True,
                              capture_output=True, text=True).stdout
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
            exports.append(dict(size=int(parts[2]), type=parts[3],
                                binding=parts[4], visibility=parts[5], index=parts[6]))
    candidates = [e for e in exports if e["type"] == "OBJECT"
                  and e["binding"] in ("GLOBAL", "WEAK")
                  and e["visibility"] in ("DEFAULT", "PROTECTED")
                  and e["index"] not in ("UND", "ABS")]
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
