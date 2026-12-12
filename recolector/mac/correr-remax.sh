#!/bin/bash
# Corre el lector de REMAX en la Mac de Alberto (REMAX bloquea los servidores de GitHub).
# Lo lanza cada noche ~/Library/LaunchAgents/com.miquintave.remax.plist a la 1:30 a. m. hora Venezuela.
# Las claves (DATABASE_URL y R2_*) van en recolector/mac/.env, que NO se sube a GitHub.
set -u
CARPETA="$(cd "$(dirname "$0")/../.." && pwd)"
LOG="$CARPETA/recolector/mac/remax.log"
exec >>"$LOG" 2>&1
echo "===== $(date) ====="
cd "$CARPETA" || exit 1
git pull -q --ff-only origin main || echo "Aviso: no se pudo actualizar el código; sigo con el que hay"
set -a; source recolector/mac/.env; set +a
export R2_BUCKET="${R2_BUCKET:-miquintave-fotos}"
cd recolector || exit 1
/usr/bin/caffeinate -i "$CARPETA/.venv/bin/python" -m recolector --portal remax "$@"
echo "terminó con código $?"
# Deja solo las últimas ~5000 líneas del registro
tail -n 5000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
