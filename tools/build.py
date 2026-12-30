"""Build a reproducible Linux Python zipapp without local files or dependencies."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo

root = Path(__file__).resolve().parents[1]
out = root / "dist/atmos-bridge"
out.parent.mkdir(exist_ok=True)
with out.open("wb") as file:
    file.write(b"#!/usr/bin/env python3\n")
    with ZipFile(file, "w") as archive:
        archive.writestr(ZipInfo("__main__.py"), "from bridge.__main__ import cli\nraise SystemExit(cli())\n")
        for path in sorted((root / "bridge").glob("*.py")):
            archive.writestr(ZipInfo(str(path.relative_to(root))), path.read_bytes())
out.chmod(0o755)
print(out)
