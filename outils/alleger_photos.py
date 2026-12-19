"""Prépare la version légère des photos de sensibilisation, pour les téléphones en 3G.

Pour chaque photo `static/sbcc/photos/<code>.jpg` (800 × 500), écrit `<code>-480.webp` (480 × 300).
À relancer quand une photo est ajoutée ou remplacée :

    .venv\\Scripts\\python.exe outils\\alleger_photos.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

FOLDER = Path(__file__).resolve().parent.parent / "static" / "sbcc" / "photos"
SMALL_SIZE = (480, 300)
QUALITY = 55


def lighten(source: Path) -> Path:
    target = source.with_name(f"{source.stem}-{SMALL_SIZE[0]}.webp")
    with Image.open(source) as image:
        small = image.convert("RGB").resize(SMALL_SIZE, Image.Resampling.LANCZOS)
    small.save(target, "WEBP", quality=QUALITY, method=6)
    return target


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sources = sorted(FOLDER.glob("*.jpg"))
    if not sources:
        print(f"Aucune photo dans {FOLDER}.")
        return 1
    before = after = 0
    for source in sources:
        target = lighten(source)
        before += source.stat().st_size
        after += target.stat().st_size
        print(f"  {source.name} : {source.stat().st_size / 1024:.0f} Ko, version légère {target.stat().st_size / 1024:.0f} Ko")
    print(f"{len(sources)} photos : {before / 1024:.0f} Ko au total, {after / 1024:.0f} Ko en version légère.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
