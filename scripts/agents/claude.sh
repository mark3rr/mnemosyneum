#!/usr/bin/env bash
# Agent adapter for Claude Code (ADR-0023, revised by ADR-0029/ADR-0030).
#
# Contract (docs/architecture/AGENT-INTERFACE.md): invoked as
#   scripts/agents/claude.sh <brief_file> <autonomy_mode>
# working directory is the repo root, exit 0 on success / non-zero on
# failure. Nothing outside this file may know that the active agent
# happens to be Claude Code.
#
# Since ADR-0030, every mnemo sprint/task/review runs as a detached
# background job (systemd-run, no attached TTY) -- there is never a
# human present to answer an interactive permission prompt. A plain
# `claude -p` with no permission mode was tested and confirmed
# non-functional in this context: file writes and even the job's own
# phase/report files were silently denied ("permission ... being
# denied", no prompt possible in headless -p mode). Some non-interactive
# permission mode is therefore needed for implementation jobs (ADR-0029).
# The review path below captures stdout itself (ADR-0182).
set -euo pipefail

BRIEF_FILE="$1"
AUTONOMY_MODE="${2:-supervised}"

if ! command -v claude >/dev/null 2>&1; then
  echo "mnemo: agent 'claude' is configured (config/mnemo/agent.yml) but the 'claude' CLI was not found in PATH." >&2
  echo "mnemo: install Claude Code (requires Node.js/npm) and re-run, or switch active_agent to 'echo' to test the Command Center without a real agent." >&2
  echo "mnemo: see docs/architecture/AGENT-INTERFACE.md, 'Installing a Real Agent'." >&2
  exit 127
fi

if [ ! -f "$BRIEF_FILE" ]; then
  echo "mnemo: brief file not found: $BRIEF_FILE" >&2
  exit 1
fi

CLAUDE_ARGS=(-p "@$BRIEF_FILE")
if [ "${MNEMO_JOB_TYPE:-}" = review ]; then
  # Capture the result outside the model. Never grant edit mode for reviews.
  job_dir="$(dirname "$BRIEF_FILE")"
  echo ANALYSE > "$job_dir/phase"
  exec claude "${CLAUDE_ARGS[@]}" --permission-mode plan --output-format text \
    --tools "Read,Glob,Grep,Bash" --strict-mcp-config --disable-slash-commands \
    --no-session-persistence > "$job_dir/report.md"
fi
if [ "$AUTONOMY_MODE" = "autonomous" ]; then
  echo "mnemo: autonomy_mode=autonomous -- launching claude with --permission-mode bypassPermissions (all permission checks bypassed)." >&2
  CLAUDE_ARGS+=(--permission-mode bypassPermissions)
else
  echo "mnemo: autonomy_mode=supervised -- launching claude with --permission-mode acceptEdits (file edits and tool calls auto-approved; this is the minimum needed for a headless background job to do any real work at all -- see docs/architecture/AGENT-INTERFACE.md, 'Why acceptEdits Is the Supervised-Mode Floor')." >&2
  CLAUDE_ARGS+=(--permission-mode acceptEdits)
fi

exec claude "${CLAUDE_ARGS[@]}"
