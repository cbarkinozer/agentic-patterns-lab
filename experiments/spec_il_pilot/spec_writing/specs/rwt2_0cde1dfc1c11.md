Unit: _index_device_tokens() -> None
Class: InfraIndex
Async: no
Purpose: Index device identifiers by their specific lowercase query tokens.

State (attributes of self the method reads or changes):
- self.docs: iterable of mappings - source documents with optional device keys
- self._device_tokens: dict - replaced device-to-token-set index

Dependencies (names from the module the method uses: functions, constants, imported objects):
none

Rules:
- After the call, self._device_tokens contains each distinct truthy device key mapped to its lowercase string and first dot-separated label, retaining only tokens of length at least two.
- When documents have missing or false device values or duplicate device keys, it returns None without adding entries for missing or false values or extra entries for duplicates.
- After the call, self._device_tokens no longer contains entries from the previous index.

Properties (optional, only if true for ALL inputs in the domain):
none

Examples:
1. Given: self.docs = [{"device": "WEB.Example.com"}, {"device": "WEB.Example.com"}]; self._device_tokens = {"old": {"old"}}
   Call: _index_device_tokens()
   Result: None
   Also: self._device_tokens = {"WEB.Example.com": {"web.example.com", "web"}}
2. Given: self.docs = [{}, {"device": None}, {"device": ""}, {"device": 0}]
   Call: _index_device_tokens()
   Result: None
   Also: self._device_tokens = {}
3. Given: self.docs = [{"device": "A"}, {"device": "x.co"}, {"device": 42}]
   Call: _index_device_tokens()
   Result: None
   Also: self._device_tokens = {"A": set(), "x.co": {"x.co"}, 42: {"42"}}
