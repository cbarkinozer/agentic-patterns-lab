"""Publish a fully initialized hybrid without blocking the inference server."""
import io
import threading
import time
import traceback

from PIL import Image


class BackgroundHybrid:
    def __init__(self, initialize, report):
        self.factory = None
        self.error = None
        self.done = threading.Event()
        self.thread = threading.Thread(target=self._load, args=(initialize, report), daemon=True)
        self.thread.start()

    def _load(self, initialize, report):
        try:
            factory = initialize()
            self.factory = factory
            report('ready', None)
        except Exception as error:
            self.error = str(error)
            report('failed', traceback.format_exc())
        finally:
            self.done.set()


def make_startup_agent(runtime, startup):
    """Use the source notebook's probe commands until model warmup completes."""
    class StartupHybridAgent:
        def __init__(self):
            self.fallback = runtime['QwenAgent']()
            self.hybrid = None
            self.next_probe = 0.0
            self.probe_index = 0
            self.last_elapsed = float('inf')
            self.description = None

        def reset_game(self):
            self.fallback.reset_game()
            if self.hybrid is not None:
                self.hybrid.reset_game()
            self.next_probe = 0.0
            self.probe_index = 0
            self.last_elapsed = float('inf')
            self.description = None

        @property
        def active(self):
            return self.hybrid if self.hybrid is not None else self.fallback

        @property
        def last_action(self):
            return self.active.last_action

        @property
        def thought_s(self):
            return self.active.thought_s

        @property
        def ctl(self):
            return self.active.ctl

        @property
        def turn_hold(self):
            return self.active.turn_hold

        @property
        def notes(self):
            return self.active.notes

        def step(self, obs, tools):
            if self.hybrid is None and startup.done.is_set() and startup.factory is not None:
                self.hybrid = startup.factory()
                print('HYBRID_HANDOFF', flush=True)
                # Release any startup hold before the hybrid consumes its first frame.
                return runtime['Action']('wait', {'duration_ms': 100})
            if self.hybrid is not None:
                return self.hybrid.step(obs, tools)
            began = time.monotonic()
            now = float(obs.elapsed_s)
            info = obs.info or {}
            description = str(info.get('description', ''))
            receipt = getattr(obs, 'last_action', None) or {}
            restarted = any(d.get('code') in ('reload', 'relaunch') for d in receipt.get('dropped', []))
            if now < self.last_elapsed or description != self.description or restarted:
                self.reset_game()
            self.last_elapsed, self.description = now, description
            try:
                if now < self.next_probe:
                    return runtime['Action']('skip')
                image = Image.open(io.BytesIO(obs.image))
                self.fallback.table = runtime['ToolTable'](tools)
                self.fallback.mode = 'startup-probe'
                commands = runtime['UNSTICK']
                command = commands[self.probe_index % len(commands)]
                self.probe_index += 1
                self.next_probe = now + 1.0
                return self.fallback._send(
                    runtime['parse_program'](command), int(info.get('width') or image.width),
                    int(info.get('height') or image.height), now, None)
            finally:
                self.fallback.thought_s = time.monotonic() - began

    return StartupHybridAgent
