"""Load the original pixel/controller runtime without installing its GPU server."""
import json
import sys
import types
from pathlib import Path


def load_runtime(source=None):
    source = Path(source) if source else Path(__file__).resolve().parent.parent / 'gga-agent-0-429.ipynb'
    notebook = json.loads(source.read_text())
    cell = next(''.join(c['source']) for c in notebook['cells']
                if c['cell_type'] == 'code' and 'class QwenAgent:' in ''.join(c['source']))
    protocol = types.ModuleType('gga.protocol')
    protocol.Action = lambda *args, **kwargs: (args, kwargs)
    saved = {name: sys.modules.get(name) for name in ('gga', 'gga.protocol')}
    sys.modules['gga'] = types.ModuleType('gga')
    sys.modules['gga.protocol'] = protocol
    ns = {'FlashNextBackend': lambda *args: None, 'FLASH_URL': '', 'SERVED_MODEL_NAME': '',
          'CoachConvo': type('CoachConvo', (), {}), 'COACH_STATS': {}}
    try:
        exec(compile(cell, str(source) + ':controller-cell', 'exec'), ns)
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
    return ns
