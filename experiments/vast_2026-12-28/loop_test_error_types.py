import csv, json, re, collections
from pathlib import Path
from agentic_patterns_lab.domains.unit_test_generation.dataset import load_tasks
from agentic_patterns_lab.domains.unit_test_generation.experiment_config import DATASET_PATH
from agentic_patterns_lab.evaluation.sandbox import run_generated_test
tasks={t.id:t for t in load_tasks(DATASET_PATH)}
D=Path("experiments/vast_2026-12-28")
bad={(r["run"],r["task_id"]) for r in csv.DictReader(open(D/"loop_tests_vs_reference.csv")) if r["ref_passes"]=="0"}
cnt=collections.Counter(); ex={}
for run in ("c1fix","c3fix","c3kfix"):
    for line in open(D/f"code{run}_lfm3-1.7b-oai_smoke.jsonl"):
        r=json.loads(line)
        if (run,r["task_id"]) not in bad or not r.get("loop_tests"): continue
        t=tasks[r["task_id"]]
        res=run_generated_test(r["loop_tests"], t.reference_module, t.func_name, require_focal_execution=False)
        errs=re.findall(r"^E\s+(\w+(?:Error|Exception)|assert|AssertionError|Failed)", res.stdout_tail, re.M)
        kind=errs[0] if errs else "other"
        cnt[(run[:-3],kind)]+=1
        ex.setdefault((run[:-3],kind), re.findall(r"^E\s+.*$", res.stdout_tail, re.M)[:2])
for k,v in sorted(cnt.items()): print(k,v)
print()
for k,v in ex.items(): print(k, [s[:160] for s in v])
