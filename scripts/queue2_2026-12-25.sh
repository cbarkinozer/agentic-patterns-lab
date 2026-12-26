#!/bin/zsh
# Night queue v2 (2026-12-25 ~23:30). Inserts, between the in-flight p00cc run and
# the rest of queue_2026-12-25.sh, a clean-GPU benchmark and ONE validation run of
# the new batch engine (worktree ../agentic-patterns-lab-batch, branch
# batch-engine). Nothing in this repo's code changes; the batch run writes only
# to the worktree's experiments/. Then the original queue continues unchanged
# (p00cc no-op + pairing, p01ntcc, P05, P04, p06nr, seeds), sequential engine.
set -u
REPO=/Users/cbarkinozer/Documents/GitHub/agentic-patterns-lab
WT=/Users/cbarkinozer/Documents/GitHub/agentic-patterns-lab-batch
LOG=$REPO/experiments/logs/queue2_2026-12-25.log
cd $REPO || exit 1
echo "$(date) === queue2 start; waiting for in-flight runner (p00cc) ===" >> $LOG
while pgrep -f "agentic_patterns_lab.patterns.*\.run" >/dev/null; do sleep 30; done
L=lfm3-1.7b
n=$(python3 -c "import json;print(len({(json.loads(l)['task_id'],json.loads(l)['tier']) for l in open('experiments/p00cc_${L}_smoke.jsonl')}))")
echo "$(date) p00cc rows=$n" >> $LOG
# 1. score + pair p00cc right away (queue_2026 re-scores later; same result)
PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.score experiments/p00cc_${L}_smoke.jsonl >> $LOG 2>&1
echo "--- paired: p00 -> p00cc ---" >> $LOG
python3 scripts/paired.py experiments/p00_${L}_smoke.verdicts.jsonl experiments/p00cc_${L}_smoke.verdicts.jsonl >> $LOG 2>&1
# 2. benchmark on a quiet GPU (worktree code, scratch-free: prints only)
echo "$(date) === BENCH batch 1/2/4/8 ===" >> $LOG
cd $WT
PATH=$WT/.venv/bin:$PATH PYTHONPATH=src $WT/.venv/bin/python scripts/bench_batch.py 8 512 >> $LOG 2>&1
# 3. validation: P00 seed 0 with the batch engine (B=4), paired vs sequential p00
for attempt in 1 2 3; do
  echo "$(date) === RUN p00b4 (attempt $attempt) ===" >> $LOG
  PATH=$WT/.venv/bin:$PATH APL_MODEL=$L APL_SAMPLE=smoke APL_LABEL=p00b4 APL_SEED=0 APL_BATCH=4 \
    PYTHONPATH=src $WT/.venv/bin/python -m agentic_patterns_lab.patterns.single_shot.run >> $LOG 2>&1
  m=$(python3 -c "import json;print(len({(json.loads(l)['task_id'],json.loads(l)['tier']) for l in open('experiments/p00b4_${L}_smoke.jsonl')}))")
  [[ $m -ge 90 ]] && break
  echo "$(date) !!! p00b4 has $m/90 rows" >> $LOG
done
PATH=$WT/.venv/bin:$PATH PYTHONPATH=src $WT/.venv/bin/python -m agentic_patterns_lab.evaluation.score experiments/p00b4_${L}_smoke.jsonl >> $LOG 2>&1
echo "--- paired: p00 (sequential) -> p00b4 (batch 4) ---" >> $LOG
python3 $REPO/scripts/paired.py $REPO/experiments/p00_${L}_smoke.verdicts.jsonl experiments/p00b4_${L}_smoke.verdicts.jsonl >> $LOG 2>&1
echo "$(date) === BATCH_VALIDATION_DONE; handing over to queue_2026-12-25.sh ===" >> $LOG
cd $REPO
zsh scripts/queue_2026-12-25.sh
