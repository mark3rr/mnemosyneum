#!/usr/bin/env bash
# =============================================================================
# mnemosyneum-autoheal.sh -- restart unhealthy containers that opted in
# -----------------------------------------------------------------------------
# Runs every 60 s (mnemosyneum-autoheal.timer, as root). Restarts only containers
# with the label mnemo.autoheal=true whose healthcheck reports "unhealthy" --
# at most once per BACKOFF_S per container, each restart logged to the journal.
#
# Why: 2026-12-12 the Ollama token counters lost their network after their
# instance was restarted with "docker restart" (they share its network
# namespace). Docker marked them unhealthy, but nothing reacted, and the coding
# agent's model port 11437 stayed dead. Restarting the counter makes it join the
# instance's current namespace again. compose's depends_on restart covers
# "docker compose restart" (compose/ki/ollama.yml); this covers everything else.
#
# Opt-in by label on purpose: containers with known false alarms (e.g. music,
# proxy) are never touched. Add the label only where a restart is safe.
# Depends on: docker. Installed by mnemosyneum-install.sh (services/system/*/).
# =============================================================================
set -uo pipefail

BACKOFF_S=600                                # one restart per container per 10 min
STATE_DIR=/run/mnemosyneum-autoheal          # last restart per container (tmpfs, fine to lose)
mkdir -p "$STATE_DIR"

for id in $(docker ps -q --filter label=mnemo.autoheal=true --filter health=unhealthy); do
  name=$(docker inspect -f '{{.Name}}' "$id" | tr -d /)
  stamp="$STATE_DIR/$name"
  now=$(date +%s)
  last=$(cat "$stamp" 2>/dev/null || echo 0)
  if (( now - last < BACKOFF_S )); then
    echo "autoheal: $name unhealthy, letzter Neustart vor $(( now - last ))s -- warte (Rückoff ${BACKOFF_S}s)"
    continue
  fi
  echo "$now" > "$stamp"
  if docker restart "$name" >/dev/null; then
    echo "autoheal: $name war unhealthy -- neu gestartet"
  else
    echo "autoheal: $name war unhealthy -- Neustart FEHLGESCHLAGEN" >&2
  fi
done
