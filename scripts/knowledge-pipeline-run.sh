#!/usr/bin/env bash
# Wissenspipeline in Paketen laufen lassen (ADR-0082).
#
# Der Pipeline Controller verarbeitet pro Lauf hoechstens MAX_BATCH Quellen
# (siehe Filter-Knoten). Dieses Skript ruft ihn so lange auf, bis keine
# Quelle mehr ansteht oder ein Lauf keinen Fortschritt mehr bringt (dann
# laeuft etwas grundsaetzlich schief). Gescheiterte Quellen stehen mit
# last_error in knowledge/sources/ und werden beim naechsten Aufruf erneut
# versucht. Nach jedem Paket wird der Qdrant-Index
# nachgezogen, damit Ergebnisse schon waehrend eines langen Laufs
# durchsuchbar sind.
#
# Usage: scripts/knowledge-pipeline-run.sh [max_runs]   (Standard 500)
set -u
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MAX_RUNS="${1:-500}"

# Nur eine Pipeline gleichzeitig (Chat-Import, "Wissen per URL" und
# `mnemo wiki publish` stossen sie unabhaengig voneinander an). Ein zweiter
# Aufruf wartet und arbeitet danach ab, was dann noch offen ist.
exec 9>/run/lock/mnemo-knowledge-pipeline.lock
if ! flock -n 9; then
  echo "[pipeline-run] $(date -Is) andere Pipeline läuft -- warte ..."
  flock 9
fi
# Neue Dateien unter knowledge/ gehoeren oft root; der Controller-Container
# laeuft als uid 1000 und muss Status zurueckschreiben (siehe scripts/mnemo).
chown -R 1000:1000 "$REPO_ROOT/knowledge" 2>/dev/null || true

pending() {
  # Gleiche Regel wie Phase 1-3 des Controllers: aktiv, Inhalt unter docs/
  # vorhanden, Pruefsumme weicht von last_known_checksum ab.
  python3 - "$REPO_ROOT" <<'EOF'
import hashlib, json, sys
from pathlib import Path
root = Path(sys.argv[1]); n = fresh = 0
for f in (root / "knowledge" / "sources").glob("*.json"):
    try:
        s = json.loads(f.read_text())
    except (OSError, json.JSONDecodeError):
        continue
    uri = s.get("uri") or ""
    if not s.get("active") or not uri.startswith("docs/"):
        continue
    p = root / uri
    if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() != s.get("last_known_checksum"):
        n += 1
        fresh += not s.get("last_error")
print(n, fresh)
EOF
}

# Fortschritt = Zahl der offenen Quellen OHNE last_error ("frisch"). Eine
# gescheiterte Quelle bekommt last_error und zaehlt nicht mehr als frisch;
# sie wird beim naechsten Aufruf des Skripts erneut versucht (sortiert hinten).
read -r total before < <(pending)
echo "[pipeline-run] $(date -Is) start: $total offen, davon $before frisch"
for ((run = 1; run <= MAX_RUNS; run++)); do
  [ "$before" -eq 0 ] && break
  # --add-host: Der YouTube-Curator ruft den Host-Transkript-Dienst
  # (mnemo-transkript.service) unter host.docker.internal:5072 auf. Dieser
  # Einmal-Container ist nicht der Compose-n8n, darum muss der Hostname hier
  # explizit gesetzt werden (das extra_hosts der Compose-Datei greift nur fuer
  # den dauerhaften n8n-Container, nicht fuer `docker run`). Sprint 040.
  docker run --rm --network ai-network \
    --add-host host.docker.internal:host-gateway \
    -v "$REPO_ROOT/services/ki/n8n/data:/home/node/.n8n" \
    -v "$REPO_ROOT/docs:/home/node/.n8n-files/docs:ro" \
    -v "$REPO_ROOT/knowledge:/home/node/knowledge" \
    -v "$REPO_ROOT/generated:/home/node/generated" \
    -e NODE_FUNCTION_ALLOW_BUILTIN=crypto,fs,path \
    n8nio/n8n:latest execute --id=knowledgePipelineController --rawOutput 2>&1 \
    | grep -E '^\[Pipeline\] \[(filter|7-|8-|14-)|Execution was NOT successful|Error' || true
  echo "--- Qdrant-Indexierung (Lauf $run) ---"
  # ADR-0106: Privat-Tag aus privaten Themen in neue Quellen/Objekte
  # uebertragen, dann ALLE Sammlungen indexieren (Gesundheit liegt seit
  # ADR-0106 in "health", nicht mehr in "it").
  python3 "$REPO_ROOT/scripts/privat-sync.py" | tail -1
  python3 "$REPO_ROOT/scripts/rag/cli.py" index 2>/dev/null | grep -vc '^$' | sed 's/^/Index-Zeilen: /'
  read -r total after < <(pending)
  echo "[pipeline-run] $(date -Is) Lauf $run: $total offen, davon $after frisch"
  if [ "$after" -ge "$before" ]; then
    echo "[pipeline-run] kein Fortschritt -- Abbruch (Controller-Fehler? siehe Ausgabe oben)"
    break
  fi
  before="$after"
done
echo "[pipeline-run] $(date -Is) fertig"
