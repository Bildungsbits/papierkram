# papierkram

Lokale Web-App zur einfachen Dokumentenverwaltung: PDF-Dateien anzeigen,
in der Vorschau öffnen und manuell in Kategorien einsortieren.

Der Prototyp läuft vollständig lokal auf diesem Mac (nur `127.0.0.1`).
Es werden keine Dokumentinhalte an externe Dienste übertragen, es gibt
kein Tracking, keine Cloud-Schriftarten und keine externen CDNs.

## Funktionen

- Übersicht aller PDF-Dateien im Posteingang und in den Kategorieordnern
- Anzeige von Dateiname, Datum, Größe und aktueller Kategorie
- PDF-Vorschau direkt im Browser (Dialogfenster)
- Einsortieren per Klick: Kategorie wählen → „Verschieben“
- Verständliche Erfolgs- und Fehlermeldungen
- Responsive Oberfläche (Mac, später auch iPhone)
- Sicherheitsregeln: keine Zieldatei wird überschrieben, nichts wird
  gelöscht, Pfad-Manipulation wird abgeblockt

## Kategorien

| Kategorie | Ordner unter `data/` |
|---|---|
| Posteingang | `Inbox` |
| Rechnungen | `Rechnungen` |
| Briefe | `Briefe` |
| Arztbriefe | `Arztbriefe` |
| Behördenbriefe | `Behoerdenbriefe` |
| Zu prüfen | `Zu_pruefen` |

## Voraussetzungen

- macOS (getestet auf macOS mit Apple Silicon / Intel)
- Python 3 (macOS bringt `python3` mit; getestet mit Python 3.9.6)
- Ein Terminal (z. B. die macOS-App „Terminal“)

## Installation auf macOS

1. Terminal öffnen und in den Projektordner wechseln:

   ```bash
   cd ~/Projekte/papierkram
   ```

2. Virtuelle Umgebung anlegen (projektlokal, keine systemweiten Pakete):

   ```bash
   python3 -m venv .venv
   ```

3. Abhängigkeiten installieren:

   ```bash
   .venv/bin/pip install -r requirements.txt
   ```

4. Testdaten erzeugen (synthetische PDFs, keine echten Dokumente):

   ```bash
   .venv/bin/python scripts/make_test_pdfs.py
   ```

## App starten

```bash
./run.sh
```

Alternativ direkt:

```bash
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Danach im Browser öffnen: **http://127.0.0.1:8000**

Beenden mit `Ctrl+C` im Terminal.

## Tests ausführen

```bash
.venv/bin/python -m pytest tests/ -v
```

Die Tests verwenden einen isolierten temporären Speicherordner und
fassen die echten Daten unter `data/` nicht an.

## Testdaten

`scripts/make_test_pdfs.py` erzeugt fünf synthetische Test-PDFs in
`data/Inbox` (Rechnung, Brief, Arztbrief, Behördenbrief, Stromrechnung).
Alle Inhalte sind frei erfunden – es werden keine echten oder sensiblen
Dokumente verwendet. Bereits vorhandene Dateien werden nicht überschrieben;
das Skript kann daher gefahrlos wiederholt werden.

Eigene PDFs kannst du zum Ausprobieren einfach in `data/Inbox` legen.

## Projektstruktur

```
papierkram/
├── app/
│   ├── main.py            # FastAPI-Backend (API + Auslieferung des Frontends)
│   ├── config.py          # Zentrale Konfiguration: Speicherort & Kategorien
│   ├── storage.py         # Dateizugriff und sicheres Verschieben
│   ├── ai.py              # Optionale KI-Kategorisierung (Mistral, mit Schutzfiltern)
│   ├── ocr.py             # Lokale OCR ueber macOS Vision (on-device)
│   ├── search.py          # Lokale Volltextsuche
│   ├── render.py          # PDF-Seiten als Bilder (Vorschau)
│   ├── meta.py            # Notizen & Faelligkeiten (.papierkram-meta.json)
│   └── static/            # Frontend (HTML/CSS/JS, kein Build-Schritt)
│       ├── index.html
│       ├── style.css
│       └── app.js
├── data/                  # Dokumenten-Speicher (Posteingang + Kategorien)
├── scripts/
│   └── make_test_pdfs.py  # Erzeugt synthetische Test-PDFs
├── tests/
│   └── test_app.py        # Automatisierte Tests (pytest)
├── requirements.txt       # Python-Abhängigkeiten
├── run.sh                 # Startskript
└── README.md
```

## Konfiguration / Vorbereitung für spätere Erweiterungen

- **Speicherort:** Standard ist der projektlokale Ordner `data/`.
  Über die Umgebungsvariable `PAPERKRAM_STORAGE_ROOT` kann ein anderer
  lokaler Ordner konfiguriert werden – vorbereitet für eine spätere
  iCloud-Anbindung (z. B. Pfad unter `~/Library/Mobile Documents/...`),
  im Prototyp aber nicht aktiviert.
- **Kategorien:** Zentral in `app/config.py` definiert (Schlüssel,
  Anzeigename, Symbol, Ordnername).
- **Architektur für Erweiterungen:** `app/storage.py` kapselt den
  gesamten Dateizugriff. Spätere Module (Ordnerüberwachung, OCR,
  lokale KI z. B. via Ollama) können hier andocken, ohne API oder
  Frontend umbauen zu müssen. Implementiert ist davon noch nichts.

## Optionale KI-Kategorisierung (Mistral-API, Cloud)

Die App kann optional über die **Mistral-API** Kategorie-Vorschläge
erzeugen. Die KI **schlägt nur vor** – verschoben wird ausschließlich
durch deinen Klick auf „Verschieben“.

**Einrichtung:**

1. API-Key in der [Mistral-Konsole](https://console.mistral.ai) erstellen.
2. App mit gesetzter Umgebungsvariable starten (Key niemals in Code
   oder Git ablegen):

   ```bash
   cd ~/Projekte/papierkram
   PAPERKRAM_STORAGE_ROOT="$HOME/Library/Mobile Documents/com~apple~CloudDocs/Papierkram" \
   MISTRAL_API_KEY="dein-api-key" \
   ./run.sh
   ```

3. In der App erscheint an jeder Dokumenten-Karte ein Button
   **„KI-Vorschlag“**. Ohne gesetzten Key ist die Funktion deaktiviert
   und die App funktioniert uneingeschränkt weiter.

**Eingebaute Schutzregeln:**

- **Filter für sensible Daten:** Dokumente mit sensiblem Inhalt
  (Gesundheit, Versicherungen, Finanzen …; Schlüsselwörter
  wie „Arzt“, „Befund“, „Praxis“, „Krankenkasse“ im Dateinamen oder
  Text) werden **lokal erkannt und nicht an die API gesendet** – sie
  erscheinen mit dem Hinweis zur manuellen Sortierung.
- **Arztbriefe** schlägt die KI generell nicht vor; diese Kategorie
  sortierst du selbst (in `app/config.py` über
  `AI_EXCLUDED_CATEGORIES` erweiterbar).
- Es wird nur ein **Textauszug** (max. 2000 Zeichen, max. 5 Seiten)
  übertragen, niemals die Datei als Ganzes.
- **Scans ohne Textschicht** (wie dein „Gescanntes Dokument“) kann die
  KI noch nicht bearbeiten – hier ist OCR als spätere Erweiterung
  vorgesehen. Die App weist darauf hin.
- Modell einstellbar über `PAPERKRAM_AI_MODEL` (Standard:
  `mistral-small-latest`).

**Datenschutz-Hinweis:** Bei Nutzung werden Dokumenttexte an Mistral
(Serverstandort EU) übertragen – Details in der Mistral Privacy Policy
(https://legal.mistral.ai/terms/privacy-policy/). Nutze die Funktion
bewusst und nur für Dokumente, bei denen das für dich in Ordnung ist.

## Umbenennung beim Einsortieren

Beim Verschieben in eine Kategorie vergibst du optional ein **Schlagwort**
(Eingabefeld an jeder Dokumenten-Karte). Die Datei wird dann nach dem
Muster **JJJJ_MM_TT_schlagwort.pdf** umbenannt und verschoben
(Datum = Änderungsdatum der Datei, also typischerweise das Scan-Datum).

Beispiel: `scan.pdf` + Schlagwort `debeka` → `2026_12_20_debeka.pdf`

- Das Schlagwort wird bereinigt: Kleinschreibung, Umlaute aufgelöst
  (ä→ae, ö→oe, ü→ue, ß→ss), Leer- und Sonderzeichen zu Unterstrichen.
- **Kollision** (gleiches Datum + gleiches Schlagwort im Zielordner):
  automatische Nummerierung `_2`, `_3` … – **niemals wird überschrieben**.
- **Ohne Schlagwort** behält die Datei ihren bisherigen Namen; existiert
  dann eine Zieldatei gleichen Namens, bricht der Vorgang mit einer
  verständlichen Fehlermeldung ab (wie bisher).
- In der Inbox bleiben Dateien unverändert – umbenannt wird erst beim
  Einsortieren. Abschaltbar mit `PAPERKRAM_RENAME_ON_MOVE=0`.

## OCR für Scans (lokal, on-device)

Scans ohne Textschicht werden über das **macOS-eigene Vision-Framework**
texterkannt – vollständig lokal auf deinem Mac, keine Cloud, keine
System-Pakete (nur projektlokale venv: `pyobjc-framework-Vision`).

- Aktiviert mit `PAPERKRAM_OCR=1` (Standard an), abschaltbar mit `0`.
- Max. 5 Seiten pro Dokument (`PAPERKRAM_OCR_MAX_PAGES`).
- Ergebnisse werden lokal in `.cache/ocr/` zwischengespeichert.
- Die OCR-Texte durchsucht die Suche und nutzt die KI-Kategorisierung –
  der Filter für sensible Daten prüft auch OCR-Texte, bevor etwas an Mistral
  gesendet würde.

## Lokale Volltextsuche

Das Suchfeld in der Oberfläche durchsucht **Dateinamen und
Dokumenttexte** (Textschicht bzw. OCR) aller Dokumente – komplett
lokal, ohne externe Dienste. Treffer werden mit Textausschnitt
(Snippet) angezeigt.

## Zugriff vom Handy (Heimnetz / WireGuard)

Die App kann zusätzlich im Heimnetz erreichbar sein – z. B. vom iPhone aus
über einen WireGuard-Tunnel zur FRITZ!Box. Dafür gibt es einen
**Zugangs-Token** (Login im Browser).

**Start im Netzwerk (mit Token, Pflicht):**

```bash
cd ~/Projekte/papierkram
PAPERKRAM_STORAGE_ROOT="$HOME/Library/Mobile Documents/com~apple~CloudDocs/Papierkram" \
PAPERKRAM_HOST=192.168.178.44 \
PAPERKRAM_ACCESS_TOKEN='dein-geheimer-code' \
./run.sh
```

- `run.sh` **verweigert den Netzwerk-Start ohne Token** – die App hat
  sonst kein Login und wäre für jedes Gerät im WLAN offen.
- Der Token wird als Umgebungsvariable gesetzt (niemals in Code/Git)
  und im Browser als Login abgefragt; er gilt pro Browser-Tab
  (sessionStorage).
- Alle `/api/`-Endpunkte inkl. PDF-Auslieferung sind dann geschützt;
  die Login-Seite selbst bleibt ladbar.
- Lokal (127.0.0.1) kann parallel eine Instanz **ohne** Token laufen.

**Am Handy:** WireGuard aktivieren, dann in Safari
`http://192.168.178.44:8000` öffnen und den Zugangscode eingeben.
Wichtig: In der WireGuard-Konfiguration des Handys müssen die
**Allowed IPs** das Heimnetz enthalten (z. B. `192.168.178.0/24`),
sonst erreicht das Handy den Mac nicht.

**Hinweise:** Die Verbindung ist HTTP (unkodiert) – innerhalb des
WireGuard-Tunnels ist der Transport trotzdem verschlüsselt; im nackten
WLAN wäre der Code mitlesbar. Die Sicherheit hängt vollständig am
Token und daran, wer Zugriff auf dein Heimnetz/Tunnel hat.

## Weitere Funktionen (alle lokal, ohne KI)

- **Nachträgliches Umbenennen:** Jedes Dokument hat einen aufklappbaren
  Bereich „Bearbeiten“ – dort lässt sich das Schlagwort ändern (Datei
  wird nach `JJJJ_MM_TT_schlagwort.pdf` umbenannt, vorhandenes
  Datumspräfix bleibt erhalten, Kollisionen → `_2`, `_3` …).
- **Notizen:** Freitext pro Dokument, wird auf der Karte angezeigt und
  von der Volltextsuche mitdurchsucht.
- **Fälligkeiten:** Datum pro Dokument (`JJJJ-MM-TT`); die Karte zeigt
  ein farbiges Badge (überfällig / bald fällig / später), der Filter
  „Fälligkeiten“ listet alle Dokumente mit Datum, sortiert nach Frist.
- **Ordnerüberwachung:** Die App prüft alle 5 Sekunden den Datenstand
  (`/api/version`) und lädt bei Änderungen automatisch neu – neue Scans
  erscheinen ohne „Aktualisieren“ (pausiert während Eingaben/Vorschau).
- **Multi-Select:** Checkboxen an den Karten; die Sammel-Leiste am
  unteren Rand verschiebt alle ausgewählten Dokumente auf einmal
  (optional mit gemeinsamem Schlagwort), Fehler werden einzeln gemeldet.
- **Duplikate prüfen:** Button oben rechts – gruppiert Dokumente mit
  identischem Inhalt (SHA-256, gecacht) und markiert sie mit
  „⚠ Mögliches Duplikat“.

**Speicherort der Metadaten:** Notizen und Fristen liegen in einer
versteckten Datei `.papierkram-meta.json` direkt im Speicherroot
(also in `Papierkram/` in iCloud) – sie synchronisieren mit und
erscheinen nicht in der Dokumentenliste. Beim Verschieben/Umbenennen
werden sie automatisch auf die neue Dokument-ID mitgezogen.

## App-Icon / Zum Home-Bildschirm hinzufügen (iPhone)

Die App bringt ein eigenes Icon mit (Tannengrün, Papier-Dokument –
erzeugbar mit `scripts/make_icons.py`):

- `apple-touch-icon.png` (180×180) – wird von iOS beim Ablegen auf den
  Home-Bildschirm verwendet
- `manifest.json` + `icon-192/512.png` – Web-App-Manifest; beim Start
  vom Home-Bildschirm öffnet die App im Vollbild (ohne Safari-Leisten)
- `favicon.svg` / `favicon-32.png` – Icon im Browser-Tab

**Auf dem iPhone:** App in **Safari** öffnen (http://192.168.178.44:8000),
dann **Teilen-Symbol → „Zum Home-Bildschirm“**. Das papierkram-Icon
erscheint auf dem Home-Bildschirm; beim Start fragt die App ggf. nach
dem Zugangscode.

## Bekannte Grenzen des Prototyps

- Keine Authentifizierung: Die App ist nur über `127.0.0.1` erreichbar
  und darf nicht im Netzwerk freigegeben werden.
- Kein gleichzeitiger Mehrbenutzerbetrieb; das Verschieben prüft vor
  dem Verschieben auf Zielkonflikte, ein Race zwischen Prüfung und
  Verschieben ist bei lokaler Einzelnutzung aber praktisch ausgeschlossen.
- Dateinamen mit gleichen Namen in verschiedenen Ordnern sind erlaubt;
  beim Verschieben in einen Ordner mit gleichem Dateinamen wird der
  Vorgang mit einer verständlichen Fehlermeldung abgebrochen (HTTP 409).
- Die PDF-Vorschau rendert jede Seite als **JPEG-Bild** (macOS Quartz,
  lokal) und zeigt sie in einer scrollbaren Ansicht – funktioniert so
  auf jedem Geraet inkl. iPhone, über alle Seiten hinweg. Bilder sind
  auf max. 1600 px Breite optimiert und werden lokal gecacht
  (`.cache/pages/`). Der Button „In neuem Tab öffnen“ bleibt als
  Alternative erhalten.
- HEAD-Anfragen auf den Datei-Endpunkt werden nicht beantwortet
  (GET funktioniert; für die Browser-Vorschau ausreichend).
- Keine Ordnerüberwachung – neue Dateien werden beim Laden der
  Oberfläche erkannt (und ggf. umbenannt), aber nicht im Hintergrund
  überwacht.
- Die OCR erkennt max. 5 Seiten pro Dokument und ist auf macOS
  begrenzt (Vision-Framework); die Qualität hängt vom Scan ab.
- Die Suche extrahiert Texte bei jedem Suchlauf (OCR-Ergebnisse sind
  gecacht) – bei sehr vielen Dokumenten könnte ein echter Index
  (z. B. SQLite FTS) sinnvoll werden.
- Die KI-Kategorisierung ist optional und ohne API-Key deaktiviert;
  sie ersetzt nicht die manuelle Kontrolle (Vorschlag + Klick).
- Die iCloud-Anbindung ist nur als konfigurierbarer Speicherpfad
  vorbereitet, nicht aktiviert.
- Test-PDFs sind bewusst simpel aufgebaut (einfacher Text, eine Seite).

## Sicherheit

- Server lauscht ausschließlich auf `127.0.0.1`.
- Ausschließlich PDF-Dateien in den bekannten Kategorieordnern werden
  behandelt; Pfadangaben werden validiert (kein `..`, keine absoluten
  Pfade, Symlink-Schutz).
- Beim Verschieben wird niemals eine vorhandene Zieldatei überschrieben
  und nichts gelöscht.
- Keine externen Dienste, kein Tracking, keine Cloud-Schriftarten,
  keine CDNs.
