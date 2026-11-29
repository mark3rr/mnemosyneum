#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- 3D aus Fotos einrichten (ADR-0119)
# -----------------------------------------------------------------------------
# Datei   : scripts/3d-aus-fotos/einrichten.sh
# Aufruf  : sudo scripts/3d-aus-fotos/einrichten.sh            # alles (idempotent)
#           sudo scripts/3d-aus-fotos/einrichten.sh --ohne-bau # Images nicht neu bauen
# Aufrufer: Installer, Phase "stacks" (scripts/install/mnemosyneum-install.sh)
# Abhängig: Docker mit Compose; NVIDIA-Container-Toolkit nur für GPU-Betrieb
#
# Schritte (jeder wird übersprungen, wenn schon erledigt):
#   1. Systembenutzer mnemo-3d (UID/GID 64030, keine Anmeldung, kein Home) --
#      dieselbe feste Nummer steht als "user:" in compose/ki/3d-aus-fotos.yml
#   2. Arbeitsbereich ${MNEMO_3D_DIR:-/var/lib/mnemo-3d}: auftraege/ (0700,
#      nur mnemo-3d) und modelle/ -- AUSSERHALB des Repos und aller Backups
#   3. Images bauen (Basis-Images per Digest gepinnt; dauert beim ersten Mal
#      lange: OpenMVS wird kompiliert, PyTorch ist mehrere GB groß)
#   4. Modellgewichte laden (Einmal-Dienst 3d-modelle, ca. 1,9 GB) -- die
#      Gewichte gehören nie ins Installationspaket
#   5. Arbeitsdienste starten (ohne Netzwerk)
#   6. Trivy-Kurzbericht der beiden Images (ADR-0112), falls trivy installiert
# =============================================================================
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
BASIS="${MNEMO_3D_DIR:-/var/lib/mnemo-3d}"
DIENST_ID=64030
COMPOSE_DATEI=compose/ki/3d-aus-fotos.yml
BAUEN=1
[ "${1:-}" = "--ohne-bau" ] && BAUEN=0

ok()   { echo "  ✓ $*"; }
info() { echo "  · $*"; }
fehler() { echo "  ✗ $*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || fehler "bitte mit sudo ausführen"
cd "$REPO"

# Ohne NVIDIA-GPU die CPU-Ergänzung anhängen (wie der Installer, ADR-0110)
DATEIEN=(-f "$COMPOSE_DATEI")
if ! { command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1 \
       && docker info 2>/dev/null | grep -q 'Runtimes:.*nvidia'; }; then
  DATEIEN+=(-f compose/ki/3d-aus-fotos.cpu.yml)
  info "keine nutzbare NVIDIA-GPU -- 'Schnell' rechnet auf dem Prozessor"
fi
dc() { docker compose -p ki "${DATEIEN[@]}" "$@"; }

# --- 1. Benutzer -------------------------------------------------------------
if ! getent passwd mnemo-3d >/dev/null; then
  if getent passwd "$DIENST_ID" >/dev/null || getent group "$DIENST_ID" >/dev/null; then
    fehler "UID/GID $DIENST_ID ist schon vergeben -- in compose/ki/3d-aus-fotos.yml und hier anpassen"
  fi
  groupadd --system --gid "$DIENST_ID" mnemo-3d
  useradd --system --uid "$DIENST_ID" --gid "$DIENST_ID" --no-create-home \
          --home-dir /nonexistent --shell /usr/sbin/nologin mnemo-3d
  ok "Systembenutzer mnemo-3d angelegt (UID $DIENST_ID)"
else
  [ "$(id -u mnemo-3d)" = "$DIENST_ID" ] || fehler "mnemo-3d hat nicht UID $DIENST_ID"
  ok "Systembenutzer mnemo-3d vorhanden"
fi

# --- 2. Arbeitsbereich -------------------------------------------------------
install -d -m 0755 -o root -g root "$BASIS"
install -d -m 0700 -o "$DIENST_ID" -g "$DIENST_ID" "$BASIS/auftraege"
install -d -m 0755 -o "$DIENST_ID" -g "$DIENST_ID" "$BASIS/modelle"
ok "Arbeitsbereich $BASIS (auftraege 0700, nur mnemo-3d)"

# --- 3. Images ---------------------------------------------------------------
if [ "$BAUEN" = 1 ] || ! docker image inspect mnemosyneum/3d-schnell:triposr-107cefd mnemosyneum/3d-genau:openmvs-2.3.0 >/dev/null 2>&1; then
  info "baue Images (beim ersten Mal 20-40 min) …"
  dc build 3d-schnell 3d-genau
  ok "Images gebaut"
else
  ok "Images vorhanden (--ohne-bau)"
fi

# --- 4. Modelle --------------------------------------------------------------
if [ -f "$BASIS/modelle/triposr/model.ckpt" ] && [ -f "$BASIS/modelle/u2net/u2net.onnx" ]; then
  ok "Modellgewichte vorhanden"
else
  info "lade Modellgewichte (ca. 1,9 GB) …"
  dc --profile einrichten run --rm 3d-modelle
  ok "Modellgewichte geladen"
fi

# --- 5. Dienste --------------------------------------------------------------
dc up -d 3d-schnell 3d-genau
ok "Dienste mnemo-3d-schnell und mnemo-3d-genau laufen (ohne Netzwerk)"

# --- 6. Trivy (nur Bericht) --------------------------------------------------
if command -v trivy >/dev/null; then
  for img in mnemosyneum/3d-schnell:triposr-107cefd mnemosyneum/3d-genau:openmvs-2.3.0; do
    zahlen=$(trivy image --quiet --scanners vuln --severity CRITICAL,HIGH --format json "$img" 2>/dev/null \
      | python3 -c 'import sys,json
d=json.load(sys.stdin); v=[x["Severity"] for r in d.get("Results",[]) for x in r.get("Vulnerabilities") or []]
print(f"{v.count(\"CRITICAL\")} kritisch / {v.count(\"HIGH\")} hoch")' 2>/dev/null || echo "Prüfung fehlgeschlagen")
    info "Trivy $img: $zahlen"
  done
fi
info "Seite: Dashboard-Kachel '3D aus Fotos' (/3d) -- Nachweis der Trennung: sudo scripts/3d-aus-fotos/isolation-check.py"
