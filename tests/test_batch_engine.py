"""Batch engine pieces that need no model: keyed sampler, parallel loop, sandbox limits."""

from __future__ import annotations

import json
import threading
import time
from types import SimpleNamespace

import mlx.core as mx
import pytest
from mlx_lm.sample_utils import make_sampler

from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.domains.unit_test_generation.parallel import run_generations, workers_from_env
from agentic_patterns_lab.evaluation.sandbox import SANDBOX_TIMEOUT_SECONDS, run_generated_test
from agentic_patterns_lab.providers.mlx_batch_provider import KeyedSampler


def _cfg(**kw):
    base = dict(checkpoint="x", backend="mlx", precision="bf16", temperature=0.1, top_p=1.0, top_k=50)
    base.update(kw)
    return ModelConfig(**base)


@pytest.mark.parametrize("seed", [0, 1, 2, 41])
@pytest.mark.parametrize("kw", [dict(temperature=0.1, top_p=1.0, top_k=50),
                                dict(temperature=1.0, top_p=0.95, top_k=64),
                                dict(temperature=0.6, top_p=0.95, top_k=20, min_p=0.05)])
def test_keyed_sampler_reproduces_global_seed_stream(seed, kw):
    """KeyedSampler(seed) must draw exactly what make_sampler draws after mx.random.seed(seed),
    even when other sequences' samplers and foreign global draws are interleaved."""
    with mx.stream(mx.cpu):
        logits = [mx.random.normal((1, 3000), key=mx.random.key(100 + i)) * 4 for i in range(60)]
        lps = [l - mx.logsumexp(l, axis=-1, keepdims=True) for l in logits]
        ref_sampler = make_sampler(temp=kw["temperature"], top_p=kw["top_p"], top_k=kw["top_k"],
                                   min_p=kw.get("min_p", 0.0))
        mx.random.seed(seed)
        ref = [ref_sampler(lp).item() for lp in lps]

        cfg = _cfg(**kw)
        mine, other = KeyedSampler(cfg, seed), KeyedSampler(cfg, seed + 1000)
        mx.random.seed(12345)
        got = []
        for lp in lps:
            got.append(mine(lp).item())
            other(lp)
            mx.random.categorical(lp)  # unrelated global draw must not leak in
        assert got == ref


def _tasks(n):
    return [SimpleNamespace(id=f"t{i}") for i in range(n)]


def test_parallel_loop_sequential_order_and_resume(tmp_path):
    out = tmp_path / "o.jsonl"
    seen = []

    def work(task, tier):
        seen.append((task.id, tier))
        return {"task_id": task.id, "tier": tier}, "m"

    done = {("t0", "A")}
    n = run_generations(_tasks(2), ("A", "B"), done, out, 4, work, workers=1)
    assert n == 3
    assert seen == [("t0", "B"), ("t1", "A"), ("t1", "B")]
    rows = [json.loads(l) for l in out.read_text().splitlines()]
    assert [(r["task_id"], r["tier"]) for r in rows] == seen


def test_parallel_loop_concurrent_complete_and_errors_isolated(tmp_path, capsys):
    out = tmp_path / "o.jsonl"
    active, peak, lock = [0], [0], threading.Lock()

    def work(task, tier):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.02)
        with lock:
            active[0] -= 1
        if task.id == "t3" and tier == "B":
            raise RuntimeError("boom")
        if task.id == "t4" and tier == "A":
            return None  # runner's own handled failure
        return {"task_id": task.id, "tier": tier, "pad": "x" * 50000}, "m"

    n = run_generations(_tasks(10), ("A", "B", "C"), set(), out, 30, work, workers=5)
    assert n == 28
    assert peak[0] > 1
    rows = [json.loads(l) for l in out.read_text().splitlines()]  # every line is intact json
    keys = {(r["task_id"], r["tier"]) for r in rows}
    assert len(keys) == len(rows) == 28
    assert ("t3", "B") not in keys and ("t4", "A") not in keys
    assert "[ERROR] t3 tier=B" in capsys.readouterr().out


def test_workers_default_follows_batch(monkeypatch):
    monkeypatch.delenv("APL_WORKERS", raising=False)
    monkeypatch.delenv("APL_BATCH", raising=False)
    assert workers_from_env() == 1
    monkeypatch.setenv("APL_BATCH", "4")
    assert workers_from_env() == 5
    monkeypatch.setenv("APL_WORKERS", "2")
    assert workers_from_env() == 2


def test_sandbox_child_gets_resource_limits():
    """The exec launcher (replacing preexec_fn) must still impose the CPU limit on pytest."""
    test = f"""```python
import resource
def test_limits():
    assert resource.getrlimit(resource.RLIMIT_CPU) == ({SANDBOX_TIMEOUT_SECONDS}, {SANDBOX_TIMEOUT_SECONDS})
    assert f(2) == 4
```"""
    ref = "def f(x):\n    y = x * 2\n    return y\n"
    r = run_generated_test(test, ref, "f", require_focal_execution=True)
    assert r.passed, r.stdout_tail


def test_sandbox_from_many_threads():
    ref = "def f(x):\n    y = x * 2\n    return y\n"
    good = "```python\ndef test_a():\n    assert f(3) == 6\n```"
    bad = "```python\ndef test_a():\n    assert f(3) == 7\n```"
    results = {}

    def one(i):
        results[i] = run_generated_test(good if i % 2 else bad, ref, "f", require_focal_execution=True)

    ts = [threading.Thread(target=one, args=(i,)) for i in range(12)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert all(results[i].passed == bool(i % 2) for i in range(12))
    assert all(results[i].reason in ("pass", "test_failed") for i in range(12))
