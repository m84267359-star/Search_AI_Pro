from pathlib import Path
import sys

files = {
'mcp_tools/__init__.py': '',
'mcp_tools/server.py': '''from datetime import datetime
import math
from mcp.server.mcpserver import MCPServer

server = MCPServer("Search AI Pro")

@server.tool()
def get_project_info() -> dict:
    """Return basic application information."""
    return {"name": "Search AI Pro", "framework": "Flask", "transport": "stdio"}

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

if __name__ == "__main__":
    server.run(transport="stdio")
''',
'mcp_tools/client.py': '''import asyncio
import sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = Path(__file__).resolve().with_name("server.py")
ALLOWED = {"get_project_info", "get_current_datetime", "calculate"}

async def call_tool(name, arguments=None):
    if name not in ALLOWED:
        raise ValueError("Tool not allowed")
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
    async with asyncio.timeout(30):
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments or {})
                if getattr(result, "isError", False):
                    raise RuntimeError(str(result.content))
                return result

async def smoke_test():
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
    async with asyncio.timeout(30):
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {tool.name for tool in tools.tools}
                assert names == ALLOWED, names
                print("Tools:", sorted(names))
                for name, args in [("get_project_info", {}), ("get_current_datetime", {}), ("calculate", {"a": 25, "b": 4, "operation": "multiply"})]:
                    result = await session.call_tool(name, args)
                    if getattr(result, "isError", False):
                        raise RuntimeError(str(result.content))
                    print(name, result.content)
                print("SUCCESS: MCP tool calls completed")

if __name__ == "__main__":
    asyncio.run(smoke_test())
'''
}
if not Path('app.py').is_file():
    sys.exit('Run this script from the Search AI Pro project root.')
for name, source in files.items():
    compile(source, name, 'exec')
    if Path(name).exists() and Path(name).read_text(encoding='utf-8') != source:
        sys.exit(f'Existing file differs: {name}. No files changed.')
for name, source in files.items():
    p = Path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        p.write_text(source, encoding='utf-8')
    print(name)
print('SUCCESS: MCP files created. Run python -m mcp_tools.client')
