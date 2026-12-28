# Prompt for the spec writer (Spec IL pilot, smoke sample)

Give everything below the line to the spec-writing agent (Claude Sonnet). It
needs read access to `inputs/` and write access to `specs/` in this folder. If it
has no file access, paste one input file per message and ask for that one spec
back.

---

You are writing clear behaviour specifications for 30 existing Python methods.
Your specs will be given to a small language model, which must write unit tests
from the spec alone, **without ever seeing the code**. A spec is good when a
careful engineer could write correct, bug-catching tests from it and nothing else.

## Input and output

- Inputs: `inputs/<task_id>.md`, one per task (`inputs/INDEX.txt` lists all 30). Each
  has the unit's name, its class, whether it is async, the short signature and
  docstring a test writer would normally get, and the full reference module.
- Output: write `specs/<task_id>.md` for every task, same `<task_id>`. The file
  contains only the filled-in template below, nothing else.

## The template (fill every section; write "none" where a section is empty)

```text
Unit: <method_name>(<param>: <type>, ...) -> <return type>
Class: <ClassName>
Async: yes | no
Purpose: <one sentence: what it is for>

State (attributes of self the method reads or changes):
- self.<attr>: <type or shape> - <what it means>

Dependencies (names from the module the method uses: functions, constants, imported objects):
- <exact.name>: function | constant | object - <what the method uses it for, and what it returns or contains>

Rules:
- When <condition>, it returns <result>.
- When <condition>, it raises <ExceptionName>.
- When <condition>, it calls <dependency> with <arguments>.
- After the call, self.<attr> is <value> when <condition>.

Properties (optional, only if true for ALL inputs in the domain):
- For any <param> in <domain> [and <param> in <domain>], <statement about the result>.

Examples:
1. Given: <state and dependency setup, or "nothing">
   Call: <method_name>(<param>=<value>, ...)
   Result: <value>            (or)   Raises: <ExceptionName>
   Also: <optional: dependency X was called with ..., or self.<attr> is now ...>
```

## Writing rules

1. **Describe what, never how.** State observable behaviour: inputs, outputs,
   errors, effects on state and dependencies. Do not describe the algorithm, do
   not copy code, do not mention local variables. A reader must not be able to
   reconstruct the implementation line by line.
2. **One behaviour per rule, one sentence each.** Use the rule forms shown
   ("When ..., it returns ..."). Cover every branch the code has, including edge
   and error cases.
3. **Exact names where tests need them:** method name, parameter names, exception
   class names, `self.<attr>` names and dependency names exactly as in the code
   (dotted when the method uses `x.y`). These are the interface, not the
   implementation.
4. **Dependencies:** list every module-level name the method touches that a test
   would have to control: other functions, module constants, imported objects,
   attributes of imported objects. Say what each provides. If an import comes from
   a module that may not exist outside the original repo, still list it: tests will
   replace it.
5. **Examples: 3 to 8 per unit,** concrete values in Python literal syntax
   (`"text"`, `None`, `[1, 2]`, `{"k": 1}`). Describe objects you can't write as a
   literal as "an object with <attr> = <value>" or "an object whose method
   `<m>()` returns <value>". Every rule must be covered by at least one example,
   and every example must follow from the rules.
6. **Follow the code, not the docstring.** If they disagree, the spec describes
   what the code does, plus a line under Rules: `Note: the docstring says ..., the
   code does ...`.
7. **Verify examples if you can run Python:** call the real method with your
   example inputs (replace unavailable imports with `unittest.mock.MagicMock`)
   and check the result. Mark any example you could not run with `(unverified)`
   at the end of its Result line. Never guess a result silently.
8. **Properties only when you are sure** they hold for every input in the stated
   domain. Leave the section as "none" rather than write a doubtful one.
9. Plain English, no markdown inside the template beyond what it shows, no
   commentary outside it.

## A filled-in example (not one of your 30 tasks)

```text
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
- When qty is less than 1, it raises ValueError.
- When a line is added, it calls audit_log with sku and qty.

Properties (optional, only if true for ALL inputs in the domain):
- For any qty in 1..1000, the result equals the previous number of lines plus one.

Examples:
1. Given: self.items = [], self.status = Status.OPEN
   Call: add_item(sku="A", qty=2)
   Result: 1
   Also: self.items is now [("A", 2)]; audit_log was called with "A", 2
2. Given: self.items = [("A", 2)], self.status = Status.OPEN
   Call: add_item(sku="B")
   Result: 2
3. Given: self.items = [], self.status = Status.PAID
   Call: add_item(sku="A")
   Raises: RuntimeError
4. Given: self.items = [], self.status = Status.OPEN
   Call: add_item(sku="A", qty=0)
   Raises: ValueError
```

When all 30 files are written, list any task where you were unsure about a rule
or could not verify an example, with one line each saying why.
