#!/bin/sh
# Prepara l'ambiente (la prima volta) e avvia HomeGrid su http://127.0.0.1:8000
set -e
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
PY=.venv.nosync/bin/python
if [ ! -x "$PY" ]; then
  /usr/bin/python3 -m venv .venv.nosync
fi
"$PY" -W ignore -c "import ikea_api, brotli, requests" 2>/dev/null || "$PY" -m pip install -r requirements.txt
[ -f data/catalog.ikea.json ] || "$PY" -m homegrid fetch || echo "Catalogo IKEA non scaricato: uso quello di prova."
exec "$PY" -m homegrid serve "$@"
