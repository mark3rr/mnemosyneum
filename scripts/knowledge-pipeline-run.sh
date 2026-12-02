#!/usr/bin/env bash
# Run the knowledge pipeline in batches (ADR-0082).
#
# The Pipeline Controller processes at most MAX_BATCH sources per run
# (see filter node). This script calls it until no
# source is pending any more or a run makes no more progress (then
# something is fundamentally wrong). Failed sources are marked with
# last_error in knowledge/sources/ and are retried on the next call.
# After every batch the Qdrant index is
# updated, so results are searchable already during a long
# run.
#
# Usage: scripts/knowledge-pipeline-run.sh [max_runs]   (default 500)
set -u
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MAX_RUNS="${1:-500}"

# Only one pipeline at a time (chat import, "Wissen per URL" and
# `mnemo wiki publish` trigger it independently of each other). A second
# call waits and afterwards processes whatever is still open then.
exec 9>/run/lock/mnemo-knowledge-pipeline.lock
if ! flock -n 9; then
  echo "[pipeline-run] $(date -Is) andere Pipeline läuft -- warte ..."
  flock 9
fi
# New files under knowledge/ often belong to root; the controller container
# runs as uid 1000 and must write status back (see scripts/mnemo).
chown -R 1000:1000 "$REPO_ROOT/knowledge" 2>/dev/null || true

pending() {
  # Same rule as phases 1-3 of the controller: active, content under docs/
  # present, checksum differs from last_known_checksum.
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

# Progress = number of open sources WITHOUT last_error ("fresh"). A
# failed source gets last_error and no longer counts as fresh;
# it is retried on the script's next call (sorted to the back).
read -r total before < <(pending)
echo "[pipeline-run] $(date -Is) start: $total offen, davon $before frisch"
for ((run = 1; run <= MAX_RUNS; run++)); do
  [ "$before" -eq 0 ] && break
  # --add-host: the YouTube curator calls the host transcript service
  # (mnemo-transkript.service) at host.docker.internal:5072. This
  # one-off container is not the compose n8n, so the host name must be
  # set explicitly here (the compose file's extra_hosts only applies to
  # the permanent n8n container, not to `docker run`). Sprint 040.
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
  # ADR-0106: carry the private tag from private topics over to new sources/objects,
  # then index ALL collections (health has lived in "health" since
  # ADR-0106, no longer in "it").
  python3 "$REPO_ROOT/scripts/privat-sync.py" | tail -1
  # ADR-0140: new private/personal objects never become trackable in git
  python3 "$REPO_ROOT/scripts/privat-git.py" | tail -1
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
