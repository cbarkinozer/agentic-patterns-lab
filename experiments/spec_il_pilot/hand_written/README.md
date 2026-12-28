# Hand-written Spec IL for three smoke tasks (compiler validation, 2026-12-28)

Written by Claude from each task's **reference implementation**, to check that the
IL -> pytest compiler handles real benchmark tasks (dataset `Solution` methods,
mocked state, constants from missing modules). These are NOT experiment results:
the spec writer saw the code, which no arm of the planned experiment does.

| Task | Level | Strict | Tests | Focal lines | Mutants killed |
|---|---|---|---|---|---|
| is_sdk_control_response | L0 | pass | 7/7 | 2/2 | 6/7 |
| infer_filename | L1 (stateful method) | pass | 5/5 | 7/7 | 4/7 |
| get_tool_call_visibility | L2 (missing-module constants) | pass | 3/3 | 4/4 | 1/2 |
