"""Continuous-batching mlx-lm backend (2026-12-25).

Why: at batch 1 the lfm3 run decodes at ~27.5 tok/s, ~75% of the M4's
weight-streaming roofline (3.2 GB of bf16 weights per token at ~120 GB/s), with
~14 GB of the GPU working set idle. Decode is bandwidth-bound, so several
sequences can share one weight read per step. This provider keeps ONE model and
ONE `mlx_lm.BatchGenerator` on a dedicated engine thread; any number of caller
threads call `generate()` concurrently and block until their sequence finishes.
Pattern code is unchanged: a runner only has to call `generate()` from several
threads (see `domains/unit_test_generation/parallel.py`).

Equivalence with `MLXProvider` (sequential `stream_generate`), by construction:
  - same chat template call, same tokenization (same add_special_tokens rule),
    same context-window check, same EOS set, same max_tokens / finish_reason
    and generation_tokens counting;
  - same sampler chain (`make_sampler` order: top_p, min_p, top_k, then
    categorical at 1/temp) and same logits processors (`make_logits_processors`
    with repetition / presence penalty, whose context is prompt + generated
    tokens in both paths);
  - same random stream PER SEQUENCE: `MLXProvider` reseeds the global PRNG with
    `config.seed` before every call, and mlx's global PRNG draws by
    `key, sub = split(key)`. Each sequence here gets its own key chain started
    at `mx.random.key(config.seed)` and split the same way, so its draws do not
    depend on which other sequences share the batch (checked against the global
    stream: identical draws).
What can still differ: batched matmuls accumulate in a different order than
batch-1 matvecs, so logits differ in the last bits and a near-tie can flip a
token; after a flip the two continuations diverge. The sampling distribution is
the same; per-row identity with sequential runs is a measured quantity, not a
guarantee. Timing fields are per request: `wall_clock_seconds` includes time
queued behind other sequences, and `generation_tps` is this sequence's own
token rate inside a shared batch (not comparable to batch-1 runs).
"""

from __future__ import annotations

import gc
import queue
import threading
import time
from dataclasses import dataclass, field

import mlx.core as mx
from mlx_lm import load
from mlx_lm.generate import BatchGenerator
from mlx_lm.sample_utils import (
    apply_min_p,
    apply_top_k,
    apply_top_p,
    make_logits_processors,
)

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.providers.base import InferenceProvider
from agentic_patterns_lab.providers.mlx_provider import _split_thinking


class KeyedSampler:
    """`mlx_lm.sample_utils.make_sampler` (temp/top_p/min_p/top_k subset this
    project uses) on a private PRNG key chain instead of mlx's global state.
    Each draw does `key, sub = split(key)` -- the order mlx's global PRNG uses --
    so a sequence seeded with s draws exactly what `mx.random.seed(s)` followed
    by global draws would."""

    def __init__(self, config: ModelConfig, seed: int | None):
        if config.temperature == 0:
            raise ValueError("temperature 0 is handled by greedy, not KeyedSampler")
        self.temp = config.temperature
        self.top_p = config.top_p
        self.min_p = config.min_p
        self.top_k = config.top_k
        self.key = mx.random.key(seed) if seed is not None else mx.random.split(mx.random.state[0])[1]

    def __call__(self, logprobs: mx.array) -> mx.array:
        if 0 < self.top_p < 1.0:
            logprobs = apply_top_p(logprobs, self.top_p)
        if self.min_p != 0.0:
            logprobs = apply_min_p(logprobs, self.min_p, 1)
        if self.top_k > 0:
            logprobs = apply_top_k(logprobs, self.top_k)
        self.key, sub = mx.random.split(self.key)
        return mx.random.categorical(logprobs * (1.0 / self.temp), key=sub)


def _cache_arrays(obj, out: list, depth: int = 0) -> None:
    """Every mx.array reachable from a cache object's attributes (lists/tuples/
    nested caches included)."""
    if depth > 4:
        return
    if isinstance(obj, mx.array):
        out.append(obj)
    elif isinstance(obj, (list, tuple)):
        for x in obj:
            _cache_arrays(x, out, depth + 1)
    elif hasattr(obj, "__dict__"):
        for x in vars(obj).values():
            _cache_arrays(x, out, depth + 1)


# Leak fix (2026-12-26). mlx-lm's batch caches keep bookkeeping arrays (offsets,
# paddings) that are updated every decode step with `x = x + n` / `x -= n` but
# are not consumed by LFM3's decode graph, so they are never evaluated. An
# unevaluated chain keeps one Metal buffer (the step's scalar) per step: about
# 12 buffers per step at B=4, and the process hits Metal's 499000-buffer limit
# after ~40k steps ("[metal::malloc] Resource limit (499000) exceeded", the
# p00b4 crash). Reproduced in 2350 steps by pre-allocating 470k buffers;
# sequential stream_generate does not leak. Evaluating those arrays every
# _EVAL_EVERY steps cuts the chain (an evaluated chain keeps nothing). eval only
# computes values the graph defines anyway: outputs are unchanged.
_EVAL_EVERY = 32


def _eval_cache_state(gen: BatchGenerator) -> None:
    arrays: list = []
    for batch in (gen._generation_batch, gen._prompt_batch):
        for c in getattr(batch, "prompt_cache", None) or ():
            _cache_arrays(c, arrays)
    if arrays:
        mx.eval(arrays)


def _greedy(logprobs: mx.array) -> mx.array:
    return mx.argmax(logprobs, axis=-1)


@dataclass
class _Request:
    prompt_ids: list[int]
    config: ModelConfig
    submitted: float = field(default_factory=time.perf_counter)
    first_token_at: float | None = None
    tokens: list[int] = field(default_factory=list)
    finish_reason: str | None = None
    error: BaseException | None = None
    peak_memory: int | None = None
    done: threading.Event = field(default_factory=threading.Event)


class MLXBatchProvider(InferenceProvider):
    def __init__(self, model_path: str, max_batch: int = 4, prefill_batch: int | None = None) -> None:
        self.model_path = model_path
        self.max_batch = max_batch
        self._inbox: queue.Queue[_Request] = queue.Queue()
        self._prefill_batch = prefill_batch or max_batch
        self.batch_sizes: list[int] = []  # observed decode batch size per step (diagnostics)
        # mlx streams are thread-local: the model is loaded and every mlx call
        # runs on the engine thread (same layout as mlx_lm.server).
        self._ready = threading.Event()
        self._load_error: BaseException | None = None
        self._thread = threading.Thread(target=self._engine, name="mlx-batch-engine", daemon=True)
        self._thread.start()
        self._ready.wait()
        if self._load_error is not None:
            raise self._load_error

    # ---- caller side (any thread) -------------------------------------------------
    def generate(self, prompt: str, config: ModelConfig) -> GenerationResult:
        if config.backend != "mlx":
            raise ValueError(f"MLXBatchProvider received a config for backend={config.backend!r}")

        formatted_prompt = self.tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt}],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=config.thinking,
        )
        prompt_token_count = len(self.tokenizer.encode(formatted_prompt))
        if prompt_token_count >= config.context_window:
            raise ValueError(
                f"Prompt ({prompt_token_count} tokens) already exceeds the configured "
                f"context window ({config.context_window} tokens)."
            )
        # stream_generate's own rule for string prompts.
        bos = self.tokenizer.bos_token
        add_special = bos is None or not formatted_prompt.startswith(bos)
        prompt_ids = self.tokenizer.encode(formatted_prompt, add_special_tokens=add_special)

        # Sampler / processors (they create mlx arrays) are built on the engine
        # thread: every mlx call stays on one thread.
        req = _Request(prompt_ids, config)
        self._inbox.put(req)
        req.done.wait()
        if req.error is not None:
            raise RuntimeError(f"batch engine failed: {req.error!r}") from req.error

        end = time.perf_counter()
        n_text = len(req.tokens)
        gen_tokens = n_text + (1 if req.finish_reason == "stop" else 0)  # stream_generate counts the EOS step
        decode_s = max(1e-9, end - (req.first_token_at or end))
        raw = self.tokenizer.decode(req.tokens)
        reasoning_text, final_text = _split_thinking(raw, self.tokenizer, enabled=config.thinking)
        return GenerationResult(
            text=final_text,
            reasoning_text=reasoning_text,
            prompt_tokens=len(prompt_ids),
            generation_tokens=gen_tokens,
            prompt_tps=None,
            generation_tps=gen_tokens / decode_s,
            peak_memory_bytes=req.peak_memory,
            wall_clock_seconds=end - req.submitted,
            finish_reason=req.finish_reason or "unknown",
        )

    # ---- engine thread (owns every mlx call on the model) ----------------------
    def _new_generator(self) -> BatchGenerator:
        return BatchGenerator(
            self.model,
            stop_tokens=[[t] for t in self._eos],
            completion_batch_size=self.max_batch,
            prefill_batch_size=self._prefill_batch,
            stream=self._stream,
        )

    def _engine(self) -> None:
        try:
            self._stream = mx.default_stream(mx.default_device())
            self.model, self.tokenizer = load(self.model_path)
            self._eos = set(self.tokenizer.eos_token_ids)
            gen = self._new_generator()
        except BaseException as exc:  # noqa: BLE001
            self._load_error = exc
            self._ready.set()
            return
        self._ready.set()
        live: dict[int, _Request] = {}
        while True:
            try:
                block = not live
                while True:
                    req = self._inbox.get(block=block)
                    block = False
                    cfg = req.config
                    try:
                        sampler = _greedy if cfg.temperature == 0 else KeyedSampler(cfg, cfg.seed)
                        processors = make_logits_processors(
                            repetition_penalty=cfg.repetition_penalty,
                            presence_penalty=cfg.presence_penalty or None,
                        )
                        (uid,) = gen.insert(
                            [req.prompt_ids], [cfg.max_generation_tokens],
                            samplers=[sampler], logits_processors=[processors],
                        )
                    except BaseException as exc:  # noqa: BLE001 -- reject this one request only
                        req.error = exc
                        req.done.set()
                        continue
                    live[uid] = req
            except queue.Empty:
                pass
            try:
                responses = gen.next_generated()
            except BaseException as exc:  # noqa: BLE001 -- fail every waiter, never hang them
                for r in live.values():
                    r.error = exc
                    r.done.set()
                live.clear()
                # The traceback (held by the failed waiters' exceptions) keeps the
                # old generator's caches alive; collect it before building anew.
                del gen
                gc.collect()
                gen = self._new_generator()
                continue
            if responses:
                self.batch_sizes.append(len(responses))
                if len(self.batch_sizes) % _EVAL_EVERY == 0:
                    _eval_cache_state(gen)
            now = time.perf_counter()
            for r in responses:
                req = live.get(r.uid)
                if req is None:
                    continue
                if req.first_token_at is None:
                    req.first_token_at = now
                if r.finish_reason == "stop":
                    pass  # EOS: not part of the text (stream_generate drops it too)
                else:
                    req.tokens.append(r.token)
                if r.finish_reason is not None:
                    req.finish_reason = r.finish_reason
                    req.peak_memory = int(mx.get_peak_memory())
                    del live[r.uid]
                    req.done.set()
