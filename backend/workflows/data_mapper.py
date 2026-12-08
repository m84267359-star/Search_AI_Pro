
import json
import re

EXPRESSION = re.compile(
    r"\{\{\s*input((?:\.[a-zA-Z0-9_]+)*)\s*\}\}"
)


def normalize_input(output):
    value = output.get("answer", output)

    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value

    return value


def resolve_path(data, path):
    value = data

    for key in path.strip(".").split(".") if path else []:
        if isinstance(value, dict) and key in value:
            value = value[key]

        elif isinstance(value, list) and key.isdigit():
            index = int(key)

            if index >= len(value):
                raise ValueError("Input index not found.")

            value = value[index]

        else:
            raise ValueError("Input field not found: " + key)

    return value


def resolve_value(value, data):
    if isinstance(value, dict):
        return {
            key: resolve_value(item, data)
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [
            resolve_value(item, data)
            for item in value
        ]

    if not isinstance(value, str):
        return value

    match = EXPRESSION.fullmatch(value)

    if match:
        return resolve_path(data, match.group(1))

    def substitute(match):
        result = resolve_path(data, match.group(1))

        if isinstance(result, str):
            return result

        return json.dumps(result, ensure_ascii=False)

    return EXPRESSION.sub(substitute, value)


def map_parameters(parameters, previous):
    data = normalize_input(previous)
    return resolve_value(parameters, data)
