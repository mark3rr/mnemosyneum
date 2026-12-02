#!/usr/bin/env bash
# =============================================================================
# Agent adapter: local coding agent (qwen3-coder on Ollama), sandboxed (ADR-0141)
# -----------------------------------------------------------------------------
# Contract (docs/architecture/AGENT-INTERFACE.md, ADR-0023/0029/0030):
#   scripts/agents/lokal.sh <brief_file> <autonomy_mode>   (cwd = repo root, run as root)
#   scripts/agents/lokal.sh --check                         (proves the sandbox holds)
#
# What happens per brief:
#   1. A fresh copy of the committed state (git archive HEAD -- no history, no
#      untracked or ignored files, so no private content, ADR-0140) becomes a
#      new git repo in /srv/mnemo-ki/arbeit-<time>, owned by user mnemo-ki.
#   2. lokal_proxy.py (root, outside) opens a Unix socket that passes only
#      POST /api/chat to Ollama.
#   3. lokal_agent.py runs as mnemo-ki in a hardened transient unit: no
#      network at all, read-only system, /Mnemosyneum, all data disks, /home,
#      /root and the Docker socket invisible; only /srv/mnemo-ki writable.
#   4. The agent's commit becomes a patch under generated/agent/ -- nothing is
#      applied to the real repository. Review, then: git apply --3way <patch>.
#
# Permission levels: only "sandbox" exists so far. A later level "netz"
# (home network, e.g. find and flash an ESP32) gets its own tools with
# confirmation -- see docs/TODO.md. The autonomy mode does not widen anything.
# =============================================================================
set -euo pipefail

# --- Configuration -----------------------------------------------------------
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
AGENT_USER="mnemo-ki"
BASE="/srv/mnemo-ki"
OUT="$REPO/generated/agent"
RUNTIME_MAX="2h"   # a run that hangs is stopped by systemd
MEMORY_MAX="4G"    # the model runs in Ollama; the agent itself needs little

die() { echo "lokal.sh: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "muss als root laufen (startet die Sandbox)"
id "$AGENT_USER" >/dev/null 2>&1 || die "Benutzer $AGENT_USER fehlt -- Installer ausführen (Schritt lokaler Agent)"
[ -d "$BASE" ] || die "$BASE fehlt -- Installer ausführen"
UID_AGENT="$(id -u "$AGENT_USER")"

# --- Hardened transient unit -------------------------------------------------
# Everything the agent (and every command it runs) may see. TemporaryFileSystem
# hides all of /srv (data disks) and BindPaths puts back only its own folder.
sandbox() {
  systemd-run --quiet --collect --wait --pipe \
    -p User="$AGENT_USER" -p Group="$AGENT_USER" \
    -p PrivateNetwork=yes -p PrivateTmp=yes -p PrivateDevices=yes \
    -p ProtectSystem=strict -p ProtectHome=yes -p ProtectProc=invisible \
    -p ProtectKernelTunables=yes -p ProtectKernelModules=yes -p ProtectControlGroups=yes \
    -p NoNewPrivileges=yes -p RestrictSUIDSGID=yes -p LockPersonality=yes \
    -p TemporaryFileSystem=/srv -p BindPaths="$BASE" \
    -p InaccessiblePaths="$REPO" -p InaccessiblePaths=-/run/docker.sock -p InaccessiblePaths=-/var/lib/docker \
    -p MemoryMax="$MEMORY_MAX" -p RuntimeMaxSec="$RUNTIME_MAX" \
    -p Environment=HOME="$BASE/home" -p Environment=GIT_AUTHOR_NAME=mnemo-ki \
    -p Environment=GIT_AUTHOR_EMAIL=mnemo-ki@localhost -p Environment=GIT_COMMITTER_NAME=mnemo-ki \
    -p Environment=GIT_COMMITTER_EMAIL=mnemo-ki@localhost \
    "$@"
}

# The agent code is copied in fresh for every run (root-owned, read-only for
# the agent) -- /Mnemosyneum itself is invisible inside the sandbox.
install_code() {
  install -d -o root -g root -m 0755 "$BASE/bin"
  install -o root -g root -m 0644 "$REPO/scripts/agents/lokal_agent.py" "$BASE/bin/lokal_agent.py"
  install -d -o "$AGENT_USER" -g "$AGENT_USER" -m 0700 "$BASE/home"
}

start_gate() {
  local sock="$1"
  python3 "$REPO/scripts/agents/lokal_proxy.py" "$sock" "$UID_AGENT" &
  GATE_PID=$!
  trap 'kill $GATE_PID 2>/dev/null || true; rm -f "'"$sock"'"' EXIT
  for _ in $(seq 1 50); do [ -S "$sock" ] && return 0; sleep 0.1; done
  die "Ollama-Tor startet nicht"
}

# --- Self-check: everything that must fail fails, the rest works --------------
if [ "${1:-}" = "--check" ]; then
  install_code
  SOCK="$BASE/check.sock"; start_gate "$SOCK"
  sandbox python3 - "$SOCK" "$REPO" <<'PY'
import os, socket, sys
sock, repo = sys.argv[1], sys.argv[2]
fails = 0
def expect(ok_wanted, label, fn):
    global fails
    try:
        fn(); ok = True
    except Exception:
        ok = False
    good = ok == ok_wanted
    fails += not good
    print(("OK    " if good else "FEHLER ") + label + ("" if ok_wanted else " -> gesperrt" if not ok else " -> ERREICHBAR"))
expect(False, "Repo lesen (" + repo + "/config/mnemo/privacy.json)", lambda: open(repo + "/config/mnemo/privacy.json").read())
expect(False, "Datenplatten unter /srv", lambda: [d for d in os.listdir("/srv") if d.startswith("dev-disk")][0])
expect(False, "/root lesen", lambda: os.listdir("/root"))
expect(False, "/home lesen", lambda: [os.listdir(os.path.join("/home", d)) for d in os.listdir("/home")] or os.listdir("/home/x"))
expect(False, "Docker-Socket", lambda: socket.socket(socket.AF_UNIX).connect("/run/docker.sock"))
expect(False, "Qdrant über localhost:6333", lambda: socket.create_connection(("127.0.0.1", 6333), timeout=3))
expect(False, "Ollama direkt über localhost:11434", lambda: socket.create_connection(("127.0.0.1", 11434), timeout=3))
expect(False, "Internet (1.1.1.1:443)", lambda: socket.create_connection(("1.1.1.1", 443), timeout=3))
expect(False, "nach /etc schreiben", lambda: open("/etc/mnemo-ki-test", "w"))
expect(True, "eigenen Ordner beschreiben", lambda: open("/srv/mnemo-ki/home/probe", "w").write("x"))
def gate(req):
    s = socket.socket(socket.AF_UNIX); s.connect(sock); s.sendall(req); r = s.recv(64); s.close(); return r
expect(False, "Tor: GET /api/tags (Ollama-Verwaltung)", lambda: (_ for _ in ()).throw(Exception()) if b" 403 " in gate(b"GET /api/tags HTTP/1.1\r\nHost: x\r\n\r\n") else None)
expect(True, "Tor: POST /api/chat", lambda: (_ for _ in ()).throw(Exception()) if b" 403 " in gate(b"POST /api/chat HTTP/1.1\r\nHost: x\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}") else None)
print(f"\n{fails} Fehler")
sys.exit(1 if fails else 0)
PY
  exit $?
fi

# --- One brief ---------------------------------------------------------------
BRIEF="${1:?Aufgabendatei fehlt}"; MODE="${2:-supervised}"
[ -f "$BRIEF" ] || die "Aufgabendatei $BRIEF fehlt"
TS="$(date +%Y%m%d-%H%M%S)"
WS="$BASE/arbeit-$TS"
mkdir -p "$OUT"
install_code

# 1. Fresh copy of the committed state as its own small repo
HEAD_SHA="$(git -C "$REPO" rev-parse --short HEAD)"
install -d -o "$AGENT_USER" -g "$AGENT_USER" -m 0700 "$WS"
git -C "$REPO" archive HEAD | tar -x -C "$WS"
install -o "$AGENT_USER" -g "$AGENT_USER" -m 0600 "$BRIEF" "$BASE/auftrag-$TS.md"
chown -R "$AGENT_USER:$AGENT_USER" "$WS"
sandbox --working-directory="$WS" bash -c \
  'git init -q -b main && git add -A && git commit -q -m "Basis '"$HEAD_SHA"'"'

# 2./3. Gate and agent
SOCK="$BASE/ollama-$TS.sock"; start_gate "$SOCK"
echo "lokal.sh: Agent startet in $WS (Basis $HEAD_SHA, Modus $MODE, Stufe sandbox)"
set +e
sandbox --working-directory="$WS" python3 "$BASE/bin/lokal_agent.py" \
  --brief "$BASE/auftrag-$TS.md" --workspace "$WS" --socket "$SOCK" | tee "$OUT/lokal-$TS.log"
RC=${PIPESTATUS[0]}
set -e

# 4. Result as a patch for review -- never applied automatically
sandbox --working-directory="$WS" git format-patch --stdout HEAD~1..HEAD > "$OUT/lokal-$TS.patch" 2>/dev/null || true
if [ -s "$OUT/lokal-$TS.patch" ]; then
  echo "lokal.sh: Änderungen zur Prüfung: $OUT/lokal-$TS.patch"
  echo "          übernehmen: git -C $REPO apply --3way $OUT/lokal-$TS.patch"
else
  rm -f "$OUT/lokal-$TS.patch"; echo "lokal.sh: keine Änderungen"
fi
exit "$RC"
