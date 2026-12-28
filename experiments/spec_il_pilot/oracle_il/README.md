# Oracle Spec IL: 13 smoke tasks translated from the template specs ALONE (2026-12-28)

Claude translated `spec_writing/specs/<task_id>.md` to IL without reading the task's
code (the 3 tasks in `hand_written/` were read earlier; their IL here follows the spec
text). This is S2 with a perfect translator: an upper bound for S2, a check that the
specs agree with the code, and a check that the IL can express real specs.
Score: `PYTHONPATH=src uv run python scripts/score_oracle_il.py experiments/spec_il_pilot/oracle_il`

Result: strict pass 13/13 (L0 4/4, L1 4/4, L2 3/3, L3 2/2), mutants killed 55/82 (67%).
Getting there needed IL v0.1 (plain objects, real objects, class stand-ins, raising
methods, error messages, patching names the module lacks); v0 could express about
half of these specs. get_deleted_tallies guesses the query chain the spec leaves out.
