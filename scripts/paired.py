"""Paired strict Pass@1 comparison of two verdict files on identical (task_id, tier) rows.
Usage: python scripts/paired.py BASE.verdicts.jsonl NEW.verdicts.jsonl
Prints n, pass counts, +/- flips, exact two-sided sign-test p, and the reason shift."""
import collections, json, math, sys

def load(p):
    rows = {}
    for line in open(p):
        r = json.loads(line)
        rows[(r["task_id"], r["tier"])] = r
    return rows

a, b = load(sys.argv[1]), load(sys.argv[2])
keys = sorted(set(a) & set(b))
only_a, only_b = len(set(a) - set(b)), len(set(b) - set(a))
plus = sum(1 for k in keys if not a[k]["passed"] and b[k]["passed"])
minus = sum(1 for k in keys if a[k]["passed"] and not b[k]["passed"])
n = plus + minus
p = min(1.0, 2 * sum(math.comb(n, i) for i in range(0, min(plus, minus) + 1)) / 2**n) if n else 1.0
print(f"paired rows={len(keys)} (unmatched: base {only_a}, new {only_b})")
print(f"pass: base {sum(a[k]['passed'] for k in keys)}  new {sum(b[k]['passed'] for k in keys)}")
print(f"flips: +{plus} / -{minus}  sign-test p={p:.4f} (two-sided, uncorrected)")
for name, rows in (("base", a), ("new", b)):
    c = collections.Counter(rows[k]["reason"] for k in keys)
    print(f"reasons {name}: {dict(c.most_common())}")
tp = lambda rows: sum((rows[k].get("tests_passed") or 0) for k in keys) / max(1, sum((rows[k].get("tests_total") or 0) for k in keys))
print(f"per-test pass rate: base {tp(a):.1%}  new {tp(b):.1%}")
