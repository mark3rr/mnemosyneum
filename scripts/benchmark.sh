#!/usr/bin/env bash
#
# scripts/benchmark.sh
#
# Reproducible baseline performance benchmark for the Mnemosyneum host and
# the Ollama/AI stack. Measures container start times, model load time and
# token generation throughput using Ollama's own per-request timing fields
# (nanosecond-precision, returned by the /api/generate endpoint) rather than
# wall-clock approximations.
#
# Usage:
#   scripts/benchmark.sh [model ...]
#
# Defaults to qwen3:8b and llama3:latest if no models are given. Requires
# the ki-stack containers (compose/ki/ollama.yml) to be reachable and
# `jq`/`curl` on the host. Restarts the ki-stack containers as part of the
# container-start-time measurement; does not touch the smarthome stack.
#
# Output: a single JSON results file, printed path on completion.
set -euo pipefail
export LC_NUMERIC=C
export LC_ALL=C

MODELS=("${@:-qwen3:8b llama3:latest}")
if [ "$#" -gt 0 ]; then
  MODELS=("$@")
else
  MODELS=("qwen3:8b" "llama3:latest")
fi

OLLAMA_URL="http://localhost:11434"
RESULTS_DIR="/Mnemosyneum/generated"
mkdir -p "$RESULTS_DIR"
TS="$(date +%Y%m%d-%H%M%S)"
OUT="$RESULTS_DIR/benchmark-$TS.json"

log() { echo "[$(date +%H:%M:%S)] $*" >&2; }

ns_to_s() { awk -v n="$1" 'BEGIN { printf "%.3f", n/1000000000 }'; }
tokens_per_sec() { awk -v c="$1" -v d="$2" 'BEGIN { if (d > 0) printf "%.2f", c/(d/1000000000); else print "0" }'; }

# --- 1. Static host/software facts ---------------------------------------
log "Collecting host facts"
CPU_MODEL="$(lscpu | awk -F: '/Model name/{print $2; exit}' | sed 's/^ *//')"
CPU_CORES="$(nproc)"
RAM_TOTAL="$(free -h | awk '/^Speicher:|^Mem:/{print $2}')"
GPU_INFO="$(nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader)"
KERNEL="$(uname -r)"
DEBIAN_VERSION="$(cat /etc/debian_version)"
DOCKER_VERSION="$(docker --version)"
OLLAMA_VERSION="$(docker exec ollama ollama --version 2>&1 | head -1)"

# --- 2. Container start-time measurement (ki-stack only) ------------------
log "Measuring ki-stack container start times (restarting ollama, openwebui, qdrant, n8n)"
cd /Mnemosyneum/compose/ki
STOP_START=$(date +%s.%N)
docker compose -f ollama.yml -p ki down >/dev/null 2>&1
STOP_END=$(date +%s.%N)
UP_START=$(date +%s.%N)
docker compose -f ollama.yml -p ki up -d >/dev/null 2>&1
UP_END=$(date +%s.%N)

wait_http_ready() {
  local url="$1" name="$2" tries=0
  local t0 t1
  t0=$(date +%s.%N)
  until curl -s -o /dev/null -w "%{http_code}" "$url" 2>/dev/null | grep -qE "^(200|301|302)$"; do
    tries=$((tries+1))
    if [ "$tries" -gt 60 ]; then log "WARN: $name not ready after 60s"; break; fi
    sleep 1
  done
  t1=$(date +%s.%N)
  awk -v a="$t0" -v b="$t1" 'BEGIN{printf "%.2f", b-a}'
}

OLLAMA_READY_S=$(wait_http_ready "$OLLAMA_URL/" "ollama")
OPENWEBUI_READY_S=$(wait_http_ready "http://localhost:3000/" "openwebui")
N8N_READY_S=$(wait_http_ready "http://localhost:5678/" "n8n")
QDRANT_READY_S=$(wait_http_ready "http://localhost:6333/" "qdrant")
DOWN_TOTAL_S=$(awk -v a="$STOP_START" -v b="$STOP_END" 'BEGIN{printf "%.2f", b-a}')
UP_CMD_S=$(awk -v a="$UP_START" -v b="$UP_END" 'BEGIN{printf "%.2f", b-a}')

# --- 3. Per-model benchmark ------------------------------------------------
PROMPT="Explain in exactly three sentences what a vector database is used for."
MODEL_RESULTS="[]"

for MODEL in "${MODELS[@]}"; do
  log "Benchmarking $MODEL: cold load"
  docker exec ollama ollama stop "$MODEL" >/dev/null 2>&1 || true
  sleep 1

  COLD=$(curl -s "$OLLAMA_URL/api/generate" -d "{\"model\":\"$MODEL\",\"prompt\":\"$PROMPT\",\"stream\":false}")
  COLD_TOTAL=$(echo "$COLD" | jq -r '.total_duration // 0')
  COLD_LOAD=$(echo "$COLD" | jq -r '.load_duration // 0')
  COLD_EVAL_COUNT=$(echo "$COLD" | jq -r '.eval_count // 0')
  COLD_EVAL_DUR=$(echo "$COLD" | jq -r '.eval_duration // 0')
  COLD_PROMPT_COUNT=$(echo "$COLD" | jq -r '.prompt_eval_count // 0')
  COLD_PROMPT_DUR=$(echo "$COLD" | jq -r '.prompt_eval_duration // 0')

  VRAM_DURING="$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)"

  log "Benchmarking $MODEL: warm generation (model already resident)"
  WARM=$(curl -s "$OLLAMA_URL/api/generate" -d "{\"model\":\"$MODEL\",\"prompt\":\"$PROMPT\",\"stream\":false}")
  WARM_TOTAL=$(echo "$WARM" | jq -r '.total_duration // 0')
  WARM_LOAD=$(echo "$WARM" | jq -r '.load_duration // 0')
  WARM_EVAL_COUNT=$(echo "$WARM" | jq -r '.eval_count // 0')
  WARM_EVAL_DUR=$(echo "$WARM" | jq -r '.eval_duration // 0')

  MODEL_JSON=$(jq -n \
    --arg model "$MODEL" \
    --arg cold_total_s "$(ns_to_s "$COLD_TOTAL")" \
    --arg cold_load_s "$(ns_to_s "$COLD_LOAD")" \
    --arg cold_eval_tps "$(tokens_per_sec "$COLD_EVAL_COUNT" "$COLD_EVAL_DUR")" \
    --arg cold_prompt_tps "$(tokens_per_sec "$COLD_PROMPT_COUNT" "$COLD_PROMPT_DUR")" \
    --arg warm_total_s "$(ns_to_s "$WARM_TOTAL")" \
    --arg warm_load_s "$(ns_to_s "$WARM_LOAD")" \
    --arg warm_eval_tps "$(tokens_per_sec "$WARM_EVAL_COUNT" "$WARM_EVAL_DUR")" \
    --arg vram_used_mib "$VRAM_DURING" \
    --argjson cold_eval_count "$COLD_EVAL_COUNT" \
    --argjson warm_eval_count "$WARM_EVAL_COUNT" \
    '{model: $model, cold: {total_s: $cold_total_s, load_s: $cold_load_s, eval_tokens_per_s: $cold_eval_tps, prompt_tokens_per_s: $cold_prompt_tps, eval_count: $cold_eval_count}, warm: {total_s: $warm_total_s, load_s: $warm_load_s, eval_tokens_per_s: $warm_eval_tps, eval_count: $warm_eval_count}, vram_used_mib: $vram_used_mib}')

  MODEL_RESULTS=$(echo "$MODEL_RESULTS" | jq --argjson m "$MODEL_JSON" '. + [$m]')
done

# --- 4. Assemble final report ----------------------------------------------
jq -n \
  --arg timestamp "$(date -Iseconds)" \
  --arg cpu_model "$CPU_MODEL" \
  --arg cpu_cores "$CPU_CORES" \
  --arg ram_total "$RAM_TOTAL" \
  --arg gpu_info "$GPU_INFO" \
  --arg kernel "$KERNEL" \
  --arg debian_version "$DEBIAN_VERSION" \
  --arg docker_version "$DOCKER_VERSION" \
  --arg ollama_version "$OLLAMA_VERSION" \
  --arg down_total_s "$DOWN_TOTAL_S" \
  --arg up_cmd_s "$UP_CMD_S" \
  --arg ollama_ready_s "$OLLAMA_READY_S" \
  --arg openwebui_ready_s "$OPENWEBUI_READY_S" \
  --arg n8n_ready_s "$N8N_READY_S" \
  --arg qdrant_ready_s "$QDRANT_READY_S" \
  --argjson models "$MODEL_RESULTS" \
  '{
    timestamp: $timestamp,
    host: { cpu_model: $cpu_model, cpu_cores: $cpu_cores, ram_total: $ram_total, gpu: $gpu_info, kernel: $kernel, debian_version: $debian_version },
    software: { docker: $docker_version, ollama: $ollama_version },
    container_start: { down_s: $down_total_s, up_command_s: $up_cmd_s, ollama_http_ready_s: $ollama_ready_s, openwebui_http_ready_s: $openwebui_ready_s, n8n_http_ready_s: $n8n_ready_s, qdrant_http_ready_s: $qdrant_ready_s },
    models: $models
  }' > "$OUT"

log "Done. Results: $OUT"
echo "$OUT"
