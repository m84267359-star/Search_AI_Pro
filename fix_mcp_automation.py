from pathlib import Path
import shutil
from datetime import datetime
root=Path.cwd()
paths=[Path('workflows/task_planner.py'),Path('workflows/workflow_executor.py'),Path('workflows/mcp_executor.py')]
p,e,m=[(root/x).read_text(encoding='utf-8') for x in paths]
def replace(s,a,b):
    if s.count(a)!=1: raise RuntimeError('Expected exactly one match: '+a)
    return s.replace(a,b,1)
p=replace(p,"ALLOWED = {'research', 'coding', 'email', 'sql'}","from .mcp_executor import TOOLS, validate_tool\n\nALLOWED = {'research', 'coding', 'email', 'sql', 'summary'}") if 'from .mcp_executor import' not in p else replace(p,"ALLOWED = {'research', 'coding', 'email', 'sql'}","ALLOWED = {'research', 'coding', 'email', 'sql', 'summary'}")
p=replace(p,'allowed agents: research, coding, email, sql.','allowed agents: research, coding, email, sql, summary. Use summary to interpret existing tool results without web search. Research is only for explicit web research and must not receive local file content.')
p=replace(p,"    return plan, result","    # Never route retrieved tool data into external search.\n    seen_tool = False\n    for item in plan:\n        if item['agent'] == 'mcp':\n            seen_tool = True\n        elif seen_tool and item['agent'] == 'research':\n            item['agent'] = 'summary'\n    return plan, result")
e=replace(e,'from agents.agent_registry import get_agent','from agents.agent_registry import get_agent\nfrom agents.base_agent import BaseAgent')
e=replace(e,"        result = get_agent(item['agent']).run(prompt)","        if item['agent'] == 'summary' or (item['agent'] == 'research' and any(r.get('agent_id') == 'mcp' for r in state['results'])):\n            result = BaseAgent('Context Summary', 'Summarize or explain only the supplied reference data. Do not perform web research or invent facts. State if evidence is insufficient.').run(item['task'], context=previous)\n        else:\n            result = get_agent(item['agent']).run(prompt)")
m=replace(m,"    'github_repository_info': {'repository'},","    'github_repository_info': {'repository'},\n    'github_list_files': {'repository'},")
m=replace(m,"        raise RuntimeError('MCP tool failed: ' + name)","        hint = ' Check public repository access and GitHub API rate limits.' if name.startswith('github_') else ' Check tool arguments and server availability.'\n        raise RuntimeError('MCP tool failed: ' + name + '.' + hint)")
m=replace(m,"'answer': text[:12000]","'answer': text.lstrip('\\ufeff')[:12000]")
for path,src in zip(paths,[p,e,m]): compile(src,str(path),'exec')
backup=root/'backups'/('before-mcp-routing-fix-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
for path in paths:
    dest=backup/path; dest.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(root/path,dest)
try:
    for path,src in zip(paths,[p,e,m]): (root/path).write_text(src,encoding='utf-8')
except Exception:
    for path in paths: shutil.copy2(backup/path,root/path)
    raise
print('SUCCESS: MCP routing fix installed. Backup:',backup)
