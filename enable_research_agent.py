from pathlib import Path
import ast
import shutil
from datetime import datetime
p = Path('agents/agent_registry.py')
s = p.read_text(encoding='utf-8')
old = "'research': {'name': 'Research Agent', 'description': 'Web research and reports', 'enabled': False, 'tools': ['Tavily']}"
new = old.replace("'enabled': False", "'enabled': True").replace("['Tavily']", "['LangChain', 'Tavily']")
anchor = "    return BaseAgent(entry['name'], INSTRUCTIONS[agent_id])"
assert s.count(old)==1 and s.count(anchor)==1, 'Registry differs from expected; no changes made'
assert Path('agents/research_agent.py').is_file(), 'Copy research_agent.py first'
s = s.replace(old,new).replace(anchor,"    if agent_id == 'research':\n        from .research_agent import ResearchAgent\n        return ResearchAgent()\n"+anchor)
ast.parse(s)
b = Path('backups') / ('before-research-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
b.mkdir(parents=True)
shutil.copy2(p,b/p.name)
p.write_text(s,encoding='utf-8')
print('SUCCESS: Research Agent enabled. Backup:',b)
