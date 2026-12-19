r"""Fichiers du logo ConvergeFood à garder et à mettre dans les documents (rapports, présentations, courriers).

    .venv\Scripts\python.exe outils\exporter_logo.py

Écrit dans docs/logo/ : le symbole seul (PNG, JPG, SVG) et le logo complet avec le nom (PNG sur fond transparent,
JPG sur fond blanc, PNG en blanc pour les fonds sombres). Le symbole vient du même dessin que l'application
(`core/brand.py`) ; le nom est écrit avec la police de l'application (Atkinson Hyperlegible) par le navigateur
de Playwright, cherché dans .venv (PLAYWRIGHT_BROWSERS_PATH=0).
"""
from __future__ import annotations

import base64
import os
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "0")  # navigateur rangé dans .venv, rien ailleurs sur l'ordinateur

from core import brand  # noqa: E402

FOLDER = ROOT / "docs" / "logo"
FONT = ROOT / "static" / "fonts" / "atkinson-hyperlegible-latin-700-normal.woff2"
INK, WHITE = "#1E2A24", "#FFFFFF"
SYMBOL_SIZE = 1024  # pixels du symbole seul
PIXEL_RATIO = 3  # le logo complet est rendu trois fois plus fin que l'écran : net à l'impression
JPEG_QUALITY = 95


def on_white(image: Image.Image) -> Image.Image:
    """L'image posée sur un fond blanc, pour le format JPG qui ne connaît pas la transparence."""
    background = Image.new("RGB", image.size, WHITE)
    background.paste(image, mask=image.convert("RGBA").getchannel("A"))
    return background


def write_symbol() -> list[Path]:
    symbol = brand.png(SYMBOL_SIZE, "grand", rounded=True)
    png, jpg, svg = (FOLDER / f"convergefood-symbole.{ext}" for ext in ("png", "jpg", "svg"))
    symbol.save(png, optimize=True)
    on_white(symbol).save(jpg, quality=JPEG_QUALITY)
    drawing = str(brand.svg("", "grand")).replace('<svg class=""', '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    svg.write_text(drawing.replace('width="64" height="64"', 'width="512" height="512"', 1) + "\n", encoding="utf-8")
    return [png, jpg, svg]


def lockup_page(color: str) -> str:
    """Le symbole et le nom côte à côte, comme dans l'en-tête de l'application, en grand."""
    font = base64.b64encode(FONT.read_bytes()).decode("ascii")
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: "Atkinson Hyperlegible"; font-weight: 700;
  src: url(data:font/woff2;base64,{font}) format("woff2"); }}
html, body {{ margin: 0; background: transparent; }}
#logo {{ display: inline-flex; align-items: center; gap: 46px; padding: 36px;
  font: 700 108px/1 "Atkinson Hyperlegible", sans-serif; color: {color}; letter-spacing: -0.5px; }}
#logo svg {{ width: 148px; height: 148px; flex: none; }}
</style></head><body><div id="logo">{brand.svg("mark", "grand")}<span>ConvergeFood</span></div></body></html>"""


def write_lockups() -> list[Path]:
    from playwright.sync_api import sync_playwright

    written = []
    with tempfile.TemporaryDirectory() as work, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(device_scale_factor=PIXEL_RATIO, viewport={"width": 1400, "height": 400})
        for name, color in (("convergefood-logo", INK), ("convergefood-logo-blanc", WHITE)):
            html = Path(work) / f"{name}.html"
            html.write_text(lockup_page(color), encoding="utf-8")
            page.goto(html.as_uri())
            page.evaluate("document.fonts.ready")
            png = FOLDER / f"{name}.png"
            page.locator("#logo").screenshot(path=str(png), omit_background=True)
            written.append(png)
            if color == INK:
                jpg = FOLDER / f"{name}.jpg"
                on_white(Image.open(png)).save(jpg, quality=JPEG_QUALITY)
                written.append(jpg)
        browser.close()
    return written


def main() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    for path in write_symbol() + write_lockups():
        size = ""
        if path.suffix != ".svg":
            with Image.open(path) as image:
                size = f"{image.width} x {image.height} px, "
        print(f"{path.relative_to(ROOT)} ({size}{path.stat().st_size // 1024} Ko)")


if __name__ == "__main__":
    main()
