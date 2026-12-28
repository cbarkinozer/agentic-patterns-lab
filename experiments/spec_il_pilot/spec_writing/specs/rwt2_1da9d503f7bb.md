Unit: is_sdk_control_response(value: object) -> bool
Class: Solution
Async: no
Purpose: Recognize dictionaries that carry SDK control responses.

State (attributes of self the method reads or changes):
none

Dependencies (names from the module the method uses: functions, constants, imported objects):
none

Rules:
- When value is a dict with type equal to "control_response" and a response key, it returns True regardless of the response value.
- When value is not a dict, has a different or missing type, or lacks response, it returns False.

Properties (optional, only if true for ALL inputs in the domain):
none

Examples:
1. Given: nothing
   Call: is_sdk_control_response(value={"type": "control_response", "response": None})
   Result: True
2. Given: nothing
   Call: is_sdk_control_response(value={"type": "control_response"})
   Result: False
3. Given: nothing
   Call: is_sdk_control_response(value={"type": "other", "response": {}})
   Result: False
4. Given: nothing
   Call: is_sdk_control_response(value=[])
   Result: False
