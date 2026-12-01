import json
from agents.base_agent import BaseAgent
from .mcp_executor import TOOLS, validate_tool

ALLOWED = {'research', 'coding', 'email', 'sql', 'summary'}

def plan_tasks(prompt):
    schema = {k: sorted(v) for k, v in TOOLS.items()}
    instructions = ('Return only a JSON array of 1 to 3 steps in dependency order. '
        'AI steps have keys agent and task; allowed agents: research, coding, email, sql, summary. Use summary to interpret existing tool results without web search. Research is only for explicit web research and must not receive local file content. '
        'MCP steps have keys agent (value mcp), tool, arguments and task. '
        'Use only these tools and exact argument keys: ' + json.dumps(schema) +
        '. For calculate use numeric a,b and operation add/subtract/multiply/divide. '
        'For github_search_code use mode filename, folder, extension, code, function or class. '
        'Use MCP only when directly needed for the user request. Never request writes, secrets, '
        'private repositories, personal statistics or external actions. Do not invent tool results. '
        'Use an AI step after a tool when interpretation is requested. Keep tasks short.')
    result = BaseAgent('Task Planner', instructions).run(prompt)
    raw = result['answer'].strip()
    if raw.startswith('```'):
        raw = raw.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    plan = json.loads(raw)
    if not isinstance(plan, list) or not 1 <= len(plan) <= 3:
        raise ValueError('Invalid workflow plan')
    for item in plan:
        if not isinstance(item, dict) or not isinstance(item.get('task'), str) or not 1 <= len(item['task'].strip()) <= 2000:
            raise ValueError('Invalid workflow task')
        if item.get('agent') == 'mcp':
            validate_tool(item.get('tool'), item.get('arguments'))
        elif item.get('agent') not in ALLOWED:
            raise ValueError('Invalid agent')
    # Never route retrieved tool data into external search.
    seen_tool = False
    for item in plan:
        if item['agent'] == 'mcp':
            seen_tool = True
        elif seen_tool and item['agent'] == 'research':
            item['agent'] = 'summary'
    return plan, result
