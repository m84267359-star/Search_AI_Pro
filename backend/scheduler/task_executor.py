"""Execute explicitly selected, read-only scheduled capabilities."""
import asyncio
import json

AGENTS = {'research', 'coding', 'email', 'sql'}
TOOLS = {'calculate', 'get_current_datetime', 'get_project_info',
         'github_repository_info', 'github_analyze_repository', 'github_languages',
         'database_usage_stats', 'database_chat_stats', 'database_agent_stats'}
STATS = {'database_usage_stats', 'database_chat_stats', 'database_agent_stats'}


def execute_task(task):
    kind = task['task_kind']
    target = task['target']
    owner = task['user_id']
    if type(owner) is not int or not 0 < owner < 2**63:
        raise ValueError('Invalid task owner')
    if kind == 'agent' and target in AGENTS:
        from agents.agent_router import run_agent
        from services.token_agent_gateway import token_agent_scope
        with token_agent_scope(owner, 'scheduled:' + target):
            return run_agent(target, task['prompt'])
    if kind != 'mcp' or target not in TOOLS:
        raise ValueError('Unsupported scheduled capability')
    args = json.loads(task['arguments'])
    if not isinstance(args, dict):
        raise ValueError('Arguments must be an object')
    if target in STATS:
        if args:
            raise ValueError('Statistics accept no arguments')
        from mcp_tools.client import call_tool, is_tool_error
        response = asyncio.run(call_tool(target, {}, _trusted_user_id=owner))
        if is_tool_error(response):
            raise RuntimeError('Statistics tool failed')
        answer = '\n'.join(p.text for p in response.content if getattr(p, 'type', None) == 'text')
        if not answer:
            raise RuntimeError('Empty tool response')
        return {'model': 'mcp', 'tool': target, 'answer': answer[:12000], 'input_tokens': 0, 'output_tokens': 0, 'thinking_tokens': 0}
    from workflows.mcp_executor import execute_tool
    return execute_tool(target, args)


if __name__ == '__main__':
    from unittest.mock import patch
    task = {'user_id': 1, 'task_kind': 'agent', 'target': 'coding', 'prompt': 'Explain Python', 'arguments': '{}'}
    with patch('agents.agent_router.run_agent', return_value={'answer': 'mock'}) as run:
        assert execute_task(task)['answer'] == 'mock'
        run.assert_called_once_with('coding', 'Explain Python')
    with patch('workflows.mcp_executor.execute_tool', return_value={'answer': '6000'}) as run:
        assert execute_task({**task, 'task_kind': 'mcp', 'target': 'calculate', 'arguments': '{"a":125,"b":48,"operation":"multiply"}'})['answer'] == '6000'
        run.assert_called_once_with('calculate', {'a':125,'b':48,'operation':'multiply'})
    for target in ('read_file', 'automation'):
        try:
            execute_task({**task, 'task_kind': 'mcp', 'target': target})
        except ValueError:
            pass
        else:
            raise AssertionError('Disallowed tool accepted')
    print('SUCCESS: Agent dispatch, MCP dispatch and capability restrictions passed (mock tests)')
