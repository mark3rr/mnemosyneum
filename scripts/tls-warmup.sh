#!/usr/bin/env bash
# Keeps mnemo-proxy's on-demand TLS certificates from sitting expired
# for days (Sprint 023, ADR-0059, docs/architecture/TLS_ARCHITECTURE.md).
#
# Caddy's on-demand TLS (services/system/proxy/Caddyfile, every site
# block) only checks/renews a certificate reactively, on the next
# incoming connection for that hostname -- its background certificate-
# maintenance loop deliberately skips on-demand-obtained certs. If
# nothing connects for a while, the cert just sits there expired until
# someone does. Investigation this sprint found exactly that: the
# then-current on-demand cert had been expired for over two days.
#
# A safer fix (switching these site blocks off on_demand entirely) was
# attempted and caused a full-platform TLS outage on restart for
# reasons not fully understood -- reverted, not attempted again without
# offline testing first (see TLS_ARCHITECTURE.md, "Sprint-023-Vorfall").
# This script is the low-risk alternative: periodically touch every
# HTTPS endpoint from localhost so Caddy always has a recent connection
# to trigger its reactive renewal check well before the ~12h leaf
# certificate lifetime runs out.
#
# Run via mnemosyneum-tls-warmup.timer (hourly -- far more often than
# needed for a 12h cert lifetime, cheap and harmless either way).
#
# Sprint 025 (ADR-0063): each service also has its own mnemo-<name>.local
# hostname on :443 now (see Caddyfile) -- on-demand TLS issues a
# separate certificate per requested hostname/SNI, so the new names
# need their own warmup entries too; the old IP:port endpoints keep
# theirs unchanged (nothing about them changed, still reachable).
set -uo pipefail

PORTS=(443 1443 2443 4443 5443 6443 7443)
# The host's own IPv4 (interface of the default route) instead of a hard-coded
# address -- this way it also works on new installations.
HOST="${MNEMO_HOST_IP:-$(ip -4 route get 1.1.1.1 2>/dev/null | grep -oP 'src \K[\d.]+')}"

HOSTNAMES=(
  mnemo-chat.local
  mnemo-fotos.local
  mnemo-musik.local
  mnemo-video.local
  mnemo-vault.local
  mnemo-ask.local
  mnemo-wiki.local
  mnemo-n8n.local
  mnemo-start.local
  mnemo-jobs.local
  mnemo-knowledge.local
)

# 2026-11-28: the start page (mnemo-start.*, port 1443) was missing here -- its
# certificates lay expired for days, app and dashboard didn't load.
# Only the Pi-hole knows the .fritz.box names (VPN path), not the local
# resolver; so send them directly to our own address via --resolve.
# Every name gets its own on-demand certificate (SNI).
FRITZ_NAMES=(
  mnemosyneum
  mnemo-start mnemo-chat mnemo-fotos mnemo-musik mnemo-video
  mnemo-vault mnemo-ask mnemo-wiki mnemo-n8n mnemo-jobs mnemo-knowledge
)

# ADR-0159: the bare IP gets a long-lived certificate of our own in Caddy's
# storage (renewed at 45 days left, then a short proxy restart) -- Caddy's own
# 12 h certificate was renewed inside SNI-less handshakes and those hung for
# 1-2 minutes each time. Before the touch below, so a restart is already done.
python3 "$(dirname "$0")/proxy-ip-zertifikat.py" --neustart && sleep 3

for port in "${PORTS[@]}"; do
  curl -sk -o /dev/null --max-time 10 "https://${HOST}:${port}/" || true
done

for name in "${HOSTNAMES[@]}"; do
  curl -sk -o /dev/null --max-time 10 "https://${name}/" || true
done

for name in "${FRITZ_NAMES[@]}"; do
  fqdn="${name}.fritz.box"
  curl -sk -o /dev/null --max-time 10 --resolve "${fqdn}:443:${HOST}" "https://${fqdn}/" || true
done
