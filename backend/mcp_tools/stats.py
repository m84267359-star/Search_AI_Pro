import os
from decimal import Decimal

from .database import connect

def _identity():
    value = os.environ.get("MCP_AUTH_USER_ID", "")
    if not value.isascii() or not value.isdecimal() or not 0 < int(value) < 2**63:
        raise PermissionError("Authenticated user context required")
    return int(value)

def _query(sql):
    from database.database_backend import fetch_all
    uid = _identity()
    with connect() as conn:
        rows = fetch_all(conn, sql, {'uid': uid})
    # PostgreSQL SUM(bigint) returns Decimal, unlike SQLite.
    for row in rows:
        for key, value in row.items():
            if isinstance(value, Decimal):
                row[key] = float(value) if key == 'estimated_cost' else int(value)
    return rows

def database_usage_stats() -> dict:
    """Return aggregate usage for the authenticated user only."""
    return _query("SELECT count(*) requests, coalesce(sum(input_tokens),0) input_tokens, coalesce(sum(output_tokens),0) output_tokens, coalesce(sum(estimated_cost),0) estimated_cost FROM usage WHERE user_id=:uid")[0]

def database_chat_stats() -> dict:
    """Return conversation and message counts for the authenticated user."""
    return _query("SELECT count(DISTINCT c.id) chats, count(m.id) messages FROM chats c LEFT JOIN messages m ON m.chat_id=c.id WHERE c.user_id=:uid")[0]

def database_agent_stats() -> dict:
    """Return aggregate agent usage for the authenticated user only."""
    return {"agents": _query("SELECT agent_id, count(*) requests, sum(input_tokens) input_tokens, sum(output_tokens) output_tokens, sum(thinking_tokens) thinking_tokens, sum(estimated_cost) estimated_cost FROM usage WHERE user_id=:uid AND agent_id IS NOT NULL GROUP BY agent_id")}
