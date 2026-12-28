"""Spec IL: every feature compiled and run through the real sandbox with strict scoring."""

import pytest

from agentic_patterns_lab.evaluation.sandbox import run_generated_test
from agentic_patterns_lab.spec_il import SpecError, as_generation_text, compile_pytest, parse_spec


def run(spec_yaml: str, reference: str, func: str):
    module = compile_pytest(parse_spec(spec_yaml))
    return run_generated_test(as_generation_text(module), reference, func,
                              require_focal_execution=True)


DISCOUNT = """
def apply_discount(price, pct):
    if not 0 <= pct <= 100:
        raise ValueError("pct out of range")
    return price - price * pct // 100
"""
DISCOUNT_SPEC = """
unit: {name: apply_discount}
cases:
  - {name: twenty percent, call: {price: 200, pct: 20}, expect: {returns: 160}}
  - {name: free, call: {price: 99, pct: 100}, expect: {returns: 0}}
  - {name: bad pct, call: {price: 1, pct: 101}, expect: {raises: ValueError}}
  - {name: is int, call: {price: 7, pct: 50}, expect: {satisfies: "isinstance(result, int) and result <= price"}}
properties:
  - name: never above price
    forall: {price: {int: [0, 100000]}, pct: {int: [0, 100]}}
    ensures: "0 <= result <= price"
"""


def test_function_cases_and_property_pass_strictly():
    r = run(DISCOUNT_SPEC, DISCOUNT, "apply_discount")
    assert r.passed, r.stdout_tail
    assert r.tests_total == 5


def test_wrong_expectation_fails():
    bad = DISCOUNT_SPEC.replace("returns: 160", "returns: 180")
    r = run(bad, DISCOUNT, "apply_discount")
    assert not r.passed and r.reason == "test_failed"


def test_property_catches_a_bug():
    buggy = DISCOUNT.replace("// 100", "// 10")
    spec = DISCOUNT_SPEC.split("cases:")[0] + "properties:" + DISCOUNT_SPEC.split("properties:")[1]
    r = run(spec, buggy, "apply_discount")
    assert not r.passed


FETCH = """
import requests

def fetch_title(url):
    resp = requests.get(url, timeout=5)
    if resp.status_code != 200:
        return None
    return resp.json()["title"]
"""
FETCH_SPEC = """
unit: {name: fetch_title}
dependencies:
  - {name: requests.get, returns: {$mock: {status_code: 200, "json()": {title: Hello}}}}
cases:
  - name: ok
    call: {url: "http://x"}
    expect: {returns: Hello}
    calls: [{name: requests.get, with: {args: ["http://x"], kwargs: {timeout: 5}}}]
  - name: not found
    call: {url: "http://y"}
    dependencies: [{name: requests.get, returns: {$mock: {status_code: 404}}}]
    expect: {returns: null}
  - name: network error
    call: {url: "http://z"}
    dependencies: [{name: requests.get, raises: ConnectionError}]
    expect: {raises: ConnectionError}
"""


def test_dependency_fakes_and_call_checks():
    r = run(FETCH_SPEC, FETCH, "fetch_title")
    assert r.passed, r.stdout_tail


ASYNC_REF = """
import asyncio

async def load(key):
    return await store_get(key) or "default"

async def store_get(key):
    await asyncio.sleep(10)
    return None
"""
ASYNC_SPEC = """
unit: {name: load, async: true}
dependencies: [{name: store_get, async: true, returns: "v1"}]
cases:
  - {name: found, call: {key: a}, expect: {returns: v1}}
  - name: missing
    call: {key: b}
    dependencies: [{name: store_get, async: true, returns: null}]
    expect: {returns: default}
"""


def test_async_unit_and_async_dependency():
    r = run(ASYNC_SPEC, ASYNC_REF, "load")
    assert r.passed, r.stdout_tail


INFER = """
import os
from pathlib import Path

class Solution:
    def infer_filename(self):
        if isinstance(self.buffer.filename, (os.PathLike, str)):
            filename = Path(self.buffer.filename)
            if filename.suffix == ".zip":
                return filename.with_suffix("").name
            return filename.name
        return None
"""
INFER_SPEC = """
unit: {name: infer_filename, kind: method, owner: Solution}
state: {buffer: {$mock: {filename: data.csv.zip}}}
cases:
  - {name: zip suffix dropped, call: {}, expect: {returns: data.csv}}
  - name: plain name kept
    call: {}
    expect: {returns: data.csv}
"""


def test_dataset_style_method_with_mocked_state():
    # The benchmark wraps methods in `class Solution`; the sandbox drops import
    # lines naming Solution, so the compiler must reach it without importing.
    spec = INFER_SPEC.replace(
        "  - name: plain name kept\n    call: {}\n    expect: {returns: data.csv}\n", "")
    r = run(spec, INFER, "infer_filename")
    assert r.passed, r.stdout_tail


CART = """
from enum import Enum

class Status(Enum):
    OPEN = "open"
    PAID = "paid"

class Cart:
    def __init__(self, currency="EUR"):
        self.currency = currency
        self.items = []
        self.status = Status.OPEN

    def add(self, sku, qty=1):
        if self.status is not Status.OPEN:
            raise RuntimeError("cart closed")
        self.items.append((sku, qty))
        return len(self.items)
"""


def test_method_state_refs_tuples_and_raises():
    spec = """
unit: {name: add, kind: method, owner: Cart}
state: {items: [], status: {$ref: Status.OPEN}}
cases:
  - name: first item
    call: {sku: A, qty: 2}
    expect: {returns: 1}
    state_after: {items: [{$tuple: [A, 2]}]}
"""
    r = run(spec, CART, "add")
    assert r.passed, r.stdout_tail
    closed = spec.replace("Status.OPEN", "Status.PAID").replace(
        "expect: {returns: 1}\n    state_after: {items: [{$tuple: [A, 2]}]}",
        "expect: {raises: RuntimeError}")
    r = run(closed, CART, "add")
    assert r.passed, r.stdout_tail


def test_method_with_construct_runs_init():
    spec = """
unit: {name: add, kind: method, owner: Cart, construct: {currency: USD}}
cases:
  - {name: first, call: {sku: A}, expect: {returns: 1}, state_after: {currency: USD}}
"""
    r = run(spec, CART, "add")
    assert r.passed, r.stdout_tail


def test_function_named_like_an_import_still_works():
    ref = "def set(xs):\n    return len(xs)\n"
    r = run("unit: {name: set}\ncases: [{name: n, call: {xs: [1, 2]}, expect: {returns: 2}}]",
            ref, "set")
    assert r.passed, r.stdout_tail


@pytest.mark.parametrize(("doc", "fragment"), [
    ("unit: {name: f}", "at least one case"),
    ("unit: {name: f}\ncases: [{name: a, call: {}, expect: {returns: 1, raises: E}}]", "exactly one"),
    ("unit: {name: f}\nproperties: [{forall: {x: {int: [0, 9]}}, ensures: 'open(x)'}]", "unknown name"),
    ("unit: {name: f}\nproperties: [{forall: {x: {int: [0, 9]}}, ensures: 'x.__class__'}]", "dunder"),
    ("unit: {name: f}\nproperties: [{forall: {x: {float: 3}}, ensures: 'True'}]", "[low, high]"),
    ("unit: {name: f, kind: method}\ncases: [{call: {}, expect: {returns: 1}}]", "owner"),
    ("unit: {name: f}\ncases: [{call: {}, expect: {returns: 1}, calls: [{name: g}]}]", "not a declared"),
    ("unit: {name: f}\ncases: [{call: {x: {$weird: 1}}, expect: {returns: 1}}]", "tagged value"),
])
def test_validation_reports_problems(doc, fragment):
    with pytest.raises(SpecError) as info:
        parse_spec(doc)
    assert fragment in str(info.value)


def test_consistency_flags_example_contradicting_property():
    from agentic_patterns_lab.spec_il.consistency import check_consistency
    good = parse_spec(DISCOUNT_SPEC)
    assert check_consistency(good) == []
    # the "10% instead of 20%" translation error: rule says result is 90% of price
    bad = parse_spec(DISCOUNT_SPEC.replace('ensures: "0 <= result <= price"',
                                           'ensures: "result == price - price * pct // 10"'))
    problems = check_consistency(bad)
    assert len(problems) >= 1 and "twenty percent" in problems[0]


def test_per_case_state_overrides_spec_state():
    spec = """
unit: {name: infer_filename, kind: method, owner: Solution}
state: {buffer: {$mock: {filename: data.csv.zip}}}
cases:
  - {name: default state, call: {}, expect: {returns: data.csv}}
  - {name: own state, state: {buffer: {$mock: {filename: x/y.txt}}}, call: {}, expect: {returns: y.txt}}
  - {name: not a path, state: {buffer: {$mock: {filename: 42}}}, call: {}, expect: {returns: null}}
"""
    r = run(spec, INFER, "infer_filename")
    assert r.passed and r.tests_total == 3, r.stdout_tail


def test_value_dependency_replaces_missing_module_constants():
    # L2/L3 tasks import constants from modules the sandbox replaces with mocks;
    # `value:` swaps in a plain value so the unit's real logic runs.
    ref = """
from ..settings import DEFAULT_MODE, MODES, store

class Solution:
    def mode(self, key):
        m = store.modes.get(key)
        return m if m in MODES else DEFAULT_MODE
"""
    spec = """
unit: {name: mode, kind: method, owner: Solution}
dependencies:
  - {name: DEFAULT_MODE, value: off}
  - {name: MODES, value: [on, off]}
  - {name: store.modes, value: {a: on, b: weird}}
cases:
  - {name: stored, call: {key: a}, expect: {returns: on}}
  - {name: invalid falls back, call: {key: b}, expect: {returns: off}}
  - {name: missing falls back, call: {key: z}, expect: {returns: off}}
"""
    r = run(spec, ref, "mode")
    assert r.passed and r.tests_total == 3, r.stdout_tail
    with pytest.raises(SpecError, match="only one of"):
        parse_spec("unit: {name: f}\ndependencies: [{name: X, value: 1, returns: 2}]\n"
                   "cases: [{call: {}, expect: {returns: 1}}]")


# --- v0.1 test doubles -------------------------------------------------------

DOUBLES_REF = """
import io
from fake_vendor import LocalFS, VendorError, HTTPError

def size_of(stream):
    try:
        return stream.fileno() * 10
    except (AttributeError, OSError):
        pos = stream.tell()
        end = stream.seek(0, io.SEEK_END)
        stream.seek(pos)
        return end

def kind(fs):
    return "local" if isinstance(fs, LocalFS) else "remote"

def fetch(client, key):
    try:
        return client.get(key)
    except VendorError as exc:
        raise HTTPError(code=503, detail=str(exc))

def log_and_count(items):
    audit.log(len(items))
    return {i: str(i) for i in items}
"""


def test_obj_has_only_its_attributes_and_new_builds_real_objects():
    spec = """
unit: {name: size_of}
cases:
  - {name: descriptor, call: {stream: {$obj: {"fileno()": 4}}}, expect: {returns: 40}}
  - name: fallback leaves the passed stream where it was
    call: {stream: {$new: {type: io.BytesIO, args: [{$bytes: abcdef}]}}}
    expect: {satisfies: "result == 6 and stream.tell() == 0"}
  - name: method raises with arguments
    call: {stream: {$obj: {"fileno()": {$raises: {type: ValueError, args: [closed]}}}}}
    expect: {raises: ValueError, match: closed}
"""
    r = run(spec, DOUBLES_REF, "size_of")
    assert r.passed and r.tests_total == 3, r.stdout_tail


def test_class_stand_ins_for_uninstalled_modules():
    spec = """
unit: {name: kind}
dependencies: [{name: LocalFS, value: {$class: LocalFS}}]
cases:
  - {name: instance passes isinstance, call: {fs: {$instance: LocalFS}}, expect: {returns: local}}
  - {name: plain object does not, call: {fs: {$obj: {}}}, expect: {returns: remote}}
"""
    assert run(spec, DOUBLES_REF, "kind").passed
    spec2 = """
unit: {name: fetch}
dependencies:
  - {name: VendorError, value: {$class: {name: VendorError, base: Exception}}}
  - {name: HTTPError, value: {$class: {name: HTTPError, base: Exception}}}
cases:
  - name: vendor error becomes http error
    call: {client: {$obj: {"get()": {$raises: {type: VendorError, args: [down]}}}}, key: k}
    expect: {raises: HTTPError}
  - {name: value passes through, call: {client: {$obj: {"get()": 5}}, key: k}, expect: {returns: 5}}
"""
    r = run(spec2, DOUBLES_REF, "fetch")
    assert r.passed and r.tests_total == 2, r.stdout_tail


def test_missing_parent_names_and_int_keys():
    spec = """
unit: {name: log_and_count}
dependencies: [{name: audit.log, returns: null}]
cases:
  - name: int keys
    call: {items: [1, 2]}
    expect: {returns: {1: "1", 2: "2"}}
    calls: [{name: audit.log, with: {args: [2]}}]
"""
    r = run(spec, DOUBLES_REF, "log_and_count")
    assert r.passed, r.stdout_tail


def test_raises_tag_only_in_method_slots():
    with pytest.raises(SpecError, match=r"\$raises only goes on"):
        parse_spec("unit: {name: f}\ncases: [{call: {x: {$raises: ValueError}}, expect: {returns: 1}}]")
    with pytest.raises(SpecError, match="only with raises"):
        parse_spec("unit: {name: f}\ncases: [{call: {}, expect: {returns: 1, match: x}}]")


SHARED_REF = """
class Solution:
    def close(self):
        if self.wrapped:
            self.handle.flush()
            self.handles.remove(self.handle)
        for h in self.handles:
            h.close()
        self.handles = []
        print(f"closed {self.count()}")

    def health(self):
        from .services.health import collect
        return collect(self.root)
"""


def test_vars_share_objects_stdout_call_return_and_self():
    spec = """
unit: {name: close, kind: method, owner: Solution}
cases:
  - name: wrapper removed by identity, others closed, message printed
    vars: {w: {$mock: {}}, h: {$mock: {}}}
    state: {wrapped: true, handle: {$var: w}, handles: [{$var: w}, {$var: h}], count: {$mock: {"()": 2}}}
    call: {}
    expect: {satisfies: "w.flush.call_count == 1 and w.close.call_count == 0 and h.close.call_count == 1 and self.handles == []"}
    stdout: "closed 2\\n"
"""
    r = run(spec, SHARED_REF, "close")
    assert r.passed, r.stdout_tail


def test_lazy_relative_import_is_patched_in_its_module():
    spec = """
unit: {name: health, kind: method, owner: Solution}
dependencies: [{name: collect, module: ".services.health", returns: ok}]
cases:
  - name: lazy import resolved to the fake
    state: {root: /r}
    call: {}
    expect: {returns: ok}
    calls: [{name: collect, with: {args: [/r]}}]
"""
    r = run(spec, SHARED_REF, "health")
    assert r.passed, r.stdout_tail
    with pytest.raises(SpecError, match="dunder attribute"):
        parse_spec("unit: {name: f}\ncases: [{call: {x: 1}, expect: {satisfies: 'x.__class__ is int'}}]")
