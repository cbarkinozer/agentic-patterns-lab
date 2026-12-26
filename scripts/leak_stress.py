# Metal buffer-leak repro (2026-12-26): pre-allocates PRE buffers so the 499000 limit is near, then
# decodes. Old batch engine: crash at ~2350 steps (B=4, PRE=470000). Fixed: completes. SEQ=1: sequential.

import os, time, threading
import mlx.core as mx
from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.providers.mlx_batch_provider import MLXBatchProvider
B=int(os.environ.get("B","4")); TOK=int(os.environ.get("TOK","3000")); PRE=int(os.environ.get("PRE","470000"))
SEQ=os.environ.get("SEQ")=="1"
cfg=ModelConfig(checkpoint="LiquidAI/LFM3-1.7B-MLX-bf16",backend="mlx",precision="bf16",thinking=True,
                temperature=float(os.environ.get("TEMP","0.1")),top_k=50,top_p=1.0,repetition_penalty=float(os.environ.get("REP","1.1")),max_generation_tokens=TOK)
if SEQ:
    from agentic_patterns_lab.providers.mlx_provider import MLXProvider
    p=MLXProvider(cfg.checkpoint)
else:
    p=MLXBatchProvider(cfg.checkpoint,max_batch=B)
print("resource_limit", mx.device_info().get("resource_limit") if hasattr(mx,'device_info') else mx.metal.device_info().get("resource_limit"),flush=True)
hold=[]
def fill():
    for i in range(PRE//1000):
        xs=[mx.full((1,),i*1000+j,dtype=mx.int32) for j in range(1000)]; mx.eval(xs); hold.extend(xs)
if not SEQ:
    ev=threading.Event()
    p._inbox.put  # fill on engine thread? allocation is device-global, any thread is fine
fill(); print("prefilled", len(hold), flush=True)
prompts=[f"Write an extremely long pytest test module for a Python date parser variant {i}. Think at great length first." for i in range(B)]
res={}
def g(i):
    try: r=p.generate(prompts[i],cfg); res[i]=("ok",r.generation_tokens)
    except Exception as e: res[i]=("err",repr(e)[:120])
t0=time.time()
if SEQ:
    g(0)
else:
    ts=[threading.Thread(target=g,args=(i,)) for i in range(B)]; [t.start() for t in ts]
    while any(t.is_alive() for t in ts):
        time.sleep(10); print(f"t={time.time()-t0:.0f}s steps={len(p.batch_sizes)}",flush=True)
print("steps", 0 if SEQ else len(p.batch_sizes), res, flush=True)
