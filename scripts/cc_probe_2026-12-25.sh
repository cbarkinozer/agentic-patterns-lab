#!/bin/zsh
# Call-contract probe (user, 2026-12-25): try APL_CALL_CONTRACT=1 on the two
# cheapest patterns first (P00 single node, P01nt) to see whether it helps at
# all, before committing to a full contract-ON re-run of every pattern. Paired
# against the existing contract-OFF lfm3 runs. Then resumes the paused lfm3
# sweep (P05 from where it stopped -> P04 -> p06nr -> p00 seeds 1/2).
set -u
REPO=/Users/cbarkinozer/Documents/GitHub/agentic-patterns-lab
LOG=${SWEEP_LOG:-$REPO/experiments/logs/cc_probe_2026-12-25.log}
cd $REPO || exit 1
while pgrep -f "agentic_patterns_lab.patterns.*\.run" >/dev/null; do sleep 30; done
L=lfm3-1.7b
M=agentic_patterns_lab.patterns
V() { echo experiments/$1_smoke.verdicts.jsonl; }
cmp() { echo "--- compare: $* ---" >> $LOG; PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.compare "$@" >> $LOG 2>&1; }
score() { PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.score experiments/$1_smoke.jsonl >> $LOG 2>&1; }
run() {
  local label=$1 mod=$2; shift 2
  local f=experiments/${label}_${L}_smoke.jsonl
  echo "$(date) === RUN $label $L $mod $* ===" >> $LOG
  env APL_MODEL=$L APL_SAMPLE=smoke APL_LABEL=$label APL_SEED=0 "$@" \
    PYTHONPATH=src uv run python -m $M.$mod.run >> $LOG 2>&1
  score ${label}_$L
  echo "$(date) === DONE $label $L (lines=$(wc -l < $f 2>/dev/null)) ===" >> $LOG
}
run p00cc single_shot APL_CALL_CONTRACT=1
cmp $(V p00_$L) $(V p00cc_$L)
run p01ntcc react APL_CALL_CONTRACT=1 APL_MAX_TOOL_CALLS=0
cmp $(V p01nt_$L) $(V p01ntcc_$L)
echo "$(date) === CC_PROBE_DONE, resuming lfm3 sweep ===" >> $LOG
SWEEP_LOG=$REPO/experiments/logs/sweep_lfm3_resume_2026-12-25.log zsh scripts/sweep_lfm3_2026-12-21.sh
