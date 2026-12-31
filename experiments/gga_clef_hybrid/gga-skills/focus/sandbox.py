"""Load a model-written player program with no way out of the game.

The code runs on this machine, so it is checked before it is executed: no
imports, no underscore names, no `while`, and only harmless built-ins.
"""

import ast
import builtins
import math
import re
from typing import Any

from parts import PARTS
from skills import distance
from templates import TEMPLATES, Program

SAFE = (
    "abs all any bool dict enumerate float int isinstance len list max min range reversed "
    "round set sorted str sum tuple zip None True False"
).split()


def code_block(reply: str) -> str:
    """The last python block of a reply, else the whole reply."""
    blocks = re.findall(r"```(?:python)?\n(.*?)```", reply, re.DOTALL)
    return blocks[-1] if blocks else reply


def check(tree: ast.AST) -> None:
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.While, ast.ClassDef)):
            raise ValueError(f"{type(node).__name__} is not allowed")
        name = getattr(node, "id", None) or getattr(node, "attr", None)
        if isinstance(name, str) and name.startswith("_"):
            raise ValueError(f"name {name} is not allowed")


def load(reply: str) -> Program:
    tree = ast.parse(code_block(reply))
    check(tree)
    names: dict[str, Any] = {"__builtins__": {n: getattr(builtins, n) for n in SAFE}}
    names |= TEMPLATES | PARTS | {"distance": distance, "math": math}
    # checked above; this is the one place model-written code is executed
    exec(compile(tree, "<program>", "exec"), names)
    program = names.get("act")
    if not callable(program):
        raise ValueError("the reply defines no act")
    return program


def after(program: Program, decisions: int) -> Program:
    """The program as it arrives in real time: silent while it is being written."""

    def act(screen: Any, memory: dict[str, Any]) -> Any:
        memory["age"] = memory.get("age", 0) + 1
        return program(screen, memory) if memory["age"] > decisions else None

    return act
