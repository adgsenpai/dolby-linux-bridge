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
    return {"class": field("Class"), "machine": field("Machine"),
            "needed": re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic),
            "legacy_effect_export": any(
                re.search(r"\bAELI(?:@\S+)?$", line) and " UND " not in line
                for line in symbols.splitlines())}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("library")
    print(json.dumps(inspect(parser.parse_args().library), indent=2))
