Unit: print_algo_params(function_parameters: dict) -> None
Class: Solution
Async: no
Purpose: Print algorithm parameters while hiding array and list contents.

State (attributes of self the method reads or changes):
none

Dependencies (names from the module the method uses: functions, constants, imported objects):
- np.ndarray: object - array type whose contents are hidden

Rules:
- When a parameter value is an np.ndarray or list, it returns None after printing "- <key> : np.ndarray or list (not shown)" for that entry.
- When a parameter value is neither array nor list, it returns None after printing "- <key> : <value>" using its string representation.
- When function_parameters is empty, it returns None without printing anything.
- When multiple parameters exist, it returns None after printing one newline-terminated line per entry in mapping order.

Properties (optional, only if true for ALL inputs in the domain):
none

Examples:
1. Given: nothing
   Call: print_algo_params(function_parameters={"xs": [1, 2], "n": 3})
   Result: None
   Also: stdout = "- xs : np.ndarray or list (not shown)\n- n : 3\n"
2. Given: array is an np.ndarray containing [1]
   Call: print_algo_params(function_parameters={"a": array})
   Result: None
   Also: stdout = "- a : np.ndarray or list (not shown)\n"
3. Given: nothing
   Call: print_algo_params(function_parameters={})
   Result: None
