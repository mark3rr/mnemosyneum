#!/usr/bin/env bash
# =============================================================================
# Installer trial run in a fresh Debian 12 VM (ADR-0110)
#
# Tests the clean installation package the way a newcomer gets it: on
# an untouched Debian 12 (official cloud image) instead of the
# grown reference server. The VM runs locally under KVM; host network and
# firewall stay untouched (QEMU user network, forwards only on
# 127.0.0.1).
#
#   sudo scripts/install/test-in-vm.sh create        # fetch/verify image, create and start the VM
#   sudo scripts/install/test-in-vm.sh push [PAKET]  # package (default: newest from the dashboard) into the VM
#   sudo scripts/install/test-in-vm.sh seed-models [MODELL …]  # optional: models from the host instead of download
#   sudo scripts/install/test-in-vm.sh install [-- INSTALLER-OPTIONS]
#                                                    # --check, --all --dry-run, --all (with timing)
#   sudo scripts/install/test-in-vm.sh smoke         # acceptance: containers, units, doctor, web, Open WebUI, RAG
#   sudo scripts/install/test-in-vm.sh reboot-check  # restart the VM, then scripts/post-reboot-check.sh
#   sudo scripts/install/test-in-vm.sh ssh [BEFEHL]  # log in or run a command in the VM
#   sudo scripts/install/test-in-vm.sh start|stop|reboot|status
#   sudo scripts/install/test-in-vm.sh destroy       # delete the VM with its disk (image stays)
#   sudo scripts/install/test-in-vm.sh purge         # also delete image + keys
#
# Forwards (local only): ssh 127.0.0.1:2222, https://localhost:20443/
# (proxy 443), https://localhost:21443/ (dashboard 1443).
#
# Adjustable via environment variables (defaults in parentheses):
#   VM_DIR (/var/lib/mnemo-vm-test)  VM_CPUS (6)  VM_RAM (10G)  VM_DISK (100G)
#   VM_SSH_PORT (2222)  VM_HTTPS_PORT (20443)  VM_DASH_PORT (21443)
#
# Dependencies: qemu-system-x86, qemu-utils, cloud-image-utils (installed via
# apt if needed), /dev/kvm, systemd (limits for CPU/RAM/IO).
# Deliberately NOT in the repository: image, disk and keys live in VM_DIR.
# =============================================================================
set -euo pipefail

# --- Settings ----------------------------------------------------------------
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VM_DIR="${VM_DIR:-/var/lib/mnemo-vm-test}"
VM_CPUS="${VM_CPUS:-6}"
VM_RAM="${VM_RAM:-10G}"
VM_DISK="${VM_DISK:-100G}"
VM_SSH_PORT="${VM_SSH_PORT:-2222}"
VM_HTTPS_PORT="${VM_HTTPS_PORT:-20443}"
VM_DASH_PORT="${VM_DASH_PORT:-21443}"
UNIT=mnemo-vm-test                                 # transient systemd unit of the VM
IMG_BASE=https://cloud.debian.org/images/cloud/bookworm/latest
IMG_NAME=debian-12-genericcloud-amd64.qcow2
PACKAGE_DEFAULT="$REPO_ROOT/services/system/mnemo-tools/dashboard/download/mnemosyneum-latest.tar.gz"

IMG="${VM_DIR:?}/$IMG_NAME"
KEY="$VM_DIR/id_ed25519"
DISK="$VM_DIR/disk.qcow2"
SEED="$VM_DIR/seed.iso"
TIMES="$VM_DIR/zeiten.log"                         # measured duration per step

say() { echo "[vm-test] $*"; }
die() { echo "[vm-test] FEHLER: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "bitte mit sudo ausführen (KVM, systemd-Grenzen, $VM_DIR)"

# SSH without prompts: the VM gets new host keys on every 'create',
# so nothing is remembered in known_hosts.
SSH_COMMON=(-i "$KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null
            -o LogLevel=ERROR -o ConnectTimeout=5 -o ServerAliveInterval=30)
vm_ssh() { ssh "${SSH_COMMON[@]}" -p "$VM_SSH_PORT" debian@127.0.0.1 "$@"; }

# --- Tools -------------------------------------------------------------------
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

# --- Image: official Debian cloud image, checksum against SHA512SUMS ---------
fetch_image() {
  mkdir -p "$VM_DIR"; chmod 700 "$VM_DIR"
  curl -fsSL -o "$VM_DIR/SHA512SUMS" "$IMG_BASE/SHA512SUMS"
  # Reuse an existing image only if it matches the current list;
  # a newer upstream image is then downloaded fresh.
  if [ -f "$IMG" ] && (cd "$VM_DIR" && grep " $IMG_NAME\$" SHA512SUMS | sha512sum -c --quiet -); then
    say "Image vorhanden und geprüft"; return
  fi
  say "lade $IMG_NAME"
  curl -fL -sS -o "$IMG.part" "$IMG_BASE/$IMG_NAME"
  mv "$IMG.part" "$IMG"
  (cd "$VM_DIR" && grep " $IMG_NAME\$" SHA512SUMS | sha512sum -c -) || { rm -f "$IMG"; die "Prüfsumme falsch"; }
}

# --- cloud-init: user debian with its own key, passwordless sudo -------------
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

# --- VM life cycle -----------------------------------------------------------
is_running() { systemctl is-active --quiet "$UNIT"; }

wait_ssh() {
  local _i
  for _i in $(seq 1 90); do vm_ssh true 2>/dev/null && { say "SSH bereit"; return; }; sleep 4; done
  die "SSH nicht erreichbar -- siehe $VM_DIR/console.log"
}

start_vm() {
  is_running && { say "läuft bereits"; return; }
  [ -f "$DISK" ] || die "keine VM -- erst: $0 create"
  # Report occupied forwarding ports early: otherwise QEMU just aborts with
  # "Could not set up host forwarding rule" (10443 is used e.g. by the proxy
  # of the reference server itself -- hence the defaults 20443/21443).
  local p
  for p in "$VM_SSH_PORT" "$VM_HTTPS_PORT" "$VM_DASH_PORT"; do
    ss -Hltn "sport = :$p" | grep -q . && die "Port $p auf dem Host belegt -- VM_*_PORT anders setzen"
  done
  # Protection for the host's services: QEMU runs as a transient systemd unit with
  # low CPU/IO weight and a hard memory limit (guest RAM + 1.5 GB
  # for QEMU itself). On memory shortage this hits the VM, not the host.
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

# Restart INSIDE the VM (like a real server restart; QEMU keeps running)
reboot_vm() {
  vm_ssh sudo systemctl reboot 2>/dev/null || true
  sleep 15; wait_ssh
}

create_vm() {
  ensure_tools
  [ -f "$DISK" ] && die "VM existiert schon -- erst: $0 destroy"
  fetch_image
  # Thin-provisioned disk (qcow2 overlay on the image): only uses what the VM
  # really writes; cloud-init grows the root partition to VM_DISK.
  qemu-img create -q -f qcow2 -F qcow2 -b "$IMG" "$DISK" "$VM_DISK"
  make_seed
  : > "$TIMES"
  start_vm
  vm_ssh 'cloud-init status --wait >/dev/null; . /etc/os-release
          echo "$PRETTY_NAME, $(nproc) CPU, $(free -g | awk "/Mem/{print \$2}") GB RAM, $(df -h / | awk "NR==2{print \$2}") Platte"'
}

# --- Transfer the package and run the installer ------------------------------
push_package() {
  local pkg="${1:-$PACKAGE_DEFAULT}"
  [ -f "$pkg" ] || die "Paket fehlt: $pkg"
  say "übertrage $(basename "$pkg") ($(du -h "$pkg" | cut -f1))"
  scp -q "${SSH_COMMON[@]}" -P "$VM_SSH_PORT" "$pkg" debian@127.0.0.1:/tmp/mnemosyneum.tar.gz
  # As in INSTALL.md: unpack and move to /Mnemosyneum
  vm_ssh 'set -e; cd /tmp; rm -rf mnemosyneum-*/; tar xzf mnemosyneum.tar.gz
          sudo rm -rf /Mnemosyneum; sudo mv mnemosyneum-*/ /Mnemosyneum; echo "Paket liegt unter /Mnemosyneum"'
}

# Optional: copy AI models from the host's Ollama folder into the VM,
# instead of downloading them again from the Internet (about 12 GB; hours on a
# slow line). Phase ai then recognizes them as "present". Only for
# trial runs -- the download itself is then NOT tested.
seed_models() {
  local src="${OLLAMA_SRC:-$REPO_ROOT/services/ki/ollama}" files=() m name tag man
  [ $# -gt 0 ] || set -- qwen3:8b bge-m3 qwen2.5-coder:7b qwen2.5-coder:1.5b   # as in phase ai
  for m in "$@"; do
    name=${m%%:*}; tag=${m#*:}; [ "$tag" = "$m" ] && tag=latest
    man="models/manifests/registry.ollama.ai/library/$name/$tag"
    [ -f "$src/$man" ] || die "Modell $m fehlt auf dem Host ($src/$man)"
    files+=("$man")
    # The manifest names config and layers as sha256:<hash> -> blobs/sha256-<hash>
    while read -r d; do files+=("models/blobs/${d/:/-}"); done \
      < <(python3 -c 'import json,sys; j=json.load(open(sys.argv[1])); print("\n".join([j["config"]["digest"]]+[l["digest"] for l in j["layers"]]))' "$src/$man")
  done
  say "kopiere ${#files[@]} Dateien ($*) in die VM"
  tar -C "$src" -cf - "${files[@]}" | vm_ssh 'sudo mkdir -p /Mnemosyneum/services/ki/ollama && sudo tar -C /Mnemosyneum/services/ki/ollama -xf -'
  vm_ssh 'sudo docker exec ollama ollama list 2>/dev/null || echo "(Ollama läuft noch nicht -- Modelle werden beim Start erkannt)"'
}

# Run one installer call and record its duration
timed() {
  local label="$1"; shift
  local t0=$SECONDS rc=0
  say "== $label"
  vm_ssh "cd /Mnemosyneum && sudo scripts/install/mnemosyneum-install.sh $*" || rc=$?
  printf '%s\t%ss\trc=%s\n' "$label" "$((SECONDS - t0))" "$rc" | tee -a "$TIMES"
  return $rc
}

run_install() {
  # Data folder on the VM disk; --no-gpu, because the VM has no GPU
  local data=(--archive /srv/daten/Archive --private /srv/daten/Private --public /srv/daten/Public)
  timed check  --check
  timed dryrun --all --dry-run --no-gpu "${data[@]}" "$@"
  timed all    --all --yes --no-gpu "${data[@]}" "$@"
}

# --- Acceptance after installation -------------------------------------------
# Runs completely INSIDE the VM (one script via ssh). Each check reports OK/FEHLER;
# the exit code is the number of errors. Steps that create state
# (first Open WebUI account, --phase ai, index) are repeatable.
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
# A fresh installation has no knowledge objects. So that the whole chain
# (embedding -> Qdrant -> search -> LLM) really runs, the bundled
# wiki article "Mnemosyneum installieren" is registered as a knowledge object --
# exactly as the Markdown curator would do it (only in the throwaway VM).
python3 -I - <<'PY' > /tmp/rag-object.log 2>&1 && ok "Test-Wissensobjekt angelegt" || bad "Test-Wissensobjekt: $(tail -1 /tmp/rag-object.log)"
import datetime, hashlib, json, re, pathlib
ref = "docs/wiki/00-einstieg/installation.md"         # path as for real objects (core.resolve_uri)
src = pathlib.Path(ref)
raw = src.read_bytes()
chunks = [p.strip() for p in re.split(r"\n{2,}", raw.decode()) if p.strip()]   # as core.chunk_text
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
# Below 16 GB RAM qwen3:8b (5.6 GB on the CPU) doesn't fit next to all
# services -- the kernel kills the Ollama runner (HTTP 500). For the test
# media and Home Assistant are then paused briefly (VM trial run with
# 10 GB, ADR-0110); on hardware meeting the minimum requirements this is not needed.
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
  # Unload the chat model immediately (otherwise Ollama keeps it in RAM for 5 minutes)
  curl -s http://127.0.0.1:11434/api/generate -d '{"model":"qwen3:8b","keep_alive":0}' >/dev/null
  docker start "${paused[@]}" >/dev/null && echo "  INFO    angehaltene Container wieder gestartet"
fi

echo "-- Ergebnis: $F Fehler"
exit "$F"
SMOKE
  printf 'smoke\t%ss\trc=%s\n' "$((SECONDS - t0))" "$rc" | tee -a "$TIMES"
  return $rc
}

# Restart the VM, then the repo's follow-up check (scripts/post-reboot-check.sh)
reboot_check() {
  local t0=$SECONDS rc=0
  reboot_vm
  vm_ssh 'cd /Mnemosyneum && sudo scripts/post-reboot-check.sh' || rc=$?
  printf 'reboot-check\t%ss\trc=%s\n' "$((SECONDS - t0))" "$rc" | tee -a "$TIMES"
  return $rc
}

# --- Commands ----------------------------------------------------------------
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
