"""Tests fuer die Kernfunktionen von papierkram.

Aufruf:
    .venv/bin/python -m pytest tests/ -v
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import STORAGE_ROOT, ensure_storage_dirs  # noqa: E402
from app.main import app  # noqa: E402
from scripts.make_test_pdfs import build_simple_pdf  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Test-Client mit isoliertem, temporärem Speicherroot."""
    test_root = tmp_path / "data"
    monkeypatch.setattr("app.config.STORAGE_ROOT", test_root)
    monkeypatch.setattr("app.storage.STORAGE_ROOT", test_root)
    monkeypatch.setattr("app.main.STORAGE_ROOT", test_root)
    monkeypatch.delenv("PAPERKRAM_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    ensure_storage_dirs()
    with TestClient(app) as test_client:
        test_client.test_root = test_root  # type: ignore[attr-defined]
        yield test_client


def _write_pdf(root: Path, folder: str, name: str) -> Path:
    path = root / folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(build_simple_pdf("Test", ["Synthetisches Testdokument."]))
    return path


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_frontend_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "papierkram" in response.text


def test_list_documents_empty(client):
    response = client.get("/api/documents")
    assert response.status_code == 200
    assert response.json() == []


def test_list_documents_shows_category_and_metadata(client):
    _write_pdf(client.test_root, "Inbox", "test_rechnung.pdf")
    response = client.get("/api/documents")
    assert response.status_code == 200
    docs = response.json()
    assert len(docs) == 1
    doc = docs[0]
    assert doc["filename"] == "test_rechnung.pdf"
    assert doc["category_key"] == "inbox"
    assert doc["category_label"] == "Posteingang"
    assert doc["id"] == "Inbox/test_rechnung.pdf"
    assert doc["size_bytes"] > 0
    assert "modified_at" in doc


def test_pdf_preview_is_served_inline(client):
    _write_pdf(client.test_root, "Inbox", "vorschau_test.pdf")
    response = client.get("/api/documents/Inbox/vorschau_test.pdf/file")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    assert "inline" in response.headers["content-disposition"]


def test_move_document_to_category(client):
    _write_pdf(client.test_root, "Inbox", "umzug_test.pdf")
    response = client.post(
        "/api/documents/Inbox/umzug_test.pdf/move",
        json={"category": "rechnungen"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["document"]["category_key"] == "rechnungen"
    assert (client.test_root / "Rechnungen" / "umzug_test.pdf").is_file()
    assert not (client.test_root / "Inbox" / "umzug_test.pdf").exists()


def test_move_does_not_overwrite_existing_target(client):
    """Zentrale Sicherheitsanforderung: keine Zieldatei ueberschreiben."""
    _write_pdf(client.test_root, "Inbox", "doppelt.pdf")
    _write_pdf(client.test_root, "Rechnungen", "doppelt.pdf")

    response = client.post(
        "/api/documents/Inbox/doppelt.pdf/move",
        json={"category": "rechnungen"},
    )
    assert response.status_code == 409
    assert "bereits eine Datei" in response.json()["detail"]

    # Beide Dateien muessen unveraendert vorhanden sein.
    assert (client.test_root / "Inbox" / "doppelt.pdf").is_file()
    assert (client.test_root / "Rechnungen" / "doppelt.pdf").is_file()


def test_move_to_same_category_is_rejected(client):
    _write_pdf(client.test_root, "Inbox", "bleibt.pdf")
    response = client.post(
        "/api/documents/Inbox/bleibt.pdf/move",
        json={"category": "inbox"},
    )
    assert response.status_code == 400
    assert (client.test_root / "Inbox" / "bleibt.pdf").is_file()


def test_move_unknown_category_is_rejected(client):
    _write_pdf(client.test_root, "Inbox", "x.pdf")
    response = client.post(
        "/api/documents/Inbox/x.pdf/move",
        json={"category": "gibts_nicht"},
    )
    assert response.status_code == 400


def test_move_missing_file_returns_404(client):
    response = client.post(
        "/api/documents/Inbox/gibt_es_nicht.pdf/move",
        json={"category": "briefe"},
    )
    assert response.status_code == 404


def test_path_traversal_is_blocked(client):
    _write_pdf(client.test_root, "Inbox", "sicher.pdf")
    response = client.post(
        "/api/documents/..%2F..%2Fgeheim.pdf/move",
        json={"category": "briefe"},
    )
    assert response.status_code in (400, 404)
    response = client.get("/api/documents/..%2F..%2Fgeheim.pdf/file")
    assert response.status_code in (400, 404)


def test_non_pdf_is_ignored_in_listing(client):
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    (client.test_root / "Inbox" / "notizen.txt").write_text("keine PDF")
    response = client.get("/api/documents")
    names = [d["filename"] for d in response.json()]
    assert names == ["dokument.pdf"]


# ---------------------------------------------------------------------------
# KI-Kategorisierung (Mistral) – Tests ohne echte API-Aufrufe
# ---------------------------------------------------------------------------

def test_health_reports_ai_configured_flag(client, monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    assert client.get("/api/health").json()["ai_configured"] is False
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    assert client.get("/api/health").json()["ai_configured"] is True


def test_suggest_without_api_key(client, monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    _write_pdf(client.test_root, "Inbox", "x.pdf")
    response = client.post("/api/documents/Inbox/x.pdf/suggest")
    assert response.status_code == 200
    assert response.json()["status"] == "unavailable"


def test_suggest_sensitive_filter_never_calls_api(client, monkeypatch):
    """Sensible Daten: Dokument darf nicht an die Cloud-KI gesendet werden."""
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")

    def fail_call(*args, **kwargs):
        raise AssertionError("API-Aufruf bei sensiblen Daten nicht erlaubt!")

    monkeypatch.setattr("app.ai._request_mistral", fail_call)
    _write_pdf(client.test_root, "Inbox", "arztbrief_befund.pdf")
    response = client.post("/api/documents/Inbox/arztbrief_befund.pdf/suggest")
    assert response.status_code == 200
    assert response.json()["status"] == "excluded"


def test_suggest_sensitive_filter_matches_text_not_only_filename(client, monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")

    def fail_call(*args, **kwargs):
        raise AssertionError("API-Aufruf bei sensiblen Daten nicht erlaubt!")

    monkeypatch.setattr("app.ai._request_mistral", fail_call)
    monkeypatch.setattr("app.ai.extract_text", lambda path: "Sehr geehrte Patientin, anbei der Befund aus unserer Praxis.")
    _write_pdf(client.test_root, "Inbox", "schreiben_2025.pdf")
    response = client.post("/api/documents/Inbox/schreiben_2025.pdf/suggest")
    assert response.json()["status"] == "excluded"


def test_suggest_sensitive_filter_catches_insurance_compounds(client, monkeypatch):
    """Versicherungs-Schreiben (z. B. Renten-/Zusatzversicherung) werden
    ebenfalls zurueckgehalten – wie bei echten Dokumenten beobachtet."""
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")

    def fail_call(*args, **kwargs):
        raise AssertionError("API-Aufruf bei Versicherungsbezug nicht erlaubt!")

    monkeypatch.setattr("app.ai._request_mistral", fail_call)
    monkeypatch.setattr(
        "app.ai.extract_text",
        lambda path: "Änderung Ihrer Beitragsversicherung. Versicherungsbeginn 01.02.2025.",
    )
    _write_pdf(client.test_root, "Inbox", "schreiben_versicherung.pdf")
    response = client.post("/api/documents/Inbox/schreiben_versicherung.pdf/suggest")
    assert response.json()["status"] == "excluded"


def test_suggest_no_text_layer(client, monkeypatch):
    """Scans ohne Textschicht werden nicht an die KI gesendet."""
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr("app.ai.extract_text", lambda path: "")

    def fail_call(*args, **kwargs):
        raise AssertionError("API-Aufruf ohne Text nicht erlaubt!")

    monkeypatch.setattr("app.ai._request_mistral", fail_call)
    _write_pdf(client.test_root, "Inbox", "scan.pdf")
    response = client.post("/api/documents/Inbox/scan.pdf/suggest")
    assert response.json()["status"] == "no_text"


def _fake_mistral_response(category: str):
    return {
        "choices": [
            {"message": {"content": json.dumps({"kategorie": category, "begruendung": "Testbegründung"})}}
        ]
    }


def test_suggest_ok_preselects_category(client, monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr("app.ai.extract_text", lambda path: "Rechnungsnummer RE-2025-1, Betrag 49,90 EUR")
    monkeypatch.setattr("app.ai._request_mistral", lambda payload, key: _fake_mistral_response("rechnungen"))
    _write_pdf(client.test_root, "Inbox", "rechnung_x.pdf")
    response = client.post("/api/documents/Inbox/rechnung_x.pdf/suggest")
    body = response.json()
    assert body["status"] == "ok"
    assert body["category_key"] == "rechnungen"
    assert body["category_label"] == "Rechnungen"
    # Verschoben wurde nichts – das macht nur der Move-Endpunkt per Klick.
    assert (client.test_root / "Inbox" / "rechnung_x.pdf").is_file()


def test_suggest_ai_cannot_suggest_excluded_category(client, monkeypatch):
    """Die KI darf niemals 'arztbriefe' vorschlagen."""
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr("app.ai.extract_text", lambda path: "Allgemeines Schreiben ohne besonderen Inhalt.")
    monkeypatch.setattr("app.ai._request_mistral", lambda payload, key: _fake_mistral_response("arztbriefe"))
    _write_pdf(client.test_root, "Inbox", "schreiben_y.pdf")
    response = client.post("/api/documents/Inbox/schreiben_y.pdf/suggest")
    assert response.json()["status"] == "uncertain"


def test_suggest_unknown_category_from_ai(client, monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr("app.ai.extract_text", lambda path: "Irgendein Text.")
    monkeypatch.setattr("app.ai._request_mistral", lambda payload, key: _fake_mistral_response("gibts_nicht"))
    _write_pdf(client.test_root, "Inbox", "schreiben_z.pdf")
    response = client.post("/api/documents/Inbox/schreiben_z.pdf/suggest")
    assert response.json()["status"] == "uncertain"


def test_suggest_missing_file_returns_404(client, monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    response = client.post("/api/documents/Inbox/gibt_es_nicht.pdf/suggest")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Umbenennung beim Einsortieren (JJJJ_MM_TT_schlagwort.pdf)
# ---------------------------------------------------------------------------

def _set_mtime(path: Path, year=2025, month=3, day=4, hour=12):
    import os
    import time
    timestamp = time.mktime((year, month, day, hour, 0, 0, 0, 0, -1))
    os.utime(path, (timestamp, timestamp))


def test_move_with_keyword_renames_to_date_pattern(client):
    path = _write_pdf(client.test_root, "Inbox", "scan.pdf")
    _set_mtime(path)
    response = client.post(
        "/api/documents/Inbox/scan.pdf/move",
        json={"category": "rechnungen", "keyword": "Debeka"},
    )
    assert response.status_code == 200
    doc = response.json()["document"]
    assert doc["filename"] == "2025_03_04_debeka.pdf"
    assert (client.test_root / "Rechnungen" / "2025_03_04_debeka.pdf").is_file()
    assert not (client.test_root / "Inbox" / "scan.pdf").exists()


def test_move_keyword_is_sanitized(client):
    from app.storage import sanitize_keyword
    assert sanitize_keyword("  Öl Heizung ß  ") == "oel_heizung_ss"
    assert sanitize_keyword("Rechnung (März) 2025!") == "rechnung_maerz_2025"
    assert sanitize_keyword("???") == ""


def test_move_with_keyword_numbers_collisions(client):
    """Gleiches Datum + Schlagwort: automatische Nummerierung, kein Ueberschreiben."""
    first = _write_pdf(client.test_root, "Inbox", "scan1.pdf")
    _set_mtime(first)
    second = _write_pdf(client.test_root, "Inbox", "scan2.pdf")
    _set_mtime(second)

    r1 = client.post("/api/documents/Inbox/scan1.pdf/move",
                     json={"category": "briefe", "keyword": "verein"})
    r2 = client.post("/api/documents/Inbox/scan2.pdf/move",
                     json={"category": "briefe", "keyword": "verein"})
    assert r1.json()["document"]["filename"] == "2025_03_04_verein.pdf"
    assert r2.json()["document"]["filename"] == "2025_03_04_verein_2.pdf"
    # Beide Dateien vorhanden und unterschiedlich
    p1 = client.test_root / "Briefe" / "2025_03_04_verein.pdf"
    p2 = client.test_root / "Briefe" / "2025_03_04_verein_2.pdf"
    assert p1.is_file() and p2.is_file()


def test_move_without_keyword_keeps_original_name(client):
    _write_pdf(client.test_root, "Inbox", "original_name.pdf")
    response = client.post(
        "/api/documents/Inbox/original_name.pdf/move",
        json={"category": "briefe", "keyword": ""},
    )
    assert response.status_code == 200
    assert response.json()["document"]["filename"] == "original_name.pdf"


def test_move_without_keyword_still_never_overwrites(client):
    _write_pdf(client.test_root, "Inbox", "doppelt.pdf")
    _write_pdf(client.test_root, "Briefe", "doppelt.pdf")
    response = client.post(
        "/api/documents/Inbox/doppelt.pdf/move",
        json={"category": "briefe", "keyword": ""},
    )
    assert response.status_code == 409
    assert (client.test_root / "Inbox" / "doppelt.pdf").is_file()
    assert (client.test_root / "Briefe" / "doppelt.pdf").is_file()


# ---------------------------------------------------------------------------
# Lokale Volltextsuche
# ---------------------------------------------------------------------------

def test_search_finds_by_filename(client):
    _write_pdf(client.test_root, "Inbox", "rechnung_muster.pdf")
    _write_pdf(client.test_root, "Inbox", "brief_verein.pdf")
    response = client.get("/api/search?q=muster")
    results = response.json()["results"]
    assert [r["filename"] for r in results] == ["rechnung_muster.pdf"]


def test_search_finds_in_content_with_snippet(client, monkeypatch):
    monkeypatch.setattr("app.ai.extract_text", lambda path: "Vielen Dank für Ihre Zahlung vom 01.02.2025.")
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    response = client.get("/api/search?q=Zahlung")
    results = response.json()["results"]
    assert len(results) == 1
    assert "Zahlung" in results[0]["snippet"]


def test_search_no_match_returns_empty(client):
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    response = client.get("/api/search?q=gibtsnicht")
    assert response.json()["results"] == []


def test_search_empty_query_returns_empty(client):
    response = client.get("/api/search?q=")
    assert response.json()["results"] == []


# ---------------------------------------------------------------------------
# OCR-Fallback bei der Textextraktion
# ---------------------------------------------------------------------------

def test_extract_text_uses_ocr_fallback_for_scans(client, monkeypatch):
    """Ohne Textschicht wird die lokale OCR verwendet (wenn aktiviert)."""
    monkeypatch.setattr("app.config.OCR_ENABLED", True)
    monkeypatch.setattr("app.ai._extract_text_layer", lambda path: "")
    monkeypatch.setattr("app.ocr.extract_text_with_ocr", lambda path: "OCR-Text")
    from app import ai
    assert ai.extract_text(Path("egal.pdf")) == "OCR-Text"


def test_extract_text_without_ocr_returns_empty(client, monkeypatch):
    monkeypatch.setattr("app.config.OCR_ENABLED", False)
    monkeypatch.setattr("app.ai._extract_text_layer", lambda path: "")
    from app import ai
    assert ai.extract_text(Path("egal.pdf")) == ""


# ---------------------------------------------------------------------------
# Zugangs-Token (Auth) fuer den Netzwerkbetrieb
# ---------------------------------------------------------------------------

def test_api_open_when_no_token_configured(client):
    """Ohne Token (lokaler Betrieb) bleibt die API offen."""
    assert client.get("/api/documents").status_code == 200
    assert client.get("/api/health").status_code == 200


def test_auth_blocks_api_without_token(client, monkeypatch):
    monkeypatch.setenv("PAPERKRAM_ACCESS_TOKEN", "geheim123")
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/health").status_code == 401
    assert client.get("/api/search?q=x").status_code == 401


def test_auth_blocks_pdf_file_without_token(client, monkeypatch):
    monkeypatch.setenv("PAPERKRAM_ACCESS_TOKEN", "geheim123")
    _write_pdf(client.test_root, "Inbox", "streng_geheim.pdf")
    response = client.get("/api/documents/Inbox/streng_geheim.pdf/file")
    assert response.status_code == 401


def test_auth_blocks_move_without_token(client, monkeypatch):
    monkeypatch.setenv("PAPERKRAM_ACCESS_TOKEN", "geheim123")
    _write_pdf(client.test_root, "Inbox", "x.pdf")
    response = client.post("/api/documents/Inbox/x.pdf/move", json={"category": "briefe"})
    assert response.status_code == 401
    # Datei wurde nicht verschoben
    assert (client.test_root / "Inbox" / "x.pdf").is_file()


def test_auth_rejects_wrong_token(client, monkeypatch):
    monkeypatch.setenv("PAPERKRAM_ACCESS_TOKEN", "geheim123")
    response = client.get("/api/documents", headers={"X-Papierkram-Token": "falsch"})
    assert response.status_code == 401


def test_auth_accepts_correct_token(client, monkeypatch):
    monkeypatch.setenv("PAPERKRAM_ACCESS_TOKEN", "geheim123")
    headers = {"X-Papierkram-Token": "geheim123"}
    assert client.get("/api/documents", headers=headers).status_code == 200
    assert client.get("/api/health", headers=headers).status_code == 200
    _write_pdf(client.test_root, "Inbox", "x.pdf")
    response = client.get("/api/documents/Inbox/x.pdf/file", headers=headers)
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


def test_static_files_stay_accessible_for_login_page(client, monkeypatch):
    """Login-Seite, CSS und JS muessen ohne Token ladbar bleiben."""
    monkeypatch.setenv("PAPERKRAM_ACCESS_TOKEN", "geheim123")
    assert client.get("/").status_code == 200
    assert client.get("/app.js").status_code == 200
    assert client.get("/style.css").status_code == 200


def test_login_endpoint_sets_cookie_and_grants_access(client, monkeypatch):
    """Cookie-Login: danach sind auch iframe/Tab-Anfragen authentifiziert."""
    monkeypatch.setenv("PAPERKRAM_ACCESS_TOKEN", "geheim123")
    _write_pdf(client.test_root, "Inbox", "brief.pdf")

    # Vor dem Login: blockiert
    assert client.get("/api/documents").status_code == 401

    # Login mit richtigem Code setzt das Cookie (TestClient behält Cookies)
    response = client.post("/api/auth/login", json={"token": "geheim123"})
    assert response.status_code == 200
    assert "papierkram_token" in response.cookies

    # Ab jetzt laufen alle Anfragen ueber das Cookie – wie iframe/neuer Tab
    assert client.get("/api/documents").status_code == 200
    pdf = client.get("/api/documents/Inbox/brief.pdf/file")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")


def test_login_rejects_wrong_code(client, monkeypatch):
    monkeypatch.setenv("PAPERKRAM_ACCESS_TOKEN", "geheim123")
    response = client.post("/api/auth/login", json={"token": "falsch"})
    assert response.status_code == 401
    # Kein Cookie gesetzt, API bleibt blockiert
    assert client.get("/api/documents").status_code == 401


def test_login_without_configured_token_returns_400(client):
    response = client.post("/api/auth/login", json={"token": "irgendwas"})
    assert response.status_code == 400


# ---------------------------------------------------------------------------
# Bild-basierte Vorschau (Seiten als PNG)
# ---------------------------------------------------------------------------

def test_pages_endpoint_returns_page_count(client):
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    response = client.get("/api/documents/Inbox/dokument.pdf/pages")
    assert response.status_code == 200
    assert response.json()["pages"] == 1


def test_page_jpeg_renders_real_image(client):
    """Seite 1 wird als echtes JPEG gerendert (Quartz/PDFKit)."""
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    response = client.get("/api/documents/Inbox/dokument.pdf/page/1.jpg")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content.startswith(b"\xff\xd8\xff")  # JPEG-Magic-Bytes
    assert len(response.content) > 500


def test_page_jpeg_invalid_page_returns_404(client):
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    assert client.get("/api/documents/Inbox/dokument.pdf/page/99.jpg").status_code == 404
    assert client.get("/api/documents/Inbox/dokument.pdf/page/0.jpg").status_code == 404


def test_page_jpeg_missing_document_returns_404(client):
    assert client.get("/api/documents/Inbox/gibtsnicht.pdf/page/1.jpg").status_code == 404


def test_page_jpeg_protected_by_auth(client, monkeypatch):
    """Vorschau-Bilder sind im Netzwerkbetrieb hinter dem Login."""
    monkeypatch.setenv("PAPERKRAM_ACCESS_TOKEN", "geheim123")
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    url = "/api/documents/Inbox/dokument.pdf/page/1.jpg"
    assert client.get(url).status_code == 401
    assert client.get("/api/documents/Inbox/dokument.pdf/pages").status_code == 401
    # Nach Cookie-Login erreichbar (wie img es vom Browser macht)
    client.post("/api/auth/login", json={"token": "geheim123"})
    assert client.get(url).status_code == 200
    assert client.get("/api/documents/Inbox/dokument.pdf/pages").status_code == 200


# ---------------------------------------------------------------------------
# Notizen und Faelligkeiten (Metadaten)
# ---------------------------------------------------------------------------

def test_meta_set_note_and_due_shows_in_listing(client):
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    response = client.put(
        "/api/documents/Inbox/dokument.pdf/meta",
        json={"note": "Kündigung bis 31.03.", "due": "2026-03-31"},
    )
    assert response.status_code == 200
    docs = client.get("/api/documents").json()
    assert docs[0]["note"] == "Kündigung bis 31.03."
    assert docs[0]["due"] == "2026-03-31"


def test_meta_rejects_invalid_due_format(client):
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    response = client.put(
        "/api/documents/Inbox/dokument.pdf/meta",
        json={"note": "", "due": "31.03.2026"},
    )
    assert response.status_code == 400


def test_meta_empty_clears_entry(client):
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    client.put("/api/documents/Inbox/dokument.pdf/meta", json={"note": "notiz", "due": ""})
    client.put("/api/documents/Inbox/dokument.pdf/meta", json={"note": "", "due": ""})
    docs = client.get("/api/documents").json()
    assert docs[0]["note"] == "" and docs[0]["due"] == ""


def test_meta_missing_document_returns_404(client):
    response = client.put("/api/documents/Inbox/gibtsnicht.pdf/meta", json={"note": "x", "due": ""})
    assert response.status_code == 404


def test_meta_follows_document_on_move(client):
    """Notiz und Frist haften am Dokument – auch nach dem Verschieben."""
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    client.put("/api/documents/Inbox/dokument.pdf/meta", json={"note": "wichtig", "due": "2026-05-01"})
    client.post("/api/documents/Inbox/dokument.pdf/move", json={"category": "briefe", "keyword": ""})
    docs = client.get("/api/documents").json()
    assert docs[0]["id"] == "Briefe/dokument.pdf"
    assert docs[0]["note"] == "wichtig"
    assert docs[0]["due"] == "2026-05-01"


def test_meta_follows_document_on_rename(client):
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    client.put("/api/documents/Inbox/dokument.pdf/meta", json={"note": "wichtig", "due": ""})
    client.post("/api/documents/Inbox/dokument.pdf/rename", json={"keyword": "neu"})
    docs = client.get("/api/documents").json()
    assert docs[0]["note"] == "wichtig"


# ---------------------------------------------------------------------------
# Nachitraegliches Umbenennen
# ---------------------------------------------------------------------------

def test_rename_preserves_existing_date_prefix(client):
    _write_pdf(client.test_root, "Briefe", "2025_03_04_alt.pdf")
    response = client.post("/api/documents/Briefe/2025_03_04_alt.pdf/rename", json={"keyword": "neu"})
    assert response.status_code == 200
    assert response.json()["document"]["filename"] == "2025_03_04_neu.pdf"
    assert (client.test_root / "Briefe" / "2025_03_04_neu.pdf").is_file()
    assert not (client.test_root / "Briefe" / "2025_03_04_alt.pdf").exists()


def test_rename_uses_mtime_when_no_prefix(client):
    path = _write_pdf(client.test_root, "Inbox", "scan.pdf")
    _set_mtime(path)
    response = client.post("/api/documents/Inbox/scan.pdf/rename", json={"keyword": "Debeka Brief"})
    assert response.json()["document"]["filename"] == "2025_03_04_debeka_brief.pdf"


def test_rename_numbers_collisions(client):
    _write_pdf(client.test_root, "Briefe", "2025_03_04_debeka.pdf")
    _write_pdf(client.test_root, "Briefe", "anderes.pdf")
    response = client.post("/api/documents/Briefe/anderes.pdf/rename", json={"keyword": "debeka"})
    # anderes.pdf hat kein Praefix -> mtime-Datum; Kollision unwahrscheinlich.
    # Direkter Kollisionstest mit gleichem Praefix:
    _write_pdf(client.test_root, "Briefe", "2025_03_04_zweit.pdf")
    response = client.post("/api/documents/Briefe/2025_03_04_zweit.pdf/rename", json={"keyword": "debeka"})
    assert response.json()["document"]["filename"] == "2025_03_04_debeka_2.pdf"
    # Original unangetastet
    assert (client.test_root / "Briefe" / "2025_03_04_debeka.pdf").is_file()


def test_rename_same_keyword_is_noop(client):
    _write_pdf(client.test_root, "Briefe", "2025_03_04_debeka.pdf")
    response = client.post("/api/documents/Briefe/2025_03_04_debeka.pdf/rename", json={"keyword": "debeka"})
    assert response.status_code == 200
    assert response.json()["document"]["filename"] == "2025_03_04_debeka.pdf"


def test_rename_rejects_invalid_keyword(client):
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    response = client.post("/api/documents/Inbox/dokument.pdf/rename", json={"keyword": "???"})
    assert response.status_code == 400


def test_rename_missing_document_returns_404(client):
    response = client.post("/api/documents/Inbox/gibtsnicht.pdf/rename", json={"keyword": "x"})
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Ordnerueberwachung (Versions-Fingerabdruck)
# ---------------------------------------------------------------------------

def test_version_changes_when_file_added(client):
    v1 = client.get("/api/version").json()["version"]
    _write_pdf(client.test_root, "Inbox", "neu.pdf")
    v2 = client.get("/api/version").json()["version"]
    assert v1 != v2


def test_version_changes_on_meta_edit(client):
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    v1 = client.get("/api/version").json()["version"]
    client.put("/api/documents/Inbox/dokument.pdf/meta", json={"note": "neu", "due": ""})
    v2 = client.get("/api/version").json()["version"]
    assert v1 != v2


def test_version_stable_without_changes(client):
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    v1 = client.get("/api/version").json()["version"]
    v2 = client.get("/api/version").json()["version"]
    assert v1 == v2


# ---------------------------------------------------------------------------
# Duplikate-Erkennung
# ---------------------------------------------------------------------------

def test_duplicates_detects_identical_content(client, monkeypatch):
    monkeypatch.setattr("app.config.CACHE_DIR", client.test_root / "cache")
    _write_pdf(client.test_root, "Inbox", "original.pdf")
    _write_pdf(client.test_root, "Briefe", "kopie.pdf")  # gleicher Inhalt
    response = client.get("/api/duplicates")
    groups = response.json()["groups"]
    assert len(groups) == 1
    assert sorted(groups[0]) == ["Briefe/kopie.pdf", "Inbox/original.pdf"]


def test_duplicates_ignores_different_content(client, monkeypatch):
    monkeypatch.setattr("app.config.CACHE_DIR", client.test_root / "cache")
    from scripts.make_test_pdfs import build_simple_pdf
    (client.test_root / "Inbox").mkdir(parents=True, exist_ok=True)
    (client.test_root / "Inbox" / "a.pdf").write_bytes(build_simple_pdf("A", ["Inhalt A"]))
    (client.test_root / "Inbox" / "b.pdf").write_bytes(build_simple_pdf("B", ["Inhalt B"]))
    response = client.get("/api/duplicates")
    assert response.json()["groups"] == []


# ---------------------------------------------------------------------------
# Auth Schutz fuer die neuen Endpunkte
# ---------------------------------------------------------------------------

def test_new_endpoints_protected_by_auth(client, monkeypatch):
    monkeypatch.setenv("PAPERKRAM_ACCESS_TOKEN", "geheim123")
    _write_pdf(client.test_root, "Inbox", "dokument.pdf")
    assert client.get("/api/version").status_code == 401
    assert client.get("/api/duplicates").status_code == 401
    assert client.put("/api/documents/Inbox/dokument.pdf/meta", json={"note": "x", "due": ""}).status_code == 401
    assert client.post("/api/documents/Inbox/dokument.pdf/rename", json={"keyword": "x"}).status_code == 401
