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
# Deliberately without -e: a failed single check is counted (fail)
# and the run continues, so the report shows all problems at once.
set -uo pipefail

# --- Konfiguration: Zertifikatsablage, Adressen, Schwellen -------------------
PROXY_DATA="/Mnemosyneum/services/system/proxy/data/caddy/pki/authorities/local"
# The host's own IPv4 (interface of the default route) instead of a hard-coded
# address -- this way it also works on new installations.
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

# --- Output and check functions ----------------------------------------------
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

# Retries for an endpoint that doesn't answer (2026-12-06). Right after Caddy
# renews the certificate of the bare IP address (on-demand, every ~8 h with the
# 12 h internal certificates), handshakes WITHOUT a server name hung for 1-2
# minutes and then recovered by themselves -- every 1-2 days, only on the
# IP:port addresses, never on the named ones the dashboard/app use. A single
# 10 s attempt turned that into a "Dienstfehler" push each time. Now: a few
# retries; recovered = warning (logged, no failed unit), still down = failure.
RETRY_COUNT=3
RETRY_WAIT_SECONDS=30

http_status() {   # host port sni -> HTTP status, "000"/"" when unreachable
  curl -sk -o /dev/null --max-time 10 --resolve "${3}:${2}:${1}" -w '%{http_code}' "https://${3}:${2}/" 2>/dev/null
}

check_endpoint() {
  local label="$1" host="$2" port="$3" sni="$4"
  local http_code attempt=0
  http_code=$(http_status "$host" "$port" "$sni")
  while { [ -z "$http_code" ] || [ "$http_code" = "000" ]; } && [ "$attempt" -lt "$RETRY_COUNT" ]; do
    attempt=$((attempt + 1))
    sleep "$RETRY_WAIT_SECONDS"
    http_code=$(http_status "$host" "$port" "$sni")
  done
  if [ -z "$http_code" ] || [ "$http_code" = "000" ]; then
    fail "$label ($sni:$port): nicht erreichbar (auch nach $RETRY_COUNT Wiederholungen)"
    return
  fi
  if [ "$attempt" -gt 0 ]; then
    warn "$label ($sni:$port): erst nach $((attempt * RETRY_WAIT_SECONDS)) s erreichbar (kurzer Hänger, z. B. direkt nach einer Zertifikatserneuerung)"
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
