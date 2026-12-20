#!/bin/zsh
# Frontier calibration (2026-12-20): Claude Sonnet 5.5, smoke sample (30 tasks x 3 tiers).
# API-only, so it can run alongside the local GPU sweep. Hard spend cap shared via
# APL_API_BUDGET_USD per process (each run gets its own slice). Order = most informative first.
# Usage: APL_API_BUDGET_TOTAL=20 zsh scripts/sonnet_calibration.sh
set -u
cd /Users/cbarkinozer/Documents/GitHub/agentic-patterns-lab || exit 1
TOTAL=${APL_API_BUDGET_TOTAL:-20}
M=claude-sonnet-5-5
run() {  # <label> <module> <budget_usd> [ENV=VAL ...]
  local label=$1 mod=$2 budget=$3; shift 3
  echo "$(date) === SONNET RUN $label ($mod) cap \$$budget $* ==="
  env APL_MODEL=$M APL_SAMPLE=smoke APL_LABEL=$label APL_API_BUDGET_USD=$budget "$@" \
    PYTHONPATH=src uv run python -m agentic_patterns_lab.patterns.$mod.run
  PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.score experiments/${label}_${M}_smoke.jsonl
}
# 1. anomaly test: today's prompt          2. call contract ON
run p00   single_shot        $(( TOTAL * 20 / 100 ))
run p00cc single_shot        $(( TOTAL * 20 / 100 )) APL_CALL_CONTRACT=1
# 3-4. the patterns that helped the SLMs (contract OFF, comparable with SLM runs)
run p06   execution_feedback $(( TOTAL * 25 / 100 )) APL_MAX_REPAIR_ROUNDS=2
run p01nt react              $(( TOTAL * 15 / 100 )) APL_MAX_TOOL_CALLS=0
echo "$(date) === SONNET DONE ==="
