"""Render each template spec as a plain request: same facts, no template (Spec IL pilot, Q3).

Deterministic on purpose: the C0/C1 vs C2/C3 comparison is about FORM, so the
paragraph must carry exactly the template's information. Section labels, bullets
and numbering are removed and the content is joined into prose paragraphs.

Usage: python scripts/render_paragraphs.py   (specs/ -> codegen_inputs/paragraphs/)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SPECS = Path("experiments/spec_il_pilot/spec_writing/specs")
OUT = Path("experiments/spec_il_pilot/codegen_inputs/paragraphs")
SECTION = re.compile(r"^(State|Dependencies|Rules|Properties|Examples)\b.*:\s*$")


def sections(text: str) -> tuple[dict[str, str], dict[str, list[str]]]:
    head: dict[str, str] = {}
    body: dict[str, list[str]] = {}
    current = ""
    for line in text.splitlines():
        m = SECTION.match(line)
        if m:
            current = m.group(1)
            body[current] = []
            continue
        if not current:
            k, _, v = line.partition(":")
            if v:
                head[k.strip()] = v.strip()
            continue
        if line.strip():
            body[current].append(line)
    return head, body


def bullets(lines: list[str]) -> list[str]:
    items = [ln.strip()[2:].strip() for ln in lines if ln.strip().startswith("- ")]
    notes = [ln.strip() for ln in lines if ln.strip().startswith("Note:")]
    return items + notes


def sentence(s: str) -> str:
    s = s.strip()
    return s if s.endswith((".", "!", "?")) else s + "."


def render(text: str) -> str:
    head, body = sections(text)
    unit, cls = head.get("Unit", ""), head.get("Class", "")
    is_async = head.get("Async", "no").lower().startswith("y")
    has_cls = bool(cls) and cls.lower() != "none"
    p1 = (f"Please write the {'async ' if is_async else ''}{'method' if has_cls else 'function'} `{unit}`"
          + (f" of the class `{cls}`" if has_cls else "")
          + f". Its purpose: {sentence(head.get('Purpose', '')[0:1].lower() + head.get('Purpose', '')[1:])}")
    state = [s for s in bullets(body.get("State", [])) if s.lower() != "none"]
    if state:
        p1 += " It works with these attributes of the instance: " + "; ".join(state) + "."
    deps = [s for s in bullets(body.get("Dependencies", [])) if s.lower() != "none"]
    if deps:
        p1 += " It relies on these names from its module: " + "; ".join(deps) + "."
    rules = bullets(body.get("Rules", []))
    p2 = " ".join(sentence(r) for r in rules)
    props = [s for s in bullets(body.get("Properties", [])) if s.lower() != "none"]
    if props:
        p2 += " It always holds that: " + " ".join(sentence(p) for p in props)
    examples: list[list[str]] = []
    for line in body.get("Examples", []):
        if re.match(r"^\d+\.\s", line.strip()):
            examples.append([re.sub(r"^\d+\.\s*", "", line.strip())])
        elif examples:
            examples[-1].append(line.strip())
    parts = []
    for ex in examples:
        fields = {}
        for f in ex:
            k, _, v = f.partition(":")
            fields[k.strip()] = v.strip()
        given = fields.get("Given", "")
        s = "If " + given[0:1].lower() + given[1:] if given and given.lower() != "nothing" else "With no setup"
        s += f", the call `{fields.get('Call', '')}`"
        if "Result" in fields:
            s += f" returns {fields['Result']}"
        elif "Raises" in fields:
            s += f" raises {fields['Raises']}"
        if fields.get("Also"):
            s += f", and afterwards {fields['Also']}"
        parts.append(sentence(s))
    p3 = ("For example: " + " ".join(parts)) if parts else ""
    return "\n\n".join(p for p in (p1, p2, p3) if p) + "\n"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    files = sorted(SPECS.glob("rwt2_*.md"))
    for f in files:
        (OUT / f.name).write_text(render(f.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"rendered {len(files)} paragraphs into {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
