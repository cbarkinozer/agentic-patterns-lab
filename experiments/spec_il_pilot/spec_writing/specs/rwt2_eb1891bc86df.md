Unit: validate_shape_expression(shape_expression: ShapeExpression | tuple[str, ...] | Any) -> str
Class: Solution
Async: no
Purpose: Validate a shape string using the configured expression pattern and optional tuple normalization.

State (attributes of self the method reads or changes):
none

Dependencies (names from the module the method uses: functions, constants, imported objects):
- _normalize_tuple: function - converts tuple input to the string to validate and return
- _REGEX_SHAPE_EXPRESSION: constant - validation pattern, absent from the supplied module
- re.match: function - tests the pattern against a quote-stripped string
- Any: object - typing.Any identity sentinel, although string replacement happens first
- InvalidShapeError: object - invalid expression exception

Rules:
- When shape_expression is a tuple, it calls _normalize_tuple with that tuple and validates the returned value.
- When the quote-stripped string matches _REGEX_SHAPE_EXPRESSION, it returns the original string or tuple-normalization result with quotes preserved.
- When the quote-stripped string does not match, it raises InvalidShapeError with "'<expression>' is not a valid shape expression." using the expression before quote removal.
- When shape_expression lacks replace, including None, integers and typing.Any, it raises AttributeError before pattern validation.

Properties (optional, only if true for ALL inputs in the domain):
none

Examples:
1. Given: _REGEX_SHAPE_EXPRESSION = "[0-9]+$"
   Call: validate_shape_expression(shape_expression="'12'")
   Result: "'12'"
2. Given: _normalize_tuple(("2", "3")) returns "2, 3"; pattern = ".*"
   Call: validate_shape_expression(shape_expression=("2", "3"))
   Result: "2, 3"
3. Given: pattern = "[0-9]+$"
   Call: validate_shape_expression(shape_expression="bad")
   Raises: InvalidShapeError
4. Given: shape_expression is typing.Any
   Call: validate_shape_expression(shape_expression=Any)
   Raises: AttributeError
