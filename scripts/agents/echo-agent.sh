#!/usr/bin/env bash
# Echo Test Agent (ADR-0023) -- a minimal, real (non-LLM) stand-in agent.
#
# Purpose: prove the Command Center's orchestration (brief generation ->
# agent handoff -> the agent does real work, reporting phase progress ->
# commit -> report) end to end without needing a real coding-agent binary
# installed. Performs one small, safe, real action per invocation (an
# append + a git commit), not a simulation that merely prints success.
#
# Contract (docs/architecture/AGENT-INTERFACE.md, docs/architecture/
# COMMAND-CENTER.md "Fortschritt melden"/"Abschlussbericht" protocol):
# invoked as scripts/agents/echo-agent.sh <brief_file> [autonomy_mode],
# working directory is the repo root. The brief always lives at
# <job_dir>/brief.md (ADR-0030), so job_dir is derived from it; phase
# updates go to <job_dir>/phase, the report to <job_dir>/report.md.
# Exit 0 on success / non-zero on failure.
set -euo pipefail

BRIEF_FILE="$1"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT"

if [ ! -f "$BRIEF_FILE" ]; then
  echo "echo-agent: brief file not found: $BRIEF_FILE" >&2
  exit 1
fi

JOB_DIR="$(dirname "$BRIEF_FILE")"
PHASE_FILE="$JOB_DIR/phase"
REPORT_FILE="$JOB_DIR/report.md"

# A rehearsal of a review must not exercise the implementation commit path.
if [ "${MNEMO_JOB_TYPE:-}" = review ]; then
  echo ANALYSE > "$PHASE_FILE"
  echo "Echo adapter only. No independent code review was performed." > "$REPORT_FILE"
  exit 0
fi

TITLE="$(grep -m1 '^# Sprint: \|^# Task: \|^# Review: ' "$BRIEF_FILE" | sed -E 's/^# (Sprint|Task|Review): //')"
[ -n "$TITLE" ] || TITLE="(ohne Titel)"
TIMESTAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
# Deliberately NOT under generated/ (gitignored in full, REPOSITORY.md) --
# this file exists specifically to prove the agent-handoff's git-commit
# step is real, so it must be a location git actually tracks.
LOG_FILE="docs/architecture/COMMAND-CENTER-TEST-LOG.md"

echo "ANALYSE" > "$PHASE_FILE"
echo "echo-agent: Analyse -- lese Brief: $BRIEF_FILE"

echo "PLANUNG" > "$PHASE_FILE"
echo "echo-agent: Planung -- Titel erkannt: '$TITLE'"

echo "IMPLEMENTIERUNG" > "$PHASE_FILE"
if [ ! -f "$LOG_FILE" ]; then
  mkdir -p "$(dirname "$LOG_FILE")"
  echo "# Command Center Test Log" > "$LOG_FILE"
  echo "" >> "$LOG_FILE"
  echo "Real, git-tracked evidence that the Echo Test Agent (ADR-0023) can" >> "$LOG_FILE"
  echo "receive a brief from mnemo, do real work, and commit it -- one" >> "$LOG_FILE"
  echo "entry per test run, oldest first." >> "$LOG_FILE"
fi
{
  echo ""
  echo "## $TIMESTAMP -- $TITLE"
  echo ""
  echo "Verarbeitet von scripts/agents/echo-agent.sh anhand von \`$BRIEF_FILE\`."
} >> "$LOG_FILE"
echo "echo-agent: Umsetzung -- Eintrag an $LOG_FILE angehängt"

echo "TESTS" > "$PHASE_FILE"
if grep -q "$TITLE" "$LOG_FILE"; then
  echo "echo-agent: Tests -- Eintrag verifiziert OK"
else
  echo "echo-agent: Tests -- FEHLGESCHLAGEN, Eintrag nicht gefunden" >&2
  exit 1
fi

echo "DOKUMENTATION" > "$PHASE_FILE"
echo "echo-agent: Dokumentation -- Log ist die Dokumentation dieses Laufs"

echo "GIT" > "$PHASE_FILE"
if [ -n "$(git status --porcelain -- "$LOG_FILE")" ]; then
  # Concurrent jobs appending to this SAME shared log file race on two
  # independent things, both found via real parallel-job testing
  # (docs/architecture/COMMAND-CENTER.md, "Concurrent Git Commits"):
  #  1. `.git/index.lock` contention -- both `git add` and `git commit`
  #     touch the index, so both must be retried, not just commit
  #     (wrapping only commit was itself a bug: add failing under set -e
  #     aborted the script before the commit retry was ever reached).
  #  2. A sibling job's own on-disk append can land between this job's
  #     append and its `git add`, so a sibling's commit may already
  #     include THIS job's entry too by the time this job gets to commit
  #     -- `git commit` then correctly reports nothing to commit. That is
  #     a real success (the entry is committed, just inside someone
  #     else's commit), not a failure, and must not be treated as one.
  attempt=0
  committed=0
  while [ "$committed" -eq 0 ]; do
    if ! git add "$LOG_FILE" 2>/dev/null; then
      attempt=$((attempt + 1))
      [ "$attempt" -lt 20 ] || { echo "echo-agent: Git -- 'git add' nach $attempt Versuchen weiterhin blockiert (.git/index.lock)" >&2; exit 1; }
      sleep "0.$((RANDOM % 5 + 1))"
      continue
    fi
    if git diff --cached --quiet -- "$LOG_FILE"; then
      committed=1  # nothing staged -- our entry is already part of a sibling job's commit
      break
    fi
    if git commit -q -m "chore(mnemo): echo-agent test run -- ${TITLE}

Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>"; then
      committed=1
      break
    fi
    attempt=$((attempt + 1))
    [ "$attempt" -lt 20 ] || { echo "echo-agent: Git -- 'git commit' nach $attempt Versuchen weiterhin blockiert (.git/index.lock)" >&2; exit 1; }
    sleep "0.$((RANDOM % 5 + 1))"
  done
  echo "echo-agent: Git -- Commit erstellt (oder bereits Teil eines parallelen Auftrags)"
else
  echo "echo-agent: Git -- keine Änderung, kein Commit nötig"
fi

echo "ABSCHLUSS" > "$PHASE_FILE"
{
  echo "# Abschlussbericht (Echo Test Agent)"
  echo ""
  echo "- Auftrag: $TITLE"
  echo "- Brief: $BRIEF_FILE"
  echo "- Zeitpunkt: $TIMESTAMP"
  echo "- Ergebnis: erfolgreich"
} > "$REPORT_FILE"

echo "echo-agent: Abschlussbericht -- $REPORT_FILE"
exit 0
