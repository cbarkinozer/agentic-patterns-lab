from pick_program import TEMPLATES, as_code, schema
import sandbox


def test_every_pick_loads() -> None:
    for name in TEMPLATES:
        choice = {"template": name, "target": "yellow", "avoid": "none", "wall": "grey"}
        code = as_code(choice)
        assert "'yellow'" in code and "target" in schema()["required"]
        assert sandbox.load(f"```python\n{code}\n```")
