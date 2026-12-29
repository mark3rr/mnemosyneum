#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum installer (ADR-0097)
#
# Turns a fresh Debian 12/13 server (optionally with OpenMediaVault) into a
# running Mnemosyneum, phase by phase. Every phase can be repeated
# (idempotent): work already done is detected and skipped; existing
# secrets, configurations and data are NEVER overwritten.
#
#   sudo scripts/install/mnemosyneum-install.sh --check            # check only
#   Set all three paths for the preview. Check them, then repeat without --dry-run to install.
#   sudo scripts/install/mnemosyneum-install.sh --all --dry-run \
#        --archive /srv/disk1/Archive --private /srv/disk2/Private --public /srv/disk2/Public
#   sudo scripts/install/mnemosyneum-install.sh --phase stacks     # single phase
#   ... --all --with-omv [--omv-network]                          # incl. OpenMediaVault (NAS)
#   ... --all --ohne zigbee,medien,3d                             # deselect building blocks (ADR-0128)
#   ... --all --name "Hugin"                                      # a name of your own (ADR-0226)
#   ... --bausteine | --hinzufuegen medien | --entfernen medien   # change later (ADR-0129)
#
# Without --ohne the installer asks once on the terminal which building blocks
# to install (remembered). Long steps show their running time; Ctrl+C
# skips the running step, pressing Ctrl+C twice quits the installer.
#
# Phases (order with --all):
#   check     check requirements (Debian, root, RAM, disk space, internet, GPU)
#   base      base packages + current rclone
#   omv       OpenMediaVault (only with --with-omv): NAS interface, disks, SMB shares
#   docker    Docker Engine from Docker's Debian repo + shared networks
#   gpu       NVIDIA driver, kernel header metapackage, container toolkit (only with an NVIDIA GPU)
#   storage   set storage locations, folder structure, /srv/mnemo/* links
#   secrets   create .env files and API keys (only where none exist yet)
#   python    host tools (Whisper, Piper, trafilatura) + default voice
#   wiki      set up MediaWiki with its CLI installer (only if LocalSettings.php is missing)
#   stacks    start all Docker stacks in the right order (incl. 3D from photos)
#   services  install and enable the mnemo command + systemd services/timers
#   ai        download AI models, configure Open WebUI, import n8n flows
#   verify    overall check
#
# Configuration is remembered in /etc/mnemosyneum/install.conf.
# Log: /var/log/mnemosyneum-install.log
# =============================================================================
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CONF_DIR=/etc/mnemosyneum
CONF="$CONF_DIR/install.conf"
LOG=/var/log/mnemosyneum-install.log
ALL_PHASES=(check base omv docker gpu storage secrets python wiki stacks services ai verify)

# Reference paths the repository still uses as fixed paths (see ADR-0097,
# docs/TODO.md "move repo to /srv/mnemo/*"). On a new server they are
# created as links to the chosen storage locations.
REF_ARCHIVE_PARENT=/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc
REF_PRIVATE_PARENT=/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066

DRY_RUN=0; ASSUME_YES=0; NO_GPU=0; WITH_KNOWLEDGE=0; WITH_OMV=0; OMV_NETWORK=0
PHASES=()
ARCHIVE=""; PRIVATE=""; PUBLIC=""; HOST_IP=""
NAME=""                # freely chosen name of this installation (ADR-0226); empty = Mnemosyneum
OHNE=""; OHNE_SET=""   # deselected building blocks (ADR-0128); OHNE_SET = a choice was made
NUR=""; ADD=""; REMOVE=""; LIST_COMPONENTS=0   # add/remove later (ADR-0129)

# ----------------------------------------------------------------- Output
c_ok=$'\e[32m'; c_warn=$'\e[33m'; c_err=$'\e[31m'; c_dim=$'\e[2m'; c_b=$'\e[1m'; c_0=$'\e[0m'
[ -t 1 ] || { c_ok=; c_warn=; c_err=; c_dim=; c_b=; c_0=; }
log()  { echo "$(date -Is) $*" >> "$LOG" 2>/dev/null || true; }
head1(){ echo; echo "${c_b}━━ $* ━━${c_0}"; log "== $*"; }
ok()   { echo "  ${c_ok}✓${c_0} $*"; log "OK   $*"; }
warn() { echo "  ${c_warn}!${c_0} $*"; log "WARN $*"; WARNINGS=$((WARNINGS+1)); }
fail() { echo "  ${c_err}✗${c_0} $*"; log "FAIL $*"; FAILURES=$((FAILURES+1)); }
info() { echo "  ${c_dim}·${c_0} $*"; log "INFO $*"; }
WARNINGS=0; FAILURES=0

# Run a command -- in a dry run only show it.
run() {
  if [ "$DRY_RUN" = 1 ]; then echo "  ${c_dim}[probelauf]${c_0} $*"; log "DRY  $*"; return 0; fi
  log "RUN  $*"
  "$@" >> "$LOG" 2>&1
  local rc=$?
  [ $rc -ne 0 ] && fail "Befehl fehlgeschlagen (rc=$rc): $* -- Details: $LOG"
  return $rc
}
# Run a shell expression (pipes etc.)
runsh() { run bash -c "$1"; }

# ----------------------------------------------------------------- Long steps + Ctrl+C (ADR-0128)
# Feedback from a tester: while the containers were starting, the installer
# looked "hung" (images download silently into the log, 3D from photos
# compiles for 20-40 min), and Ctrl+C silently stopped individual containers.
# So long steps run in the background with a visible running time, and
# Ctrl+C only skips the current step -- with a note on what that means for
# the containers. Pressing Ctrl+C twice quits the installer.
CURRENT_STEP=""; INT_COUNT=0; STEP_PID=""
on_interrupt() {
  INT_COUNT=$((INT_COUNT+1))
  echo
  if [ "$INT_COUNT" -ge 2 ] || [ -z "$CURRENT_STEP" ]; then
    echo "  ${c_err}✗${c_0} Installer per Strg+C beendet."
    show_stopped_containers
    echo "  Fortsetzen: sudo $0 --all   (Erledigtes wird erkannt und übersprungen)"
    log "ABBRUCH per Strg+C (Schritt: ${CURRENT_STEP:-keiner})"
    exit 130
  fi
  echo "  ${c_warn}!${c_0} Strg+C: Schritt „$CURRENT_STEP“ wird abgebrochen und übersprungen."
  echo "    Bereits laufende Container laufen weiter; gerade startende können unvollständig sein."
  echo "    Nochmal Strg+C beendet den ganzen Installer."
  [ -n "$STEP_PID" ] && kill -TERM "$STEP_PID" 2>/dev/null
}
trap on_interrupt INT

# Name containers that aren't running after an abort -- instead of the
# user only noticing later.
show_stopped_containers() {
  command -v docker >/dev/null || return 0
  local stopped; stopped=$(docker ps -a --filter status=exited --filter status=created --format '{{.Names}}' 2>/dev/null | tr '\n' ' ')
  [ -n "$stopped" ] && echo "    Nicht laufende Container: $stopped" \
    && echo "    Nachholen: sudo $0 --phase stacks"
}

# Run a long command with visible running time: run_long "<description>" "<duration hint>" command...
# Runs in the background -- there it ignores Ctrl+C (bash rule for background
# commands without job control), so not every container stops along with it.
# Only on_interrupt decides what Ctrl+C does.
run_long() {
  local desc="$1" dauer="$2"; shift 2
  if [ "$DRY_RUN" = 1 ]; then echo "  ${c_dim}[probelauf]${c_0} $*"; log "DRY  $*"; return 0; fi
  log "RUN  $*"
  CURRENT_STEP="$desc"; INT_COUNT=0
  "$@" >> "$LOG" 2>&1 &
  STEP_PID=$!
  local start=$SECONDS el
  while kill -0 "$STEP_PID" 2>/dev/null; do
    el=$((SECONDS-start))
    [ -t 1 ] && printf '\r  %s⏳%s %s … %dm%02ds %s(%s; Details: %s)%s ' "$c_dim" "$c_0" "$desc" $((el/60)) $((el%60)) "$c_dim" "$dauer" "$LOG" "$c_0"
    sleep 1
  done
  wait "$STEP_PID"; local rc=$?
  [ -t 1 ] && printf '\r\033[K'
  STEP_PID=""; CURRENT_STEP=""
  if [ "$INT_COUNT" -gt 0 ]; then
    warn "übersprungen per Strg+C: $desc"; show_stopped_containers; INT_COUNT=0; return 130
  fi
  [ $rc -ne 0 ] && fail "fehlgeschlagen (rc=$rc): $desc -- Details: $LOG"
  return $rc
}

# ----------------------------------------------------------------- Building blocks (ADR-0128)
# Building blocks that can be deselected. Deselected ones are skipped quietly
# (info instead of warning) -- requested in the tester feedback. The core
# (Ollama, proxy, dashboard) can't be deselected. Choose via --ohne a,b or
# interactively; remembered in install.conf (OHNE=...).
COMPONENTS=(zigbee smarthome sprache musik matter wiki medien vaultwarden suche code 3d mcpo fritzing strudel slicer tonbibliothek spiele)
declare -A COMPONENT_TEXT=(
  [zigbee]="Zigbee2MQTT (braucht einen Zigbee-USB-Stick)"
  [smarthome]="Home Assistant + MQTT"
  [sprache]="Lokale Sprachsteuerung (Whisper/Piper)"
  [musik]="Music Assistant"
  [matter]="Matter-Server"
  [wiki]="MediaWiki"
  [medien]="Medien: Immich, Navidrome, Jellyfin"
  [vaultwarden]="Passwort-Tresor (Vaultwarden)"
  [suche]="Websuche (SearXNG, auch für den Chat)"
  [code]="Code-Ausführung für den Chat (Jupyter-Container, ohne Sonderrechte)"
  [3d]="3D aus Fotos (kompiliert beim ersten Mal 20-40 min)"
  [mcpo]="MCP-Werkzeuge im lokalen Chat (mcpo/OpenAPI, ADR-0191)"
  [fritzing]="Fritzing (Elektronik-Entwurf als Desktop im Browser, eigener Container)"
  [strudel]="TidalCycles/Strudel (Musik als Code im Browser)"
  [slicer]="Slicer (PrusaSlicer: STL -> G-Code für den 3D-Druck)"
  [tonbibliothek]="Tonbibliothek: schnelle Texterkennung und Stimmen (Modelle, bis 1,6 GB)"
  [spiele]="Spiele: Übertragung auf den Handheld Mnemo-Boy und sein Design (kleine Programme)"
)
wanted() { [[ ",$OHNE," != *",$1,"* ]]; }
# Part of the current run? With --hinzufuegen (NUR set) only the named
# building blocks -- the core (empty name) is then not touched again.
in_scope() {
  wanted "$1" || return 1
  [ -z "$NUR" ] && return 0
  [ -n "$1" ] && [[ ",$NUR," == *",$1,"* ]]
}
# Check a comma list against COMPONENTS; unknown names abort.
check_component_list() {
  local c
  for c in ${1//,/ }; do
    [[ " ${COMPONENTS[*]} " == *" $c "* ]] || { echo "Unbekannter Baustein: $c (bekannt: ${COMPONENTS[*]})"; exit 1; }
  done
}
list_without() {   # list_without "<list>" "<remove>" -> list without those entries
  local out="" c
  for c in ${1//,/ }; do [[ ",$2," == *",$c,"* ]] || out="${out:+$out,}$c"; done
  echo "$out"
}

# --bausteine: overview of what is selected and whether it is running.
show_components() {
  echo "${c_b}Bausteine${c_0}  (hinzufügen: --hinzufuegen <name>, entfernen: --entfernen <name>)"
  local c f files running
  for c in "${COMPONENTS[@]}"; do
    running=""
    for f in $(component_files "$c"); do
      docker compose -p "${f%%:*}" -f "$REPO_ROOT/${f#*:}" ps -q 2>/dev/null | grep -q . && running=1
    done
    if wanted "$c"; then
      printf '  %s✓%s %-12s %s %s\n' "$c_ok" "$c_0" "$c" "${COMPONENT_TEXT[$c]}" "$([ -n "$running" ] && echo "${c_dim}(läuft)${c_0}")"
    else
      printf '  %s·%s %-12s %s %s(abgewählt)%s\n' "$c_dim" "$c_0" "$c" "${COMPONENT_TEXT[$c]}" "$c_dim" "$c_0"
    fi
  done
}

# Interactive choice: only on a terminal, without --yes and while nothing is remembered.
choose_components() {
  [ -n "${OHNE_SET:-}" ] && return 0
  [ "$ASSUME_YES" = 1 ] || [ "$DRY_RUN" = 1 ] || ! [ -t 0 ] && return 0
  echo; echo "${c_b}Welche Bausteine sollen installiert werden?${c_0} (alle sind vorgewählt)"
  local i=1 c
  for c in "${COMPONENTS[@]}"; do printf '   %2d) %s\n' "$i" "${COMPONENT_TEXT[$c]}"; i=$((i+1)); done
  local auswahl n
  read -r -p "  Nummern zum ABWÄHLEN (z. B. 1 7 10), Enter = alle: " auswahl
  OHNE=""
  for n in $auswahl; do
    [[ "$n" =~ ^[0-9]+$ ]] && [ "$n" -ge 1 ] && [ "$n" -le ${#COMPONENTS[@]} ] && OHNE="${OHNE:+$OHNE,}${COMPONENTS[$((n-1))]}"
  done
  OHNE_SET=1
  [ -n "$OHNE" ] && info "Abgewählt: $OHNE (später nachholen: mnemo bausteine hinzufuegen <name>)" || info "Alle Bausteine werden installiert"
}

# The name of the installation, asked once on the terminal (ADR-0226). It is kept in
# config/mnemo/name.json, where the dashboard menu can change it later -- so an existing
# file is left alone unless --name was given.
choose_name() {
  local tool="$REPO_ROOT/scripts/mnemo_name.py"
  if [ -z "$NAME" ]; then
    [ -f "$REPO_ROOT/config/mnemo/name.json" ] && return 0
    [ "$ASSUME_YES" = 1 ] || [ "$DRY_RUN" = 1 ] || ! [ -t 0 ] && return 0
    echo; read -r -p "  Wie soll dein System heißen? (Enter = Mnemosyneum) " NAME
    [ -z "$NAME" ] && return 0
  fi
  [ "$DRY_RUN" = 1 ] && { info "[probelauf] Name: $NAME"; return 0; }
  # shellcheck disable=SC2015
  python3 "$tool" "$NAME" >/dev/null && ok "Name: $NAME (basiert auf Mnemosyneum)" || warn "Der Name \"$NAME\" geht nicht -- es bleibt bei Mnemosyneum"
}

confirm() {
  [ "$ASSUME_YES" = 1 ] || [ "$DRY_RUN" = 1 ] && return 0
  read -r -p "  $1 [j/N] " a; [[ "$a" =~ ^[jJyY] ]]
}

usage() { sed -n '2,40p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

# ----------------------------------------------------------------- Arguments
while [ $# -gt 0 ]; do
  case "$1" in
    --all) PHASES=("${ALL_PHASES[@]}") ;;
    --check) PHASES=(check) ;;
    --phase) shift; PHASES+=("$1") ;;
    --dry-run) DRY_RUN=1 ;;
    --yes|-y) ASSUME_YES=1 ;;
    --no-gpu) NO_GPU=1 ;;
    --with-knowledge) WITH_KNOWLEDGE=1 ;;
    --with-omv) WITH_OMV=1 ;;
    --omv-network) OMV_NETWORK=1 ;;
    --archive) shift; ARCHIVE="$1" ;;
    --private) shift; PRIVATE="$1" ;;
    --public) shift; PUBLIC="$1" ;;
    --host-ip) shift; HOST_IP="$1" ;;
    --name) shift; NAME="$1" ;;
    --ohne) shift; OHNE="$1"; OHNE_SET=1 ;;   # e.g. --ohne zigbee,medien,3d ("" = all)
    --bausteine) LIST_COMPONENTS=1 ;;
    --hinzufuegen|--hinzufügen) shift; ADD="$1" ;;
    --entfernen) shift; REMOVE="$1" ;;
    -h|--help) usage 0 ;;
    *) echo "Unbekannte Option: $1"; usage 1 ;;
  esac
  shift
done
[ ${#PHASES[@]} -eq 0 ] && [ "$LIST_COMPONENTS" = 0 ] && [ -z "$ADD$REMOVE" ] && usage 1

if [ "$(id -u)" -ne 0 ]; then echo "Bitte als root ausführen (sudo)."; exit 1; fi
mkdir -p "$CONF_DIR" && touch "$LOG" 2>/dev/null || true

# load remembered configuration, command line takes precedence
if [ -f "$CONF" ]; then
  _a="$ARCHIVE"; _p="$PRIVATE"; _u="$PUBLIC"; _h="$HOST_IP"; _g="$NO_GPU"; _o="$OHNE"; _os="$OHNE_SET"
  # shellcheck disable=SC1090
  . "$CONF"
  [ -n "$_a" ] && ARCHIVE="$_a"; [ -n "$_p" ] && PRIVATE="$_p"; [ -n "$_u" ] && PUBLIC="$_u"; [ -n "$_h" ] && HOST_IP="$_h"
  [ -n "$_os" ] && { OHNE="$_o"; OHNE_SET=1; }   # --ohne on the command line takes precedence
  [ "$_g" = 1 ] && NO_GPU=1   # --no-gpu given once applies permanently (remembered below)
fi
[ -z "$HOST_IP" ] && HOST_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"

save_conf() {
  [ "$DRY_RUN" = 1 ] && return 0
  cat > "$CONF" <<EOF
# Mnemosyneum installer -- remembered settings ($(date -Is))
ARCHIVE="$ARCHIVE"
PRIVATE="$PRIVATE"
PUBLIC="$PUBLIC"
HOST_IP="$HOST_IP"
NO_GPU="$NO_GPU"
OHNE="$OHNE"
OHNE_SET="$OHNE_SET"
EOF
  chmod 600 "$CONF"
}

has_nvidia() { [ "$NO_GPU" = 0 ] && lspci 2>/dev/null | grep -qi 'vga.*nvidia\|3d.*nvidia'; }
is_reference_host() { [ -d "$REF_ARCHIVE_PARENT/Archive" ] && [ ! -L "$REF_ARCHIVE_PARENT/Archive" ]; }
# Docker Compose for one stack file. Without an NVIDIA GPU the addition
# <file>.cpu.yml is added (if present): it removes the GPU reservation that
# would otherwise make "docker compose up" fail with 'could not select device
# driver "nvidia"' (found during the VM test run, ADR-0110).
compose_files() {
  local f="$REPO_ROOT/$1" cpu="$REPO_ROOT/${1%.yml}.cpu.yml"
  printf -- '-f\n%s\n' "$f"
  if ! has_nvidia && [ -f "$cpu" ]; then printf -- '-f\n%s\n' "$cpu"; fi
}
compose() {
  local files; mapfile -t files < <(compose_files "$2")
  docker compose -p "$1" "${files[@]}" "${@:3}"
}

# ============================================================ Phase: check
phase_check() {
  head1 "Voraussetzungen prüfen"
  . /etc/os-release 2>/dev/null
  if [ "${ID:-}" = debian ] && [ "${VERSION_ID:-}" = 12 ]; then ok "Debian 12 (bookworm)"
  # Debian 13: fully installed by a tester in a VM (2026-11, ADR-0128) --
  # hence info instead of warning; the reference stays Debian 12.
  elif [ "${ID:-}" = debian ] && [ "${VERSION_ID:-}" = 13 ]; then info "Debian 13 (trixie) -- von Testern installiert, Referenzsystem ist Debian 12"
  elif [ "${ID:-}" = debian ]; then warn "Debian ${VERSION_ID:-?} -- getestet sind Debian 12 und 13"
  else fail "Kein Debian (${PRETTY_NAME:-unbekannt}) -- nicht unterstützt"; fi
  [ "$(uname -m)" = x86_64 ] && ok "x86_64" || warn "Architektur $(uname -m) -- getestet nur x86_64"
  local mem; mem=$(awk '/MemTotal/{printf "%d", $2/1048576}' /proc/meminfo)
  [ "$mem" -ge 15 ] && ok "Arbeitsspeicher ${mem} GB" || warn "Nur ${mem} GB Arbeitsspeicher -- empfohlen 16 GB+"
  local free; free=$(df -BG --output=avail "$REPO_ROOT" | tail -1 | tr -dc 0-9)
  [ "$free" -ge 60 ] && ok "Freier Platz am Repository: ${free} GB" || warn "Nur ${free} GB frei am Repository -- Images/Modelle brauchen ~60 GB"
  curl -fsS --max-time 10 https://deb.debian.org >/dev/null 2>&1 && ok "Internetzugang" || fail "Kein Internetzugang"
  [ "$REPO_ROOT" = /Mnemosyneum ] && ok "Repository unter /Mnemosyneum" \
    || warn "Repository liegt unter $REPO_ROOT -- viele Dienste erwarten /Mnemosyneum (Verknüpfung anlegen: ln -s $REPO_ROOT /Mnemosyneum)"
  if lspci 2>/dev/null | grep -qi 'nvidia'; then
    ok "NVIDIA-GPU gefunden: $(lspci | grep -i 'vga.*nvidia\|3d.*nvidia' | head -1 | cut -d: -f3- | xargs)"
    [ "$NO_GPU" = 1 ] && info "--no-gpu gesetzt: GPU wird nicht eingerichtet"
  else
    info "Keine NVIDIA-GPU -- KI läuft auf dem Prozessor (langsamer, aber funktionsfähig)"
  fi
  command -v omv-confdbadm >/dev/null && ok "OpenMediaVault vorhanden" || info "Kein OpenMediaVault (optional; Freigaben dann selbst einrichten)"
  is_reference_host && info "Referenz-Server erkannt (Original-Datenpfade vorhanden) -- Speicher-Phase legt hier nichts an"
  if [ -n "$ARCHIVE" ]; then ok "Speicherorte gemerkt: Archive=$ARCHIVE Private=$PRIVATE Public=$PUBLIC"
  else info "Speicherorte noch nicht festgelegt (Phase storage, Optionen --archive/--private/--public)"; fi
}

# ============================================================ Phase: base
phase_base() {
  head1 "Grundpakete"
  local pkgs=(git curl ca-certificates gnupg lsb-release jq tmux pandoc smartmontools btrfs-progs
              avahi-daemon avahi-utils nmap python3 python3-pip python3-yaml python3-requests python3-jsonschema
              python3-venv python3-cryptography python3-websockets pciutils unzip ffmpeg python3-pil fonts-dejavu-core poppler-utils tesseract-ocr tesseract-ocr-deu php-cli)  # cryptography: Web Push, ADR-0105; websockets: sprache-einrichten.py, ADR-0115; pil/poppler/tesseract/php-cli: webflyer colours, PDF flyers, OCR, preview of the CMS pages (ADR-0142/0145)
  run apt-get update -qq
  run env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${pkgs[@]}" && ok "Grundpakete installiert"
  # Optional headless FDM conversion (Baustein "slicer", ADR-0205). CAD remains
  # usable without it; deselecting skips only the PrusaSlicer package.
  if ! wanted slicer; then info "Slicer abgewählt -- PrusaSlicer übersprungen"
  elif ! in_scope slicer; then :
  elif ! command -v prusa-slicer >/dev/null 2>&1; then
    run env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends prusa-slicer \
      || warn "PrusaSlicer fehlt. Forma CAD funktioniert, die G-Code-Erzeugung bleibt aus."
  fi
  # rclone >= 1.69 (iCloud backend, ADR-0092) -- Debian's 1.60 is too old
  local rv; rv=$(rclone version 2>/dev/null | head -1 | grep -oE '[0-9]+\.[0-9]+' | head -1)
  if [ -n "$rv" ] && awk "BEGIN{exit !($rv >= 1.69)}"; then ok "rclone $rv"
  else
    local tmp; tmp=$(mktemp -d)
    run curl -fsSLo "$tmp/rclone.deb" https://downloads.rclone.org/rclone-current-linux-amd64.deb
    run env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$tmp/rclone.deb" && ok "rclone aktuell installiert"
    rm -rf "$tmp"
  fi
}

# ============================================================ Phase: omv
# OpenMediaVault following the official guide (docs.openmediavault.org,
# "Installation on Debian"): package source + package, fill the configuration
# database. Debian 12 -> OMV 7 (sandworm), Debian 13 -> OMV 8 (synchrony).
# The community script (installScript) only supports Debian 13 since 2026 --
# hence the official way here. OMV only takes over the network with
# --omv-network (switches to systemd-networkd, SSH drops briefly);
# without it the existing network configuration stays unchanged.
# OpenMediaVault manages /etc/ssh/sshd_config itself and only admits root
# and members of the group "_ssh" (AllowGroups root _ssh). Without an entry
# the admin user who ran the installer locks themselves out at the next SSH
# login -- found during the VM test run with --with-omv (ADR-0110). So that
# user is added to the group (repeatable).
omv_ssh_access() {
  local adm="${SUDO_USER:-}"
  [ -z "$adm" ] || [ "$adm" = root ] && adm=$(getent passwd 1000 | cut -d: -f1)
  if [ -z "$adm" ]; then
    warn "Kein normaler Benutzer gefunden -- für SSH-Zugang unter OMV: usermod -aG _ssh <benutzer>"
  elif [ "$DRY_RUN" = 1 ] && ! getent group _ssh >/dev/null; then
    info "[probelauf] würde $adm in die OMV-Gruppe _ssh aufnehmen (SSH-Zugang)"
  elif id -nG "$adm" | tr ' ' '\n' | grep -qx _ssh; then
    ok "SSH-Zugang unter OMV: $adm ist in der Gruppe _ssh"
  else
    run usermod -aG _ssh "$adm" && ok "SSH-Zugang unter OMV: $adm in die Gruppe _ssh aufgenommen"
  fi
}

phase_omv() {
  head1 "OpenMediaVault"
  if command -v omv-confdbadm >/dev/null; then ok "OpenMediaVault bereits installiert"; omv_ssh_access; return; fi
  if [ "$WITH_OMV" != 1 ] && [ "${PHASES[*]}" != "omv" ]; then
    info "übersprungen (ohne --with-omv). Ohne OMV: Platten per /etc/fstab, SMB-Freigaben selbst einrichten"; return
  fi
  . /etc/os-release 2>/dev/null
  local codename
  case "${VERSION_CODENAME:-}" in
    bookworm) codename=sandworm ;;   # OMV 7
    trixie)   codename=synchrony ;;  # OMV 8
    *) fail "OpenMediaVault: Debian ${VERSION_CODENAME:-?} nicht unterstützt (bookworm/trixie)"; return ;;
  esac
  local key=/usr/share/keyrings/openmediavault-archive-keyring.gpg
  runsh "curl -fsSL https://packages.openmediavault.org/public/archive.key | gpg --dearmor --yes --output $key"
  runsh "echo 'deb [signed-by=$key] https://packages.openmediavault.org/public $codename main' > /etc/apt/sources.list.d/openmediavault.list"
  run apt-get update -qq
  run env LANG=C.UTF-8 DEBIAN_FRONTEND=noninteractive APT_LISTCHANGES_FRONTEND=none apt-get --yes --auto-remove \
      --allow-downgrades --allow-change-held-packages --no-install-recommends \
      -o DPkg::Options::=--force-confdef -o DPkg::Options::=--force-confold install openmediavault \
    && ok "OpenMediaVault ($codename) installiert"
  run omv-confdbadm populate && ok "OMV-Konfiguration angelegt"
  omv_ssh_access
  if [ "$OMV_NETWORK" = 1 ]; then
    warn "OMV übernimmt jetzt das Netzwerk (systemd-networkd) -- SSH kann kurz abbrechen; danach erneut verbinden und den Installer fortsetzen"
    run omv-salt deploy run systemd-networkd
  else
    info "Netzwerk bleibt wie es ist (OMV übernimmt es nur mit --omv-network)"
  fi
  # Port 80 belongs to the Mnemosyneum proxy (HTTP->HTTPS redirect) --
  # move the OMV interface to 880, as on the reference server.
  if [ "$DRY_RUN" = 1 ]; then info "[probelauf] würde die OMV-Oberfläche auf Port 880 verlegen"
  else
    local ws; ws=$(omv-rpc -u admin WebGui getSettings 2>/dev/null | jq -c '.port=880 | .sslport=(if .sslport==443 then 8443 else .sslport end)')
    if [ -n "$ws" ] && omv-rpc -u admin WebGui setSettings "$ws" >/dev/null && omv-salt deploy run nginx >/dev/null 2>&1; then
      ok "OMV-Oberfläche auf Port 880 (Port 80/443 bleiben für den Mnemosyneum-Proxy)"
    else
      warn "OMV-Port konnte nicht verlegt werden -- in der OMV-Oberfläche unter System → Arbeitsbereich auf 880 stellen"
    fi
  fi
  info "Weboberfläche: http://${HOST_IP:-<server-ip>}:880/ (Benutzer admin, Passwort openmediavault -- sofort ändern!)"
}

# ============================================================ Phase: docker
phase_docker() {
  head1 "Docker"
  if command -v docker >/dev/null && docker compose version >/dev/null 2>&1; then
    ok "Docker $(docker version --format '{{.Server.Version}}' 2>/dev/null) + Compose vorhanden"
  else
    # Docker's own DEBIAN repo (ADR-0008: not the Ubuntu repo!)
    run install -m 0755 -d /etc/apt/keyrings
    runsh "curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc && chmod a+r /etc/apt/keyrings/docker.asc"
    runsh "printf 'Types: deb\nURIs: https://download.docker.com/linux/debian\nSuites: %s\nComponents: stable\nSigned-By: /etc/apt/keyrings/docker.asc\n' \"\$(. /etc/os-release && echo \$VERSION_CODENAME)\" > /etc/apt/sources.list.d/docker.sources"
    run apt-get update -qq
    run env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin \
      && ok "Docker installiert"
  fi
  local n
  for n in ai-network medien-network security-network wiki-network; do
    if docker network inspect "$n" >/dev/null 2>&1; then ok "Netzwerk $n"
    else run docker network create "$n" && ok "Netzwerk $n angelegt"; fi
  done
}

# ============================================================ Phase: gpu
phase_gpu() {
  head1 "GPU (NVIDIA)"
  if ! has_nvidia; then info "Übersprungen (keine NVIDIA-GPU oder --no-gpu)"; return 0; fi
  if ! grep -rqsE '^[^#].*non-free' /etc/apt/sources.list /etc/apt/sources.list.d/; then
    fail "APT-Komponente 'non-free' fehlt (für nvidia-driver nötig) -- in den Paketquellen ergänzen und erneut ausführen"
    return 1
  fi
  # Kernel headers as a METAPACKAGE matching the kernel source (ADR-0087):
  # otherwise DKMS doesn't build the driver for the next kernel update.
  local hdr=linux-headers-amd64 rel=()
  uname -r | grep -q bpo && rel=(-t "$(. /etc/os-release; echo "$VERSION_CODENAME")-backports")
  run env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${rel[@]}" "$hdr" && ok "Kernel-Header-Metapaket ($hdr)"
  if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then
    ok "NVIDIA-Treiber aktiv: $(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1)"
  else
    run env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq nvidia-driver nvidia-smi libcuda1 firmware-misc-nonfree \
      && warn "NVIDIA-Treiber installiert -- NEUSTART nötig, danach Installer erneut ausführen"
  fi
  if ! command -v nvidia-ctk >/dev/null; then
    runsh "curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg --yes"
    runsh "curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' > /etc/apt/sources.list.d/nvidia-container-toolkit.list"
    run apt-get update -qq
    run env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq nvidia-container-toolkit
  fi
  if grep -q nvidia /etc/docker/daemon.json 2>/dev/null; then ok "Docker-NVIDIA-Runtime konfiguriert"
  else run nvidia-ctk runtime configure --runtime=docker && run systemctl restart docker && ok "Docker-NVIDIA-Runtime konfiguriert"; fi
  run mkdir -p /var/run/cdi && run nvidia-ctk cdi generate --output=/var/run/cdi/nvidia.yaml && ok "CDI-Spezifikation erzeugt"
  local dk; dk=$(dkms status 2>/dev/null | grep -c installed)  # readelf warnings suppressed
  [ "${dk:-0}" -gt 0 ] && ok "DKMS: $(dkms status 2>/dev/null | grep nvidia | tr '\n' ' ')" || warn "DKMS meldet kein installiertes NVIDIA-Modul"
}

# ============================================================ Phase: storage
phase_storage() {
  head1 "Speicherorte"
  if is_reference_host && [ -z "$ARCHIVE" ]; then
    ARCHIVE="$REF_ARCHIVE_PARENT/Archive"; PRIVATE="$REF_PRIVATE_PARENT/Private"; PUBLIC="$REF_PRIVATE_PARENT/Public"
    info "Referenz-Server: Original-Pfade übernommen"
  fi
  if [ -z "$ARCHIVE" ] || [ -z "$PRIVATE" ] || [ -z "$PUBLIC" ]; then
    if [ "$ASSUME_YES" = 1 ] || [ "$DRY_RUN" = 1 ] || [ ! -t 0 ]; then
      fail "Speicherorte fehlen -- mit --archive, --private und --public angeben"; return 1
    fi
    echo "  Wo sollen die Daten liegen? (Ordner auf den Datenplatten, z. B. aus OpenMediaVault)"
    read -r -p "  Archive (Fotos, Musik, Videos, App-Daten): " ARCHIVE
    read -r -p "  Private (persönliche Dateien): " PRIVATE
    read -r -p "  Public (Freigaben): " PUBLIC
  fi
  local d
  for d in "$ARCHIVE" "$PRIVATE" "$PUBLIC"; do
    case "$d" in /*) ;; *) fail "Kein absoluter Pfad: $d"; return 1 ;; esac
    [ -d "$d" ] && ok "vorhanden: $d" || { run mkdir -p "$d" && ok "angelegt: $d"; }
  done
  save_conf

  # Folder structure the Compose files expect below Archive
  local sub
  while read -r sub; do
    [ -z "$sub" ] && continue
    [ -e "$ARCHIVE/$sub" ] || run mkdir -p "$ARCHIVE/$sub"
  done < <(grep -rhoE "$REF_ARCHIVE_PARENT/Archive/[A-Za-z0-9._/-]+" "$REPO_ROOT/compose" 2>/dev/null \
            | sed "s#$REF_ARCHIVE_PARENT/Archive/##; s#/\$##" | grep -vE '\.[a-z]{2,4}$' | sort -u)
  for sub in media/photos/icloud documents/iCloud-Drive backups; do
    [ -e "$ARCHIVE/$sub" ] || run mkdir -p "$ARCHIVE/$sub"
  done
  # Private opt-in inbox. Never adjust existing media or permissions.
  if [ ! -e "$ARCHIVE/Kreativstudio" ] && [ ! -L "$ARCHIVE/Kreativstudio" ]; then
    run install -d -m 0700 -o 1000 -g 100 "$ARCHIVE/Kreativstudio"
  fi
  ok "Ordnerstruktur unter Archive vorbereitet"
  # Jellyfin and Navidrome run as "user: 1000:100" (compose/medien/*.yml)
  # and write into their appdata folders. Created by root, those wouldn't be
  # writable -> containers end up in a restart loop (found during the VM test
  # run, ADR-0110). Only adjust root-owned folders without files (freshly
  # created) -- never rewrite existing data.
  for sub in appdata/jellyfin appdata/navidrome; do
    if [ -d "$ARCHIVE/$sub" ] && [ "$(stat -c %u "$ARCHIVE/$sub")" = 0 ] \
       && [ -z "$(find "$ARCHIVE/$sub" -type f -print -quit)" ]; then
      run chown -R 1000:100 "$ARCHIVE/$sub"
    elif [ "$DRY_RUN" = 1 ]; then echo "  ${c_dim}[probelauf]${c_0} chown -R 1000:100 $ARCHIVE/$sub"; fi
  done

  # Uniform paths for all future references
  run mkdir -p /srv/mnemo
  local name target
  for name in archive private public; do
    case $name in archive) target=$ARCHIVE ;; private) target=$PRIVATE ;; public) target=$PUBLIC ;; esac
    if [ -L "/srv/mnemo/$name" ] || [ ! -e "/srv/mnemo/$name" ]; then run ln -sfn "$target" "/srv/mnemo/$name"; fi
  done
  ok "/srv/mnemo/{archive,private,public} → gewählte Speicherorte"

  # Transition: the repository still refers to the reference paths (ADR-0097)
  if is_reference_host; then
    info "Referenz-Server: Original-Pfade bleiben unverändert"
  else
    run mkdir -p "$REF_ARCHIVE_PARENT" "$REF_PRIVATE_PARENT"
    [ -e "$REF_ARCHIVE_PARENT/Archive" ] || run ln -sfn "$ARCHIVE" "$REF_ARCHIVE_PARENT/Archive"
    [ -e "$REF_PRIVATE_PARENT/Private" ] || run ln -sfn "$PRIVATE" "$REF_PRIVATE_PARENT/Private"
    [ -e "$REF_PRIVATE_PARENT/Public" ]  || run ln -sfn "$PUBLIC"  "$REF_PRIVATE_PARENT/Public"
    ok "Kompatibilitäts-Verknüpfungen für die im Repo eingetragenen Pfade angelegt"
  fi
}

# ============================================================ Phase: secrets
gen() { python3 -c "import secrets; print(secrets.token_urlsafe(${1:-32}))"; }
phase_secrets() {
  head1 "Geheimnisse und Konfiguration"
  local ex env
  for ex in "$REPO_ROOT"/compose/*/.env.example; do
    env="${ex%.example}"
    if [ -f "$env" ]; then ok "vorhanden: ${env#$REPO_ROOT/}"; continue; fi
    if [ "$DRY_RUN" = 1 ]; then info "[probelauf] würde ${env#$REPO_ROOT/} aus Vorlage erzeugen"; continue; fi
    python3 - "$ex" "$env" <<'PY'
import re, secrets, sys
src, dst = sys.argv[1], sys.argv[2]
out = []
for line in open(src):
    m = re.match(r"^([A-Z0-9_]+)=(.*)$", line.rstrip("\n"))
    if m:
        k, v = m.groups()
        if re.search(r"(PASSWORD|TOKEN|SECRET)$", k):
            v = secrets.token_urlsafe(24)
        elif k == "VAULTWARDEN_DOMAIN":
            v = "https://mnemo-vault.local"
        elif k == "VAULTWARDEN_SIGNUPS_ALLOWED":
            v = "true"
        line = f"{k}={v}\n"
    out.append(line if line.endswith("\n") else line + "\n")
open(dst, "w").write("".join(out))
PY
    chmod 600 "$env"; ok "erzeugt: ${env#$REPO_ROOT/} (Passwörter zufällig -- in deinen Passwort-Manager übernehmen)"
  done
  # Server address for services that report it to the outside (Jellyfin)
  local menv="$REPO_ROOT/compose/medien/.env"
  if [ -f "$menv" ] && ! grep -q '^MNEMO_HOST_IP=.' "$menv"; then
    run sed -i '/^MNEMO_HOST_IP=/d' "$menv"; runsh "echo 'MNEMO_HOST_IP=$HOST_IP' >> '$menv'" && ok "MNEMO_HOST_IP=$HOST_IP in compose/medien/.env"
  fi
  # Proxy secrets: key for the Ollama API used by editors (/ollama/)
  local penv="$REPO_ROOT/config/mnemo/proxy.env"
  if [ -f "$penv" ]; then ok "vorhanden: config/mnemo/proxy.env"
  elif [ "$DRY_RUN" = 1 ]; then info "[probelauf] würde config/mnemo/proxy.env (Ollama-Schlüssel) erzeugen"
  else
    printf '# Secrets for mnemo-proxy (not in Git) -- see compose/system/proxy.yml\nMNEMO_OLLAMA_KEY=%s\n' \
      "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" > "$penv"
    chmod 600 "$penv"; ok "erzeugt: config/mnemo/proxy.env (Schlüssel für Editoren, z. B. Continue in VS Code)"
  fi
  # Host IP for access by IP address (Caddy default_sni, ADR-0128): without it
  # https://<ip>:1443/ gets a certificate for the internal Docker address
  # that no device trusts. Also added to existing files.
  if [ -f "$penv" ] && [ -n "$HOST_IP" ] && ! grep -q '^MNEMO_HOST_IP=' "$penv"; then
    if [ "$DRY_RUN" = 1 ]; then info "[probelauf] würde MNEMO_HOST_IP=$HOST_IP in proxy.env eintragen"
    else echo "MNEMO_HOST_IP=$HOST_IP" >> "$penv" && ok "proxy.env: Host-IP $HOST_IP für Zertifikate per IP-Aufruf"; fi
  fi
  # Installation-specific base setting: the non-root user that agent jobs
  # and knowledge fetches run as. Without this file the "mnemo" command and
  # the Job API (dashboard pages /jobs, /nachtschicht, /api/stats) fail
  # immediately -- found during the VM test run (ADR-0110).
  # Default: whoever runs the installer via sudo, otherwise the first normal user.
  local dep="$REPO_ROOT/config/mnemo/deployment.yml"
  if [ -f "$dep" ]; then ok "vorhanden: config/mnemo/deployment.yml"
  else
    local su="${SUDO_USER:-}"
    [ -z "$su" ] || [ "$su" = root ] && su=$(getent passwd 1000 | cut -d: -f1)
    if [ -z "$su" ]; then
      warn "Kein normaler Benutzer gefunden -- config/mnemo/deployment.yml aus der Vorlage anlegen und service_user eintragen"
    elif [ "$DRY_RUN" = 1 ]; then info "[probelauf] würde config/mnemo/deployment.yml anlegen (service_user: $su)"
    else
      sed "s/^service_user: .*/service_user: \"$su\"/" "$REPO_ROOT/config/mnemo/deployment.yml.example" > "$dep"
      ok "config/mnemo/deployment.yml angelegt (service_user: $su; für Agenten-Aufträge braucht er sudo ohne Passwort, siehe Vorlage)"
    fi
  fi
  local jc="$REPO_ROOT/config/mnemo/job-api-clients.json"
  if [ -f "$jc" ]; then ok "vorhanden: config/mnemo/job-api-clients.json"
  elif [ "$DRY_RUN" = 1 ]; then info "[probelauf] würde Job-API-Schlüssel erzeugen"
  else
    local k; k=$(gen 32)
    printf '{\n  "primary": {"key": "%s", "enabled": true, "rate_limit_per_minute": 10}\n}\n' "$k" > "$jc"; chmod 600 "$jc"
    ok "Job-API-Schlüssel erzeugt (für die Seiten Jobs/Wissen/Import/Backup/iCloud): $k"
  fi
  local ac="$REPO_ROOT/config/mnemo/api-clients.json"
  if [ -f "$ac" ]; then ok "vorhanden: config/mnemo/api-clients.json"
  elif [ "$DRY_RUN" = 1 ]; then info "[probelauf] würde Ask-API-Schlüssel erzeugen"
  else
    local hk; hk=$(gen 32)
    printf '{\n  "home-assistant": {"key": "%s", "rate_limit_per_minute": 60, "enabled": true}\n}\n' "$hk" > "$ac"; chmod 600 "$ac"
    printf '%s\n' "$hk" > "$REPO_ROOT/config/mnemo/api-key.secret"; chmod 600 "$REPO_ROOT/config/mnemo/api-key.secret"
    ok "Ask-API-Schlüssel erzeugt (config/mnemo/api-clients.json)"
  fi
  local hs="$REPO_ROOT/services/smarthome/homeassistant/config/secrets.yaml"
  if [ -f "$hs" ]; then ok "Home-Assistant-secrets.yaml vorhanden"
  elif [ "$DRY_RUN" = 1 ]; then info "[probelauf] würde eine leere Home-Assistant-secrets.yaml anlegen"
  else
    mkdir -p "$(dirname "$hs")"
    echo "# Home Assistant secrets (ADR-0006) -- fill in as needed" > "$hs"
    warn "Home-Assistant-secrets.yaml leer angelegt -- MQTT/Integrationen später eintragen"
  fi
}

# ============================================================ Phase: python
phase_python() {
  head1 "Host-Werkzeuge (Python)"
  local mods="faster_whisper piper trafilatura"
  if python3 -c "import faster_whisper, piper, trafilatura" 2>/dev/null; then ok "faster-whisper, piper-tts, trafilatura vorhanden"
  else run pip install --break-system-packages -q faster-whisper piper-tts trafilatura lxml_html_clean && ok "Python-Werkzeuge installiert ($mods)"; fi
  # Knowledge: podcasts/videos (yt-dlp, ADR-0102) -- yt-dlp needs a JS runtime (deno) for YouTube
  if command -v yt-dlp >/dev/null && python3 -c "import feedparser" 2>/dev/null; then ok "yt-dlp, feedparser vorhanden"
  else run pip install --break-system-packages -q "yt-dlp[default,curl-cffi]" feedparser && ok "yt-dlp, feedparser installiert"; fi
  if command -v deno >/dev/null; then ok "deno vorhanden (JS-Laufzeit für yt-dlp)"
  elif [ "$DRY_RUN" = 1 ]; then info "[probelauf] würde deno installieren"
  else
    local dz; dz=$(mktemp -d)
    curl -fsSL -o "$dz/deno.zip" https://github.com/denoland/deno/releases/latest/download/deno-x86_64-unknown-linux-gnu.zip \
      && python3 -c "import zipfile,sys;zipfile.ZipFile(sys.argv[1]).extract('deno','/usr/local/bin')" "$dz/deno.zip" \
      && chmod 755 /usr/local/bin/deno && ok "deno installiert" || warn "deno nicht installiert -- YouTube-Abrufe evtl. eingeschränkt"
    rm -rf "$dz"
  fi
  local vdir="$REPO_ROOT/services/voice/piper-voices"
  if ls "$vdir"/de_DE-thorsten-medium.onnx >/dev/null 2>&1; then ok "Piper-Stimme de_DE-thorsten-medium vorhanden"
  else run mkdir -p "$vdir" && run python3 -m piper.download_voices de_DE-thorsten-medium --data-dir "$vdir" && ok "Piper-Stimme geladen"; fi
  # ADR-0157: voices of the language packs chosen on the page "Sprachen"
  # (config/mnemo/sprachen.json survives a reinstall, the voice files don't)
  if [ -f "$REPO_ROOT/config/mnemo/sprachen.json" ]; then
    run python3 "$REPO_ROOT/scripts/sprachen/sprachpakete.py" nachladen && ok "Stimmen der Sprachpakete vorhanden" \
      || warn "Sprachpakete: Stimmen nicht geladen (Seite Sprachen erneut installieren)"
  fi

  # Knowledge map projection (ADR-0122): own venv for UMAP/scikit-learn.
  # The system Python can't hold the packages because of PEP 668 -- without
  # them the night shift only projects via PCA (numpy). Reproducible under
  # generated/ (not in the package), hence created via setup.sh. Expensive
  # (internet), so only when the venv is missing. No private data. If it
  # fails, the projection continues with the PCA fallback -- the install doesn't abort.
  if [ -f "$REPO_ROOT/services/ki/wissenskarte/setup.sh" ]; then
    if [ -d "$REPO_ROOT/generated/wissenskarte/venv" ]; then
      ok "Wissenskarte: UMAP-venv vorhanden"
    elif [ "$DRY_RUN" = 1 ]; then
      info "[probelauf] würde das UMAP-venv der Wissenskarte via setup.sh anlegen"
    else
      run bash "$REPO_ROOT/services/ki/wissenskarte/setup.sh" >/dev/null \
        && ok "Wissenskarte: UMAP-venv eingerichtet (schönere 2D-Projektion)" \
        || warn "Wissenskarte-venv nicht eingerichtet -- Projektion nutzt PCA-Fallback"
    fi
  fi

  # Strudel (TidalCycles im Browser, ADR-0202): ~5 MB Fremdcode, nicht im Paket,
  # daher per Skript geholt. Braucht Internet; schlägt es fehl, fehlt nur die
  # Kachel -- der Install bricht nicht ab.
  if ! wanted strudel; then info "TidalCycles/Strudel abgewählt -- übersprungen"
  elif ! in_scope strudel; then :
  elif [ -f "$REPO_ROOT/scripts/install/strudel-einrichten.sh" ]; then
    if [ -f "$REPO_ROOT/services/system/mnemo-tools/dashboard/strudel/index.mjs" ]; then
      ok "TidalCycles/Strudel: Bundle vorhanden"
    elif [ "$DRY_RUN" = 1 ]; then
      info "[probelauf] würde das Strudel-Bundle (TidalCycles) holen"
    else
      run bash "$REPO_ROOT/scripts/install/strudel-einrichten.sh" >/dev/null \
        && ok "TidalCycles/Strudel: Bundle eingerichtet (/strudel/)" \
        || warn "Strudel-Bundle nicht geholt -- Kachel TidalCycles bleibt leer, später nachholen"
    fi
  fi
}

# ============================================================ Phase: wiki
phase_wiki() {
  head1 "MediaWiki"
  wanted wiki || { info "MediaWiki abgewählt -- übersprungen"; return 0; }
  local ls="$REPO_ROOT/services/wiki/mediawiki/LocalSettings.php"
  if [ -f "$ls" ]; then
    ok "LocalSettings.php vorhanden"
    grep -q MnemosyneumSettings.php "$ls" && ok "Mnemosyneum-Anpassungen eingebunden" \
      || { run bash -c "printf '\n# Mnemosyneum customizations (ADR-0097)\nrequire_once \"\$IP/MnemosyneumSettings.php\";\n' >> '$ls'"; ok "Mnemosyneum-Anpassungen ergänzt"; }
    return 0
  fi
  if [ ! -f "$REPO_ROOT/compose/wiki/.env" ]; then
    # Normal in a dry run: phase secrets only announced the file
    [ "$DRY_RUN" = 1 ] && { info "[probelauf] würde MediaWiki per CLI-Installer einrichten"; return 0; }
    fail "compose/wiki/.env fehlt -- erst Phase secrets"; return 1
  fi
  # shellcheck disable=SC1091
  set -a; . "$REPO_ROOT/compose/wiki/.env"; set +a
  local img; img=$(grep -E '^\s+image: mediawiki' "$REPO_ROOT/compose/wiki/mediawiki.yml" | awk '{print $2}' | head -1)
  run mkdir -p "$REPO_ROOT/services/wiki/mediawiki/images" "$REPO_ROOT/services/wiki/mariadb"
  run compose wiki compose/wiki/mediawiki.yml up -d mariadb
  info "warte auf die Datenbank …"; [ "$DRY_RUN" = 1 ] || sleep 20
  # CLI installer in a bare container (MEDIAWIKI.md, gotcha 1: never start
  # with a mounted LocalSettings.php that doesn't exist yet)
  run docker rm -f mediawiki-installer
  run docker run --name mediawiki-installer --network wiki-network "$img" php maintenance/run.php install \
    --dbtype=mysql --dbserver=mediawiki-db --dbname="${MEDIAWIKI_DB_NAME:-}" --dbuser="${MEDIAWIKI_DB_USER:-}" \
    --dbpass="${MEDIAWIKI_DB_PASSWORD:-}" --installdbuser="${MEDIAWIKI_DB_USER:-}" --installdbpass="${MEDIAWIKI_DB_PASSWORD:-}" \
    --server="https://mnemo-wiki.local" --scriptpath="" --pass="${MEDIAWIKI_ADMIN_PASSWORD:-}" --lang=de \
    "Mnemosyneum Wiki" "${MEDIAWIKI_ADMIN_USER:-Admin}"
  run docker cp mediawiki-installer:/var/www/html/LocalSettings.php "$ls"
  run docker rm mediawiki-installer
  run bash -c "printf '\n# Mnemosyneum customizations (ADR-0097)\nrequire_once \"\$IP/MnemosyneumSettings.php\";\n' >> '$ls'"
  ok "MediaWiki eingerichtet (Admin: ${MEDIAWIKI_ADMIN_USER:-Admin}, Passwort in compose/wiki/.env)"
}

# ============================================================ Phase: stacks
# Compose file -> building block that can be deselected (empty = core, always installed).
stack_component() {
  case "$1" in
    compose/smarthome/zigbee2mqtt.yml) echo zigbee ;;
    compose/smarthome/mosquitto.yml|compose/smarthome/homeassistant.yml) echo smarthome ;;
    compose/smarthome/sprache.yml) echo sprache ;;
    compose/smarthome/musik.yml) echo musik ;;
    compose/smarthome/matter.yml) echo matter ;;
    compose/wiki/*) echo wiki ;;
    compose/medien/*) echo medien ;;
    compose/security/vaultwarden.yml) echo vaultwarden ;;
    compose/ki/searxng.yml) echo suche ;;
    compose/ki/werkzeuge.yml) echo code ;;
    compose/ki/mcpo.yml) echo mcpo ;;
    compose/system/fritzing.yml) echo fritzing ;;
  esac
}
# Building block -> its stacks ("project:file" per line), for overview/removal.
component_files() {
  local spec
  for spec in "${STACKS[@]}"; do
    [ "$(stack_component "${spec#*:}")" = "$1" ] && echo "$spec"
  done
}
# Order: AI, smart home, wiki, media, security, the proxy last
STACKS=(ki:compose/ki/ollama.yml ki:compose/ki/searxng.yml ki:compose/ki/mcpo.yml ki-werkzeuge:compose/ki/werkzeuge.yml
        smarthome:compose/smarthome/mosquitto.yml smarthome:compose/smarthome/zigbee2mqtt.yml
        smarthome:compose/smarthome/sprache.yml smarthome:compose/smarthome/homeassistant.yml
        smarthome:compose/smarthome/musik.yml smarthome:compose/smarthome/matter.yml
        wiki:compose/wiki/mediawiki.yml
        medien:compose/medien/immich.yml medien:compose/medien/navidrome.yml medien:compose/medien/jellyfin.yml
        security:compose/security/vaultwarden.yml
        system:compose/system/fritzing.yml
        system:compose/system/proxy.yml)
phase_stacks() {
  head1 "Docker-Stacks starten"
  local spec proj file
  # n8n runs in the container as user "node" (UID 1000) and must write into
  # its data directory. If Docker creates the folder on first start, it
  # belongs to root -> n8n ends up in a restart loop ("EACCES ...
  # /home/node/.n8n/config", found during the VM test run, ADR-0110).
  local n8n_data="$REPO_ROOT/services/ki/n8n/data"
  if [ ! -d "$n8n_data" ] || { [ "$(stat -c %u "$n8n_data")" = 0 ] && [ -z "$(ls -A "$n8n_data")" ]; }; then
    run mkdir -p "$n8n_data" && run chown 1000:1000 "$n8n_data" && ok "n8n-Datenordner für den Container-Benutzer vorbereitet"
  fi
  # MQTT only with login (ADR-0112): users, password file and the
  # Zigbee2MQTT credentials MUST exist before the broker starts the first time --
  # mosquitto.conf refers to the password file; without it, it won't start.
  if in_scope smarthome && [ ! -f "$REPO_ROOT/services/smarthome/mosquitto/config/passwd" ]; then
    run bash "$REPO_ROOT/scripts/mqtt-zugang.sh" >/dev/null && ok "MQTT-Zugang angelegt (config/mnemo/mqtt-zugang.secret)"
    info "Home Assistant: MQTT-Integration mit Benutzer 'homeassistant' und dem Passwort aus config/mnemo/mqtt-zugang.secret einrichten"
  fi
  # External LLM (optional): the Open WebUI Compose file includes generated/
  # externes-llm.env via env_file -- the file MUST exist, otherwise
  # `docker compose up` fails. Create it empty (= Ollama only); the content
  # comes later from the dashboard tile via scripts/ki/externes-llm-anwenden.sh.
  run mkdir -p "$REPO_ROOT/generated"
  [ -f "$REPO_ROOT/generated/externes-llm.env" ] || { : > "$REPO_ROOT/generated/externes-llm.env"; chmod 600 "$REPO_ROOT/generated/externes-llm.env"; }
  # Create the secret config from the template if none exists yet (0600, not in the package).
  if [ ! -f "$REPO_ROOT/config/mnemo/zugaenge/externes-llm.json" ]; then
    run mkdir -p "$REPO_ROOT/config/mnemo/zugaenge"
    run cp "$REPO_ROOT/config/mnemo/externes-llm.example.json" "$REPO_ROOT/config/mnemo/zugaenge/externes-llm.json"
    run chmod 600 "$REPO_ROOT/config/mnemo/zugaenge/externes-llm.json" && ok "Externes-LLM-Konfig angelegt (Kachel „Externes LLM“)"
  fi
  # Central model choice: Open WebUI bind-mounts ki-modelle.json, so it MUST
  # exist before `compose up` (Docker would create a directory instead).
  # The template holds the small models for 6 GB cards; bigger GPU -> edit it.
  if [ ! -f "$REPO_ROOT/config/mnemo/ki-modelle.json" ]; then
    run cp "$REPO_ROOT/config/mnemo/ki-modelle.example.json" "$REPO_ROOT/config/mnemo/ki-modelle.json" && ok "KI-Modellwahl angelegt (config/mnemo/ki-modelle.json)"
  fi
  # Private knowledge (ADR-0106): the owner's e-mail stays local (gitignored).
  # The template is empty, i.e. fail-closed: nobody sees private objects until
  # the owner enters their Open WebUI e-mail (wiki: Wissensobjekte).
  if [ ! -f "$REPO_ROOT/config/mnemo/privacy.json" ]; then
    run cp "$REPO_ROOT/config/mnemo/privacy.example.json" "$REPO_ROOT/config/mnemo/privacy.json" && ok "Privat-Freigabe angelegt (config/mnemo/privacy.json, noch leer)"
  fi

  # ADR-0191: mcpo exposes the MCP tools to the local chat. Its env_file with a
  # dedicated "mcpo" Ask-API key must exist before `compose up` (env_file), so
  # create the client (if missing) and write the env. The owner still adds the
  # OpenAPI server http://mcpo:8000 in Open WebUI -> Werkzeuge (manual, wiki).
  if wanted mcpo && [ ! -f "$REPO_ROOT/compose/ki/mcpo.env" ] && [ "$DRY_RUN" = 0 ]; then
    local ac="$REPO_ROOT/config/mnemo/api-clients.json"
    if [ -f "$ac" ]; then
      # Append an "mcpo" client with a fresh key if there is none yet.
      MCPO_KEY=$(python3 - "$ac" <<'PY'
import json, secrets, sys
p = sys.argv[1]
d = json.load(open(p))
if "mcpo" not in d:
    d["mcpo"] = {"key": "mcpo-" + secrets.token_urlsafe(24),
                 "rate_limit_per_minute": 60, "enabled": True,
                 "note": "mcpo -> local Open WebUI chat (ADR-0191)"}
    json.dump(d, open(p, "w"), ensure_ascii=False, indent=2)
print(d["mcpo"]["key"])
PY
)
      (umask 077; printf 'MNEMO_API_KEY=%s\n' "$MCPO_KEY" > "$REPO_ROOT/compose/ki/mcpo.env")
      ok "mcpo-Schlüssel angelegt (config/mnemo/api-clients.json, compose/ki/mcpo.env)"
      # The Ask API reads the client list at start -- reload it so the new key works.
      command -v systemctl >/dev/null && systemctl try-reload-or-restart mnemo-ask-api.service 2>/dev/null || true
    else
      warn "mcpo übersprungen -- erst der Ask-API-Schlüssel (config/mnemo/api-clients.json)"
    fi
  fi

  # ADR-0174: code execution for the chat -- token for Open WebUI and a work folder the
  # notebook user (UID 1000) may write. Created once, never in the package.
  if wanted code && [ ! -f "$REPO_ROOT/config/mnemo/zugaenge/jupyter.env" ]; then
    run mkdir -p "$REPO_ROOT/config/mnemo/zugaenge" "$REPO_ROOT/services/ki/jupyter/arbeit"
    if [ "$DRY_RUN" = 0 ]; then
      (umask 077; echo "JUPYTER_TOKEN=$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))')" > "$REPO_ROOT/config/mnemo/zugaenge/jupyter.env")
    fi
    run chown 1000:100 "$REPO_ROOT/services/ki/jupyter/arbeit" && ok "Code-Ausführung: Zugang und Arbeitsordner angelegt"
  fi
  # ADR-0173 follow-up: the coding model gets its own Ollama on the second GPU
  # (compose profile "zweite-gpu"). With one GPU it is left out and the coding
  # router sends to the main instance instead (/etc/mnemosyneum/coder-router.env).
  local gpus=0
  command -v nvidia-smi >/dev/null && gpus=$(nvidia-smi -L 2>/dev/null | grep -c '^GPU')
  run mkdir -p /etc/mnemosyneum
  if [ "$gpus" -ge 2 ]; then
    export COMPOSE_PROFILES=zweite-gpu
    [ "$DRY_RUN" = 0 ] && echo "CODER_ZIEL=127.0.0.1:11437" > /etc/mnemosyneum/coder-router.env
    ok "Zwei GPUs: Coding-Modell auf der zweiten Karte"
  else
    [ "$DRY_RUN" = 0 ] && echo "CODER_ZIEL=127.0.0.1:11434" > /etc/mnemosyneum/coder-router.env
    info "Eine GPU: Coding-Modell teilt sich die Karte mit dem Chat-Modell"
  fi

  for spec in "${STACKS[@]}"; do
    proj=${spec%%:*}; file=${spec#*:}
    [ -f "$REPO_ROOT/$file" ] || { warn "fehlt: $file"; continue; }
    local comp; comp=$(stack_component "$file")
    if [ -n "$comp" ] && ! wanted "$comp"; then info "abgewählt, übersprungen: $file"; continue; fi
    in_scope "$comp" || continue   # --hinzufuegen: only the components named
    if [ "$file" = compose/smarthome/zigbee2mqtt.yml ] && ! ls /dev/serial/by-id/* >/dev/null 2>&1; then
      # Info instead of warning: the normal case on VMs/servers without a stick.
      info "Kein Zigbee-Stick gefunden -- Zigbee2MQTT übersprungen (später: --phase stacks)"; continue
    fi
    if [ "$file" = compose/wiki/mediawiki.yml ] && [ ! -f "$REPO_ROOT/services/wiki/mediawiki/LocalSettings.php" ] && [ "$DRY_RUN" = 0 ]; then
      warn "MediaWiki übersprungen -- erst Phase wiki"; continue
    fi
    # mcpo needs its secret env_file (created above when selected); without it
    # `compose up` would fail -- skip cleanly when it is not configured.
    if [ "$file" = compose/ki/mcpo.yml ] && [ ! -f "$REPO_ROOT/compose/ki/mcpo.env" ]; then
      info "mcpo übersprungen (keine mcpo.env)"; continue
    fi
    # On the first run Docker downloads the images here (some several GB) -- hence
    # with visible running time instead of silently into the log (ADR-0128).
    run_long "Starte $(basename "$file" .yml)" "beim ersten Mal Images laden, einige Minuten" \
      compose "$proj" "$file" up -d && ok "$file (Projekt $proj)"
  done
  # Zigbee2MQTT only creates its configuration.yaml on first start --
  # then add the MQTT credentials there, otherwise the broker rejects it
  local z2m="$REPO_ROOT/services/smarthome/zigbee2mqtt/data/configuration.yaml"
  if [ -f "$z2m" ] && ! grep -q '!secret mqtt_password' "$z2m"; then
    run bash "$REPO_ROOT/scripts/mqtt-zugang.sh" >/dev/null && run docker restart zigbee2mqtt >/dev/null \
      && ok "Zigbee2MQTT: MQTT-Zugang eingetragen"
  fi
  # Local voice control (ADR-0115): the services are running now; Home Assistant
  # needs an access token for the setup that only the owner can create after
  # logging in for the first time -- hence a hint instead of automation
  if in_scope smarthome; then
    info "Sprachsteuerung: in Home Assistant einen langlebigen Token erzeugen (Profil -> Sicherheit), in eine Datei legen und"
    info "  python3 scripts/sprache-einrichten.py --token-datei <datei>  ausführen (Wiki: Sprache über Home Assistant)"
    # Camera tile (ADR-0117): needs its own HA token on the server.
    info "Kamera-Kachel: langlebigen HA-Token in config/mnemo/zugaenge/ha-kameras.secret legen (chmod 600) --"
    info "  dann zeigt die Dashboard-Kachel 'Kameras' die eigenen Home-Assistant-Kameras (Wiki: Kameras ansehen)"
  fi
  # 3D from photos (ADR-0119): own user + isolated work area, build images
  # (OpenMVS is compiled -- 20-40 min the first time), download model weights
  # (~1.9 GB, never in the package), start the services without network.
  # If it fails (e.g. no internet), the installation continues.
  if ! wanted 3d; then info "3D aus Fotos abgewählt -- übersprungen"
  elif ! in_scope 3d; then :   # --hinzufuegen ohne 3d: nicht anfassen
  elif [ -f "$REPO_ROOT/scripts/3d-aus-fotos/einrichten.sh" ]; then
    run_long "3D aus Fotos einrichten" "beim ersten Mal 20-40 min" bash "$REPO_ROOT/scripts/3d-aus-fotos/einrichten.sh" \
      && ok "3D aus Fotos eingerichtet (Kachel '3D aus Fotos', Nachweis: scripts/3d-aus-fotos/isolation-check.py)" \
      || info "3D aus Fotos später nachholen: sudo scripts/3d-aus-fotos/einrichten.sh"
  fi
  # Music Assistant (ADR-0116): initial setup right away, otherwise any device
  # on the home network could create the administrator. The Navidrome user and
  # HA token only exist after logging in there -- hence a hint for these steps.
  if in_scope musik && [ -f "$REPO_ROOT/compose/smarthome/musik.yml" ]; then
    run python3 "$REPO_ROOT/scripts/musik-einrichten.py" && ok "Music Assistant: Grundeinrichtung erledigt (Zugang in config/mnemo/zugaenge/)"
    info "Musik: in Navidrome einen Benutzer (kein Admin) anlegen, dann"
    info "  python3 scripts/musik-einrichten.py --navidrome-benutzer <name> --navidrome-passwort-datei <datei> --ha-token-datei <datei>"
    info "  Sprachgerät als Lautsprecher (ADR-0223): zusätzlich --ha-lautsprecher media_player.<name>"
  fi
  # Matter (ADR-0120): the Matter server is running now (port 5580). The HA
  # integration connects to it -- set up once, since it expects a URL and
  # isn't discovered automatically. The owner then pairs devices with the
  # Home Assistant app (QR code).
  if in_scope matter && [ -f "$REPO_ROOT/compose/smarthome/matter.yml" ]; then
    info "Matter: in Home Assistant die Integration 'Matter (BETA)' hinzufügen und als Server-Adresse"
    info "  ws://127.0.0.1:5580/ws eintragen (Wiki: Matter). Geräte dann per HA-App am Handy koppeln."
  fi
  info "Optional, nicht automatisch: compose/medien/icloudpd.yml (über die Seite /icloud)"
}

# ============================================================ Phase: services
phase_services() {
  head1 "Host-Dienste"
  run ln -sfn "$REPO_ROOT/scripts/mnemo" /usr/local/bin/mnemo && ok "Befehl 'mnemo'"
  # Custom dashboard tiles (home network devices like Pi-hole, printer, router):
  # create an empty template if no own file exists yet. Guide: wiki
  # "Eigene Dashboard-Kacheln" (docs/wiki/04-betrieb/eigene-dashboard-kacheln.md).
  local dash="$REPO_ROOT/services/system/mnemo-tools/dashboard"
  if [ ! -f "$dash/dashboard-custom.js" ]; then
    run cp "$dash/dashboard-custom.example.js" "$dash/dashboard-custom.js" && ok "Vorlage für eigene Dashboard-Kacheln angelegt"
  else
    info "eigene Dashboard-Kacheln vorhanden: dashboard-custom.js"
  fi
  # OpenMediaVault (optional, phase omv): add a tile if installed and not yet
  # listed -- the dashboard fills in "{host}" itself
  if command -v omv-confdbadm >/dev/null && [ -f "$dash/dashboard-custom.js" ] && ! grep -q 'OpenMediaVault' "$dash/dashboard-custom.js"; then
    run sed -i 's#^(window.DASHBOARD_CONFIG = window.DASHBOARD_CONFIG || { services: \[\] }).services.push($#&\n  { name: "OpenMediaVault", description: "NAS · Platten · Freigaben", icon: "🗄️", url: "http://{host}:880/" },#' \
      "$dash/dashboard-custom.js" && ok "Dashboard-Kachel OpenMediaVault ergänzt"
  fi
  # Link list "Webprojekte" (own websites) -- only where present; as a private
  # project it isn't part of the installation package
  if [ -f "$REPO_ROOT/scripts/update-webprojekte.py" ]; then
    if [ ! -f "$REPO_ROOT/config/mnemo/webprojekte.json" ] && [ -f "$REPO_ROOT/config/mnemo/webprojekte.example.json" ]; then
      run cp "$REPO_ROOT/config/mnemo/webprojekte.example.json" "$REPO_ROOT/config/mnemo/webprojekte.json" && ok "Vorlage für Webprojekte angelegt"
    fi
    run python3 "$REPO_ROOT/scripts/update-webprojekte.py" >/dev/null && ok "Linkliste Webprojekte erzeugt"
  fi
  # Test service (ADR-0108): system user mnemo-dienst + work area
  # /var/lib/mnemo-dienst MUST exist before the units, otherwise
  # mnemo-dienst-worker.service fails on "User=". Without a website configuration
  # the script only creates an empty placeholder; the worker then exits immediately.
  # (The test service is a private project and missing from the package -> only where present)
  if [ -f "$REPO_ROOT/scripts/dienst/dienst-setup.sh" ]; then
    run bash "$REPO_ROOT/scripts/dienst/dienst-setup.sh" >/dev/null && ok "Testdienst: Benutzer und isolierter Arbeitsbereich"
  fi
  # Security checks (ADR-0111): install the check tools -- private project,
  # missing from the package -> only where present
  if [ -f "$REPO_ROOT/scripts/sicherheit/einrichten.sh" ]; then
    run bash "$REPO_ROOT/scripts/sicherheit/einrichten.sh" >/dev/null && ok "Sicherheitschecks: Prüfwerkzeuge installiert"
  fi
  # Night shift (ADR-0107): own settings from the template if none exist yet
  if [ ! -f "$REPO_ROOT/config/mnemo/nachtschicht.json" ]; then
    run cp "$REPO_ROOT/config/mnemo/nachtschicht.example.json" "$REPO_ROOT/config/mnemo/nachtschicht.json" && ok "Nachtschicht-Einstellungen angelegt (Seite /nachtschicht)"
  fi
  # Alarm agent (ADR-0123): watcher config from the template if none exists yet.
  # Price alarm, disk-full and service errors are preconfigured in it; the
  # permanent service mnemosyneum-alarme.service checks them (the systemd loop
  # further down enables it). An earlier timer is replaced.
  run systemctl disable --now mnemosyneum-alarme.timer >/dev/null 2>&1 || true
  run rm -f /etc/systemd/system/mnemosyneum-alarme.timer
  if [ ! -f "$REPO_ROOT/config/mnemo/alarme.json" ]; then
    run cp "$REPO_ROOT/config/mnemo/alarme.example.json" "$REPO_ROOT/config/mnemo/alarme.json" && ok "Alarm-Agent eingerichtet (Kachel „Alarme“, Preisalarm vorkonfiguriert)"
  fi
  # Transcript service (sprint 040): own user mnemo-transkript + Whisper model
  # MUST exist before mnemo-transkript.service (the unit runs as this user and
  # offline). Isolation of third-party data.
  if [ -f "$REPO_ROOT/services/ki/transkript/einrichten.sh" ]; then
    run bash "$REPO_ROOT/services/ki/transkript/einrichten.sh" >/dev/null \
      && ok "Transkript-Dienst: Benutzer + Whisper-Modell bereit (YouTube-Curator)"
  fi
  # Sound library (ADR-0225): works without these models too, only slower and without voices
  if ! wanted tonbibliothek; then info "Modelle der Tonbibliothek abgewählt -- sie läuft auf dem Prozessor"
  elif in_scope tonbibliothek || in_scope ""; then
    run bash "$REPO_ROOT/scripts/ton-einrichten.sh" >/dev/null && ok "Tonbibliothek: Modelle bereit (Kachel „Tonbibliothek“)" \
      || info "Tonbibliothek später nachholen: sudo scripts/ton-einrichten.sh"
  fi
  # Games (ADR-0227): the library works without them; the network share and the drawing tools are
  # only needed for the handheld.
  if ! wanted spiele; then info "Spiele abgewählt -- Sammlung ohne Verbindung zum Handheld"
  elif in_scope spiele || in_scope ""; then
    run env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends smbclient python3-pil python3-numpy librsvg2-bin ffmpeg >/dev/null \
      && ok "Spiele: bereit (Kachel „Spiele“)" || info "Spiele: smbclient, python3-pil, python3-numpy und librsvg2-bin später nachinstallieren"
  fi
  # Wake word automation (Nemo): the scripts are a package template under
  # services/ki/wakeword/. Runtime data (venv, models, RECORDINGS)
  # lives under generated/wakeword/ and is deliberately NOT in the package -- either
  # reproducible (venv/models) or private voice data (samples_real*).
  # Roll out the scripts here (so the recorder/update units find them) and,
  # if the venv is missing, set up the training environment once. Never
  # create or copy recordings.
  if [ -d "$REPO_ROOT/services/ki/wakeword" ]; then
    local ww="$REPO_ROOT/generated/wakeword"
    run mkdir -p "$ww" "$ww/samples_real" "$ww/samples_real_negativ"
    run cp "$REPO_ROOT"/services/ki/wakeword/*.py \
           "$REPO_ROOT"/services/ki/wakeword/*.sh "$ww/"
    run chmod +x "$ww/naechtliche-aktualisierung.sh" "$ww/setup.sh"
    # 2026-12-05: training is paused and its ~40 GB of data were removed on the
    # owner's wish (docs/TODO.md "Weckwort-Training neu denken"). So no automatic
    # setup.sh any more -- it would download all of it again. By hand when needed:
    #   bash generated/wakeword/setup.sh
    ok "Wake-Word-Skripte ausgerollt (Aufnahmeseite; Training pausiert)"
  fi

  local u units=() enable=()
  for u in "$REPO_ROOT"/scripts/systemd/*.service "$REPO_ROOT"/scripts/systemd/*.timer \
           "$REPO_ROOT"/services/system/*/*.service "$REPO_ROOT"/services/system/*/*.timer \
           "$REPO_ROOT"/services/ki/*/*.service; do
    [ -f "$u" ] || continue
    local b; b=$(basename "$u")
    case "$b" in
      mnemosyneum-leds-off.service) command -v openrgb >/dev/null || { info "übersprungen: $b (OpenRGB nicht installiert, nur für RGB-Hardware)"; continue; } ;;
      mnemosyneum-gpu-persistence.service) command -v nvidia-smi >/dev/null || { info "übersprungen: $b (keine NVIDIA-GPU)"; continue; } ;;
      # Wake word retraining paused (2026-12-05, see above): not enabled by the installer.
      mnemosyneum-wakeword-update.timer|mnemosyneum-wakeword-update.service) info "übersprungen: $b (Weckwort-Training pausiert)"; continue ;;
      # Fan control only makes sense with an NVIDIA GPU; the unit itself stays
      # inactive until /etc/mnemosyneum/gpu-fan.conf is written (wiki gpu-luefter).
      mnemosyneum-gpu-fan.service) command -v nvidia-smi >/dev/null || { info "übersprungen: $b (keine NVIDIA-GPU)"; continue; } ;;
      # Mirror for the Mac app's git access (ADR-0172) exists only where the Mac agent's git account is set up.
      mnemosyneum-spiegel-sync.service|mnemosyneum-spiegel-sync.timer)
        [ -d /srv/git/mnemosyneum.git ] || { info "übersprungen: $b (kein Git-Spiegel für den Mac eingerichtet)"; continue; } ;;
      # Telegram bridge (ADR-0187) only where a bot token is configured (config-gated secret).
      mnemo-telegram.service)
        [ -f "$REPO_ROOT"/config/mnemo/zugaenge/telegram.json ] || { info "übersprungen: $b (keine Telegram-Konfig)"; continue; } ;;
      # Fokus-Briefing (ADR-0194): nur mit Konfig (config-gated, opt-in).
      mnemo-briefing.timer|mnemo-briefing.service)
        [ -f "$REPO_ROOT"/config/mnemo/zugaenge/briefing.json ] || { info "übersprungen: $b (kein Fokus-Briefing konfiguriert)"; continue; } ;;
      # Morgenbriefing (ADR-0197): nur mit Konfig (config-gated, opt-in).
      mnemo-morgenbriefing.timer|mnemo-morgenbriefing.service)
        [ -f "$REPO_ROOT"/config/mnemo/zugaenge/morgenbriefing.json ] || { info "übersprungen: $b (kein Morgenbriefing konfiguriert)"; continue; } ;;
      mnemosyneum-cpu-power.service) ls /sys/devices/system/cpu/cpufreq/policy0/energy_performance_preference >/dev/null 2>&1 || { info "übersprungen: $b (CPU ohne EPP)"; continue; } ;;
      # Snapshots and scrub require Btrfs data disks (reference server);
      # on ext4/xfs they would fail daily/monthly (VM test run, ADR-0110)
      mnemosyneum-btrfs-scrub.*|mnemosyneum-media-snapshot.*)
        [ "$(stat -f -c %T "${ARCHIVE:-/}/" 2>/dev/null)" = btrfs ] || { info "übersprungen: $b (Datenordner nicht auf Btrfs)"; continue; } ;;
    esac
    units+=("$u")
    # Enable timers instead of their service units; permanent services directly.
    # The Zigbee reconnect unit has no [Install]: udev pulls it in on demand.
    if [[ "$b" == mnemosyneum-zigbee-reconnect.service ]]; then :
    elif [[ "$b" == *.timer ]]; then enable+=("$b")
    elif [ ! -f "${u%.service}.timer" ]; then enable+=("$b"); fi
  done
  for u in "${units[@]}"; do run install -m 0644 "$u" /etc/systemd/system/; done
  # udev rules (e.g. Zigbee stick re-plug -> restart Zigbee2MQTT)
  local r
  for r in "$REPO_ROOT"/services/system/*/*.rules; do
    [ -f "$r" ] && run install -m 0644 "$r" /etc/udev/rules.d/
  done
  run udevadm control --reload
  run systemctl daemon-reload
  for u in "${enable[@]}"; do run systemctl enable --now "$u" >/dev/null && ok "aktiv: $u"; done
}

# ============================================================ Phase: ai
phase_ai() {
  head1 "KI-Inhalte"
  if [ "$DRY_RUN" = 1 ] && ! docker ps --format '{{.Names}}' 2>/dev/null | grep -qx ollama; then
    info "[probelauf] würde Modelle laden (qwen3:8b, bge-m3, qwen2.5-coder 7b/1.5b), Open WebUI konfigurieren, n8n-Abläufe einspielen"
    return 0
  fi
  if ! docker ps --format '{{.Names}}' | grep -qx ollama; then fail "Container ollama läuft nicht -- erst Phase stacks"; return 1; fi
  local m
  # qwen3:8b = chat, bge-m3 = embeddings (search), qwen2.5-coder 7b/1.5b =
  # local coding assistant "Mnemo-Coder" and autocomplete in the editor
  for m in qwen3:8b bge-m3 qwen2.5-coder:7b qwen2.5-coder:1.5b; do
    # exact match incl. size (otherwise 1.5b would wrongly count as 7b)
    if docker exec ollama ollama list 2>/dev/null | grep -qE "^${m//./\.}([: ]|$)"; then ok "Modell $m vorhanden"
    else run docker exec ollama ollama pull "$m" && ok "Modell $m geladen"; fi
  done
  if [ -f "$REPO_ROOT/services/ki/openwebui/data/webui.db" ]; then
    run python3 "$REPO_ROOT/scripts/openwebui_seed_config.py" && ok "Open WebUI konfiguriert (Deutsch, qwen3:8b, Mnemo-Coder, num_ctx 8192, RAG-Filter)"
  else
    warn "Open WebUI noch nicht initialisiert -- einmal im Browser öffnen, Konto anlegen, dann: --phase ai"
  fi
  # n8n flows of the knowledge pipeline (controller + active curators).
  # Website curator since the web sources sprint, YouTube curator since
  # sprint 040 (needs the host transcript service, see above).
  if docker ps --format '{{.Names}}' | grep -qx n8n; then
    local wf id
    for wf in Knowledge-Curator-Markdown-V1 Knowledge-Curator-Website-V1 Knowledge-Curator-YouTube-V1 Knowledge-Pipeline-Controller; do
      id=$(python3 -c "import json;print(json.load(open('$REPO_ROOT/workflows/$wf.json'))['id'])")
      run docker cp "$REPO_ROOT/workflows/$wf.json" "n8n:/tmp/$wf.json"
      run docker exec n8n n8n import:workflow --input="/tmp/$wf.json"
      run docker exec n8n n8n publish:workflow --id="$id"
    done
    run docker restart n8n && ok "n8n-Abläufe eingespielt und veröffentlicht"
  else warn "n8n läuft nicht -- Wissenspipeline-Abläufe nicht eingespielt"; fi
  if [ "$WITH_KNOWLEDGE" = 1 ]; then
    run systemd-run --unit=mnemo-knowledge-pipeline --collect "$REPO_ROOT/scripts/knowledge-pipeline-run.sh" \
      && ok "Wissenspipeline läuft im Hintergrund (systemctl status mnemo-knowledge-pipeline)"
  else
    info "Wissensdatenbank aufbauen (dauert): scripts/knowledge-pipeline-run.sh -- oder Installer mit --with-knowledge"
  fi

  # Local coding agent (ADR-0141): own unprivileged user and work folder.
  # It runs in a hardened unit without network (scripts/agents/lokal.sh);
  # nothing else is set up here. Proof: scripts/agents/lokal.sh --check
  if ! id mnemo-ki >/dev/null 2>&1; then
    run useradd --system --user-group --no-create-home --home-dir /srv/mnemo-ki/home \
      --shell /usr/sbin/nologin mnemo-ki && ok "Benutzer mnemo-ki für den lokalen Agenten angelegt"
  fi
  run install -d -o mnemo-ki -g mnemo-ki -m 0700 /srv/mnemo-ki
  # Project folders the agent builds in (MNEMO_AGENT_PROJEKT) and their tested,
  # published copies; Caddy may serve the latter
  # read-only through a local snippet (services/system/proxy/lokal/, not in git).
  run install -d -o mnemo-ki -g mnemo-ki -m 0755 /srv/mnemo-ki/ausgabe
  run install -d -m 0755 /srv/mnemo-ki/veroeffentlicht
  # Browser automation for the client's UI acceptance tests (scripts/agents/abnahme/,
  # imported by absolute path; the sandbox has no network). Root-owned under /opt so the
  # agent cannot change it. playwright-core 1.61.0 is the last release for Node 18
  # (1.62 needs Node 20); it drives the system chromium, no browser download.
  if command -v npm >/dev/null && command -v chromium >/dev/null; then
    run install -d -m 0755 /opt/mnemosyneum-node
    [ -f /opt/mnemosyneum-node/package.json ] || run sh -c 'printf "{\"name\":\"mnemosyneum-node-werkzeuge\",\"private\":true}\n" > /opt/mnemosyneum-node/package.json'
    run sh -c 'cd /opt/mnemosyneum-node && npm install --silent --no-audit --no-fund playwright-core@1.61.0'
  else
    info "übersprungen: playwright-core für UI-Abnahmen (npm oder chromium fehlt)"
  fi
  run install -d -m 0755 "$REPO/services/system/proxy/lokal"

  # Webflyer agent (ADR-0142): customer flyers are third-party data -> own user,
  # work area outside the repo/backups, processing in a sandbox without network.
  if ! id mnemo-webflyer >/dev/null 2>&1; then
    run useradd --system --user-group --no-create-home --home-dir /var/lib/mnemo-webflyer \
      --shell /usr/sbin/nologin mnemo-webflyer && ok "Benutzer mnemo-webflyer angelegt"
  fi
  run install -d -o mnemo-webflyer -g mnemo-webflyer -m 0700 /var/lib/mnemo-webflyer
  # Reading flyers needs a vision model (~6 GB); only worth it with a GPU.
  if has_nvidia; then
    if docker exec ollama ollama list 2>/dev/null | grep -q '^qwen2.5vl:7b'; then ok "Modell qwen2.5vl:7b vorhanden"
    else run docker exec ollama ollama pull qwen2.5vl:7b && ok "Modell qwen2.5vl:7b geladen (Webflyer)"; fi
  fi
  # Local image generation (ComfyUI + FLUX, ADR-0143): GPU with >= 16 GB only.
  # The script is idempotent and skips itself without an NVIDIA GPU.
  if has_nvidia; then
    run bash "$REPO_ROOT/scripts/bilder-einrichten.sh" && ok "Bilderzeugung eingerichtet (ComfyUI)"
  fi
}

# ============================================================ Phase: verify
phase_verify() {
  head1 "Gesamtprüfung"
  if [ "$DRY_RUN" = 1 ]; then info "[probelauf] Gesamtprüfung erst nach der echten Installation"; return 0; fi
  local total healthy
  total=$(docker ps -q 2>/dev/null | wc -l); healthy=$(docker ps --format '{{.Status}}' 2>/dev/null | grep -c healthy)
  [ "$total" -gt 0 ] && ok "$total Container laufen, $healthy davon healthy" || fail "Keine Container laufen"
  docker ps --format '{{.Names}} {{.Status}}' 2>/dev/null | grep -iE 'unhealthy|restarting' | while read -r l; do warn "Container: $l"; done
  local url
  local urls=("https://localhost/" "https://localhost:1443/" "https://localhost:9443/health")
  wanted medien && urls+=("https://localhost:2443/api/server/ping")   # Immich
  for url in "${urls[@]}"; do
    curl -sk -o /dev/null --max-time 10 -w '%{http_code}' "$url" 2>/dev/null | grep -qE '^(200|30[12])$' && ok "antwortet: $url" || warn "antwortet nicht: $url"
  done
  # ADR-0159: long-lived certificate for access by IP (Caddy's CA exists by now)
  run python3 "$REPO_ROOT/scripts/proxy-ip-zertifikat.py" --neustart && sleep 3 \
    || warn "IP-Zertifikat nicht angelegt -- läuft sonst stündlich über mnemosyneum-tls-warmup nach"
  # Check the certificate strictly (without -k), like a browser with the root
  # certificate installed: covers access by IP among others (default_sni, ADR-0128).
  local ca; ca=$(mktemp)
  if docker cp mnemo-proxy:/data/caddy/pki/authorities/local/root.crt "$ca" >/dev/null 2>&1; then
    curl -s --cacert "$ca" -o /dev/null --max-time 10 "https://${HOST_IP}:1443/" \
      && ok "Zertifikat gültig für https://${HOST_IP}:1443/ (mit Root-Zertifikat)" \
      || warn "Zertifikat für https://${HOST_IP}:1443/ ungültig -- MNEMO_HOST_IP in config/mnemo/proxy.env prüfen, Proxy neu erstellen"
  fi
  rm -f "$ca"
  if has_nvidia; then
    docker exec ollama nvidia-smi -L >/dev/null 2>&1 && ok "GPU im Ollama-Container sichtbar" || warn "GPU im Ollama-Container NICHT sichtbar"
  fi
  local failed; failed=$(systemctl --failed --no-legend 2>/dev/null | grep -c .)
  [ "$failed" -eq 0 ] && ok "keine fehlgeschlagenen systemd-Units" || warn "$failed fehlgeschlagene systemd-Units (systemctl --failed)"
  [ -f /var/run/reboot-required ] && warn "Neustart erforderlich (/var/run/reboot-required)"
  # Fill the wiki automatically (ADR-0026): the articles are in the package as
  # Markdown, but MediaWiki is empty after the install. Publish once here so the
  # wiki is filled without an extra step. Deliberately NOT fatal: if MediaWiki
  # isn't ready yet or similar, the hint below remains and the user catches up
  # with "mnemo wiki publish".
  if [ -f "$REPO_ROOT/config/mnemo/wiki-publisher.yml" ] && [ -x "$REPO_ROOT/scripts/wiki-publish.py" ] \
     && docker ps --format '{{.Names}}' 2>/dev/null | grep -qx mediawiki; then
    if [ "$DRY_RUN" = 1 ]; then
      info "[probelauf] würde das Wiki befüllen (docs/wiki -> MediaWiki)"
    else
      # Wait briefly until the freshly started MediaWiki answers on :8090
      for _ in $(seq 1 20); do curl -sf -o /dev/null --max-time 5 http://localhost:8090/ && break; sleep 3; done
      if "$REPO_ROOT/scripts/wiki-publish.py" >> "$LOG" 2>&1; then
        ok "Wiki befüllt (docs/wiki -> MediaWiki)"
      else
        warn "Wiki-Befüllung fehlgeschlagen -- später nachholen: mnemo wiki publish (Details: $LOG)"
      fi
    fi
  fi
  echo
  echo "  Nächste Schritte:"
  echo "   1. Dashboard: https://${HOST_IP:-<server-ip>}:1443/"
  echo "      Zuerst auf jedem Gerät dem Root-Zertifikat vertrauen: https://${HOST_IP:-<server-ip>}/downloads/root.crt"
  echo "      (einmalige Browser-Warnung dabei wegklicken). Danach je nach Gerät:"
  echo "      - iPhone/iPad: Profil installieren, dann Einstellungen > Allgemein > Info > Zertifikatsvertrauen einschalten"
  echo "      - Firefox (nutzt eigene Liste): Einstellungen > Datenschutz & Sicherheit > Zertifikate anzeigen >"
  echo "        Zertifizierungsstellen > Importieren, Haken „Websites identifizieren“"
  echo "      - Chrome/Edge unter Linux: chrome://settings/certificates > Zertifizierungsstellen > Importieren"
  echo "      - Windows/macOS: Datei öffnen, als vertrauenswürdige Stammzertifizierungsstelle installieren"
  echo "   2. Open WebUI öffnen und Konto anlegen, danach: $0 --phase ai"
  echo "   3. Wiki aktualisieren (bei eigenen Änderungen; beim Install schon befüllt): mnemo wiki publish"
  echo "   4. Home Assistant: http://${HOST_IP:-<server-ip>}:8123 einrichten"
  echo "   5. Bausteine später ändern: mnemo bausteine  (hinzufuegen|entfernen <name>)"
}

# ============================================================ Main flow
# Inside { ...; exit; }: bash reads a script piece by piece. If the file is
# replaced during a long run (git pull, new package), bash would otherwise
# continue reading the NEW content at the old byte offset after the last
# phase. The block is read completely before it runs (like build-release.sh).
{
echo "${c_b}Mnemosyneum-Installer${c_0}  (Repository: $REPO_ROOT$( [ "$DRY_RUN" = 1 ] && echo ', PROBELAUF -- es wird nichts verändert'))"
log "===== Start: ${PHASES[*]} (dry_run=$DRY_RUN)"
# --- Managing building blocks (ADR-0129) ---------------------------------------
if [ "$LIST_COMPONENTS" = 1 ]; then show_components; exit 0; fi
if [ -n "$ADD" ]; then
  # Adding = remove from the deselection and set up ONLY these building blocks.
  # Phase secrets creates missing passwords (e.g. media, if never selected).
  check_component_list "$ADD"
  OHNE=$(list_without "$OHNE" "$ADD"); OHNE_SET=1; NUR="$ADD"; save_conf
  PHASES=(secrets)
  [[ ",$ADD," == *",wiki,"* ]] && PHASES+=(wiki)
  PHASES+=(stacks)
  info "Füge hinzu: $ADD"
fi
if [ -n "$REMOVE" ]; then
  # Removing = stop containers and deselect. Data is deliberately kept
  # (photos, databases) -- running --hinzufuegen again continues.
  check_component_list "$REMOVE"
  confirm "Bausteine $REMOVE anhalten und abwählen? Ihre Daten bleiben erhalten." || exit 0
  for c in ${REMOVE//,/ }; do
    for spec in $(component_files "$c"); do
      [ "$c" = 3d ] && continue
      run compose "${spec%%:*}" "${spec#*:}" down && ok "angehalten: ${spec#*:}"
    done
    [ "$c" = 3d ] && info "3D aus Fotos: Dienste per 'sudo systemctl disable --now' der 3D-Units anhalten (Wiki: 3D aus Fotos)"
  done
  OHNE="${OHNE:+$OHNE,}$REMOVE"; OHNE_SET=1; save_conf
  ok "abgewählt: $REMOVE (wieder hinzufügen: --hinzufuegen $REMOVE)"
  [ ${#PHASES[@]} -eq 0 ] && exit 0
fi
# Ask for building blocks only if a phase concerns them (ADR-0128).
if [ -z "$ADD" ] && [[ " ${PHASES[*]} " == *" stacks "* || " ${PHASES[*]} " == *" wiki "* ]]; then
  choose_name
  choose_components; [ -n "$OHNE_SET" ] && save_conf
fi
for p in "${PHASES[@]}"; do
  if ! declare -f "phase_$p" >/dev/null; then echo "Unbekannte Phase: $p"; exit 1; fi
  "phase_$p"
done
echo
echo "${c_b}Fertig:${c_0} $FAILURES Fehler, $WARNINGS Hinweise.  Protokoll: $LOG"
[ "$FAILURES" -eq 0 ]; exit
}
