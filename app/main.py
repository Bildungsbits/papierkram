"""papierkram – lokales Backend (FastAPI).

Start (aus dem Projektordner):
    .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

Der Server lauscht ausschliesslich auf 127.0.0.1 (nur dieser Mac).
"""

from __future__ import annotations

import hmac
import os
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ai, meta, render, storage
from .config import CATEGORIES, STORAGE_ROOT, ensure_storage_dirs
from .search import search_documents

BASE_DIR = Path(__file__).resolve().parent

ensure_storage_dirs()

app = FastAPI(title="papierkram", version="0.1.0")

LOGIN_PATH = "/api/auth/login"
COOKIE_NAME = "papierkram_token"


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    """Optionaler Zugangs-Token fuer den Netzwerkbetrieb.

    Ist PAPERKRAM_ACCESS_TOKEN gesetzt, schuetzt er alle /api/-Endpunkte
    (inkl. PDF-Auslieferung). Der Token wird als Header
    (X-Papierkram-Token) ODER als Cookie akzeptiert – das Cookie wird
    beim Login gesetzt und von iframes/neuen Tabs automatisch
    mitgeschickt (Header koennen die nicht setzen).
    Statische Dateien (Login-Seite, CSS, JS) bleiben offen.
    Ohne gesetzten Token ist die App offen – dann bitte nur auf
    127.0.0.1 betreiben (siehe run.sh, das das erzwingt).
    """
    token = os.environ.get("PAPERKRAM_ACCESS_TOKEN", "").strip()
    path = request.url.path
    if token and path.startswith("/api/") and path != LOGIN_PATH:
        provided = request.headers.get("X-Papierkram-Token", "") or request.cookies.get(COOKIE_NAME, "")
        if not provided or not hmac.compare_digest(provided, token):
            return JSONResponse(
                status_code=401,
                content={"detail": "Zugriff verweigert. Bitte melde dich mit dem Zugangscode an."},
            )
    return await call_next(request)


class LoginRequest(BaseModel):
    token: str = ""


@app.post(LOGIN_PATH)
def login(body: LoginRequest) -> JSONResponse:
    """Prüft den Zugangscode und setzt bei Erfolg ein Sitzungs-Cookie.

    Das Cookie (HttpOnly, SameSite=Lax) sorgt dafuer, dass auch
    iframe-Vorschauen und neue Tabs authentifiziert sind.
    """
    token = os.environ.get("PAPERKRAM_ACCESS_TOKEN", "").strip()
    if not token:
        raise _error(400, "Kein Zugangs-Token konfiguriert.")
    if not hmac.compare_digest(body.token.strip(), token):
        raise _error(401, "Zugangscode nicht korrekt.")
    response = JSONResponse({"ok": True})
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", path="/")
    return response


class MoveRequest(BaseModel):
    category: str = Field(..., description="Schluessel der Ziel-Kategorie")
    keyword: str = Field("", description="Optionales Schlagwort fuer die Umbenennung")


class RenameRequest(BaseModel):
    keyword: str = Field(..., description="Neues Schlagwort fuer den Dateinamen")


class MetaRequest(BaseModel):
    note: str = Field("", description="Notiz zum Dokument")
    due: str = Field("", description="Faelligkeitsdatum als JJJJ-MM-TT (leer = keine)")


def _error(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "storage_root": str(STORAGE_ROOT),
        "ai_configured": ai.is_configured(),
    }


@app.get("/api/categories")
def categories() -> list[dict]:
    return CATEGORIES


@app.get("/api/documents")
def list_documents() -> list[dict]:
    """Liste aller Dokumente, angereichert um Notiz und Faelligkeit."""
    meta_data = meta.load_meta()
    result = []
    for doc in storage.list_documents():
        entry = doc.__dict__.copy()
        extra = meta_data.get(doc.id) or {}
        entry["note"] = extra.get("note", "")
        entry["due"] = extra.get("due", "")
        result.append(entry)
    return result


@app.get("/api/version")
def state_version() -> dict:
    """Fingerabdruck des Datenstands – das Frontend pollt diesen Wert,
    um neue oder veraenderte Dokumente automatisch anzuzeigen."""
    return {"version": storage.state_version()}


@app.get("/api/duplicates")
def duplicates() -> dict:
    """Gruppen von Dokumenten mit identischem Inhalt (SHA-256)."""
    return {"groups": storage.find_duplicates()}


@app.get("/api/search")
def search(q: str = "") -> dict:
    """Lokale Volltextsuche ueber Dateinamen und Dokumenttexte (inkl. OCR)."""
    results = search_documents(q)
    return {"query": q, "results": results}


@app.get("/api/documents/{doc_id:path}/file")
def document_file(doc_id: str, request: Request) -> FileResponse:
    """Liefert die PDF-Datei fuer die Browser-Vorschau (inline)."""
    try:
        _, path = storage.get_document(doc_id)
    except storage.NotFoundError as exc:
        raise _error(404, str(exc))
    except storage.StorageError as exc:
        raise _error(400, str(exc))
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{path.name}"'},
    )


@app.get("/api/documents/{doc_id:path}/pages")
def document_pages(doc_id: str) -> dict:
    """Liefert die Seitenanzahl fuer die Bild-Vorschau."""
    try:
        _, path = storage.get_document(doc_id)
    except storage.NotFoundError as exc:
        raise _error(404, str(exc))
    except storage.StorageError as exc:
        raise _error(400, str(exc))
    return {"pages": render.page_count(path)}


@app.get("/api/documents/{doc_id:path}/page/{page_number}.jpg")
def document_page_jpeg(doc_id: str, page_number: int) -> Response:
    """Rendert eine einzelne PDF-Seite (1-basiert) als JPEG-Bild.

    So funktioniert die Vorschau auf jedem Geraet (auch iPhone) als
    normal scrollbare Bildansicht statt als iframe. Groesse und
    Dateiformat sind fuer mobile Geraete optimiert.
    """
    try:
        _, path = storage.get_document(doc_id)
    except storage.NotFoundError as exc:
        raise _error(404, str(exc))
    except storage.StorageError as exc:
        raise _error(400, str(exc))

    count = render.page_count(path)
    if page_number < 1 or page_number > count:
        raise _error(404, f"Seite {page_number} nicht gefunden (Dokument hat {count} Seiten).")

    jpeg = render.render_page_jpeg(path, page_number - 1)
    if not jpeg:
        raise _error(500, "Die Seite konnte nicht gerendert werden.")
    return Response(
        content=jpeg,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@app.post("/api/documents/{doc_id:path}/move")
def move_document(doc_id: str, body: MoveRequest) -> dict:
    """Verschiebt ein Dokument in eine Kategorie (ohne Ueberschreiben).

    Mit Schlagwort wird die Datei nach JJJJ_MM_TT_schlagwort.pdf umbenannt.
    Notizen und Fristen werden auf die neue Dokument-ID mitgezogen.
    """
    try:
        document = storage.move_document(doc_id, body.category, body.keyword)
    except storage.NotFoundError as exc:
        raise _error(404, str(exc))
    except storage.ConflictError as exc:
        raise _error(409, str(exc))
    except storage.StorageError as exc:
        raise _error(400, str(exc))
    meta.migrate_key(doc_id, document.id)
    return {"ok": True, "document": document.__dict__}


@app.post("/api/documents/{doc_id:path}/rename")
def rename_document(doc_id: str, body: RenameRequest) -> dict:
    """Benennt ein Dokument im gleichen Ordner nach JJJJ_MM_TT_schlagwort.pdf um.

    Vorhandenes Datumspräfix bleibt erhalten; Kollisionen werden mit
    _2, _3 ... aufgeloest. Notizen und Fristen bleiben erhalten.
    """
    try:
        document = storage.rename_document(doc_id, body.keyword)
    except storage.NotFoundError as exc:
        raise _error(404, str(exc))
    except storage.StorageError as exc:
        raise _error(400, str(exc))
    meta.migrate_key(doc_id, document.id)
    return {"ok": True, "document": document.__dict__}


@app.put("/api/documents/{doc_id:path}/meta")
def set_document_meta(doc_id: str, body: MetaRequest) -> dict:
    """Speichert Notiz und/or Faelligkeitsdatum zu einem Dokument."""
    try:
        storage.get_document(doc_id)
    except storage.NotFoundError as exc:
        raise _error(404, str(exc))
    except storage.StorageError as exc:
        raise _error(400, str(exc))

    due = body.due.strip()
    if due:
        try:
            datetime.strptime(due, "%Y-%m-%d")
        except ValueError:
            raise _error(400, "Datum bitte im Format JJJJ-MM-TT angeben (z. B. 2026-03-31).")

    meta.set_entry(doc_id, body.note, due)
    return {"ok": True, "note": body.note.strip(), "due": due}


@app.post("/api/documents/{doc_id:path}/suggest")
def suggest_document_category(doc_id: str) -> dict:
    """Liefert einen KI-Kategorie-Vorschlag fuer ein Dokument.

    Verschiebt nichts – der Benutzer bestaetigt den Vorschlag selbst.
    Dokumente mit sensiblem Inhalt und Scans ohne Textschicht werden
    nicht an die KI gesendet (siehe app/ai.py).
    """
    try:
        document, path = storage.get_document(doc_id)
    except storage.NotFoundError as exc:
        raise _error(404, str(exc))
    except storage.StorageError as exc:
        raise _error(400, str(exc))

    text = ai.extract_text(path)
    try:
        return ai.suggest_category(document.filename, text)
    except ai.AiError as exc:
        raise _error(502, str(exc))


@app.exception_handler(storage.StorageError)
def storage_error_handler(request: Request, exc: storage.StorageError):
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=400, content={"detail": str(exc)})


# Frontend (statische Dateien, kein Build-Schritt)
app.mount("/", StaticFiles(directory=BASE_DIR / "static", html=True), name="static")
