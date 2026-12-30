"""Monitor only observes saved records, including while appenders are active."""
import json

from agentic_patterns_lab import monitor


def test_partial_append_does_not_hide_completed_rows(tmp_path):
    path = tmp_path / 'run.jsonl'
    path.write_text('{"task_id":"one","tier":"A","text":"old"}\n'
                    '{"task_id":"one","tier":"A","text":"new"}\n'
                    '{"task_id":')
    assert monitor.read_rows(path) == [{'task_id': 'one', 'tier': 'A', 'text': 'new'}]


def test_loop_pass_is_not_a_strict_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(monitor, 'ROOT', tmp_path)
    path = monitor.artifact('p06ccb4')
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({'task_id': 'one', 'tier': 'A', 'passed_in_loop': True,
                                'wall_clock_seconds': 100}) + '\n')
    state = monitor.run_state(monitor.RUNS[0], '=== RUN(b4) p06ccb4 execution_feedback', True)
    assert state['count'] == 1
    assert state['in_loop_passed'] == 1
    assert state['passed'] == 0
    assert state['scored'] == 0
    assert state['status'] == 'running'
    stopped = monitor.run_state(monitor.RUNS[0], '=== RUN(b4) p06ccb4 execution_feedback', False)
    assert stopped['status'] == 'paused'


def test_eta_uses_this_run_start_not_queue_start(tmp_path, monkeypatch):
    monkeypatch.setattr(monitor, 'ROOT', tmp_path)
    monkeypatch.setattr(monitor.time, 'time', lambda: 1798592400.0)  # 2026-12-30 01:00 UTC
    path = monitor.artifact('p05')
    path.parent.mkdir(parents=True)
    path.write_text(''.join(json.dumps({'task_id': str(i), 'tier': 'A', 'wall_clock_seconds': 10}) + '\n' for i in range(60)))
    log = ('Tue Dec 29 03:00:00 +03 2026 === RESUME_START ===\n'
           'Wed Dec 30 03:00:00 +03 2026 === RUN(seq) p05 builder_verifier')
    state = monitor.run_state(monitor.RUNS[1], log, True)
    start = monitor.datetime.strptime('2026-12-30 00:00 +0000', '%Y-%m-%d %H:%M %z').timestamp()
    monkeypatch.setattr(monitor.time, 'time', lambda: start + 3600)
    state = monitor.run_state(monitor.RUNS[1], log, True)
    assert state['eta_seconds'] == 3600 * 30
    assert state['eta_basis'] == 'observed throughput'


def test_detail_only_exposes_selected_public_fields(tmp_path, monkeypatch):
    monkeypatch.setattr(monitor, 'ROOT', tmp_path)
    monkeypatch.setattr(monitor, 'contexts', lambda: {'one': {'context_card': {'A': {'text': 'def f(): ...'}}}})
    path = monitor.artifact('p06ccb4')
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({'task_id': 'one', 'tier': 'A', 'text': 'def test_f(): pass',
                                'reasoning_text': 'private', 'repair_transcript': '[round 1] pass'}) + '\n')
    result = monitor.detail('p06ccb4', 'one', 'A')
    encoded = json.dumps(result)
    assert 'private' not in encoded
    assert 'reasoning_text' not in encoded
    assert 'def f(): ...' in encoded
    assert 'do not reimplement it' in encoded
