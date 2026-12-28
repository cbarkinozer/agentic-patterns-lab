#!/bin/bash
# Contract arms without IL (C0k, C2k) + seed replicates of the main arms.
cd /workspace/apl
export APL_MODEL=lfm3-1.7b-oai APL_SAMPLE=smoke APL_WORKERS=30 APL_CODE_ROUNDS=2 APL_IL_REPAIRS=1 \
       APL_OAI_URL=http://127.0.0.1:8011/v1 APL_OAI_FLAVOR=vllm APL_OAI_PRECISION=bf16 \
       APL_DATASET_PATH=/workspace/data/realworld-py-v2-tier-B.jsonl PYTHONPATH=src
PY=/workspace/lab-venv/bin/python
for arm in C0k C2k; do
  echo "=== $(date +%H:%M:%S) $arm seed default"
  APL_CODE_ARM=$arm $PY -m agentic_patterns_lab.patterns.spec_first.run_codegen
done
for seed in 1 2; do for arm in C0 C0k C2 C2k C3k; do
  echo "=== $(date +%H:%M:%S) $arm seed $seed"
  lab=$(echo code$arm | tr A-Z a-z)s$seed
  APL_SEED=$seed APL_LABEL=$lab APL_CODE_ARM=$arm $PY -m agentic_patterns_lab.patterns.spec_first.run_codegen
done; done
echo "=== $(date +%H:%M:%S) ALL DONE"
