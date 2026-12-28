Unit: _load_config() -> object
Class: Wordlists
Async: no
Purpose: Load JSON wordlist configuration or fall back to defaults on missing or invalid JSON.

State (attributes of self the method reads or changes):
- self._get_defaults: callable - supplies fallback configuration

Dependencies (names from the module the method uses: functions, constants, imported objects):
- Path: object - locates wordlists.json two directory levels above __file__
- __file__: constant - module source path
- open: function - opens that configuration path in default text read mode
- json.load: function - parses and returns any JSON value
- json.JSONDecodeError: object - caught parse error type
- get_app_logger: function - supplies an object with warning(message)

Rules:
- When wordlists.json at Path(__file__).parent.parent is valid JSON, it returns json.load output unchanged.
- When opening or parsing raises FileNotFoundError, it calls get_app_logger().warning with "Wordlists file <path> not found, using default values" and returns self._get_defaults().
- When parsing raises json.JSONDecodeError, it calls get_app_logger().warning with "Invalid JSON in <path>: <error>" and returns self._get_defaults().
- When another exception occurs, it raises that exception without falling back.

Properties (optional, only if true for ALL inputs in the domain):
none

Examples:
1. Given: __file__ = "/repo/tools/module.py"; open supplies "[1, 2]"
   Call: _load_config()
   Result: [1, 2]
2. Given: __file__ = "/repo/tools/module.py"; open raises FileNotFoundError; defaults = {"a": []}
   Call: _load_config()
   Result: {"a": []}
   Also: warning = "Wordlists file /repo/wordlists.json not found, using default values"
3. Given: open supplies "{"; defaults = {}
   Call: _load_config()
   Result: {}
   Also: warning starts with "Invalid JSON in /repo/wordlists.json: "
4. Given: open raises PermissionError
   Call: _load_config()
   Raises: PermissionError
