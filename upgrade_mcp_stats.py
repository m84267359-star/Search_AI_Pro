from pathlib import Path
from datetime import datetime
import shutil
root=Path.cwd()
server=root/'mcp_tools/server.py'; client=root/'mcp_tools/client.py'
s=server.read_text(encoding='utf-8'); c=client.read_text(encoding='utf-8')
marker='if __name__ == "__main__":'
assert marker in s and 'async def call_tool(name, arguments=None):' in c
assert 'MCP_STATS_V1' not in s
module='''import os
from contextlib import closing
from .database import connect

def _identity():
    value = os.environ.get("MCP_AUTH_USER_ID", "")
    if not value.isascii() or not value.isdecimal() or not 0 < int(value) < 2**63:
        raise PermissionError("Authenticated user context required")
    return int(value)

def _query(sql):
    uid = _identity()
    with closing(connect()) as conn:
        import sqlite3
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(sql, (uid,))]

def database_usage_stats() -> dict:
    """Return aggregate usage for the authenticated user only."""
    return _query("SELECT count(*) requests, coalesce(sum(input_tokens),0) input_tokens, coalesce(sum(output_tokens),0) output_tokens, coalesce(sum(estimated_cost),0) estimated_cost FROM usage WHERE user_id=?")[0]

def database_chat_stats() -> dict:
    """Return conversation and message counts for the authenticated user."""
    return _query("SELECT count(DISTINCT c.id) chats, count(m.id) messages FROM chats c LEFT JOIN messages m ON m.chat_id=c.id WHERE c.user_id=?")[0]

def database_agent_stats() -> dict:
    """Return aggregate agent usage for the authenticated user only."""
    return {"agents": _query("SELECT agent_id, count(*) requests, sum(input_tokens) input_tokens, sum(output_tokens) output_tokens, sum(thinking_tokens) thinking_tokens, sum(estimated_cost) estimated_cost FROM usage WHERE user_id=? AND agent_id IS NOT NULL GROUP BY agent_id")}
'''
bridge='''from flask_login import current_user
from flask import has_request_context
from .client import call_tool

async def call_user_tool(name):
    if name not in {"database_usage_stats", "database_chat_stats", "database_agent_stats"}:
        raise ValueError("Unsupported statistics tool")
    if not has_request_context() or not current_user.is_authenticated:
        raise PermissionError("Login required")
    return await call_tool(name, _trusted_user_id=int(current_user.id))
'''
s=s.replace(marker,'# MCP_STATS_V1\nfrom mcp_tools.stats import database_usage_stats, database_chat_stats, database_agent_stats\nfor fn in (database_usage_stats, database_chat_stats, database_agent_stats):\n    server.tool()(fn)\n\n'+marker,1)
c=c.replace('async def call_tool(name, arguments=None):','''import os
ALLOWED.update({"database_usage_stats", "database_chat_stats", "database_agent_stats"})

async def call_tool(name, arguments=None, *, _trusted_user_id=None):''',1)
old='params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])'
assert c.count(old)==2
c=c.replace(old,'''env = {k: v for k, v in os.environ.items() if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA"}}
    env["MCP_AUTH_USER_ID"] = "" if _trusted_user_id is None else str(_trusted_user_id)
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)], env=env)''',1)
c=c.replace('                        raise RuntimeError(str(result.content))\n','')
files={server:s,client:c,root/'mcp_tools/stats.py':module,root/'mcp_tools/auth_bridge.py':bridge}
for p,t in files.items(): compile(t,str(p),'exec')
backup=root/'backups'/('before-mcp-stats-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')); backup.mkdir(parents=True)
for p in files:
    if p.exists(): shutil.copy2(p,backup/p.name)
for p,t in files.items(): p.write_text(t,encoding='utf-8')
print('SUCCESS: statistics tools and Flask authentication bridge installed. Backup:',backup)
