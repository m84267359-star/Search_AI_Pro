from flask_login import current_user
from flask import has_request_context
from .client import call_tool

async def call_user_tool(name):
    if name not in {"database_usage_stats", "database_chat_stats", "database_agent_stats"}:
        raise ValueError("Unsupported statistics tool")
    if not has_request_context() or not current_user.is_authenticated:
        raise PermissionError("Login required")
    return await call_tool(name, _trusted_user_id=int(current_user.id))
