"""CLEF-Flash direct action decisions, with one outstanding visual request.

Uses the release's actual joint schema head, never model.generate().
"""
import io
import copy
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image


ACTIONS = {
    'left': ('hold ArrowLeft', 'Hold the Left arrow key to move or steer left.'),
    'right': ('hold ArrowRight', 'Hold the Right arrow key to move or steer right.'),
    'up': ('hold ArrowUp', 'Hold the Up arrow key to move up or turn upward.'),
    'down': ('hold ArrowDown', 'Hold the Down arrow key to move down or turn downward.'),
    'space': ('tap Space', 'Tap Space to launch, start, or perform the Space action described by the game.'),
    'wait': ('wait 100', 'Release held keys and briefly wait; no direction is needed now.'),
}


def load_clef(path):
    path = str(Path(path).resolve())
    sys.path.insert(0, path)
    from joint_schema_model import load_release_model, systemone
    model, processor = load_release_model(path, device='cuda')
    return model, processor, systemone


class ClefDecision:
    def __init__(self, loaded, brief, image_side=384, max_age=2.0):
        self.model, self.processor, self.systemone = loaded
        self.brief, self.image_side, self.max_age = brief, image_side, max_age
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.started = 0
        self.events = []
        self.calls = 0
        self.last_action = 'wait 100'
        self.failures = 0
        self.disabled = False
        self.policy = {'actions': dict(ACTIONS), 'instructions': '', 'context': {}, 'version': 0}
        self.pending_version = 0

    def set_policy(self, actions, instructions='', context=None, version=0):
        """Caller supplies a validated, bounded menu; snapshot it before inference."""
        self.policy = {'actions': dict(actions), 'instructions': instructions,
                       'context': copy.deepcopy(context or {}), 'version': version}

    def infer(self, frames, policy=None):
        policy = policy or dict(self.policy, previous_action=self.last_action)
        images=[]
        for frame in frames:
            image=Image.open(io.BytesIO(frame)).convert('RGB')
            image.thumbnail((self.image_side, self.image_side))
            images.append(image)
        request = {
            'model': 'Cloudflare/clef-flash',
            'state': {'task': 'Play the running game to maximize progress. Choose the next immediate input.',
                      'brief': self.brief, 'previous_action': policy['previous_action'],
                      'coach_instructions': policy['instructions'], 'function_observations': policy['context'],
                      'frames': 'Earlier screenshot, then latest screenshot. The game keeps running during inference.'},
            'images': images,
            'questions': {'action': {
                'type': 'choice',
                'instructions': 'Which input should be applied now? Use the latest image for position and the pair for motion. Follow the brief; avoid hazards and make progress.',
                'criteria': {name: description for name, (_, description) in policy['actions'].items()},
            }},
        }
        before=time.monotonic()
        response=self.systemone(self.model, self.processor, request, max_length=4096)
        answer=response['answers']['action']
        command=policy['actions'][answer['choice']][0]
        return command, {'latency_s': time.monotonic()-before,
                         'choice': answer['choice'], 'confidence': answer['confidence'],
                         'usage': response.get('usage', {})}

    def poll(self, now, frames, request=True):
        result=None
        if self.future is not None and self.future.done():
            try:
                command, event=self.future.result()
                event['status']=('superseded' if self.pending_version != self.policy['version'] else
                                 'accepted' if now-self.started <= self.max_age else 'stale')
                if event['status']=='accepted':
                    self.last_action=command
                    result=command
            except Exception as error:
                if self.pending_version != self.policy['version']:
                    event={'status':'superseded'}
                else:
                    event={'status':'error', 'error': str(error)[:180]}
                    self.failures += 1
                    self.disabled = self.failures >= 3
                    result = 'wait 100'
            self.events.append(event)
            self.future=None
        if request:
            self.request(now,frames)
        return result

    def request(self, now, frames):
        """Submit only; never consume a just-completed response as a side effect."""
        if self.future is None and not self.disabled:
            self.calls+=1
            self.started=now
            self.pending_version = self.policy['version']
            snapshot = dict(self.policy, previous_action=self.last_action)
            self.future=self.pool.submit(self.infer, list(frames), snapshot)

    def close(self):
        # The scored episode has ended. Avoid overlapping GPU inference between games.
        self.pool.shutdown(wait=True, cancel_futures=True)
