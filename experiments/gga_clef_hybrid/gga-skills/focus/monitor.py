"""Local status page for the Kaggle player studies.

Rewrites one self-refreshing HTML file from the live kernel logs until both runs
end. Usage: python monitor.py PAGE.html [--frame screenshot.jpg]
"""

import argparse
import base64
import html
import json
import os
from pathlib import Path
import subprocess
import time
from typing import Any

from decision_player import questions, state_text
from explorer import profile

HERE = Path(__file__).resolve().parent
KAGGLE = "/tmp/gga-kaggle-cli/bin/kaggle"
RUNS = {
    "cbarkinozer/gga-player-study": ("explorer", "reflex", "d1"),
    "cbarkinozer/gga-player-paused": ("reflex", "d1"),
    "cbarkinozer/gga-player-hint-paused": ("reflex-hint", "d1-hint"),
}
GAMES = ("asteroid_capitalist", "blarglike", "cavebots", "off_line")
EXAMPLE = {
    "description": "<the game's public description>",
    "controls": "Arrow keys move. Click to place. Press B to build.",
}
STYLE = """
body{font:14px/1.45 -apple-system,sans-serif;margin:24px auto;max-width:980px;padding:0 16px;
color:#1d1d1f;background:#fafafa}
h2{margin:28px 0 8px;font-size:17px}table{border-collapse:collapse;width:100%}
td,th{border:1px solid #ddd;padding:6px 8px;text-align:left;background:#fff}
.now{background:#fff3c4}.flow{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.box{background:#fff;border:1px solid #bbb;border-radius:8px;padding:8px 10px;max-width:190px}
.model{border-color:#3567d6;border-width:2px}pre{background:#fff;border:1px solid #ddd;
padding:10px;white-space:pre-wrap}img{max-width:100%;border:1px solid #ddd}
"""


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


def results(log: str) -> list[dict[str, Any]]:
    """Finished games, from the RESULT lines of a streamed or saved log."""
    found: list[dict[str, Any]] = []
    for line in log.splitlines():
        if line.startswith(",{") or line.startswith("[{"):  # saved logs are JSON records
            try:
                line = str(json.loads(line[1:].rstrip("]"))["data"]).strip()
            except (ValueError, KeyError):
                continue
        if line.startswith("RESULT "):
            try:
                found.append(json.loads(line[7:]))
            except ValueError:
                continue  # cut off mid-line
    return found


def run_table(name: str, arms: tuple[str, ...], status: str, done: list[dict[str, Any]]) -> str:
    by_key = {(r["policy"], r["game"]): r for r in done}
    order = [(arm, game) for arm in arms for game in GAMES]
    current = next((k for k in order if k not in by_key), None) if status == "RUNNING" else None
    rows: list[str] = []
    for arm in arms:
        cells: list[str] = []
        for game in GAMES:
            r = by_key.get((arm, game))
            if r is not None:
                text = f"{r['normalized_score']:.3f}"
                if r.get("error") or r.get("driver_error"):
                    text = "error"
                cells.append(f"<td>{text}</td>")
            elif (arm, game) == current:
                cells.append('<td class="now">playing now</td>')
            else:
                cells.append("<td>–</td>")
        rows.append(f"<tr><th>{arm}</th>{''.join(cells)}</tr>")
    head = "".join(f"<th>{g}</th>" for g in GAMES)
    return (
        f"<h2>{html.escape(name.split('/')[1])}: {status.lower()}, "
        f"{len(done)}/{len(order)} games done</h2>"
        f"<table><tr><th>player</th>{head}</tr>{''.join(rows)}</table>"
    )


def pipeline() -> str:
    boxes = [
        ("", "<b>1 Game</b><br>screenshot + public description and controls"),
        ("", "<b>2 Menu skill</b><br>every 20 steps or screen stalled: click buttons, Space, Enter"),
        ("model", "<b>3 Teacher</b> (hint runs only)<br>Qwen3.5-4B writes a short hint"),
        ("model", "<b>4 Decision model</b><br>Reflex-1 or d1-2B answers typed questions"),
        ("", "<b>5 Action skills</b><br>answers become keys and clicks, back to 1"),
    ]
    inner = "<span>→</span>".join(f'<div class="box {c}">{t}</div>' for c, t in boxes)
    return f'<h2>Pipeline</h2><div class="flow">{inner}</div>'


def examples(frame: Path | None) -> str:
    brief = profile(EXAMPLE["description"], EXAMPLE["controls"])
    asked = {n: list(q["criteria"]) for n, q in questions(brief).items()}
    parts = [
        "<h2>What goes into the models in-game</h2>",
        f"<pre>{html.escape(state_text(EXAMPLE, '<teacher hint, if any>'))}\n\n"
        + "\n".join(f"{n}: {' | '.join(map(html.escape, c))}" for n, c in asked.items())
        + "\n\n+ the current screenshot</pre>",
    ]
    probe = HERE / "runs/vision_probe_2026-12-30"
    if frame is not None and frame.exists():
        data = base64.b64encode(frame.read_bytes()).decode("ascii")
        parts.append(
            "<h2>Real example from the reading test (different questions)</h2>"
            f'<img src="data:image/jpeg;base64,{data}" width="640">'
        )
        rows: list[str] = []
        for model in ("reflex", "d1"):
            for row in json.loads((probe / f"{model}.json").read_text())["rows"]:
                if row["frame"] == frame.name and row["image"]:
                    answer = row["answer"]
                    value = answer.get("choice", answer.get("noul"))
                    rows.append(
                        f"<tr><td>{model}</td><td>{row['question']}</td>"
                        f"<td>{html.escape(str(value))}</td><td>{row['correct']}</td></tr>"
                    )
        parts.append(
            "<table><tr><th>model</th><th>question</th><th>answered</th><th>correct</th></tr>"
            f"{''.join(rows)}</table>"
        )
    return "".join(parts)


def outputs(done: list[dict[str, Any]]) -> str:
    parts = ["<h2>What came out of the models (finished games)</h2>"]
    for r in done:
        if r["policy"] == "explorer":
            continue
        answers = json.dumps(r.get("answers"))
        hints = "".join(f"<li>{html.escape(str(h))}</li>" for h in r.get("hint_samples", []))
        parts.append(
            f"<p><b>{r['policy']} / {r['game']}</b>: answer counts</p>"
            f"<pre>{html.escape(answers)}</pre>" + (f"<ul>{hints}</ul>" if hints else "")
        )
    if len(parts) == 1:
        parts.append("<p>No model game has finished yet.</p>")
    return "".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("page", type=Path)
    parser.add_argument("--frame", type=Path)
    args = parser.parse_args()
    seen: dict[str, list[dict[str, Any]]] = {name: [] for name in RUNS}
    while True:
        tables, states = [], []
        for name, arms in RUNS.items():
            reply = kaggle("status", name, seconds=60)
            words = ("QUEUED", "RUNNING", "COMPLETE", "ERROR", "CANCEL")
            status = next((w for w in words if w in reply), "UNKNOWN")
            if status != "QUEUED":
                follow = ["-f"] if status == "RUNNING" else []
                latest = results(kaggle("logs", name, *follow, seconds=45))
                if len(latest) >= len(seen[name]):
                    seen[name] = latest
            states.append(status)
            tables.append(run_table(name, arms, status, seen[name]))
        done = [r for found in seen.values() for r in found]
        args.page.write_text(
            '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="30">'
            f"<title>GGA player runs</title><style>{STYLE}</style><h1>GGA player runs</h1>"
            f"<p>Updated {time.strftime('%H:%M:%S')}. Scores are our stand-ins, 1.0 = reference; "
            "3-minute games, seed 0. In player-study the game keeps running while a model "
            "thinks (real timing); in the paused runs it waits.</p>"
            + pipeline()
            + "".join(tables)
            + outputs(done)
            + examples(args.frame)
        )
        if all(s in ("COMPLETE", "ERROR", "CANCEL") for s in states):
            break
        time.sleep(90)


if __name__ == "__main__":
    main()
