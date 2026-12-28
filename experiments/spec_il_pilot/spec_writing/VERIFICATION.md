# Spec-writing verification — 2026-12-28

All 30 input task IDs have a matching file in `specs/`. Each output contains only
the requested template, with Class=Solution, the correct async flag and exact
method and parameter names. All parameters have type descriptions; where the
reference has no annotation, these descriptions do not imply extra validation.
Each task has 3–8 examples, for a total of 131 examples.

All 131 examples were executed against the supplied reference method bodies,
with assertions on results, exceptions, state or dependency calls as applicable.
No example is marked unverified. The temporary verification driver is
`/tmp/write_pilot_specs.py`; its summary is `/tmp/spec_pilot_verification.json`.
The driver recreates the specs if rerun, so treat the checked-in Markdown as the
review artifact and do not rerun it after editing specifications manually.

Verification used Python 3, compiling the supplied class/method ASTs with postponed
annotations. Unrelated module imports were omitted; unavailable services, database
pools, filesystem command runners and UI objects were replaced with controlled
mocks or minimal doubles. Lazy imports used synthetic modules. Method bodies,
including lazy import statements, were retained. This verifies the examples under
the explicitly stated setups, not integration with the original projects, actual
GPU hardware, or the semantics of missing dependencies. The input modules and
PROMPT.md were not changed, and S1/S2 runs were not started.

The following tasks have context missing from the supplied reference module;
the specs express behavior relative to those dependencies instead of inventing
production values:

- `rwt2_3c4119d291b2`: `_FSSPEC_URL_PATTERN` is absent, so actual accepted URL syntax is unknown; examples explicitly control its match result.
- `rwt2_eb1891bc86df`: `_normalize_tuple` and `_REGEX_SHAPE_EXPRESSION` are absent, so actual shape grammar and tuple normalization are unknown; examples supply both explicitly.
- `rwt2_12a782a830b8`: allowed statuses, receipt directory constant and `error_exit` implementation are absent; examples explicitly supply the constants and make `error_exit` raise `SystemExit(2)`.
- `rwt2_c430dd19ad31`: actual default visibility and allowed modes are absent; examples explicitly supply them.

The `_is_fitted` spec notes that, despite its documented bool return, a custom
hook or aggregator result is returned unchanged. Observable edge cases retained
include repeated saves in `save`, insertion-order results when `near_vector`
metadata is not requested, errors before/after cleanup, and `typing.Any` failing
before shape validation.

Changes are Markdown only; no repository Python code, contracts, harness prompts
or safety-gate settings were changed.
