from pathlib import Path
import ast
import re
import shutil
from datetime import datetime

p = Path('agents/agent_registry.py')
s = p.read_text(encoding='utf-8')
from agents.automation_agent import AutomationAgent
assert callable(AutomationAgent().run)
if "if agent_id == 'automation':" not in s:
    pattern = r"(?m)^(    return BaseAgent\(entry\['name'\], INSTRUCTIONS\[agent_id\]\))$"
    s, n = re.subn(pattern, "    if agent_id == 'automation':\n        from .automation_agent import AutomationAgent\n        return AutomationAgent()\n\\1", s)
    if n != 1:
        raise SystemExit('Registry structure differs; no changes made.')
s, n = re.subn(r"(?m)^(\s*'automation':\s*\{[^\n]*?'enabled':\s*)(False|True)", r'\g<1>True', s)
if n != 1:
    raise SystemExit('Automation entry not found uniquely; no changes made.')
ast.parse(s)
backup = Path('backups') / ('before-automation-enable-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir(parents=True)
shutil.copy2(p, backup / p.name)
p.write_text(s, encoding='utf-8')
print('SUCCESS: Automation Agent enabled. Backup:', backup)
