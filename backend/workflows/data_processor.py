
import json

from workflows.data_mapper import (
    normalize_input,
    map_parameters
)

from workflows.condition_executor import compare_condition


DATA_NODES = {
    "merge", "switch", "filter",
    "edit_fields", "json_parser", "sort"
}


def get_items(previous):
    data = normalize_input(previous)

    if isinstance(data, list):
        return data

    return [data]


def parse_json(previous):
    value = normalize_input(previous)

    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            raise ValueError("Invalid JSON input.")

    return {"answer": value}


def filter_items(config, previous):
    items = get_items(previous)
    selected = []

    for item in items:
        result = compare_condition(
            config, {"answer": item}
        )

        if result["condition"]:
            selected.append(item)

    return {
        "answer": selected,
        "input_count": len(items),
        "output_count": len(selected)
    }


def edit_fields(config, previous):
    data = normalize_input(previous)

    updates = config.get("fields", {})
    remove = config.get("remove_fields", [])

    if not isinstance(updates, dict):
        raise ValueError("Fields must be a JSON object.")

    if not isinstance(remove, list):
        raise ValueError("Remove fields must be a JSON array.")

    def edit(item):
        if not isinstance(item, dict):
            raise ValueError("Edit Fields requires JSON objects.")

        result = dict(item)

        mapped = map_parameters(
            updates, {"answer": item}
        )

        result.update(mapped)

        for key in remove:
            if not isinstance(key, str):
                raise ValueError("Invalid field name.")

            result.pop(key, None)

        return result

    if isinstance(data, list):
        return {"answer": [edit(item) for item in data]}

    return {"answer": edit(data)}


def sort_items(config, previous):
    items = get_items(previous)
    field = config.get("field", "")
    direction = config.get("direction", "asc")

    if direction not in ("asc", "desc"):
        raise ValueError("Invalid sort direction.")

    def sort_key(item):
        value = item

        for key in field.split(".") if field else []:
            if not isinstance(value, dict) or key not in value:
                raise ValueError("Sort field not found: " + key)

            value = value[key]

        if isinstance(value, bool) or not isinstance(
            value, (int, float, str)
        ):
            raise ValueError("Sort requires numbers or strings.")

        return value

    try:
        result = sorted(
            items,
            key=sort_key,
            reverse=direction == "desc"
        )
    except TypeError:
        raise ValueError("Sort fields must have compatible types.")

    return {"answer": result}


def merge_inputs(inputs):
    merged = []

    for output in inputs:
        value = normalize_input(output)

        if isinstance(value, list):
            merged.extend(value)
        else:
            merged.append(value)

    return {
        "answer": merged,
        "input_count": len(inputs),
        "output_count": len(merged)
    }


def switch_branch(config, previous):
    rules = config.get("rules", [])

    if not isinstance(rules, list) or len(rules) > 10:
        raise ValueError("Maximum 10 switch rules.")

    for index, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise ValueError("Invalid switch rule.")

        result = compare_condition(rule, previous)

        if result["condition"]:
            return {
                **previous,
                "branch": "case_" + str(index)
            }

    return {
        **previous,
        "branch": "default"
    }


def execute_data_node(kind, config, previous):
    if kind == "json_parser":
        return parse_json(previous)

    if kind == "filter":
        return filter_items(config, previous)

    if kind == "edit_fields":
        return edit_fields(config, previous)

    if kind == "sort":
        return sort_items(config, previous)

    if kind == "switch":
        return switch_branch(config, previous)

    if kind == "merge":
        if not isinstance(previous, list):
            raise ValueError("Merge requires multiple input outputs.")

        return merge_inputs(previous)

    raise ValueError("Unsupported data processing node.")
