Unit: save(filename: str | os.PathLike) -> None
Class: Saveable
Async: no
Purpose: Persist selected object attributes in a compressed NumPy archive.

State (attributes of self the method reads or changes):
- self._saved_attributes: iterable of str - names eligible for saving
- self.<selected name>: object - present attributes included in the archive

Dependencies (names from the module the method uses: functions, constants, imported objects):
- np.ndarray: object - values of this type do not receive an item marker
- np.savez_compressed: function - writes the filename and archive keyword entries
- version: function - version("vip_hci") provides _vip_version

Rules:
- When self._saved_attributes is missing, it raises RuntimeError with "_saved_attributes not found for class <class name>".
- When self._saved_attributes is empty, it returns None without writing an archive.
- When self._saved_attributes has entries, it calls np.savez_compressed once per entry with filename, _vip_version=version("vip_hci"), _vip_object equal to the runtime class name, and all eligible values accumulated through that entry.
- When a selected attribute exists and is not an np.ndarray, it calls np.savez_compressed with an additional "_item_<attribute>" entry equal to True.
- When a selected attribute is absent, it returns None after still making that entry's save call without adding the missing attribute.
- When a dependency raises, it raises that exception without undoing earlier archive writes.

Properties (optional, only if true for ALL inputs in the domain):
none

Examples:
1. Given: self._saved_attributes is missing
   Call: save(filename="x.npz")
   Raises: RuntimeError
2. Given: self._saved_attributes = []
   Call: save(filename="x.npz")
   Result: None
   Also: np.savez_compressed not called
3. Given: self._saved_attributes = ["a", "missing", "b"]; self.a = 2; self.b is np.ndarray([3]); version("vip_hci") = "1.2"
   Call: save(filename="x.npz")
   Result: None
   Also: three save calls; first two contain a=2, _item_a=True; last also contains b without _item_b; all have _vip_version="1.2", _vip_object="Saveable"
4. Given: self._saved_attributes = ["a"]; self.a = 2; save dependency raises OSError
   Call: save(filename="x.npz")
   Raises: OSError
