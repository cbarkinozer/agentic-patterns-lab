"""Local status page for the player experiments.

Collects finished results and the live Kaggle logs, writes monitor_page.html with
that data, and repeats until every run has ended.

Usage: python monitor.py WORK_DIR
WORK_DIR holds `gen` (local explorer runs) and `player-out` (first study output);
the page is WORK_DIR/monitor.html and other run outputs are downloaded there.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import time
from typing import Any

HERE = Path(__file__).resolve().parent
KAGGLE = "/tmp/gga-kaggle-cli/bin/kaggle"
OWNER = "cbarkinozer"
GAMES = ("asteroid_capitalist", "blarglike", "cavebots", "off_line")
JOBS = {
    "gga-player-paused": ("Player models, game waits for them", ("reflex", "d1")),
    "gga-player-hint-paused": ("Same, plus teacher hints", ("reflex-hint", "d1-hint")),
}
FINAL = ("COMPLETE", "ERROR", "CANCEL")
SAMPLES = 30  # trace steps kept per player and game
SCREENS = {  # the games' viewports, for click markers on reconstructed traces
    "asteroid_capitalist": (1600, 1000),
    "blarglike": (1600, 1000),
    "cavebots": (1600, 900),
    "off_line": (640, 640),
}
Json = dict[str, Any]


def kaggle(*args: str, seconds: int) -> str:
    """Output of a Kaggle CLI call; a stream still running at the limit is kept."""
    env = os.environ | {"PYTHONUNBUFFERED": "1"}
    try:
        done = subprocess.run(
            [KAGGLE, "kernels", *args], capture_output=True, timeout=seconds, env=env, check=False
        )
        return done.stdout.decode(errors="replace")
    except subprocess.TimeoutExpired as running:
        return (running.stdout or b"").decode(errors="replace")


def gpu_hours_left() -> str:
    done = subprocess.run([KAGGLE, "quota"], capture_output=True, timeout=60, check=False)
    for line in done.stdout.decode(errors="replace").splitlines():
        fields = line.split()
        if fields and fields[0] == "GPU":
            return fields[2]
    return "unknown"


def last_scores(results: list[Json]) -> Json:
    """The newest finished model comparison, for the first tab."""
    arms = ("explorer", "reflex", "reflex-hint", "d1", "d1-hint")
    rows = [[g, *(mean_score(results, a, g) for a in arms)] for g in GAMES]
    return {"players": arms, "rows": rows}


def tagged(log: str, tag: str) -> list[Json]:
    """The JSON payloads of `TAG {...}` lines in a streamed log."""
    found: list[Json] = []
    for line in log.splitlines():
        if line.startswith(tag + " "):
            try:
                found.append(json.loads(line[len(tag) + 1 :]))
            except ValueError:
                continue  # cut off mid-line
    return found


def saved_results(root: Path) -> list[Json]:
    return [json.loads(p.read_text()) for p in sorted(root.glob("**/result.json"))]


def words(tool: str, params: Json) -> str:
    """An input program in plain words."""
    if tool == "press_key":
        return f"press {params['key']}"
    if tool == "click":
        return f"click at ({params['x']}, {params['y']})"
    if tool == "sequence":
        parts: list[str] = []
        for step in params["steps"]:
            held = [*step.get("keys", []), *(f"mouse {b}" for b in step.get("buttons", []))]
            where = f" at ({step['x']}, {step['y']})" if "x" in step else ""
            if held or where:
                parts.append(f"{'hold ' + ' + '.join(held) if held else 'point'}{where}")
        return ", then ".join(parts) or "release everything"
    return "wait" if tool in ("wait", "skip") else f"{tool} {params}"


def point(tool: str, params: Json, size: tuple[int, int]) -> list[float] | None:
    steps = params.get("steps", [params]) if tool in ("click", "sequence") else []
    for step in steps:
        if "x" in step:
            return [step["x"] / size[0], step["y"] / size[1]]
    return None


def model_step(entry: Json, image: str | None) -> Json:
    """A traced model decision in the shape the page draws."""
    tool, params = entry["action"]
    answers: list[Json] = []
    for question, answer in entry["answers"].items():
        options = answer.get("probabilities") or {answer["choice"]: answer.get("confidence", 1)}
        top = sorted(options.items(), key=lambda item: -item[1])[:4]
        answers.append({"question": question, "chosen": answer["choice"], "options": top})
    return {
        "title": f"{entry['arm']} on {entry['game']}, decision {entry['step']}",
        "image": image,
        "action": words(tool, params),
        "point": point(tool, params, (entry["size"][0], entry["size"][1])),
        "hint": entry.get("hint"),
        "answers": answers,
        "input": entry["state"],
    }


def thin(steps: list[Json]) -> list[Json]:
    stride = max(1, -(-len(steps) // SAMPLES))
    return steps[::stride]


def saved_traces(root: Path, label: str) -> dict[str, list[Json]]:
    """Traces from downloaded outputs: model decisions, else screenshots with actions."""
    traces: dict[str, list[Json]] = {}
    for result_file in sorted(root.glob("**/result.json")):
        run = json.loads(result_file.read_text())
        folder = result_file.parent
        key = f"{label}: {run['policy']} on {run['game']}"
        if key in traces:
            continue  # one seed is enough to look at
        traced = folder / "trace.jsonl"
        if traced.exists():
            entries = [json.loads(line) for line in traced.read_text().splitlines()]
            steps = [
                model_step(e, (folder / e["image"]).as_uri()) for e in entries if "image" in e
            ]
        else:
            steps = frame_steps(folder, run)
        traces[key] = thin(steps)
    return traces


def frame_steps(folder: Path, run: Json) -> list[Json]:
    log = folder / "actions.jsonl"
    if not log.exists():
        return []
    actions = [json.loads(line) for line in log.read_text().splitlines()]
    steps: list[Json] = []
    for frame in sorted(folder.glob("frame-*.jpg")):
        second = int(frame.stem.split("-")[1])
        action = next((a for a in actions if a["t"] >= second), None)
        if action is not None:
            size = SCREENS[run["game"]]
            steps.append(
                {
                    "title": f"{run['policy']} on {run['game']}, at {second} s",
                    "image": frame.as_uri(),
                    "action": words(action["tool"], action["params"]),
                    "point": point(action["tool"], action["params"], size),
                }
            )
    return steps


def mean_score(results: list[Json], policy: str, game: str) -> float | None:
    scores = [
        r["normalized_score"] for r in results if r["policy"] == policy and r["game"] == game
    ]
    return sum(scores) / len(scores) if scores else None


def score_charts(results: list[Json], policies: tuple[str, ...]) -> list[Json]:
    return [
        {
            "title": game,
            "digits": 3,
            "floor": 0.2,
            "bars": [[p, mean_score(results, p, game)] for p in policies],
        }
        for game in GAMES
    ]


def reading_charts() -> list[Json]:
    probe = HERE / "runs/vision_probe_2026-12-30"
    scores = {m: json.loads((probe / f"{m}.json").read_text())["summary"] for m in ("reflex", "d1")}
    names = {"kind": "Which kind of game?", "screen": "Menu or game?", "play_button": "PLAY button?"}
    return [
        {
            "title": f"{text} (right answers out of 12)",
            "digits": 0,
            "floor": 12,
            "bars": [
                [f"{model}, {how}", int(summary["score"][f"{key}_{how}"].split("/")[0])]
                for model, summary in scores.items()
                for how in ("image", "blind")
            ],
        }
        for key, text in names.items()
    ]


def experiments(work: Path, jobs: list[Json], by_job: dict[str, list[Json]]) -> list[Json]:
    first = saved_results(work / "player-out")
    explorer = saved_results(work / "gen")
    listed: list[Json] = [
        {
            "title": "1. Can the models read a game screenshot?",
            "status": "COMPLETE",
            "question": "Do Reflex-1 and d1-2B get information from the picture at all?",
            "setup": "12 screenshots, 3 questions, each asked with the image and blind.",
            "charts": reading_charts(),
            "conclusion": "Yes. Both do much better with the image on game type. Reflex-1 is weak "
            "on menus and buttons. This says nothing about playing.",
        },
        {
            "title": "2. Hand-written generic explorer against random",
            "status": "COMPLETE",
            "question": "How far do general skills get without any model or per-game code?",
            "setup": "10-minute games, mean of 3 seeds.",
            "charts": score_charts(explorer, ("explorer", "random")),
            "conclusion": "Clearly better than random on Asteroid Capitalist and Cavebots, no "
            "better on Blarglike and Off Line. Those two need understanding of the screen.",
        },
        {
            "title": "3. Models as players, real timing",
            "status": "COMPLETE",
            "question": "Does a model choosing the moves beat the explorer?",
            "setup": "3-minute games, seed 0. The game keeps running while the model thinks.",
            "charts": score_charts(first, ("explorer", "reflex", "d1")),
            "conclusion": "No. But it mostly measured speed (d1 made about 34 decisions to the "
            "explorer's 899), and the models repeated the same answers. Rerun as 4.",
        },
    ]
    for job, (name, question, conclusion) in zip(
        jobs,
        (
            (
                "4. Models as players, game waits",
                "Ignoring speed, are the models' choices good?",
                "Mostly no. Speed matters (Reflex on Asteroid went from 0.047 to 0.132), but the "
                "answers hardly follow the screen: Reflex always says right and up, d1 mostly "
                "says stay. On Cavebots Reflex was trapped on the Defeat screen by the old "
                "button finder.",
            ),
            (
                "5. Teacher hints",
                "Do hints from Qwen3.5-4B make the player better?",
                "No evidence. Over 8 pairs the change ran from -0.150 to +0.036, one seed each. "
                "Hints do change some answers, but several hints describe the screen wrongly.",
            ),
        ),
        strict=True,
    ):
        results = by_job[job["id"]]
        base = [r for r in first if r["policy"] == "explorer"]
        arms = ("explorer", *JOBS[job["id"]][1])
        listed.append(
            {
                "title": name,
                "status": job["status"],
                "question": question,
                "setup": "3-minute games, seed 0, the game pauses for each decision.",
                "charts": score_charts([*base, *results], arms),
                "conclusion": conclusion
                if job["status"] == "COMPLETE"
                else "No conclusion yet: the run has not finished.",
            }
        )
    return listed


def minutes_left(results: dict[Any, Json], pending: list[tuple[str, str]]) -> int | None:
    """Rough time to finish, from the wall time of finished games of the same player."""
    walls = {k: r["render_stats"]["episode_wall_s"] for k, r in results.items()}
    if not walls or not pending:
        return None
    total = 0.0
    for arm, _ in pending:
        same = [w for (other, _), w in walls.items() if other == arm] or list(walls.values())
        total += sum(same) / len(same)
    return round(total / 60)


def poll(job: str, work: Path, seen: dict[str, Json]) -> Json:
    """Status, finished games and traced decisions of one Kaggle run."""
    label, arms = JOBS[job]
    reply = kaggle("status", f"{OWNER}/{job}", seconds=60)
    status = next((s for s in ("QUEUED", "RUNNING", *FINAL) if s in reply), "UNKNOWN")
    kept = seen.setdefault(job, {"results": {}, "traces": {}})
    if status == "RUNNING":
        log = kaggle("logs", f"{OWNER}/{job}", "-f", seconds=45)
        for r in tagged(log, "RESULT"):
            kept["results"][(r["policy"], r["game"])] = r
        for t in tagged(log, "TRACE"):
            kept["traces"][(t["arm"], t["game"], t["call"])] = t
    elif status == "COMPLETE" and not (work / job).exists():
        kaggle("output", f"{OWNER}/{job}", "-p", str(work / job), seconds=1800)
    for r in saved_results(work / job):
        kept["results"][(r["policy"], r["game"])] = r
    order = [(arm, game) for arm in arms for game in GAMES]
    pending = [k for k in order if k not in kept["results"]]
    traced = [kept["traces"][k] for k in sorted(kept["traces"])]
    current = pending[0] if status == "RUNNING" and pending else (None, None)
    here = [t for t in traced if (t["arm"], t["game"]) == current]
    live = [model_step(t, f"data:image/jpeg;base64,{t['jpeg']}") for t in traced]
    traces: dict[str, list[Json]] = {}
    for t, step in zip(traced, live, strict=True):
        traces.setdefault(f"{label}: {t['arm']} on {t['game']}", []).append(step)
    traces = {k: thin(v) for k, v in traces.items()}
    traces.update(saved_traces(work / job, label))
    return {
        "id": job,
        "label": label,
        "status": status,
        "arm": current[0],
        "game": current[1],
        "step": max((t["step"] for t in here), default=None),
        "latest": live[-1] if live else None,
        "done": len(order) - len(pending),
        "eta_min": minutes_left(kept["results"], pending),
        "total": len(order),
        "results": list(kept["results"].values()),
        "traces": traces,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    work = parser.parse_args().work.resolve()
    seen: dict[str, Json] = {}
    older = saved_traces(work / "player-out", "Real timing") | saved_traces(
        work / "gen", "Explorer 10 min"
    )
    while True:
        jobs = [poll(job, work, seen) for job in JOBS]
        by_job = {j["id"]: j.pop("results") for j in jobs}
        traces: dict[str, list[Json]] = {}
        for job in jobs:
            traces |= job.pop("traces")
        first = saved_results(work / "player-out")
        paused = [r for results in by_job.values() for r in results]
        explorer = [r for r in first if r["policy"] == "explorer"]
        data = {
            "updated": time.strftime("%H:%M:%S"),
            "epoch": int(time.time()),
            "jobs": jobs,
            "gpu_left": gpu_hours_left(),
            "last": last_scores([*explorer, *paused]),
            "experiments": experiments(work, jobs, by_job),
            "traces": {k: v for k, v in (traces | older).items() if v},
        }
        template = (HERE / "monitor_page.html").read_text()
        text = json.dumps(data).replace("</", "<\\/")
        (work / "monitor.html").write_text(template.replace("__DATA__", text))
        print("written", data["updated"], [(j["status"], j["done"]) for j in jobs], flush=True)
        if all(j["status"] in FINAL for j in jobs):
            break
        time.sleep(60)


if __name__ == "__main__":
    main()
