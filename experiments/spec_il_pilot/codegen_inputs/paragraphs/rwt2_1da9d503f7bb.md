Please write the method `is_sdk_control_response(value: object) -> bool` of the class `Solution`. Its purpose: recognize dictionaries that carry SDK control responses.

When value is a dict with type equal to "control_response" and a response key, it returns True regardless of the response value. When value is not a dict, has a different or missing type, or lacks response, it returns False.

For example: With no setup, the call `is_sdk_control_response(value={"type": "control_response", "response": None})` returns True. With no setup, the call `is_sdk_control_response(value={"type": "control_response"})` returns False. With no setup, the call `is_sdk_control_response(value={"type": "other", "response": {}})` returns False. With no setup, the call `is_sdk_control_response(value=[])` returns False.
