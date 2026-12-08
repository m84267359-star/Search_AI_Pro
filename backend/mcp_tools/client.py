import asyncio
import sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = Path(__file__).resolve().with_name("server.py")
ALLOWED = {"get_project_info", "get_current_datetime", "calculate"}

# WEBSITE_MCP_ALLOWLIST_V1
ALLOWED.update({
    'analyze_website_seo',
    'check_website_accessibility',
    'analyze_page_performance',
    'check_http_headers'
})
ALLOWED.update({"list_files", "search_files", "read_file", "get_file_info"})

ALLOWED.update({'github_search_code', 'github_read_file', 'github_list_files', 'github_languages', 'github_analyze_repository', 'github_repository_info'})

ALLOWED.update({"database_info", "database_list_tables", "database_table_schema"})
ALLOWED.update({"job_search_provider_status", "search_public_jobs"})

import os
ALLOWED.update({"database_usage_stats", "database_chat_stats", "database_agent_stats"})

# WEBSITE_CLIENT_ALLOWLIST_V2

from .website_browser_tools import TOOL_NAMES

ALLOWED.update(TOOL_NAMES)


def is_tool_error(result):
    return bool(getattr(result, "is_error", getattr(result, "isError", False)))


async def call_tool(name, arguments=None, *, _trusted_user_id=None):
    if name not in ALLOWED:
        raise ValueError("Tool not allowed")
    env = {k: v for k, v in os.environ.items() if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA"}}
    env["MCP_AUTH_USER_ID"] = "" if _trusted_user_id is None else str(_trusted_user_id)
    params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_tools.server"], cwd=str(SERVER.parents[1]), env=env)
    async with asyncio.timeout(30):
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments or {})
                return result

async def smoke_test():
    params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_tools.server"], cwd=str(SERVER.parents[1]))
    async with asyncio.timeout(30):
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {tool.name for tool in tools.tools}
                assert names == ALLOWED, names
                print("Tools:", sorted(names))
                for name, args in [
                    ("get_project_info", {}),
                    ("get_current_datetime", {}),
                    ("calculate", {"a": 25, "b": 4, "operation": "multiply"}),
                    ("job_search_provider_status", {}),
                ]:
                    result = await session.call_tool(name, args)
                    if is_tool_error(result):
                        raise RuntimeError("MCP smoke test tool failed")
                    print(name, result.content)
                print("SUCCESS: MCP tool calls completed")

if __name__ == "__main__":
    asyncio.run(smoke_test())
