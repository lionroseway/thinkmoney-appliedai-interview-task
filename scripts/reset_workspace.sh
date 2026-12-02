#!/usr/bin/env bash
# Clean slate: removes eval runs, the eval journal, traces, MCP state and saved agent sessions.
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf evals/runs evals/journal.jsonl traces .tm_state
find scratch/sessions -type f ! -name .gitkeep -delete 2>/dev/null || true
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) workspace reset" >> evals/RESET_LOG
echo "Workspace reset: eval runs, journal, traces and saved sessions removed."
