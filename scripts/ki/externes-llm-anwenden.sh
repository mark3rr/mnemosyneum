#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- apply the external LLM in Open WebUI
# -----------------------------------------------------------------------------
# File  : scripts/ki/externes-llm-anwenden.sh
# Purpose: writes the env file generated/externes-llm.env from
#         config/mnemo/zugaenge/externes-llm.json (compose/ki/ollama.yml includes it
#         for the Open WebUI service via env_file) and restarts the container, so
#         Open WebUI offers the external, OpenAI-compatible provider.
# Principle: local/Ollama stays the default -- the external provider is ADDED
#         in Open WebUI (model selection in the chat). If nothing is active/
#         enabled, the env is emptied and WebUI only uses Ollama.
# Called : by the installer and by the dashboard tile (job_api) after
#         saving. Idempotent, safe to run repeatedly.
# Security: the env file contains the API key -> 0600, lives under
#         generated/ (gitignored), never into Git/the package.
# =============================================================================
set -euo pipefail

REPO="/Mnemosyneum"
KONFIG="$REPO/config/mnemo/zugaenge/externes-llm.json"
ENV_DATEI="$REPO/generated/externes-llm.env"
COMPOSE="$REPO/compose/ki/ollama.yml"

mkdir -p "$(dirname "$ENV_DATEI")"

# --- 1. Generate the env from the config ------------------------------------
# Python reads the JSON robustly and decides whether the external provider is
# active for Open WebUI. Output: finished env lines (or empty).
python3 - "$KONFIG" > "$ENV_DATEI" <<'PY'
import json, sys
try:
    k = json.loads(open(sys.argv[1]).read())
except Exception:
    k = {}
nf = k.get("nutzen_fuer") or {}
aktiv = bool(k.get("aktiv")) and bool(nf.get("open_webui", True))
base = (k.get("base_url") or "").strip()
key = (k.get("api_key") or "").strip()
if aktiv and base and key:
    # Open WebUI: additional OpenAI-compatible provider (Ollama stays on).
    print("ENABLE_OPENAI_API=true")
    print(f"OPENAI_API_BASE_URL={base}")
    print(f"OPENAI_API_KEY={key}")
else:
    # Nothing active -> no external connection (deliberately leave the file empty).
    pass
PY
chmod 600 "$ENV_DATEI"

# --- 2. Recreate Open WebUI with the new env --------------------------------
# --force-recreate, because only then a changed env_file reliably applies.
if command -v docker >/dev/null 2>&1 && docker ps --format '{{.Names}}' | grep -qx openwebui; then
  docker compose -p ki -f "$COMPOSE" up -d --force-recreate openwebui >/dev/null 2>&1 || {
    echo "externes-llm-anwenden: Open WebUI konnte nicht neu gestartet werden." >&2
    exit 1
  }
  echo "externes-llm-anwenden: Open WebUI neu gestartet."
else
  echo "externes-llm-anwenden: Env geschrieben; Open WebUI laeuft nicht (wird beim naechsten Start uebernommen)."
fi
