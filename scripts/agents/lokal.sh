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
# Permission levels (MNEMO_AGENT_STUFE, default "sandbox"):
#   sandbox  no network at all (only the Ollama gate).
#   netz     additionally the home network -- but NOT this server itself (its
#            services: Home Assistant, Job/Ask API, ...), not localhost (Qdrant)
#            and not the Internet. For finding and talking to devices such as an
#            ESP32 (flashing was removed with the page "ESP flashen", ADR-0169).
# The autonomy mode does not widen anything.
#
# Own project instead of a repository copy (MNEMO_AGENT_PROJEKT=<name>, 2026-12-12):
#   the agent works in /srv/mnemo-ki/ausgabe/<name> -- a folder only for that
#   project, which may be served read-only (e.g. by Caddy). Its own git history
#   records every run; no patch, nothing touches /Mnemosyneum. Files the agent
#   cannot fetch itself (no network) are put there beforehand.
# MNEMO_AGENT_SCHRITTE=<n> raises the step limit for larger briefs (default 40).
# MNEMO_AGENT_MODELL=<name> picks another model of the coding instance (e.g. qwen2.5-coder:32b).
# MNEMO_AGENT_OLLAMA=<port> sends the gate to another Ollama on 127.0.0.1 for this run
#   (e.g. a temporary instance on both GPUs for a larger model; lokal_proxy.py).
# MNEMO_AGENT_KONTEXT=<tokens> sets num_ctx (default 32768; qwen2.5-coder:32b on the L4: 8192 fully on the GPU, 12288 with 4 % on the CPU).
#   After a project run, lokal.sh itself runs the project's tests in the sandbox
#   (test/*.test.mjs|js with node, or "npm test" if package.json has one) and
#   writes the result into the log -- instead of trusting the model's summary.
#   Only after a regular end and with green tests the folder is published (no tests:
#   only with MNEMO_AGENT_OHNE_TESTS=1), without .git, to
#   /srv/mnemo-ki/veroeffentlicht/<name>; that copy is what Caddy serves, so
#   visitors never see half-finished intermediate states.
# Acceptance tests from the client (scripts/agents/abnahme/<name>/, 2026-12-12):
#   copied root-owned to /srv/mnemo-ki/abnahme/<name> (the agent cannot change
#   them) and, for reading, to <project>/abnahme/. The agent's finish and the
#   check below run that root-owned abnahme.test.mjs; publishing needs it green.
#   Node runs with --experimental-global-webcrypto (Node 18: globalThis.crypto
#   as in the browser). The published folder also gets <name>.zip.
# =============================================================================
set -euo pipefail

# --- Configuration -----------------------------------------------------------
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
AGENT_USER="mnemo-ki"
BASE="/srv/mnemo-ki"
OUT="$REPO/generated/agent"
RUNTIME_MAX="2h"   # a run that hangs is stopped by systemd
MEMORY_MAX="4G"    # the model runs in Ollama; the agent itself needs little
STUFE="${MNEMO_AGENT_STUFE:-sandbox}"
PROJEKT="${MNEMO_AGENT_PROJEKT:-}"
SCHRITTE="${MNEMO_AGENT_SCHRITTE:-40}"
# Model override (default in lokal_agent.py: qwen3-coder:30b). Only names of models the
# coding instance already has; the gate passes /api/chat only, nothing is pulled.
MODELL="${MNEMO_AGENT_MODELL:-}"
[[ -z "$MODELL" || "$MODELL" =~ ^[a-z0-9._:-]+$ ]] || { echo "lokal.sh: ungültiger Modellname" >&2; exit 1; }
KONTEXT="${MNEMO_AGENT_KONTEXT:-}"
# Parallel parts of the Projektwerkstatt (2026-12-13): a part runs in its own copy
# "<projekt>--<teil>" with the acceptance of the project (MNEMO_AGENT_ABNAHME_VON),
# is not published by itself (MNEMO_AGENT_NICHT_VEROEFFENTLICHEN=1), and on the chat
# GPU releases the model quickly (MNEMO_AGENT_HALTEN, Ollama keep_alive, e.g. "1m").
ABNAHME_VON="${MNEMO_AGENT_ABNAHME_VON:-${MNEMO_AGENT_PROJEKT:-}}"
NICHT_VEROEFFENTLICHEN="${MNEMO_AGENT_NICHT_VEROEFFENTLICHEN:-0}"
HALTEN="${MNEMO_AGENT_HALTEN:-}"
[[ -z "$HALTEN" || "$HALTEN" =~ ^[0-9]+[smh]$ ]] || { echo "lokal.sh: MNEMO_AGENT_HALTEN wie 1m" >&2; exit 1; }
case "$ABNAHME_VON" in ""|[a-z0-9]*) ;; *) echo "lokal.sh: ungültiger Abnahme-Name" >&2; exit 1 ;; esac
case "$ABNAHME_VON" in */*|*..*) echo "lokal.sh: ungültiger Abnahme-Name" >&2; exit 1 ;; esac
[[ -z "$KONTEXT" || "$KONTEXT" =~ ^[0-9]+$ ]] || { echo "lokal.sh: MNEMO_AGENT_KONTEXT muss eine Zahl sein" >&2; exit 1; }
ABNAHME=""   # set in project mode when the client gave acceptance tests
# Partial brief: finish only needs the acceptance tests whose name matches this
# (node --test-name-pattern); publishing still needs ALL of them green.
MUSTER="${MNEMO_AGENT_ABNAHME_MUSTER:-}"; MUSTER_TEIL=""
case "$PROJEKT" in ""|[a-z0-9]*) ;; *) echo "lokal.sh: ungültiger Projektname" >&2; exit 1 ;; esac
case "$PROJEKT" in */*|*..*) echo "lokal.sh: ungültiger Projektname" >&2; exit 1 ;; esac
[[ "$SCHRITTE" =~ ^[0-9]+$ ]] || { echo "lokal.sh: MNEMO_AGENT_SCHRITTE muss eine Zahl sein" >&2; exit 1; }
case "$STUFE" in sandbox|netz) ;; *) echo "lokal.sh: unbekannte Stufe '$STUFE' (sandbox|netz)" >&2; exit 1 ;; esac

die() { echo "lokal.sh: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "muss als root laufen (startet die Sandbox)"
id "$AGENT_USER" >/dev/null 2>&1 || die "Benutzer $AGENT_USER fehlt -- Installer ausführen (Schritt lokaler Agent)"
[ -d "$BASE" ] || die "$BASE fehlt -- Installer ausführen"
UID_AGENT="$(id -u "$AGENT_USER")"

# Network properties per level. "netz": the home subnet minus this server's
# own address, as CIDR blocks -- systemd lets an IPAddressAllow match win over
# IPAddressDeny, so the server can't simply be denied inside an allowed /24.
net_props() {
  if [ "$STUFE" = sandbox ]; then echo "-p PrivateNetwork=yes"; return; fi
  local cidr ip
  cidr="$(ip -4 -o addr show "$(ip -4 route show default | awk '{print $5; exit}')" | awk '{print $4; exit}')"
  ip="${cidr%/*}"
  echo "-p IPAddressDeny=any -p Environment=MNEMO_AGENT_NETZ=$cidr"
  python3 -c "import ipaddress,sys; n=ipaddress.ip_network(sys.argv[1],strict=False); h=ipaddress.ip_network(sys.argv[2]+'/32')
for b in n.address_exclude(h): print('-p IPAddressAllow='+str(b))" "$cidr" "$ip"
}

# --- Hardened transient unit -------------------------------------------------
# Everything the agent (and every command it runs) may see. TemporaryFileSystem
# hides all of /srv (data disks) and BindPaths puts back only its own folder.
sandbox() {
  # $(net_props) stays unquoted on purpose: it yields several "-p Key=Value"
  # arguments (or none) that must arrive as separate words.
  # shellcheck disable=SC2046
  systemd-run --quiet --collect --wait --pipe \
    -p User="$AGENT_USER" -p Group="$AGENT_USER" \
    $(net_props) -p PrivateTmp=yes -p PrivateDevices=yes \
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
  GW="$(ip -4 route show default | awk '{print $3; exit}')"
  HOSTIP="$(ip -4 route get "$GW" | awk '{for(i=1;i<=NF;i++) if($i=="src") print $(i+1)}')"
  echo "Stufe: $STUFE"
  sandbox python3 - "$SOCK" "$REPO" "$STUFE" "$GW" "$HOSTIP" <<'PY'
import os, socket, sys
sock, repo, stufe, gw, hostip = sys.argv[1:6]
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
expect(False, "dieser Server über das Netz (" + hostip + ":8123, Home Assistant)", lambda: socket.create_connection((hostip, 8123), timeout=3))
expect(stufe == "netz", "Gerät im Heimnetz (Router " + gw + ":80)", lambda: socket.create_connection((gw, 80), timeout=3))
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
TS="$(date +%Y%m%d-%H%M%S)-$$"   # with the PID: parallel runs may start in the same second
mkdir -p "$OUT"
install_code
install -o "$AGENT_USER" -g "$AGENT_USER" -m 0600 "$BRIEF" "$BASE/auftrag-$TS.md"

if [ -n "$PROJEKT" ]; then
  # 1. (project) The project folder, created on first use, with its own history.
  WS="$BASE/ausgabe/$PROJEKT"
  HEAD_SHA="projekt-$PROJEKT"
  install -d -o "$AGENT_USER" -g "$AGENT_USER" -m 0755 "$BASE/ausgabe" "$WS"
  chown -R "$AGENT_USER:$AGENT_USER" "$WS"
  # Acceptance tests: the root-owned copy is the one that counts.
  ABNAHME=""
  if [ -f "$REPO/scripts/agents/abnahme/$ABNAHME_VON/abnahme.test.mjs" ]; then
    install -d -o root -g root -m 0755 "$BASE/abnahme" "$BASE/abnahme/$PROJEKT"
    install -o root -g root -m 0644 "$REPO/scripts/agents/abnahme/$ABNAHME_VON"/* "$BASE/abnahme/$PROJEKT/"
    install -d -o "$AGENT_USER" -g "$AGENT_USER" -m 0755 "$WS/abnahme"
    install -o "$AGENT_USER" -g "$AGENT_USER" -m 0644 "$REPO/scripts/agents/abnahme/$ABNAHME_VON"/* "$WS/abnahme/"
    ABNAHME="$BASE/abnahme/$PROJEKT/abnahme.test.mjs"
  fi
  sandbox --working-directory="$WS" bash -c \
    '[ -d .git ] || git init -q -b main; git add -A; git commit -q --allow-empty -m "Stand vor Lauf '"$TS"'"'
  # Partial brief: acceptance cases that are green BEFORE the run must stay green.
  # Lauf 8 (2026-12-13) had pattern "Modus A" only, and the model broke parseCsr on the
  # way (6/6 -> 1/6) while finish only looked at Modus A. So the pattern given to finish
  # and to the check below is widened by the exact names of the cases already passing.
  if [ -n "$ABNAHME" ] && [ -n "$MUSTER" ]; then
    GRUEN=$(sandbox --working-directory="$WS" timeout 300 node --experimental-global-webcrypto --test \
              --test-reporter=tap "$ABNAHME" 2>/dev/null | python3 -c '
import re, sys
names = [m.group(1).strip() for m in (re.match(r"^ok \d+ - (.*?)( # .*)?$", l.rstrip("\n")) for l in sys.stdin)
         if m and not re.match(r" # (SKIP|TODO)", m.group(2) or "", re.I)]
esc = lambda s: re.sub(r"([\\^$.*+?()\[\]{}|/])", r"\\\1", s)
print("|".join("^" + esc(n) + "$" for n in names))
print("\n".join(names), file=sys.stderr)' 2>"$OUT/gruen-$TS.txt"; exit 0)
    if [ -n "$GRUEN" ]; then
      MUSTER_TEIL="$MUSTER"; MUSTER="(?:$MUSTER)|$GRUEN"
      echo "lokal.sh: schon grün und mitgeprüft: $(wc -l < "$OUT/gruen-$TS.txt") Abnahmefälle"
      { echo; echo "## Schon grün -- muss grün bleiben"; echo
        echo "Diese Abnahmefälle bestehen schon. finish wird erst angenommen, wenn sie weiter grün sind:"
        sed 's/^/- /' "$OUT/gruen-$TS.txt"; } >> "$BASE/auftrag-$TS.md"
    fi
    rm -f "$OUT/gruen-$TS.txt"
  fi
else
  # 1. Fresh copy of the committed state as its own small repo
  WS="$BASE/arbeit-$TS"
  HEAD_SHA="$(git -C "$REPO" rev-parse --short HEAD)"
  install -d -o "$AGENT_USER" -g "$AGENT_USER" -m 0700 "$WS"
  git -C "$REPO" archive HEAD | tar -x -C "$WS"
  chown -R "$AGENT_USER:$AGENT_USER" "$WS"
  sandbox --working-directory="$WS" bash -c \
    'git init -q -b main && git add -A && git commit -q -m "Basis '"$HEAD_SHA"'"'
fi

# 2./3. Gate and agent
SOCK="$BASE/ollama-$TS.sock"; start_gate "$SOCK"
echo "lokal.sh: Agent startet in $WS (Basis $HEAD_SHA, Modus $MODE, Stufe $STUFE)"
set +e
sandbox --working-directory="$WS" python3 "$BASE/bin/lokal_agent.py" \
  --brief "$BASE/auftrag-$TS.md" --workspace "$WS" --socket "$SOCK" --max-steps "$SCHRITTE" \
  ${PROJEKT:+--projekt "$PROJEKT"} ${ABNAHME:+--abnahme "$ABNAHME"} ${MUSTER:+--abnahme-muster "$MUSTER"} ${MODELL:+--model "$MODELL"} ${KONTEXT:+--num-ctx "$KONTEXT"} ${HALTEN:+--keep-alive "$HALTEN"} | tee "$OUT/lokal-$TS.log"
RC=${PIPESTATUS[0]}
set -e

# 4. Result as a patch for review -- never applied automatically.
#    Project mode: the result already is the project folder; the patch only documents the run.
if [ -n "$PROJEKT" ]; then echo "lokal.sh: Ergebnis im Projektordner $WS"; fi
sandbox --working-directory="$WS" git format-patch --stdout HEAD~1..HEAD > "$OUT/lokal-$TS.patch" 2>/dev/null || true
if [ -s "$OUT/lokal-$TS.patch" ]; then
  echo "lokal.sh: Änderungen zur Prüfung: $OUT/lokal-$TS.patch"
  echo "          übernehmen: git -C $REPO apply --3way $OUT/lokal-$TS.patch"
else
  rm -f "$OUT/lokal-$TS.patch"; echo "lokal.sh: keine Änderungen"
fi

# 5./6. Project mode: own test run, then publish the tested state.
if [ -n "$PROJEKT" ]; then
  LIVE="$BASE/veroeffentlicht/$PROJEKT"
  TEST_RC=0
  if [ -n "$ABNAHME" ]; then
    # Fresh root-owned copy right before the check: /srv/mnemo-ki belongs to the agent
    # user, so during the run it could have renamed or replaced $BASE/abnahme (the files
    # are read-only, the directory entry is not). The check must use the client's version.
    # Only this run's folder: a parallel run uses $BASE/abnahme/<its name>. The parent is
    # recreated only if it is not a root-owned real directory (tampered).
    if [ -L "$BASE/abnahme" ] || [ "$(stat -c %u "$BASE/abnahme" 2>/dev/null)" != 0 ]; then rm -rf "$BASE/abnahme"; fi
    rm -rf "$BASE/abnahme/$PROJEKT"
    install -d -o root -g root -m 0755 "$BASE/abnahme" "$BASE/abnahme/$PROJEKT"
    install -o root -g root -m 0644 "$REPO/scripts/agents/abnahme/$ABNAHME_VON"/* "$BASE/abnahme/$PROJEKT/"
  fi
  {
    echo "=== Prüfung durch lokal.sh (nicht durch das Modell) ==="
    if [ -n "$ABNAHME" ]; then
      # The client's acceptance tests decide; node:test sets the exit code.
      echo "--- Abnahme: node --test ${ABNAHME}"
      sandbox --working-directory="$WS" timeout 300 node --experimental-global-webcrypto --test "$ABNAHME" 2>&1 || TEST_RC=1
      if [ -n "$MUSTER" ]; then
        # Partial brief: report its own part separately (informational, publishing needs all).
        if sandbox --working-directory="$WS" timeout 300 node --experimental-global-webcrypto --test \
             --test-name-pattern="$MUSTER" "$ABNAHME" >/dev/null 2>&1; then
          echo "Teilauftrag (${MUSTER_TEIL:-$MUSTER}, dazu schon Grünes): grün"
        else
          echo "Teilauftrag (${MUSTER_TEIL:-$MUSTER}, dazu schon Grünes): NICHT grün"
        fi
      fi
    fi
    shopt -s nullglob
    tests=("$WS"/test/*.test.mjs "$WS"/test/*.test.js)
    if [ ${#tests[@]} -gt 0 ]; then
      for t in "${tests[@]}"; do
        echo "--- node ${t#"$WS"/}"
        # Exit code AND output: the agent's own test of 2026-12-12 printed "✗ Fehler ..."
        # but exited with 0, and the broken state was published.
        aus=$(sandbox --working-directory="$WS" timeout 300 node --experimental-global-webcrypto "$t" 2>&1) || TEST_RC=1
        printf '%s\n' "$aus"
        if printf '%s\n' "$aus" | grep -qE '✗|❌|FAIL|not ok|AssertionError|Error:'; then
          echo "(Fehlermeldung in der Ausgabe -- zählt als fehlgeschlagen)"; TEST_RC=1
        fi
      done
    elif [ -f "$WS/package.json" ] && grep -q '"test"' "$WS/package.json"; then
      echo "--- npm test"
      sandbox --working-directory="$WS" timeout 300 npm test --silent || TEST_RC=1
    else
      # Without tests nothing proves the result -- not published unless explicitly allowed.
      # The acceptance test (if any) is the proof; otherwise none is allowed only on request.
      if [ -n "$ABNAHME" ]; then echo "keine eigenen Tests (Abnahme zählt)"
      elif [ "${MNEMO_AGENT_OHNE_TESTS:-0}" = 1 ]; then echo "keine Tests gefunden (erlaubt)"; else echo "keine Tests gefunden"; TEST_RC=1; fi
    fi
    echo "Tests: $([ "$TEST_RC" = 0 ] && echo bestanden || echo FEHLGESCHLAGEN)"
  } 2>&1 | tee -a "$OUT/lokal-$TS.log"
  TEST_RC=$(tail -1 "$OUT/lokal-$TS.log" | grep -q bestanden && echo 0 || echo 1)
  if [ "$NICHT_VEROEFFENTLICHEN" = 1 ]; then
    echo "lokal.sh: Teil-Lauf -- Veröffentlichung macht die Projektwerkstatt" | tee -a "$OUT/lokal-$TS.log"
  elif [ "$RC" != 0 ]; then
    echo "lokal.sh: Lauf nicht regulär beendet (rc=$RC) -- nichts veröffentlicht" | tee -a "$OUT/lokal-$TS.log"
  elif [ "$TEST_RC" = 0 ]; then
    install -d -m 0755 "$BASE/veroeffentlicht" "$LIVE"
    # --no-links: the agent writes this folder; a symlink in it (e.g. to
    # /etc/caddy/lokal with the basic_auth hash) would be followed by Caddy.
    rsync -a --no-links --delete --exclude .git --exclude abnahme --exclude "$PROJEKT.zip" "$WS/" "$LIVE/"
    # The whole published project as one download, built here rather than by the model.
    (cd "$LIVE" && python3 - "$PROJEKT" <<'PY'
import os, sys, zipfile
name = sys.argv[1]
with zipfile.ZipFile(f"{name}.zip.tmp", "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk("."):
        dirs.sort()
        for f in sorted(files):
            p = os.path.normpath(os.path.join(root, f))
            if not p.startswith(name + ".zip"):
                z.write(p, os.path.join(name, p))
os.replace(f"{name}.zip.tmp", f"{name}.zip")
PY
    )
    echo "lokal.sh: veröffentlicht nach $LIVE (mit $PROJEKT.zip)" | tee -a "$OUT/lokal-$TS.log"
  else
    echo "lokal.sh: Tests nicht grün -- nichts veröffentlicht, $LIVE bleibt beim alten Stand" | tee -a "$OUT/lokal-$TS.log"
    [ "$RC" = 0 ] && RC=1
  fi
fi

exit "$RC"
