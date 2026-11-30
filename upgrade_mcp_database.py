from pathlib import Path
from datetime import datetime
import shutil
root=Path.cwd()
server=root/'mcp_tools/server.py'; client=root/'mcp_tools/client.py'; target=root/'mcp_tools/database.py'
s=server.read_text(encoding='utf-8'); c=client.read_text(encoding='utf-8')
if target.exists() or 'MCP_DATABASE_V1' in s: raise SystemExit('Database integration already exists; no changes made')
anchor='if __name__ == "__main__":'
assert s.count(anchor)==1 and 'async def call_tool(' in c
code='''from pathlib import Path
import sqlite3
from contextlib import closing

DB = Path(__file__).resolve().parent.parent / "search_ai_pro.db"
ALLOWED_TABLES = ("chats", "usage")

def connect():
    conn = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True, timeout=5)
    conn.execute("PRAGMA query_only=ON")
    return conn

def database_info() -> dict:
    """Return SQLite engine information without exposing user records."""
    with closing(connect()) as conn:
        return {"engine": "SQLite", "version": sqlite3.sqlite_version, "read_only": bool(conn.execute("PRAGMA query_only").fetchone()[0]), "permitted_tables": len(ALLOWED_TABLES)}

def database_list_tables() -> dict:
    """List only permitted database tables."""
    with closing(connect()) as conn:
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type=? AND name IN (?,?) ORDER BY name", ("table", *ALLOWED_TABLES)).fetchall()
        return {"tables": [r[0] for r in rows]}

def database_table_schema(table: str) -> dict:
    """Return column names and types for a permitted table, never row data."""
    if table not in ALLOWED_TABLES:
        raise ValueError("Table not permitted")
    with closing(connect()) as conn:
        rows = conn.execute("SELECT name, type FROM pragma_table_info(?)", (table,)).fetchall()
        return {"table": table, "columns": [{"name": r[0], "type": r[1]} for r in rows]}
'''
ns=s.replace(anchor,'# MCP_DATABASE_V1\nfrom mcp_tools.database import database_info, database_list_tables, database_table_schema\nfor fn in (database_info, database_list_tables, database_table_schema):\n    server.tool()(fn)\n\n'+anchor)
nc=c.replace('async def call_tool(', 'ALLOWED.update({"database_info", "database_list_tables", "database_table_schema"})\n\nasync def call_tool(',1)
for name,src in [(str(target),code),(str(server),ns),(str(client),nc)]: compile(src,name,'exec')
backup=root/'backups'/('before-mcp-database-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')); backup.mkdir(parents=True)
for p in (server,client): shutil.copy2(p,backup/p.name)
try:
    target.write_text(code,encoding='utf-8'); server.write_text(ns,encoding='utf-8'); client.write_text(nc,encoding='utf-8')
except Exception:
    for p in (server,client): shutil.copy2(backup/p.name,p)
    target.unlink(missing_ok=True); raise
print('SUCCESS: Database metadata MCP tools installed')
print('Backup:',backup)
