#!/bin/zsh
# Spec-first Q3 pilot (2026-12-28): five code-generation arms, lfm3-1.7b MLX, smoke.
cd "$(dirname "$0")/.."
export APL_MODEL=lfm3-1.7b APL_SAMPLE=smoke APL_BATCH=4 APL_CODE_ROUNDS=2 APL_IL_REPAIRS=1 PYTHONPATH=src
for arm in C0 C2 C3 C1 C3k; do
  echo "=== $(date '+%H:%M:%S') arm $arm"
  APL_CODE_ARM=$arm uv run --quiet python -m agentic_patterns_lab.patterns.spec_first.run_codegen
done
echo "=== $(date '+%H:%M:%S') all arms done"
