from datetime import datetime
import math
from mcp.server.mcpserver import MCPServer

server = MCPServer("Agentic Nexus")

@server.tool()
def get_project_info() -> dict:
    """Return basic application information."""
    return {"name": "Agentic Nexus", "framework": "Flask", "transport": "stdio"}

@server.tool()
def get_current_datetime() -> str:
    """Return the server's local date and time."""
    return datetime.now().astimezone().isoformat()

@server.tool()
def calculate(a: float, b: float, operation: str) -> float:
    """Calculate using add, subtract, multiply or divide."""
    if not math.isfinite(a) or not math.isfinite(b):
        raise ValueError("Finite numbers required")
    if operation == "add": result = a + b
    elif operation == "subtract": result = a - b
    elif operation == "multiply": result = a * b
    elif operation == "divide":
        if b == 0: raise ValueError("Cannot divide by zero")
        result = a / b
    else: raise ValueError("Unsupported operation")
    if not math.isfinite(result): raise ValueError("Result out of range")
    return result

# MCP_FILESYSTEM_V1
from mcp_tools.filesystem import list_files, search_files, read_file, get_file_info
for fn in (list_files, search_files, read_file, get_file_info):
    server.tool()(fn)


# MCP_GITHUB_V1
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mcp_tools.github import github_repository_info, github_list_files, github_search_code, github_read_file, github_analyze_repository, github_languages
for fn in (github_repository_info, github_list_files, github_search_code, github_read_file, github_analyze_repository, github_languages):
    server.tool()(fn)

# MCP_DATABASE_V1
from mcp_tools.database import database_info, database_list_tables, database_table_schema
for fn in (database_info, database_list_tables, database_table_schema):
    server.tool()(fn)

# MCP_STATS_V1
from mcp_tools.stats import database_usage_stats, database_chat_stats, database_agent_stats
for fn in (database_usage_stats, database_chat_stats, database_agent_stats):
    server.tool()(fn)


# WEBSITE_MCP_REGISTRATION_V1
from mcp_tools.website_tools import register_website_tools
register_website_tools(server)

if __name__ == "__main__":
    server.run(transport="stdio")
