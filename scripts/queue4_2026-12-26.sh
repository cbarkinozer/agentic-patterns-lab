#!/bin/zsh
# queue4 (2026-12-26). User: "batch'i artıralım", re-run P09 and P06 with the call
# contract in <=10 h each. Batch engine (worktree agentic-patterns-lab-batch, branch
# batch-engine, Metal buffer-leak fixed) at APL_BATCH=4, outputs in the worktree's
# experiments/. A same-engine contract baseline p00ccb4 runs first, so P09/P06 are
# compared inside one engine (engine effect cancels) as well as against the
# sequential p00cc/p09/p06. Then the old sequential section B (contract OFF).
set -u
REPO=/Users/cbarkinozer/Documents/GitHub/agentic-patterns-lab
WT=/Users/cbarkinozer/Documents/GitHub/agentic-patterns-lab-batch
LOG=$REPO/experiments/logs/queue4_2026-12-26.log
L=lfm3-1.7b
M=agentic_patterns_lab.patterns
cd $REPO || exit 1
echo "$(date) === queue4 start; waiting for in-flight runner (p01ntcc) ===" >> $LOG
while pgrep -f "agentic_patterns_lab.patterns.*\.run" >/dev/null; do sleep 30; done
uniq_rows() { python3 -c "
import json,sys
try: print(len({(json.loads(l)['task_id'],json.loads(l)['tier']) for l in open(sys.argv[1])}))
except FileNotFoundError: print(0)" $1; }
gate() {  # <file> <n> <label>
  [[ $2 -lt 90 ]] && echo "$(date) !!! INCOMPLETE $3 $2/90 rows" >> $LOG
  [[ $(wc -l < $1) -ne $2 ]] && echo "$(date) !!! DUPLICATE rows in $3: lines=$(wc -l < $1) unique=$2" >> $LOG
}
run_seq() {  # <label> <module> [ENV=VAL ...]  -- main repo, sequential engine
  local label=$1 mod=$2; shift 2
  local f=$REPO/experiments/${label}_${L}_smoke.jsonl n=0 attempt
  cd $REPO
  for attempt in 1 2 3; do
    echo "$(date) === RUN(seq) $label $mod $* (attempt $attempt) ===" >> $LOG
    env APL_MODEL=$L APL_SAMPLE=smoke APL_LABEL=$label APL_SEED=0 "$@" \
      PYTHONPATH=src uv run python -m $M.$mod.run >> $LOG 2>&1
    n=$(uniq_rows $f); [[ $n -ge 90 ]] && break
    echo "$(date) !!! $label has $n/90 rows after attempt $attempt, retrying" >> $LOG
  done
  gate $f $n $label
  PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.score $f >> $LOG 2>&1
  echo "$(date) === DONE $label (unique rows=$n) ===" >> $LOG
}
run_b4() {  # <label> <module> [ENV=VAL ...]  -- worktree, batch engine B=4
  local label=$1 mod=$2; shift 2
  local f=$WT/experiments/${label}_${L}_smoke.jsonl n=0 attempt
  cd $WT
  for attempt in 1 2 3 4 5; do
    echo "$(date) === RUN(b4) $label $mod $* (attempt $attempt) ===" >> $LOG
    env PATH=$WT/.venv/bin:$PATH APL_MODEL=$L APL_SAMPLE=smoke APL_LABEL=$label APL_SEED=0 APL_BATCH=4 "$@" \
      PYTHONPATH=src $WT/.venv/bin/python -m $M.$mod.run >> $LOG 2>&1
    n=$(uniq_rows $f); [[ $n -ge 90 ]] && break
    echo "$(date) !!! $label has $n/90 rows after attempt $attempt, retrying" >> $LOG
  done
  gate $f $n $label
  PATH=$WT/.venv/bin:$PATH PYTHONPATH=src $WT/.venv/bin/python -m agentic_patterns_lab.evaluation.score $f >> $LOG 2>&1
  echo "$(date) === DONE $label (unique rows=$n) ===" >> $LOG
  cd $REPO
}
VM() { echo $REPO/experiments/$1_${L}_smoke.verdicts.jsonl; }
VW() { echo $WT/experiments/$1_${L}_smoke.verdicts.jsonl; }
pair() { echo "--- paired: $1 -> $2 ---" >> $LOG; python3 $REPO/scripts/paired.py $3 $4 >> $LOG 2>&1; }

# A. finish p01ntcc (in flight, sequential)
run_seq p01ntcc react APL_CALL_CONTRACT=1 APL_MAX_TOOL_CALLS=0
pair p01nt p01ntcc $(VM p01nt) $(VM p01ntcc)
echo "$(date) === CC_PROBE_DONE ===" >> $LOG
# B. contract runs on the batch engine (B=4)
run_b4 p00ccb4 single_shot APL_CALL_CONTRACT=1
pair "p00cc(seq)" "p00ccb4" $(VM p00cc) $(VW p00ccb4)
pair "p00(seq)" "p00ccb4" $(VM p00) $(VW p00ccb4)
run_b4 p09ccb4 best_of_n APL_CALL_CONTRACT=1 APL_BEST_OF_N=3
pair "p00ccb4" "p09ccb4 (same engine)" $(VW p00ccb4) $(VW p09ccb4)
pair "p00cc(seq)" "p09ccb4" $(VM p00cc) $(VW p09ccb4)
pair "p09(seq)" "p09ccb4" $(VM p09) $(VW p09ccb4)
run_b4 p06ccb4 execution_feedback APL_CALL_CONTRACT=1 APL_MAX_REPAIR_ROUNDS=2
pair "p00ccb4" "p06ccb4 (same engine)" $(VW p00ccb4) $(VW p06ccb4)
pair "p00cc(seq)" "p06ccb4" $(VM p00cc) $(VW p06ccb4)
pair "p06(seq)" "p06ccb4" $(VM p06) $(VW p06ccb4)
pair "p09ccb4" "p06ccb4" $(VW p09ccb4) $(VW p06ccb4)
echo "$(date) === CONTRACT_BATCH_DONE ===" >> $LOG
# C. old sweep section B (sequential, contract OFF, unchanged)
run_seq p05 builder_verifier APL_MAX_VERIFY_ROUNDS=2
pair p00 p05 $(VM p00) $(VM p05)
run_seq p04 reflection APL_MAX_REFLECT_ROUNDS=2
pair p00 p04 $(VM p00) $(VM p04)
run_seq p06nr execution_feedback APL_MAX_REPAIR_ROUNDS=0
pair p00 p06nr $(VM p00) $(VM p06nr)
run_seq p00s1 single_shot APL_SEED=1
run_seq p00s2 single_shot APL_SEED=2
pair p00 p00s1 $(VM p00) $(VM p00s1); pair p00 p00s2 $(VM p00) $(VM p00s2); pair p00s1 p00s2 $(VM p00s1) $(VM p00s2)
echo "$(date) === QUEUE_DONE ===" >> $LOG
