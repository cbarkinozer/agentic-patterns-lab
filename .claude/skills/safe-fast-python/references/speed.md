# Speed: measure, then the cheapest fix that works

Most Python slowness is a few functions, a bad algorithm, or waiting on I/O.
Speeding up anything else is wasted effort. Steps, in order, stopping as soon
as the target is met:

1. **Profile on a realistic workload.**
   - `uv run --with py-spy py-spy record -o profile.svg -- python main.py` (flame graph; `py-spy top --pid N` for a running process; may need sudo on macOS).
   - `uv run --with scalene scalene main.py` (CPU vs native vs memory per line).
   - For one function: `python -m timeit` or `pytest-benchmark`.
   Write down the baseline number.

2. **Algorithm and I/O first.** O(n²) → O(n log n), caching, batching
   requests, async for network waits. Usually the biggest win.

3. **Use libraries that are already native.** NumPy (vectorise loops), polars
   instead of pandas for heavy frames, orjson for JSON, `re2`/compiled regex.
   Free speed, no new build step.

4. **mypyc for typed pure-Python hot modules.** It ships with mypy and compiles
   type-annotated modules into C extensions; strict types from Level 1 make it
   work. `uv run --with mypy --with setuptools mypyc src/app/hot.py` (setuptools is
   needed on Python 3.12+), which builds a `.so` next to the module that Python
   then imports instead of the `.py`; benchmark before and after. Often
   several times faster on plain-Python logic; little gain on code that already
   spends its time inside NumPy or I/O. Caveats: compiled modules reject
   monkeypatching and some dynamic tricks (another reason for the dynamic
   checker), and the build becomes platform-specific.

5. **Numba for numeric loops** over arrays: `@numba.njit` on a function using
   NumPy arrays and scalars. Not for general object-heavy code.

6. **PyO3/maturin: one Rust function, last.** Only for a proven hot path the
   above can't fix. Keep the Rust part small with a plain-types interface, keep
   the Python version as the reference, and run the same tests (including
   Hypothesis properties: `rust_f(x) == py_f(x)`) against both. `maturin new`
   scaffolds it.

7. **Newer CPython.** 3.13+ adds an experimental JIT and a free-threaded build
   (no GIL). Free to try; test before relying on it, as library support for
   free-threading is still uneven.

Report every step as measured before → after on the same workload.
