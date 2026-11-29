#!/usr/bin/env bash
#
# scripts/benchmark-rag.sh
#
# Reproducible benchmark for the RAG/retrieval and voice layers,
# complementing scripts/benchmark.sh (which only covers raw Ollama
# generation and container start times). Added in Sprint 020's
# performance/architecture audit (docs/performance/BENCHMARK_SUITE.md)
# to close the gap flagged in docs/performance/PERFORMANCE_BASELINE.md:
# until now, RAG/embedding/TTS timings were only ever measured by hand.
#
# Measures, against the real running system:
#   - Embedding latency (Ollama /api/embed, all-minilm)
#   - Qdrant search latency (single Sammlung vs. all Sammlungen)
#   - Full core.answer() latency (retrieval + LLM, grounded)
#   - TTS bridge synthesis latency (real HTTP call to mnemo-tts-bridge)
#   - GPU/CPU/RAM snapshot at rest
#
# Requires: the ki-stack running (openwebui, ollama, qdrant reachable),
# mnemo-tts-bridge.service active. Uses `docker exec openwebui python3`
# for every network-bound measurement, the same technique documented in
# this project's own session notes for reaching Ollama/Qdrant/the TTS
# bridge from inside this sandboxed environment -- also simply the
# correct way to measure "the real request path," since the Open WebUI
# Filter and the TTS bridge caller both run from exactly this container
# network position in production.
#
# Usage:
#   scripts/benchmark-rag.sh ["query text"]
#
# Output: a single JSON results file under generated/, printed path on
# completion. Does not modify Qdrant data (read-only search calls) and
# does not restart any container (unlike scripts/benchmark.sh).
set -euo pipefail

# --- Konfiguration -----------------------------------------------------------
QUERY="${1:-Was ist Mnemosyneum?}"
RESULTS_DIR="/Mnemosyneum/generated"
mkdir -p "$RESULTS_DIR"
TS="$(date +%Y%m%d-%H%M%S)"
OUT="$RESULTS_DIR/benchmark-rag-$TS.json"

log() { echo "[$(date +%H:%M:%S)] $*" >&2; }

# --- Messungen (im openwebui-Container, wie im Produktivpfad) ----------------
log "Snapshotting GPU/CPU/RAM at rest"
GPU_SNAPSHOT="$(nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total,power.draw --format=csv,noheader 2>/dev/null || echo 'unavailable')"
RAM_SNAPSHOT="$(free -h | awk '/^Mem:|^Speicher:/{print $2, $3, $7}')"

log "Measuring RAG pipeline (query: '$QUERY') inside the openwebui container"
RAG_JSON="$(docker exec openwebui python3 -c "
import sys, time, json
sys.path.insert(0, '/app/backend/data')
import rag_core as core

out = {}

t0 = time.time(); v = core.embed(['$QUERY']); out['embed_s'] = round(time.time() - t0, 4)

t0 = time.time(); hits_all = core.search('$QUERY', top_k=5); out['search_all_sammlungen_s'] = round(time.time() - t0, 4)
out['search_all_sammlungen_hits'] = len(hits_all)

t0 = time.time(); hits_one = core.search('$QUERY', sammlung='it', top_k=5); out['search_single_sammlung_s'] = round(time.time() - t0, 4)
out['search_single_sammlung_hits'] = len(hits_one)

t0 = time.time(); result = core.answer('$QUERY', spoken=False); out['answer_total_s'] = round(time.time() - t0, 4)
out['answer_hits'] = len(result['hits'])
out['answer_had_grounding'] = len(result['hits']) > 0

print(json.dumps(out))
")"

log "Measuring TTS bridge synthesis latency"
TTS_JSON="$(docker exec openwebui python3 -c "
import time, json, urllib.request
out = {}
data = json.dumps({'input': 'Dies ist ein Test der Sprachausgabe fuer die Performance-Messung.', 'voice': None}).encode()
req = urllib.request.Request('http://host.docker.internal:5050/audio/speech', data=data, headers={'Content-Type':'application/json'}, method='POST')
t0 = time.time()
try:
    r = urllib.request.urlopen(req, timeout=60)
    body = r.read()
    out['tts_synth_s'] = round(time.time() - t0, 4)
    out['tts_audio_bytes'] = len(body)
    out['tts_reachable'] = True
except Exception as exc:
    out['tts_reachable'] = False
    out['tts_error'] = str(exc)
print(json.dumps(out))
")"

# --- Ergebnis als JSON schreiben ---------------------------------------------
log "Assembling results"
jq -n \
  --arg timestamp "$(date -Iseconds)" \
  --arg query "$QUERY" \
  --arg gpu_snapshot "$GPU_SNAPSHOT" \
  --arg ram_snapshot "$RAM_SNAPSHOT" \
  --argjson rag "$RAG_JSON" \
  --argjson tts "$TTS_JSON" \
  '{
    timestamp: $timestamp,
    query: $query,
    gpu_at_rest: $gpu_snapshot,
    ram_at_rest: $ram_snapshot,
    rag: $rag,
    tts: $tts
  }' > "$OUT"

log "Done. Results: $OUT"
echo "$OUT"
