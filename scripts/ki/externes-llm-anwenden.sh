#!/usr/bin/env bash
# =============================================================================
# Mnemosyneum -- Externes LLM in Open WebUI anwenden
# -----------------------------------------------------------------------------
# Datei : scripts/ki/externes-llm-anwenden.sh
# Zweck : Schreibt aus config/mnemo/zugaenge/externes-llm.json die Env-Datei
#         generated/externes-llm.env (die compose/ki/ollama.yml beim Open-WebUI-
#         Dienst per env_file einbindet) und startet den Container neu, damit
#         Open WebUI den externen, OpenAI-kompatiblen Anbieter anbietet.
# Grundsatz: Lokal/Ollama bleibt Standard -- der externe Anbieter kommt in Open
#         WebUI ZUSAETZLICH hinzu (Modellauswahl im Chat). Ist nichts aktiv/
#         freigegeben, wird die Env geleert und WebUI nutzt nur Ollama.
# Aufruf : vom Installer und von der Dashboard-Kachel (job_api) nach dem
#         Speichern. Idempotent, gefahrlos mehrfach ausfuehrbar.
# Sicherheit: Die Env-Datei enthaelt den API-Key -> 0600, liegt unter
#         generated/ (gitignored), nie ins Git/Paket.
# =============================================================================
set -euo pipefail

REPO="/Mnemosyneum"
KONFIG="$REPO/config/mnemo/zugaenge/externes-llm.json"
ENV_DATEI="$REPO/generated/externes-llm.env"
COMPOSE="$REPO/compose/ki/ollama.yml"

mkdir -p "$(dirname "$ENV_DATEI")"

# --- 1. Env aus der Konfig erzeugen -----------------------------------------
# Python liest die JSON robust und entscheidet, ob der externe Anbieter fuer
# Open WebUI aktiv ist. Ausgabe: fertige Env-Zeilen (oder leer).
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
    # Open WebUI: zusaetzlicher OpenAI-kompatibler Anbieter (Ollama bleibt an).
    print("ENABLE_OPENAI_API=true")
    print(f"OPENAI_API_BASE_URL={base}")
    print(f"OPENAI_API_KEY={key}")
else:
    # Nichts aktiv -> keine externe Anbindung (Datei bewusst leer lassen).
    pass
PY
chmod 600 "$ENV_DATEI"

# --- 2. Open WebUI mit neuer Env neu erstellen ------------------------------
# --force-recreate, weil nur so eine geaenderte env_file sicher greift.
if command -v docker >/dev/null 2>&1 && docker ps --format '{{.Names}}' | grep -qx openwebui; then
  docker compose -p ki -f "$COMPOSE" up -d --force-recreate openwebui >/dev/null 2>&1 || {
    echo "externes-llm-anwenden: Open WebUI konnte nicht neu gestartet werden." >&2
    exit 1
  }
  echo "externes-llm-anwenden: Open WebUI neu gestartet."
else
  echo "externes-llm-anwenden: Env geschrieben; Open WebUI laeuft nicht (wird beim naechsten Start uebernommen)."
fi
