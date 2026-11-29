#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum-Installer (ADR-0097)
#
# Bringt einen frischen Debian-12-Server (optional mit OpenMediaVault) in
# Phasen zu einem laufenden Mnemosyneum. Jede Phase ist wiederholbar
# (idempotent): bereits Erledigtes wird erkannt und übersprungen; vorhandene
# Geheimnisse, Konfigurationen und Daten werden NIE überschrieben.
#
#   sudo scripts/install/mnemosyneum-install.sh --check            # nur prüfen
#   sudo scripts/install/mnemosyneum-install.sh --all --dry-run    # zeigen, was passieren würde
#   sudo scripts/install/mnemosyneum-install.sh --all \
#        --archive /srv/disk1/Archive --private /srv/disk2/Private --public /srv/disk2/Public
#   sudo scripts/install/mnemosyneum-install.sh --phase stacks     # einzelne Phase
#   ... --all --with-omv [--omv-network]                          # inkl. OpenMediaVault (NAS)
#   ... --all --ohne zigbee,medien,3d                             # Bausteine abwählen (ADR-0128)
#   ... --bausteine | --hinzufuegen medien | --entfernen medien   # später ändern (ADR-0129)
#
# Ohne --ohne fragt der Installer am Terminal einmal, welche Bausteine er
# installieren soll (gemerkt). Lange Schritte zeigen ihre Laufzeit; Strg+C
# überspringt den laufenden Schritt, zweimal Strg+C beendet den Installer.
#
# Phasen (Reihenfolge bei --all):
#   check     Voraussetzungen prüfen (Debian, root, RAM, Platz, Internet, GPU)
#   base      Grundpakete + aktuelles rclone
#   omv       OpenMediaVault (nur mit --with-omv): NAS-Oberfläche, Platten, SMB-Freigaben
#   docker    Docker Engine aus Dockers Debian-Repo + gemeinsame Netzwerke
#   gpu       NVIDIA-Treiber, Kernel-Header-Metapaket, Container-Toolkit (nur mit NVIDIA-GPU)
#   storage   Speicherorte festlegen, Ordnerstruktur, /srv/mnemo/*-Verknüpfungen
#   secrets   .env-Dateien und API-Schlüssel erzeugen (nur wo noch keine existieren)
#   python    Host-Werkzeuge (Whisper, Piper, trafilatura) + Standardstimme
#   wiki      MediaWiki per CLI-Installer einrichten (nur wenn LocalSettings.php fehlt)
#   stacks    Alle Docker-Stacks in der richtigen Reihenfolge starten (inkl. 3D aus Fotos)
#   services  mnemo-Befehl + systemd-Dienste/-Timer installieren und aktivieren
#   ai        KI-Modelle laden, Open WebUI konfigurieren, n8n-Abläufe einspielen
#   verify    Gesamtprüfung
#
# Konfiguration wird in /etc/mnemosyneum/install.conf gemerkt.
# Protokoll: /var/log/mnemosyneum-install.log
# =============================================================================
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CONF_DIR=/etc/mnemosyneum
CONF="$CONF_DIR/install.conf"
LOG=/var/log/mnemosyneum-install.log
ALL_PHASES=(check base omv docker gpu storage secrets python wiki stacks services ai verify)

# Referenz-Pfade, die das Repository (noch) fest verwendet (siehe ADR-0097,
# docs/TODO.md "Repo auf /srv/mnemo/* umstellen"). Auf einem neuen Server
# werden sie als Verknüpfungen auf die gewählten Speicherorte angelegt.
REF_ARCHIVE_PARENT=/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc
REF_PRIVATE_PARENT=/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066

DRY_RUN=0; ASSUME_YES=0; NO_GPU=0; WITH_KNOWLEDGE=0; WITH_OMV=0; OMV_NETWORK=0
PHASES=()
ARCHIVE=""; PRIVATE=""; PUBLIC=""; HOST_IP=""
OHNE=""; OHNE_SET=""   # abgewählte Bausteine (ADR-0128); OHNE_SET = Auswahl getroffen
NUR=""; ADD=""; REMOVE=""; LIST_COMPONENTS=0   # später hinzufügen/entfernen (ADR-0129)

# ----------------------------------------------------------------- Ausgabe
c_ok=$'\e[32m'; c_warn=$'\e[33m'; c_err=$'\e[31m'; c_dim=$'\e[2m'; c_b=$'\e[1m'; c_0=$'\e[0m'
[ -t 1 ] || { c_ok=; c_warn=; c_err=; c_dim=; c_b=; c_0=; }
log()  { echo "$(date -Is) $*" >> "$LOG" 2>/dev/null || true; }
head1(){ echo; echo "${c_b}━━ $* ━━${c_0}"; log "== $*"; }
ok()   { echo "  ${c_ok}✓${c_0} $*"; log "OK   $*"; }
warn() { echo "  ${c_warn}!${c_0} $*"; log "WARN $*"; WARNINGS=$((WARNINGS+1)); }
fail() { echo "  ${c_err}✗${c_0} $*"; log "FAIL $*"; FAILURES=$((FAILURES+1)); }
info() { echo "  ${c_dim}·${c_0} $*"; log "INFO $*"; }
WARNINGS=0; FAILURES=0

# Befehl ausführen -- im Probelauf nur anzeigen.
run() {
  if [ "$DRY_RUN" = 1 ]; then echo "  ${c_dim}[probelauf]${c_0} $*"; log "DRY  $*"; return 0; fi
  log "RUN  $*"
  "$@" >> "$LOG" 2>&1
  local rc=$?
  [ $rc -ne 0 ] && fail "Befehl fehlgeschlagen (rc=$rc): $* -- Details: $LOG"
  return $rc
}
# Shell-Ausdruck ausführen (Pipes etc.)
runsh() { run bash -c "$1"; }

# ----------------------------------------------------------------- Lange Schritte + Strg+C (ADR-0128)
# Rückmeldung eines Testers: Beim Start der Container sah der Installer
# „aufgehängt“ aus (Images laden still ins Protokoll, 3D aus Fotos kompiliert
# 20-40 min), und Strg+C stoppte dabei kommentarlos einzelne Container.
# Deshalb laufen lange Schritte im Hintergrund mit sichtbarer Laufzeit, und
# Strg+C überspringt nur den aktuellen Schritt -- mit Hinweis, was das für
# die Container heißt. Zweimal Strg+C beendet den Installer.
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

# Container, die nach einem Abbruch nicht laufen, beim Namen nennen -- statt
# dass der Nutzer es erst später bemerkt.
show_stopped_containers() {
  command -v docker >/dev/null || return 0
  local stopped; stopped=$(docker ps -a --filter status=exited --filter status=created --format '{{.Names}}' 2>/dev/null | tr '\n' ' ')
  [ -n "$stopped" ] && echo "    Nicht laufende Container: $stopped" \
    && echo "    Nachholen: sudo $0 --phase stacks"
}

# Langen Befehl mit sichtbarer Laufzeit ausführen: run_long "<Beschreibung>" "<Dauer-Hinweis>" befehl...
# Läuft im Hintergrund -- dort ignoriert er Strg+C (bash-Regel für Hintergrund-
# befehle ohne Job-Steuerung), so stoppt nicht mehr jeder Container mit. Über
# Strg+C entscheidet allein on_interrupt.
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

# ----------------------------------------------------------------- Komponenten (ADR-0128)
# Abwählbare Bausteine. Abgewählte werden still übersprungen (Hinweis statt
# Warnung) -- Wunsch aus dem Tester-Feedback. Kern (Ollama, Proxy, Dashboard)
# ist nicht abwählbar. Auswahl per --ohne a,b oder interaktiv; gemerkt in
# install.conf (OHNE=...).
COMPONENTS=(zigbee smarthome sprache musik matter wiki medien vaultwarden suche 3d)
declare -A COMPONENT_TEXT=(
  [zigbee]="Zigbee2MQTT (braucht einen Zigbee-USB-Stick)"
  [smarthome]="Home Assistant + MQTT"
  [sprache]="Lokale Sprachsteuerung (Whisper/Piper)"
  [musik]="Music Assistant"
  [matter]="Matter-Server"
  [wiki]="MediaWiki"
  [medien]="Medien: Immich, Navidrome, Jellyfin"
  [vaultwarden]="Passwort-Tresor (Vaultwarden)"
  [suche]="Websuche (SearXNG)"
  [3d]="3D aus Fotos (kompiliert beim ersten Mal 20-40 min)"
)
wanted() { [[ ",$OHNE," != *",$1,"* ]]; }
# Im aktuellen Lauf dran? Bei --hinzufuegen (NUR gesetzt) nur die genannten
# Bausteine -- der Kern (leerer Name) wird dann nicht erneut angefasst.
in_scope() {
  wanted "$1" || return 1
  [ -z "$NUR" ] && return 0
  [ -n "$1" ] && [[ ",$NUR," == *",$1,"* ]]
}
# Komma-Liste gegen COMPONENTS prüfen; unbekannte Namen brechen ab.
check_component_list() {
  local c
  for c in ${1//,/ }; do
    [[ " ${COMPONENTS[*]} " == *" $c "* ]] || { echo "Unbekannter Baustein: $c (bekannt: ${COMPONENTS[*]})"; exit 1; }
  done
}
list_without() {   # list_without "<liste>" "<entfernen>" -> Liste ohne die Einträge
  local out="" c
  for c in ${1//,/ }; do [[ ",$2," == *",$c,"* ]] || out="${out:+$out,}$c"; done
  echo "$out"
}

# --bausteine: Übersicht, was gewählt ist und ob es läuft.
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

# Interaktive Auswahl: nur am Terminal, ohne --yes und solange nichts gemerkt ist.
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

confirm() {
  [ "$ASSUME_YES" = 1 ] || [ "$DRY_RUN" = 1 ] && return 0
  read -r -p "  $1 [j/N] " a; [[ "$a" =~ ^[jJyY] ]]
}

usage() { sed -n '2,39p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

# ----------------------------------------------------------------- Argumente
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
    --ohne) shift; OHNE="$1"; OHNE_SET=1 ;;   # z. B. --ohne zigbee,medien,3d ("" = alle)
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

# gemerkte Konfiguration laden, Kommandozeile hat Vorrang
if [ -f "$CONF" ]; then
  _a="$ARCHIVE"; _p="$PRIVATE"; _u="$PUBLIC"; _h="$HOST_IP"; _g="$NO_GPU"; _o="$OHNE"; _os="$OHNE_SET"
  # shellcheck disable=SC1090
  . "$CONF"
  [ -n "$_a" ] && ARCHIVE="$_a"; [ -n "$_p" ] && PRIVATE="$_p"; [ -n "$_u" ] && PUBLIC="$_u"; [ -n "$_h" ] && HOST_IP="$_h"
  [ -n "$_os" ] && { OHNE="$_o"; OHNE_SET=1; }   # --ohne auf der Kommandozeile hat Vorrang
  [ "$_g" = 1 ] && NO_GPU=1   # --no-gpu einmal angegeben gilt dauerhaft (gemerkt unten)
fi
[ -z "$HOST_IP" ] && HOST_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"

save_conf() {
  [ "$DRY_RUN" = 1 ] && return 0
  cat > "$CONF" <<EOF
# Mnemosyneum-Installer -- gemerkte Einstellungen ($(date -Is))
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
# Docker Compose für eine Stack-Datei. Ohne NVIDIA-GPU kommt die Ergänzung
# <datei>.cpu.yml dazu (falls vorhanden): sie entfernt die GPU-Reservierung,
# an der "docker compose up" sonst mit 'could not select device driver
# "nvidia"' scheitert (gefunden beim VM-Probelauf, ADR-0110).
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
  # Debian 13: von einem Tester in einer VM komplett durchinstalliert
  # (2026-11, ADR-0128) -- daher Hinweis statt Warnung; Referenz bleibt 12.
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
              avahi-daemon avahi-utils python3 python3-pip python3-yaml python3-requests python3-jsonschema
              python3-venv python3-cryptography python3-websockets pciutils unzip ffmpeg)  # cryptography: Web Push, ADR-0105; websockets: sprache-einrichten.py, ADR-0115
  run apt-get update -qq
  run env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${pkgs[@]}" && ok "Grundpakete installiert"
  # rclone >= 1.69 (iCloud-Backend, ADR-0092) -- Debians 1.60 ist zu alt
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
# OpenMediaVault nach der offiziellen Anleitung (docs.openmediavault.org,
# "Installation on Debian"): Paketquelle + Paket, Konfigurationsdatenbank
# füllen. Debian 12 -> OMV 7 (sandworm), Debian 13 -> OMV 8 (synchrony).
# Das Community-Skript (installScript) kann seit 2026 nur noch Debian 13 --
# deshalb hier die offizielle Variante. Das Netzwerk übernimmt OMV nur mit
# --omv-network (stellt auf systemd-networkd um, SSH bricht kurz ab);
# ohne bleibt die bestehende Netzwerkkonfiguration unverändert.
# OpenMediaVault verwaltet /etc/ssh/sshd_config selbst und lässt nur root
# und Mitglieder der Gruppe "_ssh" herein (AllowGroups root _ssh). Ohne
# Eintrag sperrt sich der Admin-Benutzer, der den Installer aufgerufen hat,
# bei der nächsten SSH-Anmeldung aus -- gefunden beim VM-Probelauf mit
# --with-omv (ADR-0110). Deshalb kommt er in die Gruppe (wiederholbar).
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
  # Port 80 gehört dem Mnemosyneum-Proxy (HTTP->HTTPS-Weiterleitung) --
  # OMV-Oberfläche auf 880 verlegen, wie auf dem Referenz-Server.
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
    # Dockers eigenes DEBIAN-Repo (ADR-0008: nicht das Ubuntu-Repo!)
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
  # Kernel-Header als METAPAKET, passend zur Kernel-Quelle (ADR-0087): sonst
  # baut DKMS den Treiber für das nächste Kernel-Update nicht.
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
  local dk; dk=$(dkms status 2>/dev/null | grep -c installed)  # readelf-Warnungen unterdrückt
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

  # Ordnerstruktur, die die Compose-Dateien unterhalb von Archive erwarten
  local sub
  while read -r sub; do
    [ -z "$sub" ] && continue
    [ -e "$ARCHIVE/$sub" ] || run mkdir -p "$ARCHIVE/$sub"
  done < <(grep -rhoE "$REF_ARCHIVE_PARENT/Archive/[A-Za-z0-9._/-]+" "$REPO_ROOT/compose" 2>/dev/null \
            | sed "s#$REF_ARCHIVE_PARENT/Archive/##; s#/\$##" | grep -vE '\.[a-z]{2,4}$' | sort -u)
  for sub in media/photos/icloud documents/iCloud-Drive backups; do
    [ -e "$ARCHIVE/$sub" ] || run mkdir -p "$ARCHIVE/$sub"
  done
  ok "Ordnerstruktur unter Archive vorbereitet"
  # Jellyfin und Navidrome laufen als "user: 1000:100" (compose/medien/*.yml)
  # und schreiben in ihre appdata-Ordner. Von root angelegt wären sie dort
  # nicht beschreibbar -> Container starten in einer Neustart-Schleife
  # (gefunden beim VM-Probelauf, ADR-0110). Nur root gehörende Ordner ohne
  # Dateien anpassen (frisch angelegt) -- bestehende Daten nie umschreiben.
  for sub in appdata/jellyfin appdata/navidrome; do
    if [ -d "$ARCHIVE/$sub" ] && [ "$(stat -c %u "$ARCHIVE/$sub")" = 0 ] \
       && [ -z "$(find "$ARCHIVE/$sub" -type f -print -quit)" ]; then
      run chown -R 1000:100 "$ARCHIVE/$sub"
    elif [ "$DRY_RUN" = 1 ]; then echo "  ${c_dim}[probelauf]${c_0} chown -R 1000:100 $ARCHIVE/$sub"; fi
  done

  # Einheitliche Pfade für alle künftigen Bezüge
  run mkdir -p /srv/mnemo
  local name target
  for name in archive private public; do
    case $name in archive) target=$ARCHIVE ;; private) target=$PRIVATE ;; public) target=$PUBLIC ;; esac
    if [ -L "/srv/mnemo/$name" ] || [ ! -e "/srv/mnemo/$name" ]; then run ln -sfn "$target" "/srv/mnemo/$name"; fi
  done
  ok "/srv/mnemo/{archive,private,public} → gewählte Speicherorte"

  # Übergang: das Repository verweist noch auf die Referenz-Pfade (ADR-0097)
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
  # Server-Adresse für Dienste, die sie nach außen melden (Jellyfin)
  local menv="$REPO_ROOT/compose/medien/.env"
  if [ -f "$menv" ] && ! grep -q '^MNEMO_HOST_IP=.' "$menv"; then
    run sed -i '/^MNEMO_HOST_IP=/d' "$menv"; runsh "echo 'MNEMO_HOST_IP=$HOST_IP' >> '$menv'" && ok "MNEMO_HOST_IP=$HOST_IP in compose/medien/.env"
  fi
  # Proxy-Geheimnisse: Schlüssel für die Ollama-API der Editoren (/ollama/)
  local penv="$REPO_ROOT/config/mnemo/proxy.env"
  if [ -f "$penv" ]; then ok "vorhanden: config/mnemo/proxy.env"
  elif [ "$DRY_RUN" = 1 ]; then info "[probelauf] würde config/mnemo/proxy.env (Ollama-Schlüssel) erzeugen"
  else
    printf '# Geheimnisse für mnemo-proxy (nicht in Git) -- siehe compose/system/proxy.yml\nMNEMO_OLLAMA_KEY=%s\n' \
      "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" > "$penv"
    chmod 600 "$penv"; ok "erzeugt: config/mnemo/proxy.env (Schlüssel für Editoren, z. B. Continue in VS Code)"
  fi
  # Host-IP für Aufrufe per IP-Adresse (Caddy default_sni, ADR-0128): ohne sie
  # bekommt https://<ip>:1443/ ein Zertifikat für die interne Docker-Adresse,
  # dem kein Gerät vertraut. Auch in bestehende Dateien nachtragen.
  if [ -f "$penv" ] && [ -n "$HOST_IP" ] && ! grep -q '^MNEMO_HOST_IP=' "$penv"; then
    if [ "$DRY_RUN" = 1 ]; then info "[probelauf] würde MNEMO_HOST_IP=$HOST_IP in proxy.env eintragen"
    else echo "MNEMO_HOST_IP=$HOST_IP" >> "$penv" && ok "proxy.env: Host-IP $HOST_IP für Zertifikate per IP-Aufruf"; fi
  fi
  # Installationsspezifische Grundeinstellung: der Nicht-root-Benutzer, als
  # der Agenten-Aufträge und Wissens-Abrufe laufen. Ohne die Datei brechen
  # der Befehl "mnemo" und die Job API (Dashboard-Seiten /jobs, /nachtschicht,
  # /api/stats) sofort ab -- gefunden beim VM-Probelauf (ADR-0110).
  # Vorgabe: wer den Installer per sudo aufruft, sonst der erste normale Benutzer.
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
    echo "# Home Assistant secrets (ADR-0006) -- nach Bedarf füllen" > "$hs"
    warn "Home-Assistant-secrets.yaml leer angelegt -- MQTT/Integrationen später eintragen"
  fi
}

# ============================================================ Phase: python
phase_python() {
  head1 "Host-Werkzeuge (Python)"
  local mods="faster_whisper piper trafilatura"
  if python3 -c "import faster_whisper, piper, trafilatura" 2>/dev/null; then ok "faster-whisper, piper-tts, trafilatura vorhanden"
  else run pip install --break-system-packages -q faster-whisper piper-tts trafilatura lxml_html_clean && ok "Python-Werkzeuge installiert ($mods)"; fi
  # Wissen: Podcasts/Videos (yt-dlp, ADR-0102) -- yt-dlp braucht für YouTube eine JS-Laufzeit (deno)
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

  # Wissenskarte-Projektion (ADR-0122): eigenes venv fuer UMAP/scikit-learn.
  # Das System-Python kann die Pakete wegen PEP 668 nicht halten -- ohne sie
  # projiziert die Nachtschicht nur per PCA (numpy). Reproduzierbar unter
  # generated/ (nicht im Paket), daher via setup.sh anlegen. Teuer (Internet),
  # deshalb nur bei fehlendem venv. Keine privaten Daten. Schlaegt es fehl,
  # laeuft die Projektion weiter mit PCA-Fallback -- Installation bricht nicht ab.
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
}

# ============================================================ Phase: wiki
phase_wiki() {
  head1 "MediaWiki"
  wanted wiki || { info "MediaWiki abgewählt -- übersprungen"; return 0; }
  local ls="$REPO_ROOT/services/wiki/mediawiki/LocalSettings.php"
  if [ -f "$ls" ]; then
    ok "LocalSettings.php vorhanden"
    grep -q MnemosyneumSettings.php "$ls" && ok "Mnemosyneum-Anpassungen eingebunden" \
      || { run bash -c "printf '\n# Mnemosyneum-Anpassungen (ADR-0097)\nrequire_once \"\$IP/MnemosyneumSettings.php\";\n' >> '$ls'"; ok "Mnemosyneum-Anpassungen ergänzt"; }
    return 0
  fi
  if [ ! -f "$REPO_ROOT/compose/wiki/.env" ]; then
    # Im Probelauf normal: Phase secrets hat die Datei nur angekündigt
    [ "$DRY_RUN" = 1 ] && { info "[probelauf] würde MediaWiki per CLI-Installer einrichten"; return 0; }
    fail "compose/wiki/.env fehlt -- erst Phase secrets"; return 1
  fi
  # shellcheck disable=SC1091
  set -a; . "$REPO_ROOT/compose/wiki/.env"; set +a
  local img; img=$(grep -E '^\s+image: mediawiki' "$REPO_ROOT/compose/wiki/mediawiki.yml" | awk '{print $2}' | head -1)
  run mkdir -p "$REPO_ROOT/services/wiki/mediawiki/images" "$REPO_ROOT/services/wiki/mariadb"
  run compose wiki compose/wiki/mediawiki.yml up -d mariadb
  info "warte auf die Datenbank …"; [ "$DRY_RUN" = 1 ] || sleep 20
  # CLI-Installer in einem nackten Container (MEDIAWIKI.md, Gotcha 1: nie mit
  # gemounteter, noch nicht existierender LocalSettings.php starten)
  run docker rm -f mediawiki-installer
  run docker run --name mediawiki-installer --network wiki-network "$img" php maintenance/run.php install \
    --dbtype=mysql --dbserver=mediawiki-db --dbname="${MEDIAWIKI_DB_NAME:-}" --dbuser="${MEDIAWIKI_DB_USER:-}" \
    --dbpass="${MEDIAWIKI_DB_PASSWORD:-}" --installdbuser="${MEDIAWIKI_DB_USER:-}" --installdbpass="${MEDIAWIKI_DB_PASSWORD:-}" \
    --server="https://mnemo-wiki.local" --scriptpath="" --pass="${MEDIAWIKI_ADMIN_PASSWORD:-}" --lang=de \
    "Mnemosyneum Wiki" "${MEDIAWIKI_ADMIN_USER:-Admin}"
  run docker cp mediawiki-installer:/var/www/html/LocalSettings.php "$ls"
  run docker rm mediawiki-installer
  run bash -c "printf '\n# Mnemosyneum-Anpassungen (ADR-0097)\nrequire_once \"\$IP/MnemosyneumSettings.php\";\n' >> '$ls'"
  ok "MediaWiki eingerichtet (Admin: ${MEDIAWIKI_ADMIN_USER:-Admin}, Passwort in compose/wiki/.env)"
}

# ============================================================ Phase: stacks
# Compose-Datei -> abwählbarer Baustein (leer = Kern, immer installiert).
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
  esac
}
# Baustein -> seine Stacks ("projekt:datei" je Zeile), für Übersicht/Entfernen.
component_files() {
  local spec
  for spec in "${STACKS[@]}"; do
    [ "$(stack_component "${spec#*:}")" = "$1" ] && echo "$spec"
  done
}
# Reihenfolge: KI, Smart Home, Wiki, Medien, Sicherheit, zuletzt der Proxy
STACKS=(ki:compose/ki/ollama.yml ki:compose/ki/searxng.yml
        smarthome:compose/smarthome/mosquitto.yml smarthome:compose/smarthome/zigbee2mqtt.yml
        smarthome:compose/smarthome/sprache.yml smarthome:compose/smarthome/homeassistant.yml
        smarthome:compose/smarthome/musik.yml smarthome:compose/smarthome/matter.yml
        wiki:compose/wiki/mediawiki.yml
        medien:compose/medien/immich.yml medien:compose/medien/navidrome.yml medien:compose/medien/jellyfin.yml
        security:compose/security/vaultwarden.yml
        system:compose/system/proxy.yml)
phase_stacks() {
  head1 "Docker-Stacks starten"
  local spec proj file
  # n8n läuft im Container als Benutzer "node" (UID 1000) und muss in sein
  # Datenverzeichnis schreiben. Legt Docker den Ordner beim ersten Start an,
  # gehört er root -> n8n startet in einer Neustart-Schleife ("EACCES ...
  # /home/node/.n8n/config", gefunden beim VM-Probelauf, ADR-0110).
  local n8n_data="$REPO_ROOT/services/ki/n8n/data"
  if [ ! -d "$n8n_data" ] || { [ "$(stat -c %u "$n8n_data")" = 0 ] && [ -z "$(ls -A "$n8n_data")" ]; }; then
    run mkdir -p "$n8n_data" && run chown 1000:1000 "$n8n_data" && ok "n8n-Datenordner für den Container-Benutzer vorbereitet"
  fi
  # MQTT nur mit Anmeldung (ADR-0112): Benutzer, Passwortdatei und
  # Zigbee2MQTT-Zugang MÜSSEN vor dem ersten Broker-Start existieren --
  # mosquitto.conf verweist auf die Passwortdatei, ohne sie startet er nicht.
  if in_scope smarthome && [ ! -f "$REPO_ROOT/services/smarthome/mosquitto/config/passwd" ]; then
    run bash "$REPO_ROOT/scripts/mqtt-zugang.sh" >/dev/null && ok "MQTT-Zugang angelegt (config/mnemo/mqtt-zugang.secret)"
    info "Home Assistant: MQTT-Integration mit Benutzer 'homeassistant' und dem Passwort aus config/mnemo/mqtt-zugang.secret einrichten"
  fi
  # Externes LLM (optional): Die Open-WebUI-Compose bindet generated/
  # externes-llm.env per env_file ein -- die Datei MUSS existieren, sonst
  # scheitert `docker compose up`. Leer anlegen (= nur Ollama); Inhalt kommt
  # spaeter aus der Dashboard-Kachel ueber scripts/ki/externes-llm-anwenden.sh.
  run mkdir -p "$REPO_ROOT/generated"
  [ -f "$REPO_ROOT/generated/externes-llm.env" ] || { : > "$REPO_ROOT/generated/externes-llm.env"; chmod 600 "$REPO_ROOT/generated/externes-llm.env"; }
  # Secret-Konfig aus der Vorlage anlegen, falls noch keine da (0600, nicht im Paket).
  if [ ! -f "$REPO_ROOT/config/mnemo/zugaenge/externes-llm.json" ]; then
    run mkdir -p "$REPO_ROOT/config/mnemo/zugaenge"
    run cp "$REPO_ROOT/config/mnemo/externes-llm.example.json" "$REPO_ROOT/config/mnemo/zugaenge/externes-llm.json"
    run chmod 600 "$REPO_ROOT/config/mnemo/zugaenge/externes-llm.json" && ok "Externes-LLM-Konfig angelegt (Kachel „Externes LLM“)"
  fi

  for spec in "${STACKS[@]}"; do
    proj=${spec%%:*}; file=${spec#*:}
    [ -f "$REPO_ROOT/$file" ] || { warn "fehlt: $file"; continue; }
    local comp; comp=$(stack_component "$file")
    if [ -n "$comp" ] && ! wanted "$comp"; then info "abgewählt, übersprungen: $file"; continue; fi
    in_scope "$comp" || continue   # --hinzufuegen: nur die genannten Bausteine
    if [ "$file" = compose/smarthome/zigbee2mqtt.yml ] && ! ls /dev/serial/by-id/* >/dev/null 2>&1; then
      # Hinweis statt Warnung: auf VMs/Servern ohne Stick der Normalfall.
      info "Kein Zigbee-Stick gefunden -- Zigbee2MQTT übersprungen (später: --phase stacks)"; continue
    fi
    if [ "$file" = compose/wiki/mediawiki.yml ] && [ ! -f "$REPO_ROOT/services/wiki/mediawiki/LocalSettings.php" ] && [ "$DRY_RUN" = 0 ]; then
      warn "MediaWiki übersprungen -- erst Phase wiki"; continue
    fi
    # Beim ersten Mal lädt Docker hier die Images (teils mehrere GB) -- daher
    # mit sichtbarer Laufzeit statt still ins Protokoll (ADR-0128).
    run_long "Starte $(basename "$file" .yml)" "beim ersten Mal Images laden, einige Minuten" \
      compose "$proj" "$file" up -d && ok "$file (Projekt $proj)"
  done
  # Zigbee2MQTT legt seine configuration.yaml erst beim ersten Start an --
  # danach den MQTT-Zugang dort eintragen, sonst weist der Broker es ab
  local z2m="$REPO_ROOT/services/smarthome/zigbee2mqtt/data/configuration.yaml"
  if [ -f "$z2m" ] && ! grep -q '!secret mqtt_password' "$z2m"; then
    run bash "$REPO_ROOT/scripts/mqtt-zugang.sh" >/dev/null && run docker restart zigbee2mqtt >/dev/null \
      && ok "Zigbee2MQTT: MQTT-Zugang eingetragen"
  fi
  # Lokale Sprachsteuerung (ADR-0115): die Dienste laufen jetzt; Home Assistant
  # braucht für die Einrichtung einen Zugangs-Token, den nur der Eigentümer
  # nach dem ersten Anmelden erzeugen kann -- deshalb ein Hinweis statt Automatik
  if in_scope smarthome; then
    info "Sprachsteuerung: in Home Assistant einen langlebigen Token erzeugen (Profil -> Sicherheit), in eine Datei legen und"
    info "  python3 scripts/sprache-einrichten.py --token-datei <datei>  ausführen (Wiki: Sprache über Home Assistant)"
    # Kamera-Kachel (ADR-0117): braucht ein eigenes HA-Token auf dem Server.
    info "Kamera-Kachel: langlebigen HA-Token in config/mnemo/zugaenge/ha-kameras.secret legen (chmod 600) --"
    info "  dann zeigt die Dashboard-Kachel 'Kameras' die eigenen Home-Assistant-Kameras (Wiki: Kameras ansehen)"
  fi
  # 3D aus Fotos (ADR-0119): eigener Benutzer + abgekapselter Arbeitsbereich,
  # Images bauen (OpenMVS wird kompiliert -- beim ersten Mal 20-40 min),
  # Modellgewichte laden (~1,9 GB, nie im Paket), Dienste ohne Netz starten.
  # Scheitert es (z. B. kein Internet), läuft die Installation weiter.
  if ! wanted 3d; then info "3D aus Fotos abgewählt -- übersprungen"
  elif ! in_scope 3d; then :   # --hinzufuegen ohne 3d: nicht anfassen
  elif [ -f "$REPO_ROOT/scripts/3d-aus-fotos/einrichten.sh" ]; then
    run_long "3D aus Fotos einrichten" "beim ersten Mal 20-40 min" bash "$REPO_ROOT/scripts/3d-aus-fotos/einrichten.sh" \
      && ok "3D aus Fotos eingerichtet (Kachel '3D aus Fotos', Nachweis: scripts/3d-aus-fotos/isolation-check.py)" \
      || info "3D aus Fotos später nachholen: sudo scripts/3d-aus-fotos/einrichten.sh"
  fi
  # Music Assistant (ADR-0116): Ersteinrichtung sofort, sonst könnte jedes Gerät
  # im Heimnetz den Administrator anlegen. Navidrome-Benutzer und HA-Token gibt
  # es erst nach dem ersten Anmelden dort -- daher für diese Schritte ein Hinweis.
  if in_scope musik && [ -f "$REPO_ROOT/compose/smarthome/musik.yml" ]; then
    run python3 "$REPO_ROOT/scripts/musik-einrichten.py" && ok "Music Assistant: Grundeinrichtung erledigt (Zugang in config/mnemo/zugaenge/)"
    info "Musik: in Navidrome einen Benutzer (kein Admin) anlegen, dann"
    info "  python3 scripts/musik-einrichten.py --navidrome-benutzer <name> --navidrome-passwort-datei <datei> --ha-token-datei <datei>"
  fi
  # Matter (ADR-0120): Der Matter-Server läuft jetzt (Port 5580). Die
  # HA-Integration verbindet sich dorthin -- einmalig einrichten, da sie
  # eine URL erwartet und nicht automatisch erkannt wird. Geräte koppelt
  # danach der Eigentümer per Home-Assistant-App (QR-Code).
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
  # Eigene Dashboard-Kacheln (Heimnetz-Geräte wie Pi-hole, Drucker, Router):
  # leere Vorlage anlegen, falls noch keine eigene Datei existiert. Anleitung:
  # Wiki "Eigene Dashboard-Kacheln" (docs/wiki/04-betrieb/eigene-dashboard-kacheln.md).
  local dash="$REPO_ROOT/services/system/mnemo-tools/dashboard"
  if [ ! -f "$dash/dashboard-custom.js" ]; then
    run cp "$dash/dashboard-custom.example.js" "$dash/dashboard-custom.js" && ok "Vorlage für eigene Dashboard-Kacheln angelegt"
  else
    info "eigene Dashboard-Kacheln vorhanden: dashboard-custom.js"
  fi
  # OpenMediaVault (optional, Phase omv): Kachel ergänzen, falls installiert
  # und noch nicht eingetragen -- "{host}" setzt das Dashboard selbst ein
  if command -v omv-confdbadm >/dev/null && [ -f "$dash/dashboard-custom.js" ] && ! grep -q 'OpenMediaVault' "$dash/dashboard-custom.js"; then
    run sed -i 's#^(window.DASHBOARD_CONFIG = window.DASHBOARD_CONFIG || { services: \[\] }).services.push($#&\n  { name: "OpenMediaVault", description: "NAS · Platten · Freigaben", icon: "🗄️", url: "http://{host}:880/" },#' \
      "$dash/dashboard-custom.js" && ok "Dashboard-Kachel OpenMediaVault ergänzt"
  fi
  # Linkliste "Webprojekte" (eigene Websites) -- nur wo vorhanden; im
  # Installationspaket ist sie als privates Projekt nicht enthalten
  if [ -f "$REPO_ROOT/scripts/update-webprojekte.py" ]; then
    if [ ! -f "$REPO_ROOT/config/mnemo/webprojekte.json" ] && [ -f "$REPO_ROOT/config/mnemo/webprojekte.example.json" ]; then
      run cp "$REPO_ROOT/config/mnemo/webprojekte.example.json" "$REPO_ROOT/config/mnemo/webprojekte.json" && ok "Vorlage für Webprojekte angelegt"
    fi
    run python3 "$REPO_ROOT/scripts/update-webprojekte.py" >/dev/null && ok "Linkliste Webprojekte erzeugt"
  fi
  # Testdienst (ADR-0108): Systembenutzer mnemo-dienst + Arbeitsbereich
  # /var/lib/mnemo-dienst MÜSSEN vor den Units existieren, sonst scheitert
  # mnemo-dienst-worker.service an "User=". Ohne Website-Konfiguration legt
  # das Skript nur einen leeren Platzhalter an; der Worker endet dann sofort.
  # (Testdienst ist ein privates Projekt und fehlt im Installationspaket -> nur wo vorhanden)
  if [ -f "$REPO_ROOT/scripts/dienst/dienst-setup.sh" ]; then
    run bash "$REPO_ROOT/scripts/dienst/dienst-setup.sh" >/dev/null && ok "Testdienst: Benutzer und isolierter Arbeitsbereich"
  fi
  # Sicherheitschecks (ADR-0111): Prüfwerkzeuge installieren -- privates
  # Projekt, fehlt im Installationspaket -> nur wo vorhanden
  if [ -f "$REPO_ROOT/scripts/sicherheit/einrichten.sh" ]; then
    run bash "$REPO_ROOT/scripts/sicherheit/einrichten.sh" >/dev/null && ok "Sicherheitschecks: Prüfwerkzeuge installiert"
  fi
  # Nachtschicht (ADR-0107): eigene Einstellungen aus der Vorlage, falls noch keine
  if [ ! -f "$REPO_ROOT/config/mnemo/nachtschicht.json" ]; then
    run cp "$REPO_ROOT/config/mnemo/nachtschicht.example.json" "$REPO_ROOT/config/mnemo/nachtschicht.json" && ok "Nachtschicht-Einstellungen angelegt (Seite /nachtschicht)"
  fi
  # Alarm-Agent (ADR-0123): Waechter-Konfig aus der Vorlage, falls noch keine.
  # Preisalarm, Platte-voll und Dienstfehler sind darin vorkonfiguriert; der
  # Dauerdienst mnemosyneum-alarme.service prueft sie (die systemd-Schleife
  # weiter unten aktiviert ihn). Ein frueherer Timer wird abgeloest.
  run systemctl disable --now mnemosyneum-alarme.timer >/dev/null 2>&1 || true
  run rm -f /etc/systemd/system/mnemosyneum-alarme.timer
  if [ ! -f "$REPO_ROOT/config/mnemo/alarme.json" ]; then
    run cp "$REPO_ROOT/config/mnemo/alarme.example.json" "$REPO_ROOT/config/mnemo/alarme.json" && ok "Alarm-Agent eingerichtet (Kachel „Alarme“, Preisalarm vorkonfiguriert)"
  fi
  # Transkript-Dienst (Sprint 040): eigener Benutzer mnemo-transkript +
  # Whisper-Modell MÜSSEN vor mnemo-transkript.service existieren (die Unit
  # läuft als dieser Benutzer und offline). Fremddaten-Kapselung.
  if [ -f "$REPO_ROOT/services/ki/transkript/einrichten.sh" ]; then
    run bash "$REPO_ROOT/services/ki/transkript/einrichten.sh" >/dev/null \
      && ok "Transkript-Dienst: Benutzer + Whisper-Modell bereit (YouTube-Curator)"
  fi
  # Wake-Word-Automatik (Nemo): Die Skripte sind Paket-Vorlage unter
  # services/ki/wakeword/. Laufzeit (venv, Modelle, AUFNAHMEN)
  # liegt unter generated/wakeword/ und ist bewusst NICHT im Paket -- entweder
  # reproduzierbar (venv/Modelle) oder private Sprachdaten (samples_real*).
  # Hier die Skripte ausrollen (damit recorder/update-Unit sie finden) und bei
  # fehlendem venv einmalig die Trainingsumgebung einrichten. Niemals Aufnahmen
  # anlegen oder kopieren.
  if [ -d "$REPO_ROOT/services/ki/wakeword" ]; then
    local ww="$REPO_ROOT/generated/wakeword"
    run mkdir -p "$ww" "$ww/samples_real" "$ww/samples_real_negativ"
    run cp "$REPO_ROOT"/services/ki/wakeword/*.py \
           "$REPO_ROOT"/services/ki/wakeword/*.sh "$ww/"
    run chmod +x "$ww/naechtliche-aktualisierung.sh" "$ww/setup.sh"
    # setup.sh ist teuer (venv, Repos, Modelle) -> nur bei fehlendem venv.
    if [ ! -d "$ww/venv" ]; then
      run bash "$ww/setup.sh" >/dev/null && ok "Wake-Word: Trainingsumgebung eingerichtet"
    fi
    ok "Wake-Word-Skripte ausgerollt (Aufnahmeseite + Nacht-Update)"
  fi

  local u units=() enable=()
  for u in "$REPO_ROOT"/scripts/systemd/*.service "$REPO_ROOT"/services/system/*/*.service "$REPO_ROOT"/services/system/*/*.timer; do
    [ -f "$u" ] || continue
    local b; b=$(basename "$u")
    case "$b" in
      mnemosyneum-leds-off.service) command -v openrgb >/dev/null || { info "übersprungen: $b (OpenRGB nicht installiert, nur für RGB-Hardware)"; continue; } ;;
      mnemosyneum-cpu-power.service) ls /sys/devices/system/cpu/cpufreq/policy0/energy_performance_preference >/dev/null 2>&1 || { info "übersprungen: $b (CPU ohne EPP)"; continue; } ;;
      # Snapshots und Scrub setzen Btrfs-Datenplatten voraus (Referenzserver);
      # auf ext4/xfs schlügen sie täglich bzw. monatlich fehl (VM-Probelauf, ADR-0110)
      mnemosyneum-btrfs-scrub.*|mnemosyneum-media-snapshot.*)
        [ "$(stat -f -c %T "${ARCHIVE:-/}/" 2>/dev/null)" = btrfs ] || { info "übersprungen: $b (Datenordner nicht auf Btrfs)"; continue; } ;;
    esac
    units+=("$u")
    # Timer aktivieren statt ihrer Service-Units; Dauerdienste direkt
    if [[ "$b" == *.timer ]]; then enable+=("$b")
    elif [ ! -f "${u%.service}.timer" ]; then enable+=("$b"); fi
  done
  for u in "${units[@]}"; do run install -m 0644 "$u" /etc/systemd/system/; done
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
  # qwen3:8b = Chat, bge-m3 = Embeddings (Suche), qwen2.5-coder 7b/1.5b =
  # lokaler Coding-Assistent "Mnemo-Coder" bzw. Autovervollständigung im Editor
  for m in qwen3:8b bge-m3 qwen2.5-coder:7b qwen2.5-coder:1.5b; do
    # genauer Abgleich inkl. Größe (sonst gilt 1.5b fälschlich als 7b)
    if docker exec ollama ollama list 2>/dev/null | grep -qE "^${m//./\.}([: ]|$)"; then ok "Modell $m vorhanden"
    else run docker exec ollama ollama pull "$m" && ok "Modell $m geladen"; fi
  done
  if [ -f "$REPO_ROOT/services/ki/openwebui/data/webui.db" ]; then
    run python3 "$REPO_ROOT/scripts/openwebui_seed_config.py" && ok "Open WebUI konfiguriert (Deutsch, qwen3:8b, Mnemo-Coder, num_ctx 8192, RAG-Filter)"
  else
    warn "Open WebUI noch nicht initialisiert -- einmal im Browser öffnen, Konto anlegen, dann: --phase ai"
  fi
  # n8n-Abläufe der Wissenspipeline (Controller + aktive Curatoren).
  # Website-Curator seit dem Web-Quellen-Sprint dabei, YouTube-Curator seit
  # Sprint 040 (braucht den Host-Transkript-Dienst, siehe oben).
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
  # Zertifikat streng prüfen (ohne -k), so wie ein Browser mit installiertem
  # Root-Zertifikat: deckt u. a. den IP-Aufruf ab (default_sni, ADR-0128).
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
  # Wiki automatisch befüllen (ADR-0026): Die Artikel sind als Markdown im
  # Paket, die MediaWiki ist nach dem Install aber leer. Hier einmalig
  # veröffentlichen, damit das Wiki ohne Zusatzschritt gefüllt ist. Bewusst
  # NICHT fatal: ist MediaWiki noch nicht bereit o. Ä., bleibt der Hinweis
  # unten und der Nutzer holt es mit "mnemo wiki publish" nach.
  if [ -f "$REPO_ROOT/config/mnemo/wiki-publisher.yml" ] && [ -x "$REPO_ROOT/scripts/wiki-publish.py" ] \
     && docker ps --format '{{.Names}}' 2>/dev/null | grep -qx mediawiki; then
    if [ "$DRY_RUN" = 1 ]; then
      info "[probelauf] würde das Wiki befüllen (docs/wiki -> MediaWiki)"
    else
      # Kurz warten, bis die frisch gestartete MediaWiki auf :8090 antwortet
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

# ============================================================ Ablauf
# In { ...; exit; }: bash liest ein Skript stückweise. Wird die Datei während
# eines langen Laufs ersetzt (git pull, neues Paket), liest bash nach der
# letzten Phase sonst an alter Byte-Position im NEUEN Inhalt weiter. Der
# Block wird vollständig eingelesen, bevor er läuft (wie build-release.sh).
{
echo "${c_b}Mnemosyneum-Installer${c_0}  (Repository: $REPO_ROOT$( [ "$DRY_RUN" = 1 ] && echo ', PROBELAUF -- es wird nichts verändert'))"
log "===== Start: ${PHASES[*]} (dry_run=$DRY_RUN)"
# --- Bausteine verwalten (ADR-0129) -------------------------------------------
if [ "$LIST_COMPONENTS" = 1 ]; then show_components; exit 0; fi
if [ -n "$ADD" ]; then
  # Hinzufügen = aus der Abwahl nehmen und NUR diese Bausteine einrichten.
  # Phase secrets legt fehlende Passwörter an (z. B. Medien, falls nie gewählt).
  check_component_list "$ADD"
  OHNE=$(list_without "$OHNE" "$ADD"); OHNE_SET=1; NUR="$ADD"; save_conf
  PHASES=(secrets)
  [[ ",$ADD," == *",wiki,"* ]] && PHASES+=(wiki)
  PHASES+=(stacks)
  info "Füge hinzu: $ADD"
fi
if [ -n "$REMOVE" ]; then
  # Entfernen = Container anhalten und abwählen. Daten bleiben bewusst
  # liegen (Fotos, Datenbanken) -- erneutes --hinzufuegen macht weiter.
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
# Bausteine nur abfragen, wenn eine Phase sie betrifft (ADR-0128).
if [ -z "$ADD" ] && [[ " ${PHASES[*]} " == *" stacks "* || " ${PHASES[*]} " == *" wiki "* ]]; then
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
