"""OCR ueber das macOS-eigene Vision-Framework (Apple on-device OCR).

- Läuft vollstaendig lokal auf dem Mac – keine Cloud, keine externe Dienste.
- Benoetigt pyobjc-framework-Quartz und pyobjc-framework-Vision
  (projektlokale venv, keine System-Pakete).
- Ergebnisse werden in einem lokalen Cache (.cache/ocr/) zwischengespeichert,
  damit wiederholte Zugriffe (Suche, KI-Vorschlag) schnell bleiben.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from .config import CACHE_DIR, OCR_MAX_PAGES, OCR_SCALE
from .render import open_pdf, render_page_cgimage


def _cache_path(pdf_path: Path) -> Path:
    stat = pdf_path.stat()
    key = hashlib.sha256(
        f"{pdf_path}|{stat.st_mtime_ns}|{stat.st_size}".encode("utf-8")
    ).hexdigest()[:16]
    return CACHE_DIR / "ocr" / f"{key}.txt"


def extract_text_with_ocr(pdf_path: Path, max_pages: int = OCR_MAX_PAGES) -> str:
    """Erkennt Text in einem Scan-PDF (mit lokalem Cache)."""
    try:
        cache = _cache_path(pdf_path)
    except OSError:
        return ""
    if cache.is_file():
        try:
            return cache.read_text(encoding="utf-8")
        except OSError:
            pass

    text = _run_vision_ocr(pdf_path, max_pages)

    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(text, encoding="utf-8")
    except OSError:
        pass
    return text


def _ocr_cgimage(cgimage) -> str:
    import Quartz
    import Vision

    ciimage = Quartz.CIImage.imageWithCGImage_(cgimage)
    handler = Vision.VNImageRequestHandler.alloc().initWithCIImage_options_(ciimage, None)
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    request.setRecognitionLanguages_(["de-DE", "en-US"])
    ok, error = handler.performRequests_error_([request], None)
    if not ok:
        return ""
    lines = []
    for observation in request.results():
        candidates = observation.topCandidates_(1)
        if candidates:
            lines.append(candidates[0].string())
    return "\n".join(lines)


def _run_vision_ocr(pdf_path: Path, max_pages: int) -> str:
    """Fuehrt die OCR aus. Liefert '' bei Problemen (nie eine Exception nach aussen)."""
    try:
        pdf = open_pdf(pdf_path)
        if pdf is None:
            return ""
        page_count = pdf.pageCount()
        parts = []
        for index in range(min(page_count, max_pages)):
            cgimage = render_page_cgimage(pdf, index, OCR_SCALE)
            if cgimage is None:
                continue
            parts.append(_ocr_cgimage(cgimage))
        return "\n".join(part for part in parts if part).strip()
    except Exception:
        return ""
