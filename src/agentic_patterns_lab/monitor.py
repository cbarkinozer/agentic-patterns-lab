"""Read-only local monitor. Run: PYTHONPATH=src uv run python -m agentic_patterns_lab.monitor."""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime
from functools import cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[2]
LOG = ROOT / 'experiments/logs/resume_2026-12-30.log'
MODEL = 'lfm3-1.7b'


@dataclass(frozen=True)
class Run:
    label: str
    title: str
    description: str
    steps: tuple[str, ...]
    batch: int = 1
    contract: bool = False
    seed: int = 0
    start_rows: int = 0


RUNS = (
    Run('p06ccb4', 'Execution-feedback repair', 'Can real execution feedback repair test setup beyond the call contract?',
        ('Function context', 'Generate tests', 'Run in sandbox', 'Repair on failure · up to 2 times', 'Strict scoring'), 4, True, 0, 25),
    Run('p05', 'Builder-Verifier', 'An independent model reviewer checks the candidate; the builder revises it.',
        ('Function context', 'Builder writes tests', 'Independent review', 'Revise · up to 2 times', 'Strict scoring'), start_rows=59),
    Run('p04', 'Reflection', 'The model critiques and revises its own tests without execution feedback.',
        ('Function context', 'Generate tests', 'Self-critique', 'Revise · up to 2 times', 'Strict scoring')),
    Run('p06nr', 'No-repair control', 'One generation plus execution, with no repair. Compare against single shot.',
        ('Function context', 'Generate once', 'Run in sandbox', 'No repair', 'Strict scoring')),
    Run('p00s1', 'Baseline · seed 1', 'Repeat single-shot generation to measure seed variation.',
        ('Function context', 'Generate once', 'Save test module', 'Strict scoring'), seed=1),
    Run('p00s2', 'Baseline · seed 2', 'A second repeat separates pattern improvements from seed noise.',
        ('Function context', 'Generate once', 'Save test module', 'Strict scoring'), seed=2),
)


def artifact(label: str, verdict: bool = False) -> Path:
    suffix = '.verdicts.jsonl' if verdict else '.jsonl'
    return ROOT / f'experiments/{label}_{MODEL}_smoke{suffix}'


def read_rows(path: Path) -> list[dict[str, object]]:
    """Ignore a partially appended last line; completed rows remain visible."""
    if not path.exists():
        return []
    rows: dict[tuple[str, str], dict[str, object]] = {}
    for line in path.read_text().splitlines():
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and 'task_id' in value and 'tier' in value:
            row = cast('dict[str, object]', value)
            rows[(str(row['task_id']), str(row['tier']))] = row
    return list(rows.values())


def number(value: object) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


def queue_alive() -> bool:
    try:
        pid = int(LOG.with_suffix('.pid').read_text().strip())
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


def log_text() -> str:
    return LOG.read_text(errors='replace') if LOG.exists() else ''


def run_state(run: Run, log: str, alive: bool) -> dict[str, object]:
    rows, verdicts = read_rows(artifact(run.label)), read_rows(artifact(run.label, True))
    finished = f'=== DONE {run.label} ' in log
    started = bool(re.search(rf'=== RUN\([^)]*\) {re.escape(run.label)} ', log))
    status = 'complete' if finished else 'scoring' if len(rows) == 90 and started and alive else 'running' if started and alive else 'paused' if started else 'queued'
    # A finished prior run is not a current live run.
    if not finished and started:
        markers = re.findall(r'=== RUN\([^)]*\) (\w+) ', log)
        if markers and markers[-1] != run.label and len(rows) == 90:
            status = 'complete' if len(verdicts) == 90 else 'saved'
    sample = rows[run.start_rows:] or rows
    mean = sum(number(r.get('wall_clock_seconds')) for r in sample) / max(1, len(sample))
    if not mean:
        baseline = read_rows(artifact('p00'))
        mean = sum(number(r.get('wall_clock_seconds')) for r in baseline) / max(1, len(baseline))
        if run.label == 'p04':
            mean *= 3  # proxy only: two critique/revise cycles can be much longer
    workers = 5 if run.batch == 4 else 1
    eta = max(0, 90 - len(rows)) * mean / workers
    # Whole-run observed throughput includes sandbox overhead and GPU contention.
    observed = False
    if status == 'running' and len(rows) > run.start_rows:
        first = next((line for line in log.splitlines() if re.search(rf'=== RUN\([^)]*\) {re.escape(run.label)} ', line)), '')
        try:
            date = re.sub(r' ([+-]\d{2}) ', r' \g<1>00 ', first.split(' ===')[0])
            start = datetime.strptime(date, '%a %b %d %H:%M:%S %z %Y').timestamp()
            eta = (time.time() - start) / (len(rows) - run.start_rows) * (90 - len(rows))
            observed = True
        except ValueError:
            pass
    passed = sum(r.get('passed') is True for r in verdicts)
    return dict(label=run.label, title=run.title, description=run.description, steps=run.steps,
                batch=run.batch, workers=workers, contract=run.contract, seed=run.seed,
                count=len(rows), scored=len(verdicts), passed=passed, status=status,
                eta_seconds=eta, eta_basis='observed throughput' if observed else 'historical timing / proxy',
                in_loop_passed=sum(r.get('passed_in_loop') is True for r in rows),
                latest_write=artifact(run.label).stat().st_mtime if rows else None,
                tokens=sum(number(r.get('generation_tokens')) for r in rows))


def snapshot() -> dict[str, object]:
    log = log_text()
    alive = queue_alive()
    runs = [run_state(r, log, alive) for r in RUNS]
    return dict(now=time.time(), alive=alive, done='=== QUEUE_DONE ===' in log,
                model='LFM3 · 1.7B · bf16', runs=runs,
                total=sum(number(r['count']) for r in runs), target=540,
                eta_seconds=sum(number(r['eta_seconds']) for r in runs),
                log='\n'.join(log.splitlines()[-45:]))


@cache
def contexts() -> dict[str, dict[str, object]]:
    from agentic_patterns_lab.domains.unit_test_generation.experiment_config import DATASET_PATH
    return {str(r['id']): r for r in read_dataset(DATASET_PATH)}


def read_dataset(path: Path) -> list[dict[str, object]]:
    return [cast('dict[str, object]', json.loads(line)) for line in path.read_text().splitlines() if line.strip()]


def detail(label: str, task_id: str, tier: str) -> dict[str, object]:
    run = next(r for r in RUNS if r.label == label)
    rows = read_rows(artifact(label))
    verdicts = {(str(r['task_id']), str(r['tier'])): r for r in read_rows(artifact(label, True))}
    items = [dict(task_id=r['task_id'], tier=r['tier'], func_name=r.get('func_name', ''),
                  rounds=r.get('rounds_used'), in_loop=r.get('passed_in_loop'),
                  verdict=verdicts.get((str(r['task_id']), str(r['tier'])))) for r in reversed(rows)]
    row = next((r for r in rows if r['task_id'] == task_id and r['tier'] == tier), rows[-1] if rows else None)
    if row is None:
        return dict(items=items, selected=None)
    from agentic_patterns_lab.patterns.single_shot.run import CALL_CONTRACT_LINE
    task = contexts().get(str(row['task_id']), {})
    cards = cast('dict[str, dict[str, object]]', task.get('context_card', {}))
    context = str(cards.get(str(row['tier']), {}).get('text', 'Context unavailable'))
    prompt = ('Write a pytest test module for the following Python function. '
              + (CALL_CONTRACT_LINE if run.contract else '')
              + 'Only output the final code in a single fenced python block.\n\n' + context)
    return dict(items=items, selected=dict(task_id=row['task_id'], tier=row['tier'],
                func_name=row.get('func_name'), prompt=prompt, output=row.get('text', ''),
                feedback=row.get('repair_transcript', ''),
                verdict=verdicts.get((str(row['task_id']), str(row['tier']))),
                tokens=row.get('generation_tokens'), rounds=row.get('rounds_used'),
                in_loop=row.get('passed_in_loop'), finish=row.get('finish_reason')))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        url = urlparse(self.path)
        query = parse_qs(url.query)
        try:
            if url.path == '/api/status':
                self.reply(json.dumps(snapshot()).encode(), 'application/json')
            elif url.path == '/api/detail':
                label = query.get('run', [RUNS[0].label])[0]
                if label not in {r.label for r in RUNS}:
                    self.send_error(404)
                    return
                data = detail(label, query.get('task', [''])[0], query.get('tier', [''])[0])
                self.reply(json.dumps(data).encode(), 'application/json')
            elif url.path in {'/', '/index.html', '/app.js', '/style.css'}:
                name = 'index.html' if url.path == '/' else url.path.lstrip('/')
                mime = {'index.html': 'text/html', 'app.js': 'text/javascript', 'style.css': 'text/css'}[name]
                self.reply((ROOT / 'scripts/monitor' / name).read_bytes(), mime)
            else:
                self.send_error(404)
        except (OSError, ValueError, KeyError) as exc:
            self.reply(json.dumps({'error': str(exc)}).encode(), 'application/json', 500)

    def reply(self, body: bytes, mime: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'Experiment monitor: http://127.0.0.1:{args.port}', flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
