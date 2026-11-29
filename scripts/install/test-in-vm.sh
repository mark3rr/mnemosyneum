#!/usr/bin/env bash
# =============================================================================
# Installer-Probelauf in einer frischen Debian-12-VM (ADR-0110)
#
# Prüft das saubere Installationspaket so, wie ein Neuling es bekommt: auf
# einem unberührten Debian 12 (offizielles Cloud-Image) statt auf dem
# gewachsenen Referenzserver. Die VM läuft lokal unter KVM; Host-Netzwerk und
# Firewall bleiben unangetastet (QEMU-User-Netz, Weiterleitungen nur auf
# 127.0.0.1).
#
#   sudo scripts/install/test-in-vm.sh create        # Image laden/prüfen, VM anlegen und starten
#   sudo scripts/install/test-in-vm.sh push [PAKET]  # Paket (Standard: neuestes vom Dashboard) in die VM
#   sudo scripts/install/test-in-vm.sh seed-models [MODELL …]  # optional: Modelle vom Host statt Download
#   sudo scripts/install/test-in-vm.sh install [-- INSTALLER-OPTIONEN]
#                                                    # --check, --all --dry-run, --all (mit Zeitmessung)
#   sudo scripts/install/test-in-vm.sh smoke         # Abnahme: Container, Units, doctor, Web, Open WebUI, RAG
#   sudo scripts/install/test-in-vm.sh reboot-check  # VM neu starten, dann scripts/post-reboot-check.sh
#   sudo scripts/install/test-in-vm.sh ssh [BEFEHL]  # Anmelden bzw. Befehl in der VM ausführen
#   sudo scripts/install/test-in-vm.sh start|stop|reboot|status
#   sudo scripts/install/test-in-vm.sh destroy       # VM samt Platte löschen (Image bleibt)
#   sudo scripts/install/test-in-vm.sh purge         # zusätzlich Image + Schlüssel löschen
#
# Weiterleitungen (nur lokal): ssh 127.0.0.1:2222, https://localhost:20443/
# (Proxy 443), https://localhost:21443/ (Dashboard 1443).
#
# Einstellbar über Umgebungsvariablen (Standardwerte in Klammern):
#   VM_DIR (/var/lib/mnemo-vm-test)  VM_CPUS (6)  VM_RAM (10G)  VM_DISK (100G)
#   VM_SSH_PORT (2222)  VM_HTTPS_PORT (20443)  VM_DASH_PORT (21443)
#
# Abhängigkeiten: qemu-system-x86, qemu-utils, cloud-image-utils (werden bei
# Bedarf per apt installiert), /dev/kvm, systemd (Grenzen für CPU/RAM/IO).
# Bewusst NICHT im Repository: Image, Platte und Schlüssel liegen in VM_DIR.
# =============================================================================
set -euo pipefail

# --- Einstellungen -----------------------------------------------------------
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VM_DIR="${VM_DIR:-/var/lib/mnemo-vm-test}"
VM_CPUS="${VM_CPUS:-6}"
VM_RAM="${VM_RAM:-10G}"
VM_DISK="${VM_DISK:-100G}"
VM_SSH_PORT="${VM_SSH_PORT:-2222}"
VM_HTTPS_PORT="${VM_HTTPS_PORT:-20443}"
VM_DASH_PORT="${VM_DASH_PORT:-21443}"
UNIT=mnemo-vm-test                                 # transiente systemd-Unit der VM
IMG_BASE=https://cloud.debian.org/images/cloud/bookworm/latest
IMG_NAME=debian-12-genericcloud-amd64.qcow2
PACKAGE_DEFAULT="$REPO_ROOT/services/system/mnemo-tools/dashboard/download/mnemosyneum-latest.tar.gz"

IMG="${VM_DIR:?}/$IMG_NAME"
KEY="$VM_DIR/id_ed25519"
DISK="$VM_DIR/disk.qcow2"
SEED="$VM_DIR/seed.iso"
TIMES="$VM_DIR/zeiten.log"                         # gemessene Dauer je Schritt

say() { echo "[vm-test] $*"; }
die() { echo "[vm-test] FEHLER: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "bitte mit sudo ausführen (KVM, systemd-Grenzen, $VM_DIR)"

# SSH ohne Rückfragen: die VM bekommt bei jedem 'create' neue Host-Schlüssel,
# deshalb wird nichts in known_hosts gemerkt.
SSH_COMMON=(-i "$KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null
            -o LogLevel=ERROR -o ConnectTimeout=5 -o ServerAliveInterval=30)
vm_ssh() { ssh "${SSH_COMMON[@]}" -p "$VM_SSH_PORT" debian@127.0.0.1 "$@"; }

# --- Werkzeuge ---------------------------------------------------------------
ensure_tools() {
  local missing=()
  command -v qemu-system-x86_64 >/dev/null || missing+=(qemu-system-x86)
  command -v qemu-img >/dev/null           || missing+=(qemu-utils)
  command -v cloud-localds >/dev/null      || missing+=(cloud-image-utils)
  if [ ${#missing[@]} -gt 0 ]; then
    say "installiere ${missing[*]}"
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "${missing[@]}"
  fi
  [ -c /dev/kvm ] || die "/dev/kvm fehlt -- Virtualisierung im BIOS aktivieren"
}

# --- Image: offizielles Debian-Cloud-Image, Prüfsumme gegen SHA512SUMS -------
fetch_image() {
  mkdir -p "$VM_DIR"; chmod 700 "$VM_DIR"
  curl -fsSL -o "$VM_DIR/SHA512SUMS" "$IMG_BASE/SHA512SUMS"
  # Vorhandenes Image nur weiterverwenden, wenn es zur aktuellen Liste passt;
  # ein neueres Upstream-Image wird dann frisch geladen.
  if [ -f "$IMG" ] && (cd "$VM_DIR" && grep " $IMG_NAME\$" SHA512SUMS | sha512sum -c --quiet -); then
    say "Image vorhanden und geprüft"; return
  fi
  say "lade $IMG_NAME"
  curl -fL -sS -o "$IMG.part" "$IMG_BASE/$IMG_NAME"
  mv "$IMG.part" "$IMG"
  (cd "$VM_DIR" && grep " $IMG_NAME\$" SHA512SUMS | sha512sum -c -) || { rm -f "$IMG"; die "Prüfsumme falsch"; }
}

# --- cloud-init: Benutzer debian mit eigenem Schlüssel, sudo ohne Passwort ---
make_seed() {
  [ -f "$KEY" ] || ssh-keygen -q -t ed25519 -N '' -C mnemo-vm-test -f "$KEY"
  cat > "$VM_DIR/user-data" <<EOF
#cloud-config
hostname: mnemo-test
users:
  - name: debian
    sudo: ALL=(ALL) NOPASSWD:ALL
    shell: /bin/bash
    ssh_authorized_keys:
      - $(cat "$KEY.pub")
growpart: {mode: auto, devices: ['/']}
timezone: Europe/Berlin
EOF
  echo "instance-id: mnemo-test-$(date +%s)" > "$VM_DIR/meta-data"
  cloud-localds "$SEED" "$VM_DIR/user-data" "$VM_DIR/meta-data"
}

# --- Lebenszyklus der VM -----------------------------------------------------
is_running() { systemctl is-active --quiet "$UNIT"; }

wait_ssh() {
  local _i
  for _i in $(seq 1 90); do vm_ssh true 2>/dev/null && { say "SSH bereit"; return; }; sleep 4; done
  die "SSH nicht erreichbar -- siehe $VM_DIR/console.log"
}

start_vm() {
  is_running && { say "läuft bereits"; return; }
  [ -f "$DISK" ] || die "keine VM -- erst: $0 create"
  # Belegte Weiterleitungs-Ports früh melden: QEMU bricht sonst nur mit
  # "Could not set up host forwarding rule" ab (10443 belegt z. B. der Proxy
  # des Referenzservers selbst -- deshalb die Standardwerte 20443/21443).
  local p
  for p in "$VM_SSH_PORT" "$VM_HTTPS_PORT" "$VM_DASH_PORT"; do
    ss -Hltn "sport = :$p" | grep -q . && die "Port $p auf dem Host belegt -- VM_*_PORT anders setzen"
  done
  # Schutz für die Dienste des Hosts: QEMU läuft als transiente systemd-Unit mit
  # niedriger CPU-/IO-Gewichtung und harter Speichergrenze (Gast-RAM + 1,5 GB
  # für QEMU selbst). Bei Speichermangel trifft es so die VM, nicht den Host.
  local ram_mb; ram_mb=$(( $(numfmt --from=iec "$VM_RAM") / 1048576 ))
  systemd-run --unit="$UNIT" --collect --quiet \
    -p MemoryMax=$((ram_mb + 1536))M -p CPUWeight=20 -p IOWeight=20 -p Nice=10 \
    -p IOSchedulingClass=best-effort -p IOSchedulingPriority=7 \
    qemu-system-x86_64 -name mnemo-vm-test -machine q35,accel=kvm -cpu host \
      -smp "$VM_CPUS" -m "${ram_mb}M" -display none -serial "file:$VM_DIR/console.log" -monitor none \
      -drive "file=$DISK,if=virtio,discard=unmap,cache=none,aio=threads" \
      -drive "file=$SEED,if=virtio,format=raw,readonly=on" \
      -netdev "user,id=n0,hostfwd=tcp:127.0.0.1:$VM_SSH_PORT-:22,hostfwd=tcp:127.0.0.1:$VM_HTTPS_PORT-:443,hostfwd=tcp:127.0.0.1:$VM_DASH_PORT-:1443" \
      -device virtio-net-pci,netdev=n0 -device virtio-rng-pci
  say "gestartet, warte auf SSH …"
  wait_ssh
}

stop_vm() {
  is_running || { say "läuft nicht"; return; }
  vm_ssh sudo poweroff 2>/dev/null || true
  local _i; for _i in $(seq 1 45); do is_running || { say "gestoppt"; return; }; sleep 2; done
  systemctl stop "$UNIT"; say "hart gestoppt"
}

# Neustart IN der VM (wie ein echter Server-Neustart; QEMU läuft weiter)
reboot_vm() {
  vm_ssh sudo systemctl reboot 2>/dev/null || true
  sleep 15; wait_ssh
}

create_vm() {
  ensure_tools
  [ -f "$DISK" ] && die "VM existiert schon -- erst: $0 destroy"
  fetch_image
  # Dünn belegte Platte (qcow2-Overlay auf dem Image): belegt nur, was die VM
  # wirklich schreibt; cloud-init vergrößert die Root-Partition auf VM_DISK.
  qemu-img create -q -f qcow2 -F qcow2 -b "$IMG" "$DISK" "$VM_DISK"
  make_seed
  : > "$TIMES"
  start_vm
  vm_ssh 'cloud-init status --wait >/dev/null; . /etc/os-release
          echo "$PRETTY_NAME, $(nproc) CPU, $(free -g | awk "/Mem/{print \$2}") GB RAM, $(df -h / | awk "NR==2{print \$2}") Platte"'
}

# --- Paket übertragen und Installer ausführen --------------------------------
push_package() {
  local pkg="${1:-$PACKAGE_DEFAULT}"
  [ -f "$pkg" ] || die "Paket fehlt: $pkg"
  say "übertrage $(basename "$pkg") ($(du -h "$pkg" | cut -f1))"
  scp -q "${SSH_COMMON[@]}" -P "$VM_SSH_PORT" "$pkg" debian@127.0.0.1:/tmp/mnemosyneum.tar.gz
  # Wie in INSTALL.md: auspacken und nach /Mnemosyneum verschieben
  vm_ssh 'set -e; cd /tmp; rm -rf mnemosyneum-*/; tar xzf mnemosyneum.tar.gz
          sudo rm -rf /Mnemosyneum; sudo mv mnemosyneum-*/ /Mnemosyneum; echo "Paket liegt unter /Mnemosyneum"'
}

# Optional: KI-Modelle aus dem Ollama-Ordner des Hosts in die VM kopieren,
# statt sie erneut aus dem Internet zu laden (rund 12 GB; bei langsamer
# Leitung Stunden). Die Phase ai erkennt sie dann als "vorhanden". Nur für
# Probeläufe -- der Download selbst ist damit NICHT mitgetestet.
seed_models() {
  local src="${OLLAMA_SRC:-$REPO_ROOT/services/ki/ollama}" files=() m name tag man
  [ $# -gt 0 ] || set -- qwen3:8b bge-m3 qwen2.5-coder:7b qwen2.5-coder:1.5b   # wie Phase ai
  for m in "$@"; do
    name=${m%%:*}; tag=${m#*:}; [ "$tag" = "$m" ] && tag=latest
    man="models/manifests/registry.ollama.ai/library/$name/$tag"
    [ -f "$src/$man" ] || die "Modell $m fehlt auf dem Host ($src/$man)"
    files+=("$man")
    # Manifest nennt Konfiguration und Schichten als sha256:<hash> -> blobs/sha256-<hash>
    while read -r d; do files+=("models/blobs/${d/:/-}"); done \
      < <(python3 -c 'import json,sys; j=json.load(open(sys.argv[1])); print("\n".join([j["config"]["digest"]]+[l["digest"] for l in j["layers"]]))' "$src/$man")
  done
  say "kopiere ${#files[@]} Dateien ($*) in die VM"
  tar -C "$src" -cf - "${files[@]}" | vm_ssh 'sudo mkdir -p /Mnemosyneum/services/ki/ollama && sudo tar -C /Mnemosyneum/services/ki/ollama -xf -'
  vm_ssh 'sudo docker exec ollama ollama list 2>/dev/null || echo "(Ollama läuft noch nicht -- Modelle werden beim Start erkannt)"'
}

# Einen Installer-Aufruf ausführen und die Dauer festhalten
timed() {
  local label="$1"; shift
  local t0=$SECONDS rc=0
  say "== $label"
  vm_ssh "cd /Mnemosyneum && sudo scripts/install/mnemosyneum-install.sh $*" || rc=$?
  printf '%s\t%ss\trc=%s\n' "$label" "$((SECONDS - t0))" "$rc" | tee -a "$TIMES"
  return $rc
}

run_install() {
  # Datenordner auf der VM-Platte; --no-gpu, weil die VM keine GPU hat
  local data=(--archive /srv/daten/Archive --private /srv/daten/Private --public /srv/daten/Public)
  timed check  --check
  timed dryrun --all --dry-run --no-gpu "${data[@]}" "$@"
  timed all    --all --yes --no-gpu "${data[@]}" "$@"
}

# --- Abnahme nach der Installation -------------------------------------------
# Läuft komplett IN der VM (ein Skript per ssh). Jede Prüfung meldet OK/FEHLER;
# der Rückgabewert ist die Zahl der Fehler. Schritte, die Zustand anlegen
# (erstes Open-WebUI-Konto, --phase ai, Index), sind wiederholbar.
smoke() {
  local t0=$SECONDS rc=0
  vm_ssh 'sudo bash -s' <<'SMOKE' || rc=$?
set -uo pipefail
cd /Mnemosyneum
F=0
ok()  { echo "  OK      $*"; }
bad() { echo "  FEHLER  $*"; F=$((F+1)); }
http() { curl -sk -o /dev/null -w '%{http_code}' --max-time 20 "$1"; }

echo "-- Container"
bad_c=$(docker ps -a --format '{{.Names}} {{.Status}}' | grep -vE ' Up [^(]*(\(healthy\))?$' || true)
[ -z "$bad_c" ] && ok "$(docker ps -q | wc -l) Container laufen, alle healthy" || bad "nicht bereit: $(echo "$bad_c" | tr '\n' ';')"

echo "-- systemd"
failed=$(systemctl --failed --no-legend --plain | awk '{print $1}' | xargs)
[ -z "$failed" ] && ok "systemctl --failed leer" || bad "fehlgeschlagen: $failed"

echo "-- mnemo doctor"
out=$(mnemo doctor 2>&1)
echo "$out" | grep -q 'keine Probleme gefunden' && ok "mnemo doctor ohne Probleme" || { bad "mnemo doctor meldet Probleme"; echo "$out" | grep -E 'FEHLT|FEHLER' | sed 's/^/          /'; }

echo "-- Weboberflächen (über den Proxy)"
for u in https://localhost:1443/ https://localhost:1443/flyer.html https://localhost:1443/nachtschicht \
         https://localhost:1443/api/stats https://localhost/ https://localhost:8443/ \
         https://localhost:2443/api/server/ping https://localhost:9443/health; do
  c=$(http "$u"); [[ "$c" =~ ^(200|30[12])$ ]] && ok "$c $u" || bad "$c $u"
done

echo "-- Open WebUI: erstes Konto per API (wird Administrator)"
pw_file=/root/openwebui-testkonto.txt
if [ ! -f "$pw_file" ]; then
  pw=$(python3 -c 'import secrets; print(secrets.token_urlsafe(18))')
  r=$(curl -s -X POST http://127.0.0.1:3000/api/v1/auths/signup -H 'Content-Type: application/json' \
       -d "{\"name\":\"Admin\",\"email\":\"admin@example.com\",\"password\":\"$pw\"}")
  echo "$r" | grep -q '"token"' && { echo "admin@example.com $pw" > "$pw_file"; chmod 600 "$pw_file"; ok "Konto angelegt"; } \
    || bad "Anmeldung fehlgeschlagen: $(echo "$r" | cut -c1-160)"
else ok "Konto bereits vorhanden"; fi

echo "-- Installer --phase ai (Open WebUI konfigurieren, n8n-Abläufe)"
scripts/install/mnemosyneum-install.sh --phase ai > /tmp/phase-ai.log 2>&1 && ok "--phase ai ohne Fehler" \
  || { bad "--phase ai meldet Fehler"; grep -E '✗|!' /tmp/phase-ai.log | sed 's/^/          /'; }

echo "-- RAG: Test-Wissensobjekt, Index, Frage (LLM auf der CPU, dauert)"
# Eine Neuinstallation hat keine Wissensobjekte. Damit die ganze Kette
# (Embedding -> Qdrant -> Suche -> LLM) wirklich läuft, wird der mitgelieferte
# Wiki-Artikel "Mnemosyneum installieren" als Wissensobjekt eingetragen --
# genau so, wie es der Markdown-Curator täte (nur in der Wegwerf-VM).
python3 -I - <<'PY' > /tmp/rag-object.log 2>&1 && ok "Test-Wissensobjekt angelegt" || bad "Test-Wissensobjekt: $(tail -1 /tmp/rag-object.log)"
import datetime, hashlib, json, re, pathlib
ref = "docs/wiki/00-einstieg/installation.md"         # Pfad wie bei echten Objekten (core.resolve_uri)
src = pathlib.Path(ref)
raw = src.read_bytes()
chunks = [p.strip() for p in re.split(r"\n{2,}", raw.decode()) if p.strip()]   # wie core.chunk_text
oid, now = "vm-probelauf-installation", datetime.datetime.now(datetime.timezone.utc).isoformat()
obj = {"id": oid, "title": "Mnemosyneum installieren", "summary": "Installer, Phasen und Voraussetzungen.",
       "keywords": ["Installer", "Debian 12", "Installation"], "importance": "medium", "sammlung": "it",
       "topics": ["mnemosyneum-wiki"], "tags": ["wiki", "vm-probelauf"],
       "source": {"type": "markdown", "uri": ref,
                  "retrieved_at": now, "checksum": hashlib.sha256(raw).hexdigest()},
       "document_ref": ref,
       "curator": {"name": "Knowledge-Curator-Markdown-V1", "version": "1"},
       "chunks": [{"id": f"{oid}-chunk-{i}", "sequence": i, "token_count": len(c.split())} for i, c in enumerate(chunks)],
       "relations": [], "version": 1, "status": "active", "superseded_by": None, "created_at": now}
pathlib.Path("knowledge/it").mkdir(parents=True, exist_ok=True)
pathlib.Path(f"knowledge/it/{oid}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=2))
PY
python3 scripts/validate-knowledge-object.py knowledge/it/vm-probelauf-installation.json > /tmp/rag-validate.log 2>&1 \
  && ok "Wissensobjekt gegen das Schema gültig" || bad "Schema: $(tail -2 /tmp/rag-validate.log)"
python3 scripts/rag/cli.py index > /tmp/rag-index.log 2>&1 && grep -q 'Indexiert: 1' /tmp/rag-index.log \
  && ok "Index: $(grep -m1 'Indexiert' /tmp/rag-index.log | sed 's/^- //')" || bad "Index: $(grep -E 'Indexiert|Fehlgeschlagen|vm-probelauf' /tmp/rag-index.log | xargs)"
# Unter 16 GB RAM passt qwen3:8b (5,6 GB auf der CPU) nicht neben alle
# Dienste -- der Kernel beendet den Ollama-Runner (HTTP 500). Für den Test
# werden dann Medien und Home Assistant kurz angehalten (VM-Probelauf mit
# 10 GB, ADR-0110); auf Hardware nach Mindestvoraussetzung entfällt das.
paused=()
if [ "$(awk '/MemTotal/{print int($2/1048576)}' /proc/meminfo)" -lt 15 ]; then
  paused=(immich-server immich-machine-learning immich-postgres immich-redis jellyfin homeassistant)
  docker stop "${paused[@]}" >/dev/null && echo "  INFO    unter 16 GB RAM: ${paused[*]} für den KI-Test angehalten"
fi
t0=$SECONDS
ans=$(timeout 1200 python3 scripts/rag/cli.py ask "Wie installiere ich das Mnemosyneum mit dem Installer?" 2>/tmp/rag-ask.err)
if echo "$ans" | grep -q 'installation.md' && [ "${#ans}" -gt 120 ]; then
  ok "Antwort mit Quelle in $((SECONDS - t0)) s: $(echo "$ans" | tr '\n' ' ' | cut -c1-140)…"
else bad "Antwort ohne Quelle/Inhalt: $(echo "$ans" | tr '\n' ' ' | cut -c1-200) $(tail -1 /tmp/rag-ask.err)"; fi
ans=$(timeout 120 python3 scripts/rag/cli.py ask "Wie heißt die Hauptstadt der Mongolei?" 2>/dev/null)
echo "$ans" | grep -q 'nichts in der Mnemosyneum-Wissensbasis' && ok "ohne Treffer: Hinweistext statt leerer Antwort" \
  || bad "ohne Treffer: unerwartete Antwort: $(echo "$ans" | tr '\n' ' ' | cut -c1-160)"

echo "-- mnemo ask (Hintergrundauftrag wie im Alltag)"
out=$(mnemo ask "Wie installiere ich das Mnemosyneum?" 2>&1)
jid=$(echo "$out" | grep -oE 'ask-[0-9]{8}-[0-9]{6}-[a-z0-9-]+' | head -1)
for _ in $(seq 1 120); do
  st=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['status'])" "generated/mnemo-jobs/$jid/status.json" 2>/dev/null)
  case "$st" in FINISHED|FAILED|CANCELLED) break ;; esac; sleep 10
done
[ "$st" = FINISHED ] && grep -q 'installation.md' "generated/mnemo-jobs/$jid/report.md" && ok "mnemo ask: Auftrag $jid FINISHED" || bad "mnemo ask: Auftrag ${jid:-?} Status ${st:-?}"
if [ ${#paused[@]} -gt 0 ]; then
  # Chat-Modell sofort entladen (sonst hält Ollama es 5 Minuten im RAM)
  curl -s http://127.0.0.1:11434/api/generate -d '{"model":"qwen3:8b","keep_alive":0}' >/dev/null
  docker start "${paused[@]}" >/dev/null && echo "  INFO    angehaltene Container wieder gestartet"
fi

echo "-- Ergebnis: $F Fehler"
exit "$F"
SMOKE
  printf 'smoke\t%ss\trc=%s\n' "$((SECONDS - t0))" "$rc" | tee -a "$TIMES"
  return $rc
}

# Neustart der VM, danach die Nachkontrolle des Repos (scripts/post-reboot-check.sh)
reboot_check() {
  local t0=$SECONDS rc=0
  reboot_vm
  vm_ssh 'cd /Mnemosyneum && sudo scripts/post-reboot-check.sh' || rc=$?
  printf 'reboot-check\t%ss\trc=%s\n' "$((SECONDS - t0))" "$rc" | tee -a "$TIMES"
  return $rc
}

# --- Befehle -----------------------------------------------------------------
cmd="${1:-}"; shift || true
case "$cmd" in
  create)  create_vm ;;
  start)   start_vm ;;
  stop)    stop_vm ;;
  reboot)  reboot_vm ;;
  status)  if is_running; then say "läuft (Unit $UNIT)"; else say "gestoppt"; fi
           [ -f "$DISK" ] && say "Platte belegt: $(du -h "$DISK" | cut -f1)"
           [ -f "$TIMES" ] && cat "$TIMES"; true ;;
  push)    push_package "${1:-}" ;;
  seed-models) seed_models "$@" ;;
  install) [ "${1:-}" = -- ] && shift; run_install "$@" ;;
  smoke)   smoke ;;
  reboot-check) reboot_check ;;
  ssh)     vm_ssh "$@" ;;
  destroy) systemctl stop "$UNIT" 2>/dev/null || true
           rm -f "$DISK" "$SEED" "$TIMES" "$VM_DIR/user-data" "$VM_DIR/meta-data" "$VM_DIR/console.log"
           say "VM gelöscht (Image bleibt)" ;;
  purge)   systemctl stop "$UNIT" 2>/dev/null || true
           rm -rf "${VM_DIR:?}"; say "$VM_DIR entfernt" ;;
  *)       sed -n '2,32p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
