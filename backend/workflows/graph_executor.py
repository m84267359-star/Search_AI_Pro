
from collections import deque

# NEXUS_DATA_NODES_V1
from workflows.data_processor import DATA_NODES
from workflows.job_node_executor import JOB_NODES

SUPPORTED = {"trigger", "mcp", "condition", "end", "agent", "search", "pdf", "email", "telegram", "human_approval"} | DATA_NODES | JOB_NODES


def switch_ports(config):
    rules = config.get("rules", [])
    if not isinstance(rules, list) or len(rules) > 10:
        raise ValueError("Switch requires an array of up to 10 rules.")
    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError("Switch rule must be an object.")
        if rule.get("operator", "equals") not in (
            "equals", "not_equals", "contains", "greater_than", "less_than", "is_empty"
        ):
            raise ValueError("Invalid Switch operator.")
        if not isinstance(rule.get("field", ""), str):
            raise ValueError("Switch rule field must be text.")
    return {"default", *[f"case_{i}" for i in range(len(rules))]}



def build_graph(workflow):
    nodes = workflow["nodes"]
    edges = workflow["edges"]

    if not 2 <= len(nodes) <= 50:
        raise ValueError("Workflow requires 2 to 50 nodes.")

    lookup = {n["id"]: n for n in nodes}

    if len(lookup) != len(nodes):
        raise ValueError("Duplicate node IDs.")

    incoming = {nid: [] for nid in lookup}
    outgoing = {nid: [] for nid in lookup}

    triggers = [
        n for n in nodes
        if n["node_type"] == "trigger"
    ]

    if len(triggers) != 1:
        raise ValueError("Exactly one Manual Trigger is required.")

    if not any(n["node_type"] == "end" for n in nodes):
        raise ValueError("Add at least one End Workflow node.")

    for node in nodes:
        if node["node_type"] not in SUPPORTED:
            raise ValueError(
                "Execution not enabled for: " + node["label"]
            )

    for edge in edges:
        source = edge["source_node"]
        target = edge["target_node"]
        branch = edge.get("condition_value", "")

        if source not in lookup or target not in lookup:
            raise ValueError("Invalid connection.")

        if source == target:
            raise ValueError("Self connections are not allowed.")

        if lookup[source]["node_type"] == "condition":
            if branch not in ("true", "false"):
                raise ValueError("Condition requires True or False output.")
        elif lookup[source]["node_type"] == "switch":
            if branch not in switch_ports(lookup[source]["config"]):
                raise ValueError("Invalid Switch output; reconnect changed rules.")
        elif branch:
            raise ValueError("Invalid conditional connection.")

        outgoing[source].append(edge)
        incoming[target].append(edge)

    root = triggers[0]["id"]

    if incoming[root]:
        raise ValueError("Manual Trigger cannot have incoming connections.")

    for nid, node in lookup.items():

        if nid != root and not incoming[nid]:
            raise ValueError("Disconnected node: " + node["label"])

        if node["node_type"] == "merge":
            if len({e["source_node"] for e in incoming[nid]}) < 2:
                raise ValueError("Merge requires at least two distinct connected source nodes.")
        elif len(incoming[nid]) > 1:
            raise ValueError("Multiple incoming connections require a Merge node.")

        if node["node_type"] == "end":
            if outgoing[nid]:
                raise ValueError("End nodes cannot have outgoing connections.")

        elif not outgoing[nid]:
            raise ValueError("Connect the output of: " + node["label"])

        if node["node_type"] == "condition":
            branches = {
                e["condition_value"]
                for e in outgoing[nid]
            }

            if branches != {"true", "false"}:
                raise ValueError("Connect both Condition outputs.")

        if node["node_type"] == "switch":
            branches = {e["condition_value"] for e in outgoing[nid]}
            if branches != switch_ports(node["config"]):
                raise ValueError("Connect every Switch rule output and Default.")

    degree = {
        nid: len(items)
        for nid, items in incoming.items()
    }

    queue = deque(
        nid for nid, count in degree.items()
        if count == 0
    )

    ordered = []

    while queue:
        nid = queue.popleft()
        ordered.append(lookup[nid])

        for edge in outgoing[nid]:
            target = edge["target_node"]
            degree[target] -= 1

            if degree[target] == 0:
                queue.append(target)

    if len(ordered) != len(nodes):
        raise ValueError("Circular workflow detected.")

    return ordered, incoming, outgoing
