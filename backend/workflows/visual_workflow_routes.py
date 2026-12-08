import json
import math
import re

from uuid import uuid4
from datetime import datetime, timezone

from flask import jsonify, request
from flask_login import login_required, current_user

from database.database_backend import (
    database_session, execute, fetch_one, fetch_all
)

BASE = "/api/visual-workflows"

NODE_TYPES = {
    "trigger", "agent", "search", "mcp",
    "condition", "pdf", "email", "telegram", "end",
    "merge", "switch", "filter", "edit_fields", "json_parser", "sort", "human_approval",
    "resume_upload", "resume_analyzer", "linkedin_profile_analyzer",
    "job_preferences", "job_search", "job_matching", "job_verification",
    "job_recommendations", "application_preparation", "cover_letter_generator",
    "job_application", "application_tracker"
}


def now():
    return datetime.now(timezone.utc).isoformat()


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid workflow.")

    name = data.get("name", "")
    description = data.get("description", "")
    nodes = data.get("nodes", [])
    edges = data.get("edges", [])

    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 120:
        raise ValueError("Enter a valid workflow name.")

    if not isinstance(description, str) or len(description) > 2000:
        raise ValueError("Invalid description.")

    if not isinstance(nodes, list) or len(nodes) > 50:
        raise ValueError("Maximum 50 nodes.")

    if not isinstance(edges, list) or len(edges) > 100:
        raise ValueError("Maximum 100 connections.")

    ids = set()
    clean_nodes = []
    clean_edges = []
    connections = set()

    for node in nodes:
        if not isinstance(node, dict):
            raise ValueError("Invalid node.")

        nid = node.get("id")
        kind = node.get("node_type")
        label = node.get("label", "")
        config = node.get("config", {})
        x = node.get("position_x", 0)
        y = node.get("position_y", 0)

        if not isinstance(nid, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", nid):
            raise ValueError("Invalid node ID.")

        if nid in ids:
            raise ValueError("Duplicate node ID.")

        if not isinstance(kind, str) or kind not in NODE_TYPES:
            raise ValueError("Unsupported node type.")

        if not isinstance(label, str) or not 1 <= len(label.strip()) <= 120:
            raise ValueError("Invalid node label.")

        if not isinstance(config, dict):
            raise ValueError("Invalid node configuration.")

        encoded = json.dumps(config, allow_nan=False)

        if len(encoded.encode("utf-8")) > 16000:
            raise ValueError("Node configuration too large.")

        for value in (x, y):
            if type(value) not in (int, float):
                raise ValueError("Invalid node position.")
            if not -100000 <= value <= 100000:
                raise ValueError("Invalid node position.")

        ids.add(nid)

        clean_nodes.append({
            "id": nid,
            "node_type": kind,
            "label": label.strip(),
            "config": encoded,
            "position_x": x,
            "position_y": y
        })

    for edge in edges:
        if not isinstance(edge, dict):
            raise ValueError("Invalid connection.")

        source = edge.get("source_node")
        target = edge.get("target_node")
        condition = edge.get("condition_value", "")

        if not isinstance(source, str) or not isinstance(target, str):
            raise ValueError("Invalid connection.")

        if source not in ids or target not in ids or source == target:
            raise ValueError("Invalid connection.")

        if condition not in ("", "true", "false", "default", *[f"case_{i}" for i in range(10)]):
            raise ValueError("Invalid connection condition.")

        key = (source, target, condition)

        if key in connections:
            raise ValueError("Duplicate connection.")

        connections.add(key)

        clean_edges.append({
            "id": uuid4().hex,
            "source_node": source,
            "target_node": target,
            "condition_value": condition
        })

    return {
        "name": name.strip(),
        "description": description.strip(),
        "nodes": clean_nodes,
        "edges": clean_edges
    }


def owned(conn, uid, wid):
    return fetch_one(conn, """
        SELECT * FROM visual_workflows
        WHERE id=:id AND user_id=:uid
    """, {"id": wid, "uid": uid})


def details(conn, uid, wid):
    workflow = owned(conn, uid, wid)

    if workflow is None:
        return None

    nodes = fetch_all(conn, """
        SELECT * FROM visual_workflow_nodes
        WHERE workflow_id=:id
    """, {"id": wid})

    for node in nodes:
        node["config"] = json.loads(node["config"])

    workflow["nodes"] = nodes

    workflow["edges"] = fetch_all(conn, """
        SELECT * FROM visual_workflow_edges
        WHERE workflow_id=:id
    """, {"id": wid})

    return workflow


def replace_graph(conn, wid, data):
    execute(conn, """
        DELETE FROM visual_workflow_edges
        WHERE workflow_id=:id
    """, {"id": wid})

    execute(conn, """
        DELETE FROM visual_workflow_nodes
        WHERE workflow_id=:id
    """, {"id": wid})

    for node in data["nodes"]:
        execute(conn, """
            INSERT INTO visual_workflow_nodes (
                id, workflow_id, node_type, label,
                config, position_x, position_y
            ) VALUES (
                :id, :workflow_id, :node_type, :label,
                :config, :position_x, :position_y
            )
        """, {**node, "workflow_id": wid})

    for edge in data["edges"]:
        execute(conn, """
            INSERT INTO visual_workflow_edges (
                id, workflow_id, source_node,
                target_node, condition_value
            ) VALUES (
                :id, :workflow_id, :source_node,
                :target_node, :condition_value
            )
        """, {**edge, "workflow_id": wid})


def create_workflow(conn, uid, data):
    total = fetch_one(conn, """
        SELECT COUNT(*) AS total FROM visual_workflows
        WHERE user_id=:uid
    """, {"uid": uid})

    if total["total"] >= 100:
        raise ValueError("Maximum 100 workflows per user.")

    wid = uuid4().hex
    timestamp = now()

    execute(conn, """
        INSERT INTO visual_workflows (
            id, user_id, name, description,
            status, created_at, updated_at
        ) VALUES (
            :id, :uid, :name, :description,
            'draft', :created_at, :updated_at
        )
    """, {
        "id": wid,
        "uid": uid,
        "name": data["name"],
        "description": data["description"],
        "created_at": timestamp,
        "updated_at": timestamp
    })

    replace_graph(conn, wid, data)
    return wid


def register_visual_workflow_routes(app, limiter, csrf_required):

    def owner():
        return int(current_user.id)

    def error(message, code=400):
        return jsonify(error=message), code

    def payload():
        request.max_content_length = 256 * 1024
        return validate(request.get_json(silent=True))


    # VISUAL_WORKFLOW_CAPABILITIES_V1
    @app.get(BASE + "/capabilities")
    @login_required
    def visual_workflow_capabilities():
        from agents.agent_registry import list_agents
        from core.model_router import MODEL_LABELS
        from scheduler.task_executor import (
            AGENTS as allowed_agents,
            TOOLS as allowed_tools
        )
        from workflows.mcp_executor import TOOLS as tool_schema

        agents = [
            {"id": a["id"], "name": a["name"]}
            for a in list_agents()
            if a["enabled"] and a["id"] in allowed_agents
        ]

        models = [
            {"id": key, "name": label}
            for key, label in MODEL_LABELS.items()
        ]

        tools = [
            {"id": name, "arguments": sorted(tool_schema[name])}
            for name in sorted(allowed_tools)
            if name in tool_schema
        ]

        return jsonify(
            agents=agents,
            models=models,
            tools=tools
        )

    @app.get(BASE)
    @login_required
    def visual_workflow_list():
        with database_session(read_only=True) as conn:
            workflows = fetch_all(conn, """
                SELECT id, name, description, status,
                       created_at, updated_at
                FROM visual_workflows
                WHERE user_id=:uid
                ORDER BY updated_at DESC, id DESC
                LIMIT 100
            """, {"uid": owner()})

        return jsonify(workflows=workflows)

    @app.post(BASE)
    @login_required
    @csrf_required
    @limiter.limit("20 per minute")
    def visual_workflow_create():
        try:
            data = payload()

            with database_session(write_lock=True) as conn:
                wid = create_workflow(conn, owner(), data)

            return jsonify(id=wid, status="draft"), 201

        except (ValueError, TypeError, OverflowError) as exc:
            return error(str(exc))

    @app.get(BASE + "/<wid>")
    @login_required
    def visual_workflow_get(wid):
        with database_session(read_only=True) as conn:
            workflow = details(conn, owner(), wid)

        if workflow is None:
            return error("Workflow not found.", 404)

        return jsonify(workflow)

    @app.put(BASE + "/<wid>")
    @login_required
    @csrf_required
    @limiter.limit("30 per minute")
    def visual_workflow_update(wid):
        try:
            data = payload()

            with database_session(write_lock=True) as conn:
                if owned(conn, owner(), wid) is None:
                    return error("Workflow not found.", 404)

                execute(conn, """
                    UPDATE visual_workflows
                    SET name=:name,
                        description=:description,
                        updated_at=:updated_at
                    WHERE id=:id AND user_id=:uid
                """, {
                    "name": data["name"],
                    "description": data["description"],
                    "updated_at": now(),
                    "id": wid,
                    "uid": owner()
                })

                replace_graph(conn, wid, data)
                execute(conn,"UPDATE visual_workflow_schedules SET enabled=0 WHERE workflow_id=:wid",{"wid":wid})
                execute(conn,"UPDATE visual_workflow_webhooks SET enabled=0 WHERE workflow_id=:wid",{"wid":wid})
                execute(conn,"UPDATE visual_workflows SET status='draft' WHERE id=:wid",{"wid":wid})

            return jsonify(ok=True)

        except (ValueError, TypeError, OverflowError) as exc:
            return error(str(exc))

    @app.delete(BASE + "/<wid>")
    @login_required
    @csrf_required
    @limiter.limit("10 per minute")
    def visual_workflow_delete(wid):
        with database_session(write_lock=True) as conn:
            # WORKFLOW_RUNNING_DELETE_GUARD_V1
            running = fetch_one(conn, """
                SELECT r.id FROM visual_workflow_runs r
                JOIN visual_workflows w ON w.id=r.workflow_id
                WHERE w.id=:id AND w.user_id=:uid
                AND r.status IN ('running','waiting_approval','queued')
            """, {"id": wid, "uid": owner()})

            if running:
                return error("Cannot delete a running workflow.", 409)

            result = execute(conn, """
                DELETE FROM visual_workflows
                WHERE id=:id AND user_id=:uid
            """, {"id": wid, "uid": owner()})

            if result.rowcount == 0:
                return error("Workflow not found.", 404)

        return jsonify(ok=True)

    @app.post(BASE + "/<wid>/duplicate")
    @login_required
    @csrf_required
    @limiter.limit("10 per minute")
    def visual_workflow_duplicate(wid):
        try:
            with database_session(write_lock=True) as conn:
                workflow = details(conn, owner(), wid)

                if workflow is None:
                    return error("Workflow not found.", 404)

                for node in workflow['nodes']:
                    if node['node_type'] in ('email','telegram'):
                        node['config'].pop('delivery_mode',None)
                workflow["name"] = workflow["name"][:113] + " (Copy)"
                data = validate(workflow)
                new_id = create_workflow(conn, owner(), data)

            return jsonify(id=new_id, status="draft"), 201

        except (ValueError, TypeError, OverflowError) as exc:
            return error(str(exc))
