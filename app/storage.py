"""Dateizugriff und sicheres Verschieben fuer papierkram.

Sicherheitsregeln dieses Moduls:
- Es werden ausschliesslich PDF-Dateien innerhalb der bekannten
  Kategorieordner unter dem Speicherroot behandelt.
- Pfadangaben von aussen werden streng validiert (kein "..", keine
  absoluten Pfade, nur bekannte Ordner).
- Beim Verschieben wird eine vorhandene Zieldatei NIEMALS ueberschrieben.
- Es wird nichts geloescht.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .config import (
    CATEGORY_BY_KEY,
    FOLDER_BY_KEY,
    KEY_BY_FOLDER,
    STORAGE_ROOT,
)


class StorageError(Exception):
    """Fachlicher Fehler, der dem Benutzer verstaendlich angezeigt wird."""


class NotFoundError(StorageError):
    pass


class ConflictError(StorageError):
    pass


class ValidationError(StorageError):
    pass


@dataclass
class Document:
    """Ein PDF-Dokument mit seiner aktuellen Kategorie."""

    id: str            # stabile ID = relativer Pfad ab Speicherroot
    filename: str
    category_key: str
    category_label: str
    modified_at: str   # ISO-8601
    size_bytes: int


def _category_dir(category_key: str) -> Path:
    if category_key not in FOLDER_BY_KEY:
        raise ValidationError(f"Unbekannte Kategorie: {category_key}")
    return STORAGE_ROOT / FOLDER_BY_KEY[category_key]


def _resolve_document(doc_id: str) -> tuple[Path, str]:
    """Validiert eine Dokument-ID und liefert (Pfad, Kategorie-Schluessel).

    Die ID ist der relative Pfad ab Speicherroot, z. B. "Inbox/rechnung_1.pdf".
    """
    if not doc_id or "\x00" in doc_id:
        raise ValidationError("Ungueltige Dokument-ID.")
    relative = Path(doc_id)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValidationError("Ungueltiger Dateipfad.")
    if len(relative.parts) != 2:
        raise ValidationError("Ungueltiger Dateipfad.")
    folder, filename = relative.parts
    if folder not in KEY_BY_FOLDER:
        raise ValidationError("Unbekannter Ordner.")
    if not filename.lower().endswith(".pdf"):
        raise ValidationError("Nur PDF-Dateien sind erlaubt.")
    path = STORAGE_ROOT / folder / filename
    # Schutz gegen Symlink-Ausbrueche aus dem Speicherroot heraus.
    resolved = path.resolve()
    if STORAGE_ROOT.resolve() not in resolved.parents:
        raise ValidationError("Ungueltiger Dateipfad.")
    return path, KEY_BY_FOLDER[folder]


def list_documents() -> list[Document]:
    """Listet alle PDFs in allen Kategorieordnern (inkl. Posteingang)."""
    documents: list[Document] = []
    if not STORAGE_ROOT.exists():
        return documents
    for folder, category_key in KEY_BY_FOLDER.items():
        folder_path = STORAGE_ROOT / folder
        if not folder_path.is_dir():
            continue
        for path in sorted(folder_path.iterdir()):
            if not path.is_file() or path.suffix.lower() != ".pdf":
                continue
            stat = path.stat()
            category = CATEGORY_BY_KEY[category_key]
            documents.append(
                Document(
                    id=f"{folder}/{path.name}",
                    filename=path.name,
                    category_key=category_key,
                    category_label=category["label"],
                    modified_at=datetime.fromtimestamp(
                        stat.st_mtime, tz=timezone.utc
                    ).isoformat(),
                    size_bytes=stat.st_size,
                )
            )
    # Neueste zuerst
    documents.sort(key=lambda d: d.modified_at, reverse=True)
    return documents


def get_document(doc_id: str) -> tuple[Document, Path]:
    """Liefert Metadaten und Pfad eines einzelnen Dokuments."""
    path, category_key = _resolve_document(doc_id)
    if not path.is_file():
        raise NotFoundError(f"Datei nicht gefunden: {path.name}")
    stat = path.stat()
    category = CATEGORY_BY_KEY[category_key]
    document = Document(
        id=doc_id,
        filename=path.name,
        category_key=category_key,
        category_label=category["label"],
        modified_at=datetime.fromtimestamp(
            stat.st_mtime, tz=timezone.utc
        ).isoformat(),
        size_bytes=stat.st_size,
    )
    return document, path


def move_document(doc_id: str, target_category_key: str, keyword: str = "") -> Document:
    """Verschiebt ein Dokument in eine andere Kategorie.

    Mit Schlagwort wird die Datei nach dem Muster JJJJ_MM_TT_schlagwort.pdf
    umbenannt (Datum = Aenderungsdatum der Quelldatei). Kollisionen werden
    mit _2, _3 ... aufgeloest. Ohne Schlagwort behaelt die Datei ihren
    Namen; existierende Zieldateien werden dann NICHT ueberschrieben
    (ConflictError). Es wird niemals etwas ueberschrieben oder geloescht.
    """
    if target_category_key not in FOLDER_BY_KEY:
        raise ValidationError(f"Unbekannte Ziel-Kategorie: {target_category_key}")

    source_path, source_category_key = _resolve_document(doc_id)
    if not source_path.is_file():
        raise NotFoundError(f"Datei nicht gefunden: {source_path.name}")

    if source_category_key == target_category_key:
        raise ValidationError("Die Datei liegt bereits in dieser Kategorie.")

    target_dir = _category_dir(target_category_key)
    target_dir.mkdir(parents=True, exist_ok=True)

    clean_keyword = sanitize_keyword(keyword) if keyword else ""
    if clean_keyword and config.RENAME_ON_MOVE:
        date_prefix = datetime.fromtimestamp(source_path.stat().st_mtime).strftime("%Y_%m_%d")
        base = f"{date_prefix}_{clean_keyword}"
        target_path = _numbered_target(target_dir, base, source_path.suffix.lower())
    else:
        target_path = target_dir / source_path.name
        if target_path.exists():
            raise ConflictError(
                f"Im Zielordner existiert bereits eine Datei mit dem Namen "
                f"„{source_path.name}“. Es wurde nichts verschoben oder "
                f"überschrieben. Bitte vergib ein Schlagwort oder benenne "
                f"die Datei um und versuche es erneut."
            )

    # Erst prüfen, dann verschieben: kein Überschreiben, kein Löschen.
    shutil.move(str(source_path), str(target_path))

    document, _ = get_document(f"{FOLDER_BY_KEY[target_category_key]}/{target_path.name}")
    return document


def sanitize_keyword(keyword: str) -> str:
    """Bereinigt ein Schlagwort fuer die Verwendung im Dateinamen.

    Kleinschreibung, Umlaute aufgeloest (ae/oe/ue/ss), alle anderen
    Sonderzeichen werden zu Unterstrichen, max. 40 Zeichen.
    """
    cleaned = keyword.strip().lower()
    for original, replacement in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        cleaned = cleaned.replace(original, replacement)
    cleaned = re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_")
    cleaned = re.sub(r"_+", "_", cleaned)
    return cleaned[:40].strip("_")


def _numbered_target(directory: Path, base: str, suffix: str) -> Path:
    """Findet einen freien Zieldateinamen mit automatischer Nummerierung."""
    candidate = directory / f"{base}{suffix}"
    counter = 2
    while candidate.exists():
        candidate = directory / f"{base}_{counter}{suffix}"
        counter += 1
    return candidate


# Muster fuer das Datumspräfix im Dateinamen: JJJJ_MM_TT_...
DATE_PREFIX_PATTERN = re.compile(r"^(\d{4}_\d{2}_\d{2})_")


def rename_document(doc_id: str, keyword: str) -> Document:
    """Benennt ein Dokument im gleichen Ordner nach JJJJ_MM_TT_schlagwort.pdf um.

    - Ein vorhandenes Datumspräfix bleibt erhalten, sonst wird das
      Änderungsdatum der Datei verwendet.
    - Kollisionen werden mit _2, _3 ... aufgelöst; die Datei selbst
      zählt nicht als Kollision. Es wird niemals überschrieben.
    """
    path, _ = _resolve_document(doc_id)
    if not path.is_file():
        raise NotFoundError(f"Datei nicht gefunden: {path.name}")

    clean = sanitize_keyword(keyword)
    if not clean:
        raise ValidationError("Bitte ein gültiges Schlagwort eingeben (Buchstaben/Ziffern).")

    match = DATE_PREFIX_PATTERN.match(path.name)
    if match:
        prefix = match.group(1)
    else:
        prefix = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y_%m_%d")

    base = f"{prefix}_{clean}"
    suffix = path.suffix.lower()

    candidate = path.parent / f"{base}{suffix}"
    counter = 2
    while candidate.exists() and candidate != path:
        candidate = path.parent / f"{base}_{counter}{suffix}"
        counter += 1

    if candidate == path:
        # Name bleibt gleich – nichts zu tun
        document, _ = get_document(doc_id)
        return document

    path.rename(candidate)
    new_id = f"{path.parent.name}/{candidate.name}"
    document, _ = get_document(new_id)
    return document


def state_version() -> str:
    """Fingerabdruck aller Dokumente + Metadaten fuer die Ordnerueberwachung.

    Aendert sich, sobald eine Datei hinzukommt, verschwindet, umbenannt
    oder veraendert wird oder sich Notizen/Fristen aendern.
    """
    import hashlib

    from . import meta

    digest = hashlib.sha256()
    if STORAGE_ROOT.exists():
        for folder in sorted(KEY_BY_FOLDER):
            folder_path = STORAGE_ROOT / folder
            if not folder_path.is_dir():
                continue
            for path in sorted(folder_path.iterdir()):
                if path.is_file() and path.suffix.lower() == ".pdf":
                    stat = path.stat()
                    digest.update(
                        f"{folder}/{path.name}|{stat.st_mtime_ns}|{stat.st_size}".encode("utf-8")
                    )
    digest.update(meta.version_stamp().encode("utf-8"))
    return digest.hexdigest()[:16]


def find_duplicates() -> list[list[str]]:
    """Gruppiert Dokumente mit identischem Inhalt (SHA-256, mit Cache)."""
    import hashlib
    import json

    from .config import CACHE_DIR

    cache_file = CACHE_DIR / "hashes.json"
    try:
        cache = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.is_file() else {}
    except (OSError, json.JSONDecodeError):
        cache = {}

    groups: dict[str, list[str]] = {}
    new_cache: dict[str, str] = {}
    for doc in list_documents():
        path = STORAGE_ROOT / doc.id
        try:
            stat = path.stat()
        except OSError:
            continue
        key = f"{doc.id}|{stat.st_mtime_ns}|{stat.st_size}"
        if key in cache:
            digest = cache[key]
        else:
            hasher = hashlib.sha256()
            try:
                with open(path, "rb") as handle:
                    for chunk in iter(lambda: handle.read(65536), b""):
                        hasher.update(chunk)
            except OSError:
                continue
            digest = hasher.hexdigest()
        new_cache[key] = digest
        groups.setdefault(digest, []).append(doc.id)

    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(new_cache), encoding="utf-8")
    except OSError:
        pass

    return [ids for ids in groups.values() if len(ids) > 1]
