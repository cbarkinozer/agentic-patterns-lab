"""Prompts for the spec-first arms (Spec IL pilot).

Arms (all single-shot, no execution against the reference implementation, since a
spec-first workflow has no implementation yet):
  S0h  tier-A card (signature + docstring) -> pytest module       [harness line added]
  S1   template spec                        -> pytest module       [harness line added]
  S2   template spec                        -> Spec IL -> deterministic compiler -> pytest

S0h and S1 get HARNESS_LINE: the two facts the S2 compiler knows about the sandbox
(the module under test is `_reference`; a method's instance is `<name>.__self__`).
Without it, part of any S1-vs-S2 gap would be harness trivia, not the IL. S0h vs the
existing p00cc run measures that line alone.
"""

from __future__ import annotations

from agentic_patterns_lab.patterns.single_shot.run import PROMPT_PREFIX

HARNESS_LINE = (
    "The module that defines it is importable as `_reference`: to replace one of its "
    "dependencies, patch it there, e.g. `mock.patch('_reference.<name>', ...)` or "
    "`mock.patch.object(_reference.<obj>, '<attr>', ...)`. If it is a method, the "
    "instance it is bound to is `<name>.__self__`: set the instance attributes a test "
    "needs on that object, and restore or reset them so tests stay independent. "
)


def write_tests_prompt(context: str) -> str:
    """S0h / S1: the P00 prompt (call contract as configured) plus HARNESS_LINE."""
    head, _, tail = PROMPT_PREFIX.partition("Only output the final code")
    return head + HARNESS_LINE + "Only output the final code" + tail + context


IL_REFERENCE = """\
Spec IL is YAML with these keys (omit what you don't need):

unit:
  name: <method or function name>
  kind: method | function
  owner: <class name>            # methods only
  async: true | false
state:                           # methods only: attributes of self before the call
  <attr>: <value>
dependencies:                    # module-level names the unit uses, replaced in every case
  - {name: <dotted.name>, returns: <value>}     # a callable fake that returns <value>
  - {name: <dotted.name>, raises: <Exception>}  # a callable fake that raises
  - {name: <dotted.name>, raises: {type: <Exception>, args: [<message>]}}
  - {name: <dotted.name>, side_effect: [<v1>, <v2>]}  # successive return values
  - {name: <dotted.name>, value: <value>}       # a constant or object replaced by <value>
  - {name: <dotted.name>, async: true, returns: <value>}  # an async callable fake
cases:
  - name: <short description>
    state: {<attr>: <value>}               # optional, overrides state for this case
    dependencies: [<as above>]             # optional, overrides by name for this case
    call: {<param>: <value>}               # keyword arguments; {} for none
    expect: {returns: <value>}             # or {raises: <ExceptionName>, match: "<message text>"}
                                           # or {returns_approx: <number>}
                                           # or {satisfies: "<expression using result and params>"}
    calls: [{name: <dependency>, called: true, with: {args: [<v>], kwargs: {<k>: <v>}}}]  # optional
    state_after: {<attr>: <value>}         # optional, methods only
properties:                                # optional; only rules true for every input
  - name: <short description>
    forall: {<param>: <strategy>}
    requires: "<expression>"               # optional assumption
    ensures: "<expression using result and params>"

Values: YAML scalars, lists and mappings, plus
  {$tuple: [..]}  {$set: [..]}  {$bytes: "..."}
  {$obj: {<attr>: <value>, "<method>()": <return value>}}    # object with ONLY these attributes
  {$mock: {<attr>: <value>, "<method>()": <return value>}}   # mock: any other attribute exists too
  {"<method>()": {$raises: <Exception>}}                      # inside $obj/$mock: the method raises
  {$amock: {"<method>()": <return value>}}                   # object whose methods are async (await)
  {$new: {type: io.BytesIO, args: [..]}}                      # a real object, e.g. pathlib.Path
  {$instance: <ClassName>}                                    # passes isinstance(x, ClassName)
  {$ref: <Name.MEMBER>}                                       # a name from the module, e.g. an enum member
  A class or exception from a module that may not be installed: give it a stand-in first,
  - {name: <ClassName>, value: {$class: {name: <ClassName>, base: Exception}}}   # or base: object
Strategies: {int: [lo, hi]} {int: null} {float: [lo, hi]} {text: {max: 20}} {bool: null}
  {none: null} {just: <value>} {one_of: [<values>]} {any_of: [int, text, none]}
  {list: {of: <strategy>, max: 10}} {dict_of: {keys: <strategy>, values: <strategy>}}
Expressions: Python syntax over the parameters, `result` and len abs min max sum all any
  sorted set list tuple dict str int float bool isinstance round type. No other names.
"""

IL_EXAMPLE_SPEC = """\
Unit: add_item(sku: str, qty: int = 1) -> int
Class: Cart
Async: no
Purpose: Add a product line to an open cart and report how many lines the cart has.

State (attributes of self the method reads or changes):
- self.items: list of (sku, qty) tuples - the cart's lines, in insertion order
- self.status: Status - OPEN while the cart can be changed

Dependencies (names from the module the method uses: functions, constants, imported objects):
- Status: constant - enum with members OPEN and PAID
- audit_log: function - called once per added line with the sku and qty; its return value is ignored

Rules:
- When self.status is Status.OPEN, it appends (sku, qty) to self.items and returns the new number of lines.
- When self.status is not Status.OPEN, it raises RuntimeError and self.items is unchanged.
- When a line is added, it calls audit_log with sku and qty.

Properties (optional, only if true for ALL inputs in the domain):
- none

Examples:
1. Given: self.items = [], self.status = Status.OPEN
   Call: add_item(sku="A", qty=2)
   Result: 1
   Also: self.items is now [("A", 2)]; audit_log was called with "A", 2
2. Given: self.items = [], self.status = Status.PAID
   Call: add_item(sku="A")
   Raises: RuntimeError
"""

IL_EXAMPLE_IL = """\
unit: {name: add_item, kind: method, owner: Cart}
state: {items: [], status: {$ref: Status.OPEN}}
dependencies:
  - {name: audit_log, returns: null}
cases:
  - name: first line added
    call: {sku: A, qty: 2}
    expect: {returns: 1}
    calls: [{name: audit_log, with: {args: [A, 2]}}]
    state_after: {items: [{$tuple: [A, 2]}]}
  - name: paid cart rejects items
    state: {status: {$ref: Status.PAID}}
    call: {sku: A}
    expect: {raises: RuntimeError}
"""


def il_prompt(spec_text: str) -> str:
    """S2: translate a template spec into Spec IL."""
    return (
        "Translate the behaviour specification below into Spec IL, a YAML format from "
        "which unit tests are generated automatically. Encode every rule and every "
        "example as a case (use the examples' exact values), and add properties only "
        "for rules the spec states for all inputs. Use the exact names from the spec. "
        "Only output the YAML in a single fenced yaml block.\n\n"
        f"{IL_REFERENCE}\n"
        "Example specification:\n"
        f"```text\n{IL_EXAMPLE_SPEC}```\n"
        "Its Spec IL:\n"
        f"```yaml\n{IL_EXAMPLE_IL}```\n\n"
        "Specification to translate:\n"
        f"```text\n{spec_text.strip()}\n```\n"
    )


def il_repair_prompt(spec_text: str, previous: str, problems: list[str]) -> str:
    """S2 with validation feedback (no execution): fix the IL the validator rejected."""
    listed = "\n".join(f"- {p}" for p in problems[:20])
    return (
        il_prompt(spec_text)
        + f"\nYour previous answer:\n```yaml\n{previous.strip()}\n```\n"
        + f"The Spec IL validator rejected it:\n{listed}\n\n"
        + "Output the corrected YAML in a single fenced yaml block.\n"
    )
