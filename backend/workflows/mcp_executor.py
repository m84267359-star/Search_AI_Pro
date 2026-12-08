import asyncio
import json
from mcp_tools.client import call_tool
from mcp_tools.client import is_tool_error

TOOLS = {
    'calculate': {'a', 'b', 'operation'},
    'get_project_info': set(), 'get_current_datetime': set(),
    'list_files': set(), 'search_files': {'query'},
    'read_file': {'name'}, 'get_file_info': {'name'},
    'github_repository_info': {'repository'},
    'github_list_files': {'repository'},
    'github_list_files': {'repository'},
    'github_search_code': {'repository', 'query', 'mode'},
    'github_read_file': {'repository', 'path'},
    'github_analyze_repository': {'repository'},
    'github_languages': {'repository'},
    'database_info': set(), 'database_list_tables': set(),
    'database_table_schema': {'table'},
    'job_search_provider_status': set(),
    'search_public_jobs': {'query', 'country'},
}

def validate_tool(name, args):
    if not isinstance(name, str) or name not in TOOLS or not isinstance(args, dict):
        raise ValueError('Unsupported MCP tool')
    if set(args) != TOOLS[name]:
        raise ValueError('Invalid MCP arguments')
    for key, value in args.items():
        if name == 'calculate' and key in {'a', 'b'}:
            if type(value) not in (int, float):
                raise ValueError('Number required')
        elif not isinstance(value, str) or not 1 <= len(value) <= 300:
            raise ValueError('Invalid tool argument')

def execute_tool(name, args):
    validate_tool(name, args)
    response = asyncio.run(call_tool(name, args))
    if is_tool_error(response):
        hint = ' Check public repository access and GitHub API rate limits.' if name.startswith('github_') else ' Check tool arguments and server availability.'
        raise RuntimeError('MCP tool failed: ' + name + '.' + hint)
    text = '\n'.join(part.text for part in response.content if getattr(part, 'type', None) == 'text')
    if not text:
        raise RuntimeError('No text tool result')
    return {'agent': 'MCP: ' + name, 'model': 'mcp', 'answer': text.lstrip('\ufeff')[:12000], 'input_tokens': 0, 'output_tokens': 0, 'thinking_tokens': 0, 'tool': name}
