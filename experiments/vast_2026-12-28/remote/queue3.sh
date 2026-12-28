#!/bin/bash
# Rerun of the fix-loop arms after the sandbox PATH fix (sys.executable -m pytest).
# Run-1/queue2 C1/C3/C3k rows had every in-loop test run fail (system pytest on PATH).
cd /workspace/apl
export APL_MODEL=lfm3-1.7b-oai APL_SAMPLE=smoke APL_WORKERS=30 APL_CODE_ROUNDS=2 APL_IL_REPAIRS=1 \
       APL_OAI_URL=http://127.0.0.1:8011/v1 APL_OAI_FLAVOR=vllm APL_OAI_PRECISION=bf16 \
       APL_DATASET_PATH=/workspace/data/realworld-py-v2-tier-B.jsonl PYTHONPATH=src
PY=/workspace/lab-venv/bin/python
for seed in 0 1 2; do
  for arm in C3k C1 C3; do
    lab="code$(echo $arm | tr A-Z a-z)fix"; [ $seed != 0 ] && lab="${lab}s$seed"
    echo "=== $(date +%H:%M:%S) $arm seed $seed label $lab"
    if [ $seed = 0 ]; then APL_CODE_ARM=$arm APL_LABEL=$lab $PY -m agentic_patterns_lab.patterns.spec_first.run_codegen
    else APL_CODE_ARM=$arm APL_LABEL=$lab APL_SEED=$seed $PY -m agentic_patterns_lab.patterns.spec_first.run_codegen; fi
  done
done
echo "=== $(date +%H:%M:%S) ALL DONE"
