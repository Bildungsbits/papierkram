#!/usr/bin/env python3
"""Erzeugt synthetische Test-PDFs fuer papierkram.

Die PDFs werden komplett lokal und ohne externe Abhaengigkeiten erzeugt
(minimales PDF mit Helvetica-Text). Es werden ausschliesslich erfundene
Testinhalte verwendet – keine echten oder sensiblen Dokumente.

Aufruf:
    .venv/bin/python scripts/make_test_pdfs.py
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import STORAGE_ROOT, ensure_storage_dirs  # noqa: E402


def escape_pdf_text(text: str) -> str:
    return (
        text.replace("\\", r"\\")
        .replace("(", r"\(")
        .replace(")", r"\)")
    )


def build_simple_pdf(title: str, lines: list[str]) -> bytes:
    """Baut ein minimales, valides einseitiges PDF mit Text."""
    content_lines = ["BT", "/F1 20 Tf", "50 780 Td", f"({escape_pdf_text(title)}) Tj"]
    content_lines.append("/F1 12 Tf")
    for line in lines:
        content_lines.append("0 -28 Td")
        content_lines.append(f"({escape_pdf_text(line)}) Tj")
    content_lines.append("ET")
    stream = "\n".join(content_lines).encode("latin-1", errors="replace")

    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
    )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
    )

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"

    xref_pos = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n".encode()
    pdf += b"0000000000 65535 f \n"
    for offset in offsets:
        pdf += f"{offset:010d} 00000 n \n".encode()
    pdf += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode()
    )
    return bytes(pdf)


TEST_DOCUMENTS = [
    (
        "Inbox",
        "rechnung_muster GmbH_2025-01.pdf",
        "RECHNUNG (Testdokument)",
        [
            "Muster GmbH - Musterstrasse 1 - 12345 Musterstadt",
            "Rechnungsnummer: RE-2025-0001",
            "Datum: 15.01.2025",
            "Betrag: 149,90 EUR",
            "",
            "Dies ist ein synthetisches Testdokument der App papierkram.",
            "Es enthaelt keine echten Geschaeftsdaten.",
        ],
    ),
    (
        "Inbox",
        "brief_verein_einladung.pdf",
        "Brief (Testdokument)",
        [
            "Sportverein Musterstadt e.V.",
            "Einladung zur Jahreshauptversammlung",
            "Datum: 02.02.2025",
            "",
            "Dies ist ein synthetisches Testdokument der App papierkram.",
        ],
    ),
    (
        "Inbox",
        "arztbrief_dr-beispiel.pdf",
        "Arztbrief (Testdokument)",
        [
            "Dr. med. Anna Beispiel - Praxis Musterweg",
            "Befundbericht zur Vorsorgeuntersuchung",
            "Datum: 10.01.2025",
            "",
            "Dies ist ein synthetisches Testdokument der App papierkram.",
            "Es enthaelt keine echten medizinische Daten.",
        ],
    ),
    (
        "Inbox",
        "behoerdenbrief_meldeamt.pdf",
        "Behördenbrief (Testdokument)",
        [
            "Meldeamt Musterstadt",
            "Bestaetigung der Adressaenderung",
            "Aktenzeichen: MA-2025-123",
            "Datum: 20.01.2025",
            "",
            "Dies ist ein synthetisches Testdokument der App papierkram.",
        ],
    ),
    (
        "Inbox",
        "rechnung_strom_abc-energie.pdf",
        "RECHNUNG (Testdokument)",
        [
            "ABC Energie AG - Musterallee 20 - 12345 Musterstadt",
            "Rechnungsnummer: ST-2025-0042",
            "Datum: 05.01.2025",
            "Betrag: 89,50 EUR",
            "",
            "Dies ist ein synthetisches Testdokument der App papierkram.",
        ],
    ),
]


def main() -> None:
    ensure_storage_dirs()
    created = 0
    for folder, filename, title, lines in TEST_DOCUMENTS:
        target = STORAGE_ROOT / folder / filename
        if target.exists():
            print(f"Uebersprungen (existiert bereits): {target}")
            continue
        target.write_bytes(build_simple_pdf(title, lines))
        print(f"Erstellt: {target}")
        created += 1
    print(f"Fertig. {created} neue Test-PDFs angelegt in: {STORAGE_ROOT}")


if __name__ == "__main__":
    main()
