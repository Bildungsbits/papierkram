"""PDF-Seiten als Bilder rendern (macOS Quartz/PDFKit, vollstaendig lokal).

Wird fuer die Browser-Vorschau verwendet: Statt eines iframes (das auf
iOS schlecht funktioniert) liefert die App jede Seite als PNG-Bild aus.
Die Bilder werden lokal in .cache/pages/ zwischengespeichert.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from .config import CACHE_DIR

PREVIEW_SCALE = 2.0  # Standard-Skalierung (ca. 144 dpi)
PREVIEW_MAX_WIDTH = 1600  # maximale Bildbreite in Pixeln (Handy-freundlich)
PREVIEW_JPEG_QUALITY = 0.85


def page_count(pdf_path: Path) -> int:
    """Anzahl der Seiten eines PDFs (schnell ueber pypdf)."""
    try:
        from pypdf import PdfReader

        return len(PdfReader(str(pdf_path)).pages)
    except Exception:
        return 0


def open_pdf(pdf_path: Path):
    """Oeffnet ein PDF ueber PDFKit. Liefert None bei Problemen."""
    try:
        import Quartz
        from Foundation import NSURL

        url = NSURL.fileURLWithPath_(str(pdf_path))
        return Quartz.PDFDocument.alloc().initWithURL_(url)
    except Exception:
        return None


def render_page_cgimage(pdf, index: int, scale: float = PREVIEW_SCALE):
    """Rendert eine Seite (0-basiert) als CGImage."""
    import Quartz

    page = pdf.pageAtIndex_(index)
    box = page.boundsForBox_(Quartz.kPDFDisplayBoxMediaBox)
    width = int(box.size.width * scale)
    height = int(box.size.height * scale)
    color_space = Quartz.CGColorSpaceCreateDeviceRGB()
    ctx = Quartz.CGBitmapContextCreate(
        None, width, height, 8, 0, color_space, Quartz.kCGImageAlphaPremultipliedLast
    )
    if ctx is None:
        return None
    Quartz.CGContextSetRGBFillColor(ctx, 1.0, 1.0, 1.0, 1.0)
    Quartz.CGContextFillRect(ctx, Quartz.CGRectMake(0, 0, width, height))
    Quartz.CGContextScaleCTM(ctx, scale, scale)
    page.drawWithBox_toContext_(Quartz.kPDFDisplayBoxMediaBox, ctx)
    return Quartz.CGBitmapContextCreateImage(ctx)


def _cache_key(pdf_path: Path) -> str:
    stat = pdf_path.stat()
    return hashlib.sha256(
        f"{pdf_path}|{stat.st_mtime_ns}|{stat.st_size}".encode("utf-8")
    ).hexdigest()[:16]


def _cgimage_to_jpeg(cgimage, quality: float = PREVIEW_JPEG_QUALITY) -> bytes:
    """Wandelt ein CGImage in JPEG-Bytes um (deutlich kleiner als PNG
    bei Scans/Fotos, fuer die Vorschau voellig ausreichend)."""
    from AppKit import NSBitmapImageFileTypeJPEG, NSBitmapImageRep, NSImageCompressionFactor

    rep = NSBitmapImageRep.alloc().initWithCGImage_(cgimage)
    if rep is None:
        return b""
    data = rep.representationUsingType_properties_(
        NSBitmapImageFileTypeJPEG, {NSImageCompressionFactor: quality}
    )
    return bytes(data) if data else b""


def render_page_jpeg(pdf_path: Path, index: int) -> bytes:
    """Rendert eine Seite (0-basiert) als JPEG-Bytes – mit lokalem Cache.

    Die Skalierung wird an die Seitenbreite angepasst: hochaufloesende
    Scans werden auf max. PREVIEW_MAX_WIDTH Pixel heruntergerechnet,
    damit die Vorschau auch auf dem Handy schnell laedt.
    """
    try:
        cache = CACHE_DIR / "pages" / f"{_cache_key(pdf_path)}_p{index}.jpg"
    except OSError:
        cache = None
    if cache is not None and cache.is_file():
        return cache.read_bytes()

    pdf = open_pdf(pdf_path)
    if pdf is None:
        return b""
    try:
        import Quartz

        page = pdf.pageAtIndex_(index)
        box = page.boundsForBox_(Quartz.kPDFDisplayBoxMediaBox)
        scale = min(PREVIEW_SCALE, PREVIEW_MAX_WIDTH / box.size.width)
    except Exception:
        return b""

    cgimage = render_page_cgimage(pdf, index, scale)
    if cgimage is None:
        return b""
    jpeg = _cgimage_to_jpeg(cgimage)

    if cache is not None and jpeg:
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_bytes(jpeg)
        except OSError:
            pass
    return jpeg
