"""Flag dynamic Python features that defeat static type checking.

ruff covers eval/exec (S307/S102) but cannot ban setattr/getattr with computed
names or monkeypatching. This checker flags, per line:

  DYN001  setattr/getattr/delattr/hasattr with a non-literal attribute name
  DYN002  eval / exec / compile
  DYN003  write to __dict__, globals(), locals() or vars()
  DYN004  assignment to an attribute of an imported module (monkeypatching)
  DYN005  __getattr__ / __setattr__ defined at module or class level

Allow a line with a trailing comment `# dynamic-ok: <reason>` (the reason is
required). Tests are skipped by default (monkeypatching is normal there).

Usage: python check_dynamic.py [paths...]   (default: src, or . if no src)
Exit code 1 if anything is flagged.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ALLOW_RE = re.compile(r"#\s*dynamic-ok:\s*\S")
ATTR_FUNCS = {"setattr", "getattr", "delattr", "hasattr"}
EXEC_FUNCS = {"eval", "exec", "compile"}
NAMESPACE_FUNCS = {"globals", "locals", "vars"}
DUNDER_HOOKS = {"__getattr__", "__setattr__", "__delattr__", "__getattribute__"}
SKIP_PARTS = {"tests", "test", ".venv", "venv", "build", "dist", "mutants", "node_modules"}


def _imported_modules(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".")[0])
    return names


def _is_namespace_target(node: ast.expr) -> bool:
    # x.__dict__[...] = ..., globals()[...] = ..., vars(x)[...] = ...
    if isinstance(node, ast.Subscript):
        node = node.value
    if isinstance(node, ast.Attribute) and node.attr == "__dict__":
        return True
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in NAMESPACE_FUNCS
    )


def check_source(source: str, filename: str = "<src>") -> list[tuple[int, str, str]]:
    tree = ast.parse(source, filename)
    lines = source.splitlines()
    modules = _imported_modules(tree)
    found: list[tuple[int, str, str]] = []

    def flag(node: ast.AST, code: str, msg: str) -> None:
        lineno = getattr(node, "lineno", 0)
        line = lines[lineno - 1] if 0 < lineno <= len(lines) else ""
        if not ALLOW_RE.search(line):
            found.append((lineno, code, msg))

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = node.func.id
            if name in ATTR_FUNCS and len(node.args) >= 2:
                attr = node.args[1]
                if not (isinstance(attr, ast.Constant) and isinstance(attr.value, str)):
                    flag(node, "DYN001", f"{name}() with a computed attribute name")
            elif name in EXEC_FUNCS:
                flag(node, "DYN002", f"{name}() runs code the type checker can't see")
        elif isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if _is_namespace_target(target):
                    flag(node, "DYN003", "write to __dict__/globals()/locals()/vars()")
                elif (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id in modules
                ):
                    flag(node, "DYN004",
                         f"monkeypatching module attribute {target.value.id}.{target.attr}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in DUNDER_HOOKS:
            flag(node, "DYN005", f"{node.name} hook makes attributes invisible to the checker")
    return sorted(found)


def iter_files(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        p = Path(raw)
        candidates = [p] if p.is_file() else sorted(p.rglob("*.py"))
        for f in candidates:
            rel_parts = set(f.parts)
            if rel_parts & SKIP_PARTS or f.name.startswith("test_") or f.name == "conftest.py":
                continue
            files.append(f)
    return files


def main(argv: list[str]) -> int:
    paths = argv or (["src"] if Path("src").is_dir() else ["."])
    total = 0
    for f in iter_files(paths):
        try:
            results = check_source(f.read_text(encoding="utf-8"), str(f))
        except SyntaxError as exc:
            print(f"{f}:{exc.lineno}: SYNTAX {exc.msg}")
            total += 1
            continue
        for lineno, code, msg in results:
            print(f"{f}:{lineno}: {code} {msg}  (allow with '# dynamic-ok: <reason>')")
        total += len(results)
    if total:
        print(f"check_dynamic: {total} finding(s)")
        return 1
    print("check_dynamic: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
