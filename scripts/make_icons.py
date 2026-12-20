#!/usr/bin/env python3
"""Erzeugt die App-Icons fuer papierkram (Favicon, Apple-Touch-Icon, PWA).

Design passend zur App: Tannengruen-Hintergrund, helles Papier-Dokument
mit Eselsohr und Textzeilen. Wird mit Supersampling gezeichnet und
herunterskaliert (weiche Kanten).

Wichtig fuer iOS: Das Apple-Touch-Icon ist ein vollfuellendes Quadrat
(ohne transparente Ecken) – iOS rundet das Icon beim Ablegen auf dem
Home-Bildschirm selbst ab.

Aufruf:
    .venv/bin/python scripts/make_icons.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

STATIC_DIR = PROJECT_ROOT / "app" / "static"

GREEN_TOP = (53, 112, 90)      # #35705A
GREEN_BOTTOM = (35, 74, 60)    # #234A3C
PAPER = (253, 252, 249)        # #FDFCF9
FOLD = (216, 210, 192)         # #D8D2C0
INK_GREEN = (46, 93, 75)       # #2E5D4B

SS = 4  # Supersampling-Faktor


def lerp(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw_icon(size: int) -> Image.Image:
    """Zeichnet das Icon in hoher Aufloesung und skaliert herunter."""
    s = size * SS
    img = Image.new("RGB", (s, s), GREEN_BOTTOM)
    draw = ImageDraw.Draw(img)

    # Vertikaler Farbverlauf (Tannengruen)
    for y in range(s):
        draw.line([(0, y), (s, y)], fill=lerp(GREEN_TOP, GREEN_BOTTOM, y / s))

    # Dokument-Geometrie (relativ zur Groesse)
    page_w, page_h = int(s * 0.52), int(s * 0.66)
    x0 = (s - page_w) // 2
    y0 = (s - page_h) // 2
    x1, y1 = x0 + page_w, y0 + page_h
    radius = int(s * 0.035)
    fold = int(page_w * 0.28)  # Eselsohr-Groesse

    # Weicher Schlagschatten hinter dem Papier
    shadow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    offset = int(s * 0.012)
    sd.rounded_rectangle(
        [x0 + offset, y0 + offset * 2, x1 + offset, y1 + offset * 2],
        radius=radius, fill=(0, 0, 0, 90),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(s * 0.02))
    img.paste(shadow, (0, 0), shadow)
    draw = ImageDraw.Draw(img)

    # Papier-Seite
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=PAPER)

    # Eselsohr oben rechts: Ecke abschraegen + Faltdreieck
    draw.polygon([(x1 - fold, y0), (x1, y0), (x1, y0 + fold)], fill=GREEN_BOTTOM)
    # Verlauf oben angleichen (Ecke soll wie Hintergrund wirken)
    for i in range(fold):
        t = i / max(fold - 1, 1)
        draw.line(
            [(x1 - fold + i, y0), (x1, y0 + fold - i)],
            fill=lerp(GREEN_TOP, GREEN_BOTTOM, (y0 + i) / s),
            width=2,
        )
    draw.polygon([(x1 - fold, y0), (x1 - fold, y0 + fold), (x1, y0 + fold)], fill=FOLD)
    draw.line([(x1 - fold, y0), (x1 - fold, y0 + fold), (x1, y0 + fold)],
              fill=(190, 183, 163), width=max(2, s // 256))

    # Textzeilen auf dem Papier
    line_h = max(4, int(s * 0.022))
    line_gap = int(s * 0.045)
    left = x0 + int(page_w * 0.16)
    right = x1 - int(page_w * 0.16)
    top = y0 + int(page_h * 0.38)
    widths = [1.0, 1.0, 0.62]
    for i, w in enumerate(widths):
        ly = top + i * (line_h + line_gap)
        lx1 = left + int((right - left) * w)
        draw.rounded_rectangle([left, ly, lx1, ly + line_h],
                               radius=line_h // 2, fill=INK_GREEN)

    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    targets = {
        "icon-512.png": 512,    # PWA-Manifest (Android/Chrome)
        "icon-192.png": 192,    # PWA-Manifest
        "apple-touch-icon.png": 180,  # iOS Home-Bildschirm
        "favicon-32.png": 32,   # Browser-Tab (Fallback)
    }
    for filename, size in targets.items():
        icon = draw_icon(size)
        path = STATIC_DIR / filename
        icon.save(path, "PNG")
        print(f"Erstellt: {path} ({size}x{size})")


if __name__ == "__main__":
    main()
