# Prompt for the spec agent, round 2: paragraph requests + hidden tests

Give everything below the line to the same agent that wrote `spec_writing/specs/`.
It needs read access to `spec_writing/inputs/`, `spec_writing/specs/`, the repo's
`src/agentic_patterns_lab/spec_il/schema.py` (top docstring) and
`experiments/spec_il_pilot/oracle_il/` (examples), write access to
`codegen_inputs/paragraphs/` and `codegen_inputs/hidden/`, and it must be able to run
one shell command from the repository root.

---

You wrote 30 template behaviour specs in `spec_writing/specs/`. They will now be
used for a code-generation experiment: a small model writes each method from a
request, and the method is graded by hidden tests it never sees. For every task
`<task_id>` write two files.

## 1. `paragraphs/<task_id>.md`: the same request as a plain paragraph

Rewrite `specs/<task_id>.md` the way a developer would ask a colleague in a chat
message: one to three plain paragraphs, no headings, no bullet points, no template
labels, no code blocks. It must carry **exactly the same information** as the
template spec: the method signature (written inline, e.g. "add a method
`add_item(self, sku, qty=1)` to `Cart`"), every rule, every named dependency and
state attribute, and every example (woven into the prose, e.g. "for instance, with
an empty open cart, `add_item("A", 2)` returns 1"). Do not add facts, do not drop
any, do not reorder them into a list. The experiment compares FORM, so content
must match.

## 2. `hidden/<task_id>.yaml`: hidden tests in Spec IL

Write Spec IL (format: the top docstring of `src/agentic_patterns_lab/spec_il/schema.py`
and the reference at the end of this prompt; 13 worked examples in
`experiments/spec_il_pilot/oracle_il/`) that tests the reference method in
`inputs/<task_id>.md`. Rules:

1. **Use different values from the spec's examples.** These tests are held out: a
   model that copied the examples into an `if` chain must fail them.
2. **Cover every rule in the spec,** 5 to 10 cases; add a property only if it truly
   holds for every input in its domain.
3. **Test only what the spec states.** Use only the names, parameters, state
   attributes, dependencies and behaviours the spec gives. If a check would require
   knowing something the spec leaves open (for example HOW a dependency is called,
   such as a query chain, or the exact text of a message the spec doesn't quote),
   leave that check out: a correct implementation written from the spec must pass
   every hidden test. List such gaps in the note below.
4. **Verify:** from the repository root run
   `PYTHONPATH=src uv run python scripts/score_oracle_il.py experiments/spec_il_pilot/codegen_inputs/hidden -v`
   Every task must show `pass`. Then raise the `mutants=` number where you can by
   adding cases (stronger hidden tests separate good code from lucky code), within
   rule 3.

When done, write `codegen_inputs/NOTES.md`: per task, the final `mutants=` score,
and any spec gaps from rule 3 (one line each).

## Spec IL reference

```text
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
```

If the IL cannot express a check you need, say so in NOTES.md instead of working
around it; don't edit the compiler.
