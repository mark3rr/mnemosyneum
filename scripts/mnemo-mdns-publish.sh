#!/usr/bin/env bash
# Publishes one mDNS (.local) alias per productive service so each has
# its own real hostname instead of sharing one host with a numbered
# port (Sprint 025, ADR-0063, docs/architecture/URL_DNS_ARCHITECTURE.md).
#
# Single-label names only (mnemo-<service>.local, not
# <service>.mnemosyneum.local): tested this sprint against this host's
# own glibc NSS resolver (nsswitch.conf: "mdns4_minimal"), the common
# default on many Linux distributions -- it silently refuses to resolve
# any ".local" name with more than one label before the TLD, by design
# (avoids leaking multi-label DNS-shaped queries onto the LAN). Apple's
# mDNSResponder has no such restriction, but staying single-label keeps
# every mDNS client (Apple, Linux, most Android/IoT) working the same
# way rather than only the client that happens to be most permissive.
#
# `avahi-publish -a -R` (not plain `-a`): without `-R` (--no-reverse),
# avahi-publish also tries to claim the reverse (PTR) record for this
# host's IP -- which the daemon's own primary hostname record
# (Mnemosyneum.local) already owns, causing every alias to fail with
# "Local name collision" (found and diagnosed this sprint). `-R` skips
# the reverse record; only the forward A record is needed for a
# reverse-proxy hostname alias.
#
# Runs as mnemosyneum-mdns-publish.service (Type=simple, Restart=always
# -- see services/system/mdns/), one long-lived avahi-publish child per
# hostname, so a daemon restart or a hostname's process dying gets
# systemd's normal restart handling instead of silently going stale.
set -uo pipefail

DOMAIN="local"
PREFIX="mnemo-"
# service-name -> local hostname label (kept 1:1 with the Caddyfile
# site blocks and docs/architecture/URL_DNS_ARCHITECTURE.md's table).
HOSTLABELS=(chat fotos musik video vault ask wiki n8n jobs knowledge start)

IFACE="$(ip -4 route show default | awk '{print $5; exit}')"
IP="$(ip -4 addr show "$IFACE" | grep -oP 'inet \K[\d.]+' | head -1)"

if [[ -z "$IP" ]]; then
  echo "mnemo-mdns-publish: could not determine this host's IPv4 address, aborting" >&2
  exit 1
fi

pids=()
cleanup() {
  trap - TERM INT
  for pid in "${pids[@]:-}"; do
    kill "$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
}
trap cleanup TERM INT

for label in "${HOSTLABELS[@]}"; do
  name="${PREFIX}${label}.${DOMAIN}"
  avahi-publish -a -R "$name" "$IP" &
  pids+=("$!")
  echo "mnemo-mdns-publish: publishing ${name} -> ${IP} (pid $!)"
done

wait
