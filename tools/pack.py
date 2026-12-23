"""pack.py <app folder> <output folder>: SoloQ-<version>-win64.zip and its checksum, as the updater expects them."""

import hashlib
import re
import sys
import zipfile
from pathlib import Path

app, output = Path(sys.argv[1]), Path(sys.argv[2])
source = (Path(__file__).resolve().parent.parent / "soloq" / "__init__.py").read_text("utf-8")
version = re.search(r'^__version__ = "([\d.]+)"', source, re.MULTILINE)[1]
target = output / f"SoloQ-{version}-win64.zip"
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
    for file in sorted(app.rglob("*")):
        if file.is_file():
            archive.write(file, Path("SoloQ") / file.relative_to(app))
digest = hashlib.sha256(target.read_bytes()).hexdigest()
target.with_name(f"{target.name}.sha256").write_text(f"{digest} *{target.name}\n", "utf-8")
print(f"Packed: {target} ({target.stat().st_size / 1e6:.0f} MB)")
