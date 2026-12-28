#!/bin/bash
# Spec-first pilot on Vast (RTX 4090, vLLM 0.36, LFM3-1.7B bf16): 5 code arms, then 3 test-gen arms.
cd /workspace/apl
export APL_MODEL=lfm3-1.7b-oai APL_SAMPLE=smoke APL_WORKERS=30 APL_CODE_ROUNDS=2 APL_IL_REPAIRS=1 \
       APL_OAI_URL=http://127.0.0.1:8011/v1 APL_OAI_FLAVOR=vllm APL_OAI_PRECISION=bf16 \
       APL_DATASET_PATH=/workspace/data/realworld-py-v2-tier-B.jsonl PYTHONPATH=src
PY=/workspace/lab-venv/bin/python
for arm in C0 C2 C3 C1 C3k; do
  echo "=== $(date +%H:%M:%S) code arm $arm"
  APL_CODE_ARM=$arm $PY -m agentic_patterns_lab.patterns.spec_first.run_codegen
done
for arm in S0h S1 S2; do
  echo "=== $(date +%H:%M:%S) test-gen arm $arm"
  APL_CALL_CONTRACT=1 APL_SPEC_ARM=$arm $PY -m agentic_patterns_lab.patterns.spec_first.run
done
echo "=== $(date +%H:%M:%S) ALL DONE"
