"""Optionale KI-Kategorisierung ueber die Mistral-API (Cloud-Dienst).

Datenschutz-Regeln dieses Moduls (bewusst streng):
- Der API-Key kommt ausschliesslich aus der Umgebungsvariable
  MISTRAL_API_KEY und wird niemals protokolliert oder mitgesendet
  ausser an die Mistral-API selbst.
- Dokumente mit moeglichem Bezug zu sensiblen Daten (Gesundheit,
  Versicherungen, Finanzen …) werden durch einen LOKALEN
  Schluesselwort-Filter vorab erkannt und NICHT an die API gesendet.
- Die Kategorie "Arztbriefe" schlaegt die KI generell nicht vor;
  diese Dokumente sortiert der Benutzer selbst.
- Es wird nur ein Textauszug (max. 2000 Zeichen) uebertragen, keine
  Datei als Ganzes.
- Ohne API-Key ist die Funktion deaktiviert; die App funktioniert
  ohne Einschraenkung weiter.
- Die KI schlaegt nur vor – verschoben wird ausschliesslich durch
  einen bewussten Klick des Benutzers.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from .config import (
    AI_EXCLUDED_CATEGORIES,
    AI_SENSITIVE_DATA_KEYWORDS,
    AI_MODEL,
    CATEGORY_BY_KEY,
)

API_URL = "https://api.mistral.ai/v1/chat/completions"
MAX_EXCERPT_CHARS = 2000
MAX_PAGES = 5
TIMEOUT_SECONDS = 30

# Ziel-Kategorien, die die KI vorschlagen darf (Posteingang und
# ausgeschlossene Kategorien wie Arztbriefe sind nicht dabei).
AI_TARGET_CATEGORIES = [
    key
    for key in CATEGORY_BY_KEY
    if key not in ("inbox",) and key not in AI_EXCLUDED_CATEGORIES
]

SYSTEM_PROMPT = (
    "Du bist ein Assistent zur Dokumenten-Kategorisierung in einer privaten "
    "Dokumentenverwaltung. Ordne das Dokument genau einer dieser Kategorien zu: "
    + ", ".join(
        f"{CATEGORY_BY_KEY[k]['label']} ({k})" for k in AI_TARGET_CATEGORIES
    )
    + ". Antworte ausschliesslich mit einem JSON-Objekt der Form "
    '{"kategorie": "<schluessel>", "begruendung": "<kurze Begruendung auf Deutsch>"}. '
    "Wenn du unsicher bist, waehle zu_pruefen."
)


class AiError(Exception):
    """Verstaendlicher Fehler bei der KI-Anfrage."""


def is_configured() -> bool:
    """True, wenn ein API-Key gesetzt ist."""
    return bool(os.environ.get("MISTRAL_API_KEY", "").strip())


def extract_text(pdf_path: Path) -> str:
    """Extrahiert den Text eines PDFs.

    Zuerst wird die vorhandene Textschicht gelesen (pypdf). Enthält das
    PDF keinen Text (Scan), wird – wenn aktiviert – die lokale OCR
    (macOS Vision, on-device) verwendet. Liefert einen leeren String,
    wenn kein Text gewonnen werden kann.
    """
    text = _extract_text_layer(pdf_path)
    if text.strip():
        return text
    from .config import OCR_ENABLED

    if OCR_ENABLED:
        from . import ocr

        return ocr.extract_text_with_ocr(pdf_path)
    return ""


def _extract_text_layer(pdf_path: Path) -> str:
    """Liest die vorhandene Textschicht eines PDFs (ohne OCR)."""
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_path))
        parts = []
        for page in reader.pages[:MAX_PAGES]:
            parts.append(page.extract_text() or "")
        return "\n".join(parts).strip()
    except Exception:
        return ""


def contains_sensitive_data_reference(filename: str, text: str) -> bool:
    """Lokaler Filter: Erkennt moeglichen Bezug zu sensiblen Daten
    (Gesundheit, Versicherungen, Finanzen …).

    Solche Dokumente werden nicht an die Cloud-KI gesendet.
    """
    haystack = (filename + "\n" + text).lower()
    return any(keyword in haystack for keyword in AI_SENSITIVE_DATA_KEYWORDS)


def _request_mistral(payload: dict, api_key: str) -> dict:
    """Sendet eine Anfrage an die Mistral-API (separat testbar)."""
    request = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise AiError(f"KI-Anfrage abgelehnt (HTTP {exc.code}). Bitte API-Key und Kontingent pruefen.") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise AiError("KI-Anfrage fehlgeschlagen: keine Verbindung zum Anbieter.") from exc


def suggest_category(filename: str, text: str) -> dict:
    """Liefert einen Kategorie-Vorschlag oder einen verstaendlichen Grund,
    warum keiner moeglich ist. Wirft AiError bei Verbindungsproblemen."""
    if not is_configured():
        return {
            "status": "unavailable",
            "message": "Die KI-Funktion ist nicht konfiguriert (Umgebungsvariable MISTRAL_API_KEY fehlt).",
        }

    if contains_sensitive_data_reference(filename, text):
        return {
            "status": "excluded",
            "message": "Möglicher Bezug zu sensiblen Daten erkannt – dieses Dokument wird nicht an die KI gesendet. Bitte selbst einsortieren.",
        }

    if not text.strip():
        return {
            "status": "no_text",
            "message": "Kein Text im PDF gefunden (vermutlich ein Scan ohne Texterkennung). Bitte manuell einsortieren – OCR ist als spaetere Erweiterung geplant.",
        }

    api_key = os.environ["MISTRAL_API_KEY"].strip()
    payload = {
        "model": AI_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Dateiname: {filename}\n\nDokumenttext:\n{text[:MAX_EXCERPT_CHARS]}",
            },
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }

    data = _request_mistral(payload, api_key)

    try:
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        category_key = parsed["kategorie"]
        reason = parsed.get("begruendung", "")
    except (KeyError, IndexError, json.JSONDecodeError, TypeError) as exc:
        raise AiError("Die KI-Antwort konnte nicht verstanden werden.") from exc

    if category_key not in AI_TARGET_CATEGORIES:
        return {
            "status": "uncertain",
            "message": "Die KI konnte keine eindeutige Kategorie bestimmen. Bitte selbst einsortieren.",
        }

    return {
        "status": "ok",
        "category_key": category_key,
        "category_label": CATEGORY_BY_KEY[category_key]["label"],
        "reason": reason,
    }
