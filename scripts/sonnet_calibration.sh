#!/bin/zsh
# Frontier calibration (2026-12-20): Claude Sonnet 5.5, smoke sample (30 tasks x 3 tiers).
# API-only, so it can run alongside the local GPU sweep. Each run has its own hard
# spend cap (APL_API_BUDGET_USD). Order = most informative first.
# Usage: zsh scripts/sonnet_calibration.sh
set -u
cd /Users/cbarkinozer/Documents/GitHub/agentic-patterns-lab || exit 1
M=claude-sonnet-5-5
run() {  # <label> <module> <budget_usd> [ENV=VAL ...]
  local label=$1 mod=$2 budget=$3; shift 3
  echo "$(date) === SONNET RUN $label ($mod) cap \$$budget $* ==="
  env APL_MODEL=$M APL_SAMPLE=smoke APL_LABEL=$label APL_API_BUDGET_USD=$budget "$@" \
    PYTHONPATH=src uv run python -m agentic_patterns_lab.patterns.$mod.run
  PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.score experiments/${label}_${M}_smoke.jsonl
}
# User budget: $10 loaded (2026-12-20). Caps sum to $9.5, leaving margin for the
# one in-flight call each cap can overshoot by.
# 1. anomaly test: today's prompt          2. call contract ON
run p00   single_shot        3
run p00cc single_shot        3   APL_CALL_CONTRACT=1
# 3. repair, the cheap strong pattern on the SLMs (contract OFF, comparable with SLM runs)
run p06   execution_feedback 3.5 APL_MAX_REPAIR_ROUNDS=2
echo "$(date) === SONNET DONE ==="
