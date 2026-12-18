#!/bin/zsh
# Breadth-first sweep (2026-12-18), after P06 cap changed 3 -> 2.
# One GPU -> strictly sequential. Every run is resumable (skips done (task,tier)),
# so re-launching this script after an interruption continues where it stopped.
# Order: missing P06 lfm3 headline -> new patterns on both models (deterministic-
# signal ones first: P09, P08, then model-judgment P05, P04) -> P06 gemma cap2
# consistency re-run -> P06 cap0 sanity -> seed-variance error bars.
set -u
REPO=/Users/cbarkinozer/Documents/GitHub/agentic-patterns-lab
LOG=${SWEEP_LOG:-/private/tmp/claude-501/-Users-cbarkinozer/57dc9acd-7cd8-467a-86be-ef9ea8d0cf28/scratchpad/sweep.log}
cd $REPO || exit 1
echo "$(date) === sweep start ===" >> $LOG
while pgrep -f "agentic_patterns_lab.patterns.*\.run" >/dev/null; do sleep 30; done

G=gemma-4-e2b-it; L=lfm3-1.7b
M=agentic_patterns_lab.patterns
V() { echo experiments/$1_smoke.verdicts.jsonl; }
cmp() { echo "--- compare: $* ---" >> $LOG; PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.compare "$@" >> $LOG 2>&1; }
run() {  # <label> <model> <module> [ENV=VAL ...]
  local label=$1 model=$2 mod=$3; shift 3
  local f=experiments/${label}_${model}_smoke.jsonl
  echo "$(date) === RUN $label $model $mod $* ===" >> $LOG
  env APL_MODEL=$model APL_SAMPLE=smoke APL_LABEL=$label APL_SEED=0 "$@" \
    PYTHONPATH=src uv run python -m $M.$mod.run >> $LOG 2>&1
  PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.score $f >> $LOG 2>&1
  echo "$(date) === DONE $label $model (lines=$(wc -l < $f 2>/dev/null)) ===" >> $LOG
}

# 1. P06 lfm3 headline at cap 2
run p06 $L execution_feedback APL_MAX_REPAIR_ROUNDS=2
cmp $(V p00_$L) $(V p01_$L) $(V p06_$L)
# 2-5. new patterns, both models
for spec in "p09 best_of_n APL_BEST_OF_N=3" \
            "p08 evaluator_optimizer APL_MAX_EVAL_ROUNDS=2" \
            "p05 builder_verifier APL_MAX_VERIFY_ROUNDS=2" \
            "p04 reflection APL_MAX_REFLECT_ROUNDS=2"; do
  set -- ${=spec}
  run $1 $G $2 $3
  run $1 $L $2 $3
  cmp $(V p00_$G) $(V $1_$G)
  cmp $(V p00_$L) $(V $1_$L)
done
# 6. P06 gemma cap2 consistency re-run (cap3 archived as p06c3)
run p06 $G execution_feedback APL_MAX_REPAIR_ROUNDS=2
cmp $(V p00_$G) $(V p01_$G) $(V p06_$G)
# 7. P06 cap0 sanity: must reproduce P00
run p06nr $G execution_feedback APL_MAX_REPAIR_ROUNDS=0
run p06nr $L execution_feedback APL_MAX_REPAIR_ROUNDS=0
# 8. seed-variance error bars (p00s1 gemma already done)
run p00s2   $G single_shot APL_SEED=2
run p01nts1 $G react APL_SEED=1 APL_MAX_TOOL_CALLS=0
run p01nts2 $G react APL_SEED=2 APL_MAX_TOOL_CALLS=0
cmp $(V p00_$G) $(V p00s1_$G) $(V p00s2_$G)
cmp $(V p01nt_$G) $(V p01nts1_$G) $(V p01nts2_$G)
echo "$(date) === SWEEP_DONE ===" >> $LOG
