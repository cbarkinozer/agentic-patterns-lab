#!/bin/zsh
# queue3 (2026-12-26): queue_2026-12-25.sh with P09cc (user: re-run best pattern with contract) inserted after p01ntcc.
# sweep_lfm3_2026-12-21.sh. Same runs, same env, same order; adds a completeness
# gate: a runner skips a generation that raises ([ERROR] ... continue), and the
# old scripts then scored a <90-row file and moved on silently. Here every run is
# re-invoked (resumable, done rows are skipped) until it has 90 unique
# (task_id, tier) rows, up to 3 attempts; anything still short is logged as
# INCOMPLETE and the queue goes on. Scoring + paired comparison only after that.
set -u
REPO=/Users/cbarkinozer/Documents/GitHub/agentic-patterns-lab
LOG=${QUEUE_LOG:-$REPO/experiments/logs/queue3_2026-12-26.log}
cd $REPO || exit 1
L=lfm3-1.7b
M=agentic_patterns_lab.patterns
echo "$(date) === queue start; waiting for any in-flight runner ===" >> $LOG
while pgrep -f "agentic_patterns_lab.patterns.*\.run" >/dev/null; do sleep 30; done
V() { echo experiments/$1_${L}_smoke.verdicts.jsonl; }
uniq_rows() { python3 -c "
import json,sys
try: print(len({(json.loads(l)['task_id'],json.loads(l)['tier']) for l in open(sys.argv[1])}))
except FileNotFoundError: print(0)" $1; }
run() {  # <label> <module> [ENV=VAL ...]
  local label=$1 mod=$2; shift 2
  local f=experiments/${label}_${L}_smoke.jsonl n=0 attempt
  for attempt in 1 2 3; do
    echo "$(date) === RUN $label $L $mod $* (attempt $attempt) ===" >> $LOG
    env APL_MODEL=$L APL_SAMPLE=smoke APL_LABEL=$label APL_SEED=0 "$@" \
      PYTHONPATH=src uv run python -m $M.$mod.run >> $LOG 2>&1
    n=$(uniq_rows $f)
    [[ $n -ge 90 ]] && break
    echo "$(date) !!! $label has $n/90 rows after attempt $attempt, retrying" >> $LOG
  done
  [[ $n -lt 90 ]] && echo "$(date) !!! INCOMPLETE $label $n/90 rows" >> $LOG
  [[ $(wc -l < $f) -ne $n ]] && echo "$(date) !!! DUPLICATE rows in $label: lines=$(wc -l < $f) unique=$n" >> $LOG
  PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.score $f >> $LOG 2>&1
  echo "$(date) === DONE $label $L (unique rows=$n) ===" >> $LOG
}
pair() { echo "--- paired: $1 -> $2 ---" >> $LOG; python3 scripts/paired.py $(V $1) $(V $2) >> $LOG 2>&1; }
cmp() { echo "--- compare: $* ---" >> $LOG; PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.compare "$@" >> $LOG 2>&1; }

# A. finish the call-contract probe (p01ntcc runner already in flight; run() resumes it if short)
run p01ntcc react APL_CALL_CONTRACT=1 APL_MAX_TOOL_CALLS=0
pair p01nt p01ntcc
echo "$(date) === CC_PROBE_DONE ===" >> $LOG
# A2. best pattern with the contract (user, 2026-12-26)
run p09cc best_of_n APL_CALL_CONTRACT=1 APL_BEST_OF_N=3
pair p09 p09cc
pair p00cc p09cc
echo "$(date) === P09CC_DONE ===" >> $LOG
# B. paused lfm3 sweep (contract OFF, unchanged)
run p05 builder_verifier APL_MAX_VERIFY_ROUNDS=2
pair p00 p05
run p04 reflection APL_MAX_REFLECT_ROUNDS=2
pair p00 p04
run p06nr execution_feedback APL_MAX_REPAIR_ROUNDS=0
pair p00 p06nr
run p00s1 single_shot APL_SEED=1
run p00s2 single_shot APL_SEED=2
pair p00 p00s1; pair p00 p00s2; pair p00s1 p00s2
cmp $(V p00) $(V p00s1) $(V p00s2)
echo "$(date) === QUEUE_DONE ===" >> $LOG
