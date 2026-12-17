
import math
import json
import re

from workflows.mcp_executor import execute_tool, validate_tool



# DYNAMIC_WORKFLOW_INPUT_V1

# DYNAMIC_EXPRESSION_MAPPING_V1
from workflows.data_mapper import map_parameters


def resolve_arguments(config, previous):
    if config.get("input_source") == "mapping":
        return map_parameters(
            config.get("arguments", {}),
            previous
        )

    if config.get("input_source") == "previous":
        value = previous.get("answer")

        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                raise ValueError("Previous node must provide valid JSON arguments.")

        if not isinstance(value, dict):
            raise ValueError("Previous node must provide a JSON object.")

        return value

    return config.get("arguments", {})


def validate_calculator(tool, args):
    if tool != "calculate":
        raise ValueError("Only Calculator is enabled currently.")

    if not isinstance(args, dict) or set(args) != {"a", "b", "operation"}:
        raise ValueError("Calculator needs a, b and operation.")
    if any(type(args[key]) not in (int, float) for key in ("a", "b")):
        raise ValueError("Calculator values must be numbers.")
    validate_tool(tool, args)

    for key in ("a", "b"):
        if not math.isfinite(args[key]):
            raise ValueError("Invalid calculator number.")

    if args["operation"] not in (
        "add", "subtract", "multiply", "divide"
    ):
        raise ValueError("Invalid calculator operation.")

    if args["operation"] == "divide" and args["b"] == 0:
        raise ValueError("Division by zero is not allowed.")



# GRAPH_EXECUTION_V2

from workflows.graph_executor import build_graph
from workflows.condition_executor import compare_condition
from workflows.data_processor import DATA_NODES, execute_data_node
from workflows.ai_node_executor import AI_NODES, validate_ai_node, execute_ai_node
from workflows.workflow_documents import validate_document
from workflows.workflow_approvals import KINDS, validate_delivery
from workflows.job_node_executor import JOB_NODES, execute_job_node


def validate_execution(workflow):
    ordered, incoming, outgoing = build_graph(workflow)

    for node in ordered:

        config = node["config"]

        if node["node_type"] == "mcp":
            tool = config.get("tool")
            if tool not in ("calculate", "job_search_provider_status", "search_public_jobs"):
                raise ValueError("This MCP tool is not enabled for workflows.")
            if config.get("input_source") not in ("previous", "mapping"):
                arguments = config.get("arguments", {})
                if tool == "calculate":
                    validate_calculator(tool, arguments)
                else:
                    validate_tool(tool, arguments)

        elif node["node_type"] == "human_approval":
            message = config.get("message", "Review this step before continuing.")
            if not isinstance(message,str) or not 1 <= len(message.strip()) <= 1000:
                raise ValueError("Enter an approval message (1-1000 characters).")
        elif node["node_type"] in JOB_NODES:
            resume_id = config.get("resume_id", "")
            if resume_id and (not isinstance(resume_id, str) or not re.fullmatch(r"[a-f0-9]{32}", resume_id)):
                raise ValueError("Invalid resume reference.")
            if node["node_type"] == "job_search":
                roles = config.get("roles", [])
                if not isinstance(roles, list) or len(roles) > 5 or any(
                    not isinstance(role, str) or not 1 <= len(role.strip()) <= 100 for role in roles
                ):
                    raise ValueError("Configure up to five valid job roles.")
        elif node["node_type"] in KINDS:
            validate_delivery(node["node_type"], config)

        elif node["node_type"] == "pdf":
            validate_document(config)

        elif node["node_type"] in AI_NODES:
            validate_ai_node(node["node_type"], config)

        elif node["node_type"] == "condition":

            if config.get("operator", "equals") not in (
                "equals", "not_equals", "contains",
                "greater_than", "less_than", "is_empty"
            ):
                raise ValueError("Unsupported condition operator.")

    if sum(n["node_type"] in AI_NODES for n in ordered) > 5:
        raise ValueError("Maximum five AI or search nodes per workflow run.")
    if sum(n["node_type"] == "pdf" for n in ordered) > 3:
        raise ValueError("Maximum three document nodes per workflow run.")
    if sum(n["node_type"] in KINDS for n in ordered) > 3:
        raise ValueError("Maximum three delivery nodes per run.")
    node_by_id = {node["id"]: node for node in workflow["nodes"]}
    incoming_edges = {}
    for edge in workflow["edges"]:
        incoming_edges.setdefault(edge["target_node"], []).append(edge["source_node"])
    for node in ordered:
        if node["node_type"] != "job_application":
            continue
        pending = list(incoming_edges.get(node["id"], []))
        visited = set()
        has_approval = False
        while pending:
            ancestor = pending.pop()
            if ancestor in visited:
                continue
            visited.add(ancestor)
            if node_by_id[ancestor]["node_type"] == "human_approval":
                has_approval = True
                break
            pending.extend(incoming_edges.get(ancestor, []))
        if not has_approval:
            raise ValueError("Connect a Human Approval node before each Job Application node.")
    return ordered


def execute_node(node, previous, results, trigger_input=None, uid=None):
    kind = node["node_type"]
    config = node["config"]

    if kind == "trigger":
        return {
            "answer": config.get("input", ""),
            "message": "Workflow started"
        }

    if kind == "mcp":
        args = resolve_arguments(config, previous)
        if config["tool"] == "calculate":
            validate_calculator(config["tool"], args)
        else:
            validate_tool(config["tool"], args)
        return execute_tool(config["tool"], args)


    if kind == "condition":
        return compare_condition(config, previous)

    if kind in AI_NODES:
        # NEXUS_WORKFLOW_TOKEN_V4_2D: scope each Gemini node to the server-owned uid.
        if kind == "agent":
            import os
            from services.token_agent_gateway import token_agent_scope, QuotaDenied
            if uid is None:
                if (
                    os.getenv('NEXUS_TOKEN_AGENT_PILOT', 'false').lower() == 'true'
                    or os.getenv('NEXUS_TOKEN_WORKFLOW_TEST_USER_ID', '').strip()
                ):
                    raise QuotaDenied('Workflow AI token owner unavailable')
            else:
                with token_agent_scope(uid, 'visual_workflow'):
                    return execute_ai_node(kind, config, previous, trigger_input)
        return execute_ai_node(kind, config, previous, trigger_input)

    if kind in DATA_NODES:
        return execute_data_node(kind, config, previous)

    if kind in JOB_NODES:
        return execute_job_node(kind, config, previous, uid)

    if kind == "end":
        if config.get("output_source") == "all":
            return {"answer": results.copy()}

        return previous

    raise ValueError("Unsupported node type.")
