import sys, io, contextlib
sys.path.insert(0, "scripts")
from pathlib import Path
import score_codegen as sc
from score_codegen import load_tasks, DATASET_PATH, as_generation_text, compile_pytest, parse_spec, HIDDEN, grade, sign_test_p
tasks = {t.id: t for t in load_tasks(DATASET_PATH)}
hidden = {f.stem: as_generation_text(compile_pytest(parse_spec(f.read_text(encoding="utf-8")))) for f in sorted(HIDDEN.glob("*.yaml"))}
D = Path("experiments/vast_2026-12-28")
arms = ["c0", "c0k", "c2", "c2k", "c3kfix", "c1fix", "c3fix"]
seeds = ["", "s1", "s2"]
res = {}
for a in arms:
    for s in seeds:
        p = D / f"code{a}{s}_lfm3-1.7b-oai_smoke.jsonl"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            res[(a, s)] = grade(p, tasks, hidden)
        print(buf.getvalue().strip().splitlines()[0])
print()
for a in arms:
    per = [sum(res[(a, s)].values()) for s in seeds]
    print(f"{a:4s} per seed {per}  pooled {sum(per)}/90 = {sum(per)/90:.0%}")
print()
for a, b in [("c1fix","c0"),("c3fix","c2"),("c3kfix","c2k"),("c3kfix","c0"),("c3fix","c0"),("c3kfix","c3fix")]:
    w = l = 0
    for s in seeds:
        A, B = res[(a, s)], res[(b, s)]
        for t in A.keys() & B.keys():
            w += A[t] and not B[t]; l += B[t] and not A[t]
    print(f"{a} vs {b}: +{w} / -{l} over 90 paired, net {w-l:+d} ({(w-l)/90:+.0%}), p={sign_test_p(w,l):.3f}")
# per-task majority / any-of-3
print()
for a in arms:
    any3 = sum(any(res[(a, s)].get(t, False) for s in seeds) for t in hidden)
    maj = sum(sum(res[(a, s)].get(t, False) for s in seeds) >= 2 for t in hidden)
    print(f"{a}: solved by any seed {any3}/30, majority {maj}/30")
