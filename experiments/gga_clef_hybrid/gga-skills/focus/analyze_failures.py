"""Statistics on recorded runs, to see why a player fails.

`python analyze_failures.py RUNS [RUNS ...]` searches each folder for episodes
(a folder with `actions.jsonl`; the score is read from the `result.json` or
`results.json` beside it or one level up) and prints one row per game and policy,
then how much each model answer varies.
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import cast


@dataclass(frozen=True)
class Episode:
    game: str
    policy: str
    score: float
    actions: list[str]
    latencies: list[float]
    answers: list[dict[str, str]]


def normalized_entropy(values: list[str]) -> float:
    """0 when one value is always given, 1 when the observed values are even."""
    counts = Counter(values)
    if len(counts) < 2:
        return 0.0
    total = len(values)
    spread = -sum(n / total * math.log(n / total) for n in counts.values())
    return spread / math.log(len(counts))


def longest_run(values: list[str]) -> int:
    best = run = 0
    previous: str | None = None
    for value in values:
        run = run + 1 if value == previous else 1
        best = max(best, run)
        previous = value
    return best


def top_share(values: list[str]) -> float:
    return Counter(values).most_common(1)[0][1] / len(values) if values else 0.0


def _object(text: str) -> dict[str, object]:
    return cast("dict[str, object]", json.loads(text))


def _result(folder: Path) -> dict[str, object] | None:
    for place in (folder, folder.parent):
        one = place / "result.json"
        if one.exists():
            return _object(one.read_text())
        many = place / "results.json"
        if many.exists():
            return cast("list[dict[str, object]]", json.loads(many.read_text()))[0]
    return None


def load(folder: Path) -> Episode | None:
    result = _result(folder)
    if result is None:
        return None
    actions: list[str] = []
    latencies: list[float] = []
    for line in (folder / "actions.jsonl").read_text().splitlines():
        entry = _object(line)
        actions.append(json.dumps([entry["tool"], entry["params"]], sort_keys=True))
        reply = cast("dict[str, float]", entry["result"])
        latencies.append(reply.get("wall_latency_s", 0.0))
    answers = folder / "answers.json"
    return Episode(
        str(result["game"]),
        str(result["policy"]),
        float(cast("float", result["normalized_score"])),
        actions,
        latencies,
        cast("list[dict[str, str]]", json.loads(answers.read_text())) if answers.exists() else [],
    )


def report(episodes: list[Episode]) -> str:
    groups: dict[tuple[str, str], list[Episode]] = {}
    for episode in episodes:
        groups.setdefault((episode.game, episode.policy), []).append(episode)
    lines = [
        "| game | policy | runs | score mean | score sd | actions | median latency s "
        "| most common action | longest repeat |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for (game, policy), runs in sorted(groups.items()):
        scores = [e.score for e in runs]
        sd = f"{statistics.stdev(scores):.3f}" if len(scores) > 1 else "-"
        lines.append(
            f"| {game} | {policy} | {len(runs)} | {statistics.mean(scores):.3f} | {sd} "
            f"| {statistics.mean(len(e.actions) for e in runs):.0f} "
            f"| {statistics.median(x for e in runs for x in e.latencies):.2f} "
            f"| {statistics.mean(top_share(e.actions) for e in runs):.0%} "
            f"| {max(longest_run(e.actions) for e in runs)} |"
        )
    lines += ["", "| game | policy | question | most common answer | share | variety 0-1 |"]
    lines.append("|---|---|---|---|---|---|")
    for (game, policy), runs in sorted(groups.items()):
        answers = [a for e in runs for a in e.answers]
        for name in sorted({k for a in answers for k in a}):
            values = [a[name] for a in answers if name in a]
            common = Counter(values).most_common(1)[0][0]
            lines.append(
                f"| {game} | {policy} | {name} | {common} | {top_share(values):.0%} "
                f"| {normalized_entropy(values):.2f} |"
            )
    return "\n".join(lines)


def main(roots: list[str]) -> None:
    found = [load(p.parent) for root in roots for p in sorted(Path(root).rglob("actions.jsonl"))]
    print(report([e for e in found if e is not None]))


if __name__ == "__main__":
    main(sys.argv[1:])
