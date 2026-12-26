"""Aggregate decode throughput of the lfm3 profile at batch 1 (sequential MLXProvider)
vs MLXBatchProvider at B=2/4/8, on real smoke prompts. Run only when nothing else uses the GPU.
Usage: python scripts/bench_batch.py [n_prompts=8] [max_tokens=512]"""
import gc, json, sys, time
from concurrent.futures import ThreadPoolExecutor
import mlx.core as mx
from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.domains.unit_test_generation.experiment_config import DATASET_PATH, SAMPLES, MODEL_PROFILES
from agentic_patterns_lab.domains.unit_test_generation.dataset import load_tasks
from agentic_patterns_lab.patterns.single_shot.run import PROMPT_PREFIX
from agentic_patterns_lab.providers.mlx_provider import MLXProvider
from agentic_patterns_lab.providers.mlx_batch_provider import MLXBatchProvider
N = int(sys.argv[1]) if len(sys.argv) > 1 else 8
MAXT = int(sys.argv[2]) if len(sys.argv) > 2 else 512
prof = MODEL_PROFILES["lfm3-1.7b"]
ids = set(json.loads(SAMPLES["smoke"].read_text()))
tasks = [t for t in load_tasks(DATASET_PATH) if t.id in ids]
prompts = [PROMPT_PREFIX + t.context_for_tier("C") for t in tasks][:N]
cfg = ModelConfig(checkpoint=prof["checkpoint"], backend="mlx", precision="bf16", **prof["kwargs"]).model_copy(
    update={"max_generation_tokens": MAXT})
rows = []
p = MLXProvider(prof["checkpoint"])
p.generate(prompts[0], cfg.model_copy(update={"max_generation_tokens": 16}))  # warm-up
mx.reset_peak_memory()
t = time.perf_counter(); res = [p.generate(x, cfg) for x in prompts]; dt = time.perf_counter() - t
tok = sum(r.generation_tokens for r in res)
rows.append((1, tok, dt, tok / dt, mx.get_peak_memory() / 2**30))
del p; gc.collect(); mx.clear_cache()
for B in (2, 4, 8):
    bp = MLXBatchProvider(prof["checkpoint"], max_batch=B)
    bp.generate(prompts[0], cfg.model_copy(update={"max_generation_tokens": 16}))
    mx.reset_peak_memory()
    t = time.perf_counter()
    with ThreadPoolExecutor(B) as ex:
        res = list(ex.map(lambda x: bp.generate(x, cfg), prompts))
    dt = time.perf_counter() - t
    tok = sum(r.generation_tokens for r in res)
    rows.append((B, tok, dt, tok / dt, mx.get_peak_memory() / 2**30))
    del bp; gc.collect(); mx.clear_cache()
base = rows[0][3]
print(f"{'B':>3} {'tokens':>7} {'sec':>7} {'tok/s':>7} {'speedup':>8} {'peak GB':>8}")
for B, tok, dt, tps, pk in rows:
    print(f"{B:>3} {tok:>7} {dt:>7.1f} {tps:>7.1f} {tps/base:>7.2f}x {pk:>8.2f}")
