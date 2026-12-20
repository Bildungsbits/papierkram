"""Lokale Volltextsuche ueber alle Dokumente.

Durchsucht Dateinamen und Dokumenttexte (Textschicht bzw. OCR bei
Scans). Läuft vollstaendig lokal – es werden keine Suchanfragen oder
Dokumentinhalte an externe Dienste gesendet.
"""

from __future__ import annotations

from pathlib import Path

from . import ai, config, storage

SNIPPET_RADIUS = 80


def _make_snippet(text: str, query: str) -> str:
    """Liefert einen Textausschnitt um den ersten Treffer."""
    lowered = text.lower()
    index = lowered.find(query.lower())
    if index < 0:
        return ""
    start = max(0, index - SNIPPET_RADIUS)
    end = min(len(text), index + len(query) + SNIPPET_RADIUS)
    snippet = " ".join(text[start:end].split())
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(text) else ""
    return f"{prefix}{snippet}{suffix}"


def search_documents(query: str) -> list[dict]:
    """Durchsucht alle Dokumente nach dem Suchbegriff."""
    query = query.strip()
    if not query:
        return []
    results: list[dict] = []
    for document in storage.list_documents():
        path = config.STORAGE_ROOT / document.id
        if not path.is_file():
            continue
        text = ai.extract_text(path)
        haystack = f"{document.filename}\n{text}"
        if query.lower() not in haystack.lower():
            continue
        entry = document.__dict__.copy()
        entry["snippet"] = _make_snippet(text, query)
        entry["match_in_filename"] = query.lower() in document.filename.lower()
        results.append(entry)
    return results
