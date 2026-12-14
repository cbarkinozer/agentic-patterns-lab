"""Static test-smell detection (8 classic smells), ported from this project's
own paper -- `slm_test_generation/step4_evaluation/analyze_test_smells.py`
(prior work by the same author). Only the pure-AST analysis core is kept;
the paper's file-discovery/plotting/aggregation driver code is dropped since
this lab scores one generation at a time via `evaluation/score.py`.

Literature references (as in the paper):
  van Deursen et al. (2001) "Refactoring Test Code"
  Palomba et al. (2018) "Automatic Test Smell Detection"
  Alves et al. (2025); Sandoval Alcocer et al. (2026)
"""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

SMELL_NAMES = [
    "assertion_roulette",
    "eager_test",
    "mystery_guest",
    "magic_number_test",
    "obscure_test",
    "general_fixture",
    "conditional_test_logic",
    "fragile_test",
    "unknown_test",
    "trivial_assertion",
    "duplicated_setup",
]

MYSTERY_GUEST_BASE_MODULES = {
    'requests', 'httpx', 'socket', 'ftplib', 'aiohttp',
    'sqlite3', 'sqlalchemy', 'pymongo', 'psycopg2', 'pymysql', 'motor',
    'subprocess',
    'boto3', 'google', 'azure',
}

MYSTERY_GUEST_FULL_MODULES = {
    'urllib.request',       # HTTP/FTP requests
    'urllib.robotparser',   # robots.txt fetch (does network I/O)
    'http.client',          # low-level HTTP connection
    'http.server',          # HTTP server (listening on a port)
}

MYSTERY_GUEST_FS_CALLS = {
    'listdir', 'scandir', 'remove', 'unlink', 'rmdir', 'makedirs', 'mkdir',
    'rename', 'stat', 'lstat', 'access',
    'read_text', 'read_bytes', 'write_text', 'write_bytes', 'iterdir',
    'glob', 'rglob',
    'rmtree', 'copytree', 'copyfile', 'copy2',
    'mkstemp', 'mkdtemp', 'NamedTemporaryFile', 'TemporaryFile', 'TemporaryDirectory',
    'open',
}

# Numeric literals that are NOT magic numbers.
# 0, 1, -1 are universally context-free; 2/-2 are nearly so (pairs, sign-flips).
EXEMPT_NUMBERS = {0, 0.0, 1, -1, 2, -2}

_SETUP_METHODS = frozenset({
    'setUp', 'setUpClass', 'setUpModule',
    'setup_method', 'setup_function', 'setup',
})


def clean_markdown(text: str) -> str:
    """Strip markdown code-block fences."""
    if not text:
        return text
    text = re.sub(r'```python\s*\n?', '', text)
    text = re.sub(r'```\s*\n?', '', text)
    text = re.sub(r'`([^`]+)`', r'\1', text)
    return text.strip()


def _get_test_functions(tree: ast.Module) -> List[ast.FunctionDef]:
    """
    Return all test_* functions reachable from the module level.

    Covers:
      - Top-level functions:     def test_foo(): ...
      - Async top-level:         async def test_foo(): ...
      - TestCase methods:        class TestFoo(unittest.TestCase): def test_foo(self): ...
      - Async TestCase methods:  async def test_foo(self): ...
      - Nested TestCase classes: class Outer: class Inner: def test_foo(self): ...
    """
    _TEST_FUNC_TYPES = (ast.FunctionDef, ast.AsyncFunctionDef)
    funcs: List[ast.FunctionDef] = []

    def _collect(nodes, depth: int = 0) -> None:
        for node in nodes:
            if isinstance(node, _TEST_FUNC_TYPES) and node.name.startswith('test'):
                funcs.append(node)
            elif isinstance(node, ast.ClassDef) and depth < 3:
                _collect(ast.iter_child_nodes(node), depth + 1)

    _collect(ast.iter_child_nodes(tree))
    return funcs


def _walk_skip_nested(node: ast.AST):
    """Walk AST nodes but do not descend into nested FunctionDef/AsyncFunctionDef."""
    yield node
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        yield from _walk_skip_nested(child)


def detect_assertion_roulette(func: ast.FunctionDef) -> Tuple[bool, str]:
    """Assertion Roulette: >1 assertion and none carry an explanatory message."""
    assert_nodes = [n for n in _walk_skip_nested(func) if isinstance(n, ast.Assert)]
    pytest_has_msg = any(n.msg is not None for n in assert_nodes)

    unittest_nodes = []
    for node in _walk_skip_nested(func):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if not (isinstance(f, ast.Attribute) and f.attr.startswith('assert')):
            continue
        if not (isinstance(f.value, ast.Name) and f.value.id == 'self'):
            continue
        unittest_nodes.append(node)

    def _unittest_has_msg(call: ast.Call) -> bool:
        if any(kw.arg == 'msg' for kw in call.keywords):
            return True
        _RAISES_LIKE = {
            'assertRaises', 'assertRaisesRegex', 'assertRaisesRegexp',
            'assertWarns', 'assertWarnsRegex', 'assertWarnsRegexp',
        }
        if call.func.attr not in _RAISES_LIKE and len(call.args) >= 3:
            return True
        return False

    unittest_has_msg = any(_unittest_has_msg(n) for n in unittest_nodes)

    total = len(assert_nodes) + len(unittest_nodes)
    if total <= 1:
        return False, ""

    has_any_msg = pytest_has_msg or unittest_has_msg
    if not has_any_msg:
        return True, f"{total} assertions ({len(assert_nodes)} assert, {len(unittest_nodes)} unittest), none carry a failure message"
    return False, ""


def detect_eager_test(func: ast.FunctionDef, func_name: str) -> Tuple[bool, str]:
    """Eager Test: the test invokes the function-under-test more than once."""
    if not func_name:
        return False, ""
    call_count = 0
    for node in _walk_skip_nested(func):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id == func_name:
            call_count += 1
        elif isinstance(node.func, ast.Attribute) and node.func.attr == func_name:
            call_count += 1
    if call_count > 1:
        return True, f"'{func_name}' called {call_count} times in one test"
    return False, ""


def detect_mystery_guest(func: ast.FunctionDef, tree: ast.Module) -> Tuple[bool, str]:
    """Mystery Guest: the test uses external resources (files, network, databases)."""
    def _is_guest_import(dotted_name: str) -> bool:
        base = dotted_name.split('.')[0]
        if base in MYSTERY_GUEST_BASE_MODULES:
            return True
        parts = dotted_name.split('.')
        for i in range(1, len(parts) + 1):
            if '.'.join(parts[:i]) in MYSTERY_GUEST_FULL_MODULES:
                return True
        return False

    guest_names: Dict[str, str] = {}
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _is_guest_import(alias.name):
                    local = alias.asname if alias.asname else alias.name.split('.')[0]
                    guest_names[local] = f"uses '{alias.name}'"
        elif isinstance(node, ast.ImportFrom):
            if node.module and _is_guest_import(node.module):
                for alias in node.names:
                    local = alias.asname if alias.asname else alias.name
                    guest_names[local] = f"uses '{node.module}.{alias.name}'"

    if guest_names:
        for node in _walk_skip_nested(func):
            if isinstance(node, ast.Name) and node.id in guest_names:
                return True, guest_names[node.id]
            if (isinstance(node, ast.Attribute)
                    and isinstance(node.value, ast.Name)
                    and node.value.id in guest_names):
                return True, guest_names[node.value.id]

    for node in _walk_skip_nested(func):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if isinstance(f, ast.Name) and f.id in MYSTERY_GUEST_FS_CALLS:
            return True, f"calls {f.id}()"
        if isinstance(f, ast.Attribute) and f.attr in MYSTERY_GUEST_FS_CALLS:
            return True, f"calls .{f.attr}()"

    return False, ""


def _has_magic_number(subtree: ast.AST) -> Optional[str]:
    """Return an evidence string if subtree contains a magic numeric literal."""
    for child in ast.walk(subtree):
        if isinstance(child, ast.Constant):
            val = child.value
            if isinstance(val, bool):
                continue
            if isinstance(val, (int, float)) and val not in EXEMPT_NUMBERS:
                return f"magic number {val!r} in assertion"
    return None


def detect_magic_number_test(func: ast.FunctionDef) -> Tuple[bool, str]:
    """Magic Number Test: an assertion contains a numeric literal whose meaning
    is not self-evident."""
    for dec in func.decorator_list:
        if (isinstance(dec, ast.Call)
                and isinstance(dec.func, ast.Attribute)
                and dec.func.attr == 'parametrize'
                and len(dec.args) >= 2):
            evidence = _has_magic_number(dec.args[1])
            if evidence:
                return True, f"magic number in @parametrize: {evidence}"

    for node in _walk_skip_nested(func):
        if isinstance(node, ast.Assert):
            evidence = _has_magic_number(node.test)
            if evidence:
                return True, evidence

        if (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr.startswith('assert')
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == 'self'):
            for arg in node.args:
                evidence = _has_magic_number(arg)
                if evidence:
                    return True, evidence

    return False, ""


def detect_obscure_test(func: ast.FunctionDef) -> Tuple[bool, str]:
    """Obscure Test: the test is difficult to understand at a glance."""
    def _is_docstring_expr(n: ast.AST) -> bool:
        return (isinstance(n, ast.Expr)
                and isinstance(n.value, ast.Constant)
                and isinstance(n.value.value, str))

    stmt_count = sum(
        1 for n in _walk_skip_nested(func)
        if isinstance(n, ast.stmt) and n is not func and not _is_docstring_expr(n)
    )
    assign_count = sum(
        1 for n in _walk_skip_nested(func)
        if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign))
    )
    if stmt_count > 15:
        return True, f"{stmt_count} statements (threshold: 15)"
    if assign_count > 5:
        return True, f"{assign_count} assignments (threshold: 5)"
    return False, ""


def _is_pytest_fixture(node: ast.FunctionDef) -> bool:
    for dec in node.decorator_list:
        if (
            (isinstance(dec, ast.Name) and dec.id == 'fixture')
            or (isinstance(dec, ast.Attribute) and dec.attr == 'fixture')
            or (isinstance(dec, ast.Call) and (
                (isinstance(dec.func, ast.Name) and dec.func.id == 'fixture')
                or (isinstance(dec.func, ast.Attribute) and dec.func.attr == 'fixture')
            ))
        ):
            return True
    return False


def detect_general_fixture(tree: ast.Module) -> Tuple[bool, str]:
    """General Fixture: setup initialises more objects than any test needs (≥3 assignments)."""
    def _assign_count(node: ast.AST) -> int:
        return sum(1 for n in ast.walk(node) if isinstance(n, (ast.Assign, ast.AnnAssign)))

    def _check_funcdef(node: ast.FunctionDef, label_prefix: str = "") -> Tuple[bool, str]:
        count = _assign_count(node)
        if node.name in _SETUP_METHODS and count >= 3:
            return True, f"{label_prefix}{node.name} has {count} assignments"
        if _is_pytest_fixture(node) and count >= 3:
            return True, f"{label_prefix}fixture '{node.name}' has {count} assignments"
        return False, ""

    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.ClassDef):
            # Class-scoped setup: unittest's setUp/setUpClass/etc., and -- just as
            # common in pytest-style test classes -- @pytest.fixture methods. The
            # latter was previously unchecked entirely when nested inside a class.
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.FunctionDef):
                    found, detail = _check_funcdef(child)
                    if found:
                        return True, detail
        elif isinstance(node, ast.FunctionDef):
            found, detail = _check_funcdef(node)
            if found:
                return True, detail

    return False, ""


def detect_conditional_test_logic(func: ast.FunctionDef) -> Tuple[bool, str]:
    """Conditional Test Logic: control-flow constructs obscure the test's intent."""
    for node in _walk_skip_nested(func):
        if node is func:
            continue
        if isinstance(node, ast.If):
            return True, "contains if statement"
        if isinstance(node, ast.For):
            return True, "contains for loop"
        if isinstance(node, ast.While):
            return True, "contains while loop"
        if isinstance(node, (ast.Try,)):
            return True, "contains try/except"
        if isinstance(node, ast.IfExp):
            return True, "contains conditional expression (ternary)"
    return False, ""


def detect_fragile_test(func: ast.FunctionDef, tree: ast.Module) -> Tuple[bool, str]:
    """Fragile Test: depends on external, time-varying, or random state."""
    has_random_seed = any(
        isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == 'seed'
        and (
            (isinstance(n.func.value, ast.Name)
             and n.func.value.id == 'random')
            or (isinstance(n.func.value, ast.Attribute)
                and n.func.value.attr == 'random')
        )
        for n in _walk_skip_nested(func)
    )

    for node in _walk_skip_nested(func):
        if not isinstance(node, ast.Call):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                _UNIX_FS_PREFIXES = (
                    '/home/', '/root/', '/Users/', '/usr/', '/etc/',
                    '/opt/', '/var/lib/', '/var/log/', '/srv/',
                    '/data/', '/mnt/', '/media/', '/tmp/',
                )
                val = node.value
                is_windows_abs = re.match(r'^[A-Za-z]:\\', val)
                is_unix_fs = any(val.startswith(p) for p in _UNIX_FS_PREFIXES)
                if (is_windows_abs or is_unix_fs) and len(val) > 4:
                    return True, f"hardcoded absolute path: {val[:60]!r}"
            continue

        func_node = node.func
        if not isinstance(func_node, ast.Attribute):
            continue

        attr = func_node.attr

        if attr == 'sleep':
            caller = func_node.value
            if isinstance(caller, ast.Name) and caller.id in {'time', 'asyncio'}:
                return True, f"calls {caller.id}.sleep()"

        _CLOCK_READS = {
            'time', 'perf_counter', 'monotonic', 'process_time', 'thread_time',
            'gmtime', 'localtime', 'mktime', 'strftime', 'ctime',
        }
        if attr in _CLOCK_READS:
            caller = func_node.value
            if isinstance(caller, ast.Name) and caller.id == 'time':
                return True, f"calls time.{attr}() (clock read)"

        if attr in {'uuid4', 'uuid1', 'uuid3', 'uuid5'}:
            caller = func_node.value
            if isinstance(caller, ast.Name) and caller.id == 'uuid':
                return True, f"calls uuid.{attr}() (non-deterministic)"

        if attr == 'getenv':
            caller = func_node.value
            if isinstance(caller, ast.Name) and caller.id == 'os':
                return True, "calls os.getenv() (external environment dependency)"

        if attr in {'now', 'today', 'utcnow'}:
            caller = func_node.value
            if isinstance(caller, ast.Name) and caller.id in {'datetime', 'date'}:
                return True, f"calls {caller.id}.{attr}()"
            if isinstance(caller, ast.Attribute) and caller.attr in {'datetime', 'date'}:
                return True, f"calls {caller.attr}.{attr}()"

        _RANDOM_FUNCS = {'random', 'randint', 'choice', 'shuffle', 'sample', 'uniform',
                         'gauss', 'randrange', 'choices', 'expovariate'}
        if attr in _RANDOM_FUNCS and not has_random_seed:
            caller = func_node.value
            if isinstance(caller, ast.Name) and caller.id == 'random':
                return True, f"calls random.{attr}() without seed"

        if attr in _RANDOM_FUNCS and not has_random_seed:
            caller = func_node.value
            if (isinstance(caller, ast.Attribute)
                    and caller.attr == 'random'
                    and isinstance(caller.value, ast.Name)
                    and caller.value.id in {'np', 'numpy'}):
                return True, f"calls np.random.{attr}() without seed"

    for node in _walk_skip_nested(func):
        if not isinstance(node, ast.Call):
            continue
        if not isinstance(node.func, ast.Name):
            continue
        name = node.func.id
        if name == 'sleep':
            return True, "calls sleep() (from time import sleep)"

    for node in _walk_skip_nested(func):
        if (isinstance(node, ast.Attribute)
                and node.attr == 'environ'
                and isinstance(node.value, ast.Name)
                and node.value.id == 'os'):
            return True, "accesses os.environ (external environment dependency)"

    return False, ""


def detect_unknown_test(func: ast.FunctionDef) -> Tuple[bool, str]:
    """Unknown Test: no assertions at all -- false sense of coverage."""
    assert_count = sum(1 for n in _walk_skip_nested(func) if isinstance(n, ast.Assert))

    all_assert_calls = sum(
        1 for n in _walk_skip_nested(func)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr.startswith('assert')
    )

    pytest_raises_count = 0
    for node in _walk_skip_nested(func):
        if not isinstance(node, ast.With):
            continue
        for item in node.items:
            ctx = item.context_expr
            if not isinstance(ctx, ast.Call):
                continue
            # Match by bare name too, not just the `pytest.`-qualified attribute
            # form: `from pytest import raises; with raises(ValueError): ...` is a
            # real, common assertion and was previously counted as "no assertion",
            # mislabeling genuinely-tested code as the unknown_test smell.
            ctx_name = (ctx.func.attr if isinstance(ctx.func, ast.Attribute)
                       else ctx.func.id if isinstance(ctx.func, ast.Name) else None)
            if ctx_name in {'raises', 'warns', 'deprecated_call'}:
                pytest_raises_count += 1

    fail_count = sum(
        1 for n in _walk_skip_nested(func)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == 'fail'
        and isinstance(n.func.value, ast.Name)
        and n.func.value.id in {'self', 'pytest'}
    )

    if assert_count + all_assert_calls + pytest_raises_count + fail_count == 0:
        return True, "test function contains no assertions"
    return False, ""


def _is_trivial_assert(node: ast.Assert) -> bool:
    """Return True if the assert expression matches a trivially weak pattern."""
    test = node.test

    if isinstance(test, ast.Constant) and isinstance(test.value, bool):
        return True

    if isinstance(test, ast.Name):
        return True

    if (isinstance(test, ast.Call)
            and isinstance(test.func, ast.Name)
            and test.func.id == 'isinstance'):
        return True

    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        op = test.ops[0]
        comp = test.comparators[0]

        if isinstance(op, (ast.Is, ast.IsNot)) and isinstance(comp, ast.Constant) and comp.value is None:
            return True

        if isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(comp, ast.Constant) and comp.value is None:
            return True

        if isinstance(op, ast.Eq):
            if isinstance(comp, (ast.List, ast.Set)) and not comp.elts:
                return True
            if isinstance(comp, ast.Dict) and not comp.keys:
                return True
            if isinstance(comp, ast.Constant) and comp.value == "":
                return True

    return False


def _is_trivial_unittest_call(call: ast.Call) -> bool:
    """Return True if a self.assert*() call is trivially weak."""
    attr = call.func.attr
    if attr in {'assertIsNone', 'assertIsNotNone', 'assertIsInstance'}:
        return True
    if attr in {'assertTrue', 'assertFalse'} and call.args:
        arg = call.args[0]
        if isinstance(arg, ast.Name):
            return True
        if isinstance(arg, ast.Constant) and isinstance(arg.value, bool):
            return True
        if (isinstance(arg, ast.Call)
                and isinstance(arg.func, ast.Name)
                and arg.func.id == 'isinstance'):
            return True
        return False
    return False


def detect_trivial_assertion(func: ast.FunctionDef) -> Tuple[bool, str]:
    """Trivial Assertion: every assertion in the test is trivially weak."""
    assert_nodes = [n for n in _walk_skip_nested(func) if isinstance(n, ast.Assert)]

    unittest_nodes = [
        n for n in _walk_skip_nested(func)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr.startswith('assert')
        and isinstance(n.func.value, ast.Name)
        and n.func.value.id == 'self'
    ]

    total = len(assert_nodes) + len(unittest_nodes)
    if total == 0:
        return False, ""  # unknown_test handles zero-assertion case

    trivial_count = (
        sum(1 for n in assert_nodes if _is_trivial_assert(n))
        + sum(1 for n in unittest_nodes if _is_trivial_unittest_call(n))
    )

    if trivial_count == total:
        return True, f"all {total} assertion(s) are trivially weak (null/type/bool checks)"
    return False, ""


def detect_duplicated_setup(test_funcs: List[ast.FunctionDef]) -> Tuple[bool, str]:
    """Duplicated Setup: multiple test functions share identical top-level setup."""
    if len(test_funcs) < 2:
        return False, ""

    assignment_funcs: Dict[str, List[str]] = defaultdict(list)

    for func in test_funcs:
        seen_in_this_func = set()
        for node in ast.iter_child_nodes(func):
            target = None
            value = None

            if isinstance(node, ast.Assign):
                if len(node.targets) != 1:
                    continue
                target = node.targets[0]
                value = node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                target = node.target
                value = node.value

            if target is None or value is None:
                continue
            if not isinstance(target, (ast.Name, ast.Attribute)):
                continue
            target_name = target.id if isinstance(target, ast.Name) else target.attr
            key = f"{target_name}={ast.dump(value)}"
            if key not in seen_in_this_func:
                seen_in_this_func.add(key)
                assignment_funcs[key].append(func.name)

    duplicates = {k: funcs for k, funcs in assignment_funcs.items() if len(funcs) >= 2}
    if duplicates:
        worst_key = max(duplicates, key=lambda k: len(duplicates[k]))
        target_name = worst_key.split('=')[0]
        count = len(duplicates[worst_key])
        return True, f"'{target_name}' setup repeated identically in {count} test functions"
    return False, ""


def analyze_test_code(test_code: str, func_name: str) -> Tuple[Dict[str, bool], Dict[str, str], bool]:
    """
    Analyse one test-code string for all 8 smells.

    Returns:
        smells      - dict mapping smell name -> bool (True = smell detected)
        details     - dict mapping smell name -> evidence string
        parseable   - False if the code could not be parsed
    """
    smells = {s: False for s in SMELL_NAMES}
    details = {s: "" for s in SMELL_NAMES}

    cleaned = clean_markdown(test_code)
    if not cleaned:
        return smells, details, False

    try:
        tree = ast.parse(cleaned)
    except SyntaxError:
        return smells, details, False

    test_funcs = _get_test_functions(tree)

    for smell_name, detector in [
        ("general_fixture",  lambda: detect_general_fixture(tree)),
        ("duplicated_setup", lambda: detect_duplicated_setup(test_funcs)),
    ]:
        found, detail = detector()
        smells[smell_name] = found
        details[smell_name] = detail

    detectors = [
        ("assertion_roulette",     lambda f: detect_assertion_roulette(f)),
        ("eager_test",             lambda f: detect_eager_test(f, func_name)),
        ("mystery_guest",          lambda f: detect_mystery_guest(f, tree)),
        ("magic_number_test",      lambda f: detect_magic_number_test(f)),
        ("obscure_test",           lambda f: detect_obscure_test(f)),
        ("conditional_test_logic", lambda f: detect_conditional_test_logic(f)),
        ("fragile_test",           lambda f: detect_fragile_test(f, tree)),
        ("unknown_test",           lambda f: detect_unknown_test(f)),
        ("trivial_assertion",      lambda f: detect_trivial_assertion(f)),
    ]

    for func in test_funcs:
        for smell_name, detector in detectors:
            if not smells[smell_name]:
                found, detail = detector(func)
                smells[smell_name] = found
                details[smell_name] = detail

    return smells, details, True
