from pathlib import Path
from datetime import datetime
import shutil
import sqlite3
from contextlib import closing

root = Path.cwd()
path = root / 'scheduler/task_executor.py'
source = r'''"""Execute explicitly selected, read-only scheduled capabilities."""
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
        return run_agent(target, task['prompt'])
    if kind != 'mcp' or target not in TOOLS:
        raise ValueError('Unsupported scheduled capability')
    args = json.loads(task['arguments'])
    if not isinstance(args, dict):
        raise ValueError('Arguments must be an object')
    if target in STATS:
        if args:
            raise ValueError('Statistics accept no arguments')
        from mcp_tools.client import call_tool
        response = asyncio.run(call_tool(target, {}, _trusted_user_id=owner))
        if response.is_error:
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
'''
compile(source, str(path), 'exec')
db = root / 'search_ai_pro.db'
if not path.is_file() or not db.is_file() or not (root/'app.py').is_file():
    raise SystemExit('Run from Search AI Pro project root')
if path.read_text(encoding='utf-8-sig').strip() not in ('', source.strip()):
    raise SystemExit('Executor already contains different code; refusing overwrite')
backup = root/'backups'/('before-scheduler-executor-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir(parents=True)
shutil.copy2(path, backup/path.name)
with closing(sqlite3.connect(db)) as c, closing(sqlite3.connect(backup/db.name)) as dst:
    c.backup(dst)
    with c:
        c.execute('BEGIN IMMEDIATE')
        cols = {r[1] for r in c.execute('PRAGMA table_info(scheduled_tasks)')}
        if not cols:
            raise RuntimeError('Scheduled tasks table missing')
        for name, definition in [('task_kind', "TEXT NOT NULL DEFAULT 'agent'"), ('target', "TEXT NOT NULL DEFAULT 'coding'"), ('arguments', "TEXT NOT NULL DEFAULT '{}'")]:
            if name not in cols:
                c.execute(f'ALTER TABLE scheduled_tasks ADD COLUMN {name} {definition}')
        path.write_text(source, encoding='utf-8')
print('SUCCESS: Scheduler executor installed')
print('Backup:', backup)
