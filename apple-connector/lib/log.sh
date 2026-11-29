#!/usr/bin/env bash
# Structured logging to a single rolling file plus stderr -- no
# framework, just timestamped lines. Log level comes from
# config.yaml's logging.level (debug|info|error), read once at
# startup via log_init.

LOG_DIR="${MNEMO_CONNECTOR_LOG_DIR:-$HOME/Library/Logs/MnemosyneumConnector}"
LOG_LEVEL="info"

log_init() {
    mkdir -p "$LOG_DIR"
    local configured_level
    configured_level="$(config_scalar logging level 2>/dev/null)"
    [ -n "$configured_level" ] && LOG_LEVEL="$configured_level"
}

_log() {
    local level="$1"; shift
    printf '%s [%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$level" "$*" \
        | tee -a "$LOG_DIR/connector.log" >&2
}

log_debug() { [ "$LOG_LEVEL" = "debug" ] && _log DEBUG "$@"; return 0; }
log_info()  { [ "$LOG_LEVEL" = "debug" ] || [ "$LOG_LEVEL" = "info" ] && _log INFO "$@"; return 0; }
log_error() { _log ERROR "$@"; }
