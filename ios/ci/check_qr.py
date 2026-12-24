"""Draws codes with web/src/lib/qr.js and lets macOS read them. Only on a Mac."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
READER = """
import CoreImage
import Foundation
let detector = CIDetector(ofType: CIDetectorTypeQRCode, context: nil, options: [CIDetectorAccuracy: CIDetectorAccuracyHigh])!
for path in CommandLine.arguments.dropFirst() {
    let found = detector.features(in: CIImage(contentsOf: URL(fileURLWithPath: path))!) as! [CIQRCodeFeature]
    print(found.first?.messageString ?? "")
}
"""
LINK = "soloq://pair?h=192.168.1.20,10.0.0.12,DESKTOP-4F7QK2L.local&p=48620&k=AAECAwQFBgcICQoLDA0ODw&n=DESKTOP-4F7QK2L"
TEXTS = [LINK, LINK + "&x=" + "y" * 60, *["SoloQ code of growing length, " * n for n in range(1, 8)]]


def main() -> None:
    script = f"import {{ qr }} from {json.dumps((ROOT / 'web/src/lib/qr.js').as_uri())}; console.log(JSON.stringify({json.dumps(TEXTS)}.map(qr)))"
    codes = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], check=True, capture_output=True, text=True).stdout)
    with tempfile.TemporaryDirectory() as folder:
        files = []
        for number, rows in enumerate(codes):
            side = len(rows)
            image = Image.new("L", (side + 8, side + 8), 255)
            for y, row in enumerate(rows):
                for x, dark in enumerate(row):
                    if dark:
                        image.putpixel((x + 4, y + 4), 0)
            files.append(f"{folder}/{number}.png")
            image.resize((image.width * 8, image.height * 8), Image.Resampling.NEAREST).save(files[-1])
        source = Path(folder) / "read.swift"
        source.write_text(READER)
        read = subprocess.run(["swift", str(source), *files], check=True, capture_output=True, text=True).stdout.split("\n")
    for text, rows, found in zip(TEXTS, codes, read, strict=False):
        assert found == text, f"{len(rows)} cells: read {found!r} instead of {text!r}"
        print(f"{len(rows)} cells, {len(text)} letters: fine")


if __name__ == "__main__":
    main()
