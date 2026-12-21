#!/bin/zsh
# lfm3-only continuation (2026-12-21). User decision: lfm3-1.7b is the primary
# model from now on (beat gemma on every pattern, paired); gemma is kept only
# for a later generalization check on the best 2-3 patterns. Replaces the
# remainder of sweep_2026-12-18.sh (P04 gemma, P06 gemma cap2, p06nr gemma and
# the gemma seed-variance runs are dropped). Waits for the in-flight P05 lfm3.
# Runs started from here use the 2026-12-21 harness fixes (in-loop feedback too).
set -u
REPO=/Users/cbarkinozer/Documents/GitHub/agentic-patterns-lab
LOG=${SWEEP_LOG:-/private/tmp/claude-501/-Users-cbarkinozer/57dc9acd-7cd8-467a-86be-ef9ea8d0cf28/scratchpad/sweep.log}
cd $REPO || exit 1
echo "$(date) === lfm3 sweep start ===" >> $LOG
while pgrep -f "agentic_patterns_lab.patterns.*\.run" >/dev/null; do sleep 30; done

L=lfm3-1.7b
M=agentic_patterns_lab.patterns
V() { echo experiments/$1_smoke.verdicts.jsonl; }
cmp() { echo "--- compare: $* ---" >> $LOG; PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.compare "$@" >> $LOG 2>&1; }
score() { PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.score experiments/$1_smoke.jsonl >> $LOG 2>&1; }
run() {  # <label> <module> [ENV=VAL ...]
  local label=$1 mod=$2; shift 2
  local f=experiments/${label}_${L}_smoke.jsonl
  echo "$(date) === RUN $label $L $mod $* ===" >> $LOG
  env APL_MODEL=$L APL_SAMPLE=smoke APL_LABEL=$label APL_SEED=0 "$@" \
    PYTHONPATH=src uv run python -m $M.$mod.run >> $LOG 2>&1
  score ${label}_$L
  echo "$(date) === DONE $label $L (lines=$(wc -l < $f 2>/dev/null)) ===" >> $LOG
}

# 0. finish + score the in-flight P05 lfm3 (resumable: no-op if already 90/90)
run p05 builder_verifier APL_MAX_VERIFY_ROUNDS=2
cmp $(V p00_$L) $(V p05_$L)
# 1. P04 Reflection
run p04 reflection APL_MAX_REFLECT_ROUNDS=2
cmp $(V p00_$L) $(V p04_$L)
# 2. P06 cap0 sanity: must reproduce P00
run p06nr execution_feedback APL_MAX_REPAIR_ROUNDS=0
# 3. seed-variance error bars on the primary model
run p00s1 single_shot APL_SEED=1
run p00s2 single_shot APL_SEED=2
cmp $(V p00_$L) $(V p00s1_$L) $(V p00s2_$L)
echo "$(date) === LFM3_SWEEP_DONE ===" >> $LOG
