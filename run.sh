#!/bin/bash
# Startet die papierkram-App lokal auf http://127.0.0.1:8000
#
# Netzwerk-Zugriff (z. B. ueber WireGuard vom Handy):
#   PAPERKRAM_HOST=192.168.178.44 PAPERKRAM_ACCESS_TOKEN='dein-code' ./run.sh
# Die App verweigert den Netzwerk-Start ohne gesetzten Zugangs-Token.
set -e
cd "$(dirname "$0")"

HOST="${PAPERKRAM_HOST:-127.0.0.1}"
PORT="${PAPERKRAM_PORT:-8000}"

if [ ! -d .venv ]; then
  echo "Virtuelle Umgebung fehlt. Bitte zuerst installieren:"
  echo "  python3 -m venv .venv"
  echo "  .venv/bin/pip install -r requirements.txt"
  exit 1
fi

# Sicherheitsregel: Zugriff aus dem Netz nur mit Zugangs-Token
if [ "$HOST" != "127.0.0.1" ] && [ "$HOST" != "localhost" ] && [ -z "$PAPERKRAM_ACCESS_TOKEN" ]; then
  echo "FEHLER: Fuer Netzwerk-Zugriff (Host: $HOST) muss PAPERKRAM_ACCESS_TOKEN gesetzt sein."
  echo "Die App hat sonst kein Login und waere fuer jedes Geraet im Netz offen."
  echo "Beispiel:"
  echo "  PAPERKRAM_HOST=$HOST PAPERKRAM_ACCESS_TOKEN='dein-geheimer-code' ./run.sh"
  exit 1
fi

exec .venv/bin/uvicorn app.main:app --host "$HOST" --port "$PORT"
