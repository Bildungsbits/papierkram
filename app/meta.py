"""Metadaten pro Dokument: Notizen und Faelligkeitsdaten.

Gespeichert in EINER versteckten JSON-Datei im Speicherroot
(.papierkram-meta.json). Vorteile:
- synchronisiert ueber iCloud mit (steht im gleichen Ordner),
- erscheint nicht in der Dokumentenliste (die nur PDFs in den
  Kategorieordnern zeigt) und ist im Finder durch den Punkt unsichtbar,
- Schluessel ist die Dokument-ID (relativer Pfad) – beim Verschieben
  und Umbenennen wird der Schluessel mitmigriert (siehe main.py),
  damit Notizen und Fristen am Dokument haften bleiben.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from . import config

META_FILENAME = ".papierkram-meta.json"


def _meta_path() -> Path:
    # Bewusst zur Laufzeit aufloesen (config.STORAGE_ROOT), damit
    # Tests den Speicherroot austauschen koennen.
    return config.STORAGE_ROOT / META_FILENAME


def load_meta() -> dict:
    path = _meta_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_meta(meta: dict) -> None:
    path = _meta_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)  # atomar: keine halb geschriebenen Dateien


def set_entry(doc_id: str, note: str, due: str) -> None:
    """Setzt Notiz und/oder Faelligkeitsdatum; leeres loescht den Eintrag."""
    meta = load_meta()
    note = (note or "").strip()
    due = (due or "").strip()
    if not note and not due:
        meta.pop(doc_id, None)
    else:
        meta[doc_id] = {"note": note, "due": due}
    save_meta(meta)


def migrate_key(old_id: str, new_id: str) -> None:
    """Zieht Notiz/Faelligkeit beim Verschieben oder Umbenennen mit um."""
    if old_id == new_id:
        return
    meta = load_meta()
    if old_id in meta:
        meta[new_id] = meta.pop(old_id)
        save_meta(meta)


def version_stamp() -> str:
    """Aenderungsmarke der Metadaten (fuer die Ordnerueberwachung)."""
    path = _meta_path()
    try:
        return str(path.stat().st_mtime_ns)
    except OSError:
        return "0"
