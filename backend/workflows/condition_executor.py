
import json
import math

from workflows.data_mapper import normalize_input


def compare_condition(config, previous):

    field = config.get("field", "")
    operator = config.get("operator", "equals")
    expected = config.get("value", "")

    actual = previous if field == "answer" else normalize_input(previous)

    for key in field.split(".") if field else []:

        if isinstance(actual, dict) and key in actual:
            actual = actual[key]
        elif isinstance(actual, list) and key.isdigit() and int(key) < len(actual):
            actual = actual[int(key)]
        else:
            raise ValueError("Condition field not found: " + key)

    if isinstance(expected, str):
        try:
            expected = json.loads(expected)
        except ValueError:
            pass

    if operator == "equals":
        matched = actual == expected

    elif operator == "not_equals":
        matched = actual != expected

    elif operator == "contains":
        if isinstance(actual, str):
            matched = str(expected) in actual
        elif isinstance(actual, list):
            matched = expected in actual
        else:
            raise ValueError("Contains requires a string or list.")

    elif operator in ("greater_than", "less_than"):

        if isinstance(actual, bool) or isinstance(expected, bool):
            raise ValueError("Numeric comparison requires numbers.")

        a = float(actual)
        b = float(expected)

        if not math.isfinite(a) or not math.isfinite(b):
            raise ValueError("Invalid comparison number.")

        matched = a > b if operator == "greater_than" else a < b

    elif operator == "is_empty":
        matched = actual is None or actual in ("", [], {})

    else:
        raise ValueError("Unsupported condition operator.")

    return {
        **previous,
        "condition": bool(matched),
        "branch": "true" if matched else "false"
    }
