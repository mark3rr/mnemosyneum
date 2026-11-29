#!/usr/bin/env bash
# Verifies TLS certificate health for mnemo-proxy (Sprint 030, ADR-0070,
# docs/architecture/TLS_ARCHITECTURE.md).
#
# Two things this checks, both read-only/observational -- this script
# never triggers a certificate operation itself, only reports on what
# Caddy has already done, so running it repeatedly (or on a schedule)
# is always safe and never forces unnecessary reissuance:
#
#   1. The internal PKI's Root and Intermediate CA (read directly from
#      Caddy's on-disk storage, no network round-trip needed). Caddy
#      renews its own Intermediate automatically -- verified this
#      sprint via container logs showing 4 clean automatic renewals
#      (2026-07-22, 07-28, 08-02, 08-08), each ~33.5h before the
#      previous one's 7-day expiry, entirely on its own, no operator
#      action, no dependency on the warmup script below. This check
#      exists as a safety net in case that internal mechanism ever
#      stops working (Caddy upgrade, config change, disk issue) --
#      not because it's expected to fail.
#   2. Every HTTPS endpoint's actually-served leaf certificate
#      (openssl s_client, real TLS handshake) plus a plain HTTP-status
#      reachability check -- this is the "reachability of all HTTPS
#      services" verification required after every renewal cycle.
#
# Run via the same mnemosyneum-tls-warmup.timer/.service as
# scripts/tls-warmup.sh (second ExecStart= line, same oneshot unit) --
# so every hourly warmup touch is immediately followed by a full
# verification pass. Deliberately not a separate timer: this check is
# cheap (local file reads + a handful of TLS handshakes against
# localhost) and there is no benefit to a different schedule than the
# renewal trigger it verifies.
#
# Exit code: 0 if everything is reachable and no certificate (Root,
# Intermediate, or any leaf) is actually expired. Non-zero if
# something is genuinely broken (expired cert, unreachable endpoint)
# -- this is what makes `systemctl status`/`systemctl --failed` and
# journalctl -p err reflect real problems. Approaching-expiry warnings
# are logged clearly but do not fail the unit on their own (avoids
# false "failed" flapping for normal, expected renewal timing).
# Bewusst ohne -e: eine fehlgeschlagene Einzelprüfung wird gezählt (fail)
# und der Lauf geht weiter, damit der Bericht alle Probleme auf einmal zeigt.
set -uo pipefail

# --- Konfiguration: Zertifikatsablage, Adressen, Schwellen -------------------
PROXY_DATA="/Mnemosyneum/services/system/proxy/data/caddy/pki/authorities/local"
# Eigene IPv4 des Hosts (Schnittstelle der Standardroute) statt fest
# eingetragener Adresse -- funktioniert so auch auf neuen Installationen.
HOST="${MNEMO_HOST_IP:-$(ip -4 route get 1.1.1.1 2>/dev/null | grep -oP 'src \K[\d.]+')}"
PORTS=(443 2443 4443 5443 6443 7443)

# Kept in sync with scripts/tls-warmup.sh by hand (deliberately not
# sourced from it -- that script is untouched working code from Sprint
# 023/025 and this check should not create a hidden runtime dependency
# on it; see file header).
HOSTNAMES=(
  mnemo-chat.local
  mnemo-fotos.local
  mnemo-musik.local
  mnemo-video.local
  mnemo-vault.local
  mnemo-ask.local
  mnemo-wiki.local
  mnemo-n8n.local
)

# Thresholds
CA_WARN_SECONDS=$((48 * 3600))     # Intermediate normally self-renews ~33.5h before expiry
LEAF_WARN_SECONDS=$((4 * 3600))    # Leaf lifetime is ~12h, hourly warmup should keep this comfortable
LEAF_FAIL_SECONDS=$((1 * 3600))

problems=0
warnings=0

# --- Ausgabe und Prüffunktionen ----------------------------------------------
log()  { echo "[tls-check] $*"; }
warn() { echo "[tls-check] WARN: $*" >&2; warnings=$((warnings + 1)); }
fail() { echo "[tls-check] FAIL: $*" >&2; problems=$((problems + 1)); }

check_local_cert() {
  local label="$1" path="$2" warn_seconds="$3"
  if [ ! -r "$path" ]; then
    fail "$label: Datei nicht lesbar ($path)"
    return
  fi
  local end_epoch now remaining
  end_epoch=$(openssl x509 -in "$path" -noout -enddate 2>/dev/null | cut -d= -f2 | xargs -I{} date -d {} +%s 2>/dev/null)
  if [ -z "$end_epoch" ]; then
    fail "$label: notAfter konnte nicht gelesen werden ($path)"
    return
  fi
  now=$(date +%s)
  remaining=$((end_epoch - now))
  if [ "$remaining" -le 0 ]; then
    fail "$label: ABGELAUFEN seit $(( -remaining / 3600 ))h ($path)"
  elif [ "$remaining" -lt "$warn_seconds" ]; then
    warn "$label: läuft in $((remaining / 3600))h ab -- früher als erwartet, Caddys eigene Erneuerung prüfen ($path)"
  else
    log "OK  $label: noch $((remaining / 3600))h gültig"
  fi
}

check_endpoint() {
  local label="$1" host="$2" port="$3" sni="$4"
  local http_code
  http_code=$(curl -sk -o /dev/null --max-time 10 --resolve "${sni}:${port}:${host}" -w '%{http_code}' "https://${sni}:${port}/" 2>/dev/null)
  if [ -z "$http_code" ] || [ "$http_code" = "000" ]; then
    fail "$label ($sni:$port): nicht erreichbar"
    return
  fi

  local end_date end_epoch now remaining
  end_date=$(echo | timeout 10 openssl s_client -connect "${host}:${port}" -servername "${sni}" 2>/dev/null | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2)
  if [ -z "$end_date" ]; then
    warn "$label ($sni:$port): HTTP $http_code, aber Zertifikat konnte nicht gelesen werden"
    return
  fi
  end_epoch=$(date -d "$end_date" +%s 2>/dev/null)
  now=$(date +%s)
  remaining=$((end_epoch - now))
  if [ "$remaining" -le 0 ]; then
    fail "$label ($sni:$port): HTTP $http_code, Zertifikat ABGELAUFEN seit $(( -remaining / 60 ))min"
  elif [ "$remaining" -lt "$LEAF_FAIL_SECONDS" ]; then
    fail "$label ($sni:$port): HTTP $http_code, Zertifikat läuft in $((remaining / 60))min ab"
  elif [ "$remaining" -lt "$LEAF_WARN_SECONDS" ]; then
    warn "$label ($sni:$port): HTTP $http_code, Zertifikat läuft in $((remaining / 3600))h ab"
  else
    log "OK  $label ($sni:$port): HTTP $http_code, Zertifikat noch $((remaining / 3600))h gültig"
  fi
}

# --- Ablauf: CA-Zertifikate, dann alle Endpunkte -----------------------------
log "=== Interne PKI (Root/Intermediate) ==="
check_local_cert "Root-CA"         "${PROXY_DATA}/root.crt"         $((365 * 24 * 3600))
check_local_cert "Intermediate-CA" "${PROXY_DATA}/intermediate.crt" "$CA_WARN_SECONDS"

log "=== HTTPS-Endpunkte (IP:Port) ==="
for port in "${PORTS[@]}"; do
  check_endpoint "IP-Endpunkt" "$HOST" "$port" "$HOST"
done

log "=== HTTPS-Endpunkte (mDNS-Hostnamen) ==="
for name in "${HOSTNAMES[@]}"; do
  check_endpoint "mDNS-Endpunkt" "$HOST" 443 "$name"
done

log "=== Zusammenfassung ==="
if [ "$problems" -eq 0 ] && [ "$warnings" -eq 0 ]; then
  log "Alle Zertifikate und Endpunkte OK."
elif [ "$problems" -eq 0 ]; then
  log "Keine Fehler, aber $warnings Warnung(en) -- siehe oben."
else
  fail "$problems Fehler, $warnings Warnung(en) -- siehe oben."
fi

[ "$problems" -eq 0 ]
