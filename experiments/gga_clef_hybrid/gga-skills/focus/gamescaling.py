"""GameScaling's action contract mapped onto GGA's `sequence` tool.

Prompt text, history turns and the action grammar follow
https://github.com/THUSI-Lab/GameScaling (Apache-2.0): a chunk is
`X Y Z ; g1 ; ... ; g6`, mouse movement in per-mille of the screen and six
33 ms key groups. GGA applies 50 ms frames, so the six groups are merged into
four frames without dropping taps. Scroll is ignored.
"""

import math

SYSTEM = """You are a gaming expert, and you are currently playing {game}. You are proficient in \
keyboard and mouse operations. You understand game mechanics and combat pacing, can quickly extract \
key information from the current screen, and can think and make precise decisions at critical \
moments. Based on the current screen, plan the next 200ms of actions, consisting of 6 steps spaced \
33ms apart. Each step lasts 33ms, until the next step begins. If the current situation continues \
the previous strategy, output the action directly. Think only when the situation changes \
significantly, the previous analysis is no longer valid, or a new objective appears.
**Game Rules**
{rules}
**Common Keys in {game}**
{keys}
**Output Format**
**Action only (usual)**
<think></think><|action_start|>X Y Z ; k1 k2 k3 ; k4 k5 ; k6 ; k7 ; k8 ; k9 k10<|action_end|>
**Thinking + action (when necessary)**
<think>reasoning</think><|action_start|>X Y Z ; k1 k2 k3 ; k4 k5 ; k6 ; k7 ; k8 ; k9 k10<|action_end|>
**Explanation**
1. **Mouse Movement**: First, specify the relative displacement X, Y (X>0 means move right, Y>0 \
means move down) and scroll amount Z (Z>0 means scroll up).
2. **Key Sequence**: Then list 6 groups of keys; within each group, keys are separated by spaces, \
and groups are separated by semicolons.
- Each group can contain up to 4 keys.
- If a group has no keys, leave it empty but keep the `;`.
3. Only output a plain string that conforms to the above format — no line breaks and no quotation \
marks.
**Key Naming Rules**
- Number keys `0-9`: use lowercase English words, e.g., `zero` for `0`, `one` for `1`, ... `nine` \
for `9`.
- Function keys `F1-F12`: use capitalized English words, e.g., `One` represents `F1`, `Two` \
represents `F2`, and so on.
- Mouse buttons: use `LB`, `RB`, `MB` for the left, right, and middle mouse button.
- Letters: use the uppercase letter, e.g., `A`, `D`, `W`, `S`.
- Arrow keys: use `Up`, `Down`, `Left`, `Right`.
- Modifier/special keys: `Shift`, `Ctrl`, `Alt`, `Tab`, `Caps`, `Esc`, `Space`, `Enter`, `Back` \
(backspace), `Delete`, `Insert`, `Home`, `End`, `Pause`."""

PREFILL = "<think>\n\n</think>"
ACTION_START, ACTION_END = "<|action_start|>", "<|action_end|>"
NO_OP = f"{ACTION_START}0 0 0 ; ; ; ; ; ; {ACTION_END}"
USER_TEXT = "current game screen"
HISTORY = 5
GROUPS = 6
MAX_GROUP_KEYS = 4
FRAMES = 4

BUTTONS = {"LB": "left", "RB": "right", "MB": "middle"}
_DIGITS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
_FUNCTIONS = (
    *("One", "Two", "Three", "Four", "Five", "Six"),
    *("Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve"),
)
KEYS = {
    **{letter: letter.lower() for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"},
    **{word: str(number) for number, word in enumerate(_DIGITS)},
    **{word: f"F{number}" for number, word in enumerate(_FUNCTIONS, 1)},
    **{name: f"Arrow{name}" for name in ("Up", "Down", "Left", "Right")},
    **{name: name for name in ("Shift", "Alt", "Tab", "Space", "Enter", "Delete", "Insert")},
    **{name: name for name in ("Home", "End", "Pause")},
    "Ctrl": "Control",
    "Caps": "CapsLock",
    "Esc": "Escape",
    "Back": "Backspace",
}


def system_prompt(game, description, controls):
    return SYSTEM.format(game=game, rules=description, keys=f"- {controls}")


def messages(system, history, frame):
    """Chat turns, oldest first. `history` is [(image, action text)]."""
    result = [{"role": "system", "content": [{"type": "text", "text": system}]}]
    for image, action in history[-HISTORY:]:
        result.append(_user(image))
        result.append({"role": "assistant", "content": [{"type": "text", "text": action}]})
    result.append(_user(frame))
    result.append({"role": "assistant", "content": [{"type": "text", "text": PREFILL}]})
    return result


def _user(image):
    content = [{"type": "text", "text": USER_TEXT}, {"type": "image", "image": image}]
    return {"role": "user", "content": content}


def parse(reply):
    """(x, y, six key groups), or None when the reply holds no complete action."""
    if "<think>" in reply and "</think>" not in reply:
        return None
    body = reply.rsplit("</think>", 1)[-1]
    body = body.split(ACTION_START, 1)[-1].split(ACTION_END, 1)[0]
    head, *groups = body.split(";")
    mouse = head.split()
    if len(mouse) != 3:
        return None
    try:
        values = [float(value) for value in mouse[:2]]
        if not all(math.isfinite(value) for value in values):
            return None
        x, y = (int(round(max(-1000.0, min(1000.0, value)))) for value in values)
    except ValueError:
        return None
    keys = [group.split()[:MAX_GROUP_KEYS] for group in groups[:GROUPS]]
    return x, y, keys + [[] for _ in range(GROUPS - len(keys))]


def history_text(action):
    """The canonical past-action turn; an unparsed reply is an explicit no-op."""
    if action is None:
        return NO_OP
    x, y, groups = action
    body = " ; ".join([f"{x} {y} 0", *(" ".join(group) for group in groups)])
    return f"{ACTION_START}{body}{ACTION_END}"


def to_sequence(action, pointer, width, height):
    """(`sequence` params, new pointer). The last frame's state stays held."""
    x, y, groups = action if action is not None else (0, 0, [[]] * GROUPS)
    px = max(0, min(width - 1, pointer[0] + round(x * width / 1000)))
    py = max(0, min(height - 1, pointer[1] + round(y * height / 1000)))
    frames = [[] for _ in range(FRAMES)]
    for index, group in enumerate(groups):
        frames[index * FRAMES // GROUPS].extend(group)
    steps = []
    for tokens in frames:
        step = {
            "keys": list(dict.fromkeys(KEYS[t] for t in tokens if t in KEYS))[:8],
            "duration_frames": 1,
        }
        buttons = list(dict.fromkeys(BUTTONS[t] for t in tokens if t in BUTTONS))
        if buttons or x or y:
            step.update(buttons=buttons, x=px, y=py)
        steps.append(step)
    return {"steps": steps}, (px, py)
