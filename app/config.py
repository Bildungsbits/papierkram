"""Zentrale Konfiguration der papierkram-App.

Alle Speicherorte und Kategorien sind hier an EINER Stelle definiert.
So lassen sich spaetere Erweiterungen (z. B. iCloud-Ordner, Ordner-
ueberwachung, OCR, lokale KI via Ollama) anschliessen, ohne die uebrige
Anwendung umbauen zu muessen.

Wichtig: Es werden ausschliesslich lokale Pfade verwendet. Es findet
keine Übertragung von Dokumentinhalten an externe Dienste statt.
"""

from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Speicherort
# ---------------------------------------------------------------------------
# Standard: projektlokaler Ordner "data/".
# Fuer eine spaetere iCloud-Anbindung kann der Speicherroot per
# Umgebungsvariable PAPERKRAM_STORAGE_ROOT auf einen anderen lokalen
# Ordner (z. B. einen iCloud-Drive-Pfad) zeigen. Diese Funktion ist
# vorbereitet, aber im Prototyp nicht aktiviert.
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def get_storage_root() -> Path:
    """Liefert den Wurzelordner fuer alle Dokumente."""
    env_root = os.environ.get("PAPERKRAM_STORAGE_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    return PROJECT_ROOT / "data"


STORAGE_ROOT = get_storage_root()

# ---------------------------------------------------------------------------
# Kategorien
# ---------------------------------------------------------------------------
# "key"     = technischer Schluessel (auch Ordnername)
# "label"   = Anzeigename in der Oberfläche
# "icon"    = Schluessel fuer das SVG-Symbol im Frontend
# "folder"  = Ordnername unter dem Speicherroot
CATEGORIES = [
    {"key": "inbox",          "label": "Posteingang",    "icon": "inbox",    "folder": "Inbox"},
    {"key": "rechnungen",     "label": "Rechnungen",     "icon": "invoice",  "folder": "Rechnungen"},
    {"key": "briefe",         "label": "Briefe",         "icon": "letter",   "folder": "Briefe"},
    {"key": "arztbriefe",     "label": "Arztbriefe",     "icon": "medical",  "folder": "Arztbriefe"},
    {"key": "behoerdenbriefe", "label": "Behördenbriefe", "icon": "authority", "folder": "Behoerdenbriefe"},
    {"key": "zu_pruefen",     "label": "Zu prüfen",      "icon": "review",   "folder": "Zu_pruefen"},
]

# Kategorien, in die manuell einsortiert werden darf (Posteingang ist
# ebenfalls ein gueltiges Ziel, um Dokumente zurueckzulegen).
MOVABLE_CATEGORIES = [c["key"] for c in CATEGORIES]

CATEGORY_BY_KEY = {c["key"]: c for c in CATEGORIES}
FOLDER_BY_KEY = {c["key"]: c["folder"] for c in CATEGORIES}
KEY_BY_FOLDER = {c["folder"]: c["key"] for c in CATEGORIES}


def ensure_storage_dirs() -> None:
    """Legt alle benoetigten Ordner an (falls noch nicht vorhanden)."""
    for category in CATEGORIES:
        (STORAGE_ROOT / category["folder"]).mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Optionale KI-Kategorisierung (Mistral-API, Cloud)
# ---------------------------------------------------------------------------
# Der API-Key wird NICHT hier konfiguriert, sondern ausschliesslich ueber
# die Umgebungsvariable MISTRAL_API_KEY gelesen (siehe app/ai.py).
AI_MODEL = os.environ.get("PAPERKRAM_AI_MODEL", "mistral-small-latest")

# Kategorien, die die KI niemals vorschlagen darf. Der Benutzer
# sortiert diese selbst (z. B. Arztbriefe und andere sensible Dokumente).
AI_EXCLUDED_CATEGORIES = ["arztbriefe"]

# Lokaler Schluesselwort-Filter: Dokumente mit diesen Begriffen im
# Dateinamen oder Text werden NICHT an die Cloud-KI gesendet.
# Bewusst grosszuegig: Lieber ein harmloses Dokument zu viel zurueckhalten
# (manuelle Sortierung) als sensible Daten ungewollt senden.
# Erfasst Gesundheitsdaten, Versicherungen, Finanzen und Aehnliches.
# Die Liste kann in dieser Datei angepasst werden.
AI_SENSITIVE_DATA_KEYWORDS = [
    "arzt", "ärzt", "befund", "praxis", "klinik", "krankenhaus",
    "krankenkasse", "krankenversicherung", "rezept", "diagnose",
    "therapie", "patient", "medizin", "heilmittel", "überweisung",
    "gesundheit", "versicherung", "rente", "pflege",
]

# ---------------------------------------------------------------------------
# Umbenennung beim Einsortieren
# ---------------------------------------------------------------------------
# Beim Verschieben in eine Kategorie wird die Datei – wenn ein Schlagwort
# vergeben wird – nach dem Muster JJJJ_MM_TT_schlagwort.pdf umbenannt
# (Datum = Aenderungsdatum der Datei, also typischerweise das Scan-Datum).
# Ohne Schlagwort behalten Dateien ihren bisherigen Namen.
# Kollisionen (gleiches Datum + Schlagwort) werden mit _2, _3 ... aufgeloest,
# es wird niemals ueberschrieben. Abschaltbar mit PAPERKRAM_RENAME_ON_MOVE=0.
RENAME_ON_MOVE = os.environ.get("PAPERKRAM_RENAME_ON_MOVE", "1") != "0"

# ---------------------------------------------------------------------------
# OCR (macOS Vision, lokal) und Cache
# ---------------------------------------------------------------------------
# OCR ergaenzt die Textschicht-Erkennung fuer Scans ohne Textlayer.
# Aus mit PAPERKRAM_OCR=0. OCR laeuft vollstaendig lokal auf dem Mac.
OCR_ENABLED = os.environ.get("PAPERKRAM_OCR", "1") != "0"
OCR_MAX_PAGES = int(os.environ.get("PAPERKRAM_OCR_MAX_PAGES", "5"))
OCR_SCALE = 2.0  # Rendering-Aufloesung (2x = ca. 144 dpi)

# Lokaler Cache fuer OCR-Ergebnisse (projektlokale, kein Dokumenteninhalt
# in iCloud; in .gitignore eingetragen).
CACHE_DIR = PROJECT_ROOT / ".cache"
