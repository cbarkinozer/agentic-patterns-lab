Unit: _render_config_health() -> Any
Class: DoctorScreen
Async: no
Purpose: Render configuration health warnings as styled text.

State (attributes of self the method reads or changes):
- self._workspace_root: object - optional workspace path passed as str when truthy

Dependencies (names from the module the method uses: functions, constants, imported objects):
- src.services.config_health.collect_config_warnings: function - imported on each call and called with workspace string or None; returns warnings with message()
- Text: object - rich text result with styles and append support

Rules:
- When importing or calling collect_config_warnings raises Exception, it returns Text("check failed", style="dim").
- When collect_config_warnings returns a false value, it returns Text("all config files OK", style="green").
- When warnings exist, it returns Text containing "⚠ " followed by each warning.message(), separated by single newlines, with each warning text styled yellow.
- When called successfully, it calls collect_config_warnings with str(self._workspace_root) if truthy and None otherwise.
- When warning.message raises after collection succeeds, it raises that exception.

Properties (optional, only if true for ALL inputs in the domain):
none

Examples:
1. Given: self._workspace_root = None; collector returns []
   Call: _render_config_health()
   Result: Text("all config files OK", style="green")
2. Given: self._workspace_root = Path("/repo"); collector returns two warnings whose message() returns "bad" and "ignored"
   Call: _render_config_health()
   Result: Text with plain="⚠ bad\n⚠ ignored" and yellow warning spans
3. Given: self._workspace_root = ""; collector raises RuntimeError
   Call: _render_config_health()
   Result: Text("check failed", style="dim")
4. Given: self._workspace_root = None; one warning.message raises ValueError("message")
   Call: _render_config_health()
   Raises: ValueError
