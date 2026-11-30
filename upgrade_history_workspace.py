from pathlib import Path
from datetime import datetime
import shutil, subprocess
p=Path('static/app.js'); c=Path('static/style.css')
j=p.read_text(encoding='utf-8-sig'); s=c.read_text(encoding='utf-8-sig')
marker='SEARCH_AI_HISTORY_WORKSPACE_V18'
if marker in j: raise SystemExit('Already installed.')
if 'SEARCH_AI_HISTORY_V16' not in j: raise SystemExit('Install upgrade_chat_history.py first. No changes made.')
# Support both versions of the history toggle.
anchor='function setOpen(open){panel.hidden=!open;'
if j.count(anchor)!=1: raise SystemExit('History code differs; no changes made.')
j=j.replace(anchor, 'function setOpen(open){panel.hidden=!open;side.classList.toggle("history-open",open);toggle.hidden=false;',1)
j=j.replace('toggle.hidden=open;','',1)
j=j.replace('if(open){close.focus();refreshChats()', 'if(open){refreshChats()',1)
s+='''\n/* SEARCH_AI_HISTORY_WORKSPACE_V18 */
#workspace .sidebar.history-open .side-bottom{display:none!important}
#workspace .sidebar #chat-history-toggle{flex-shrink:0}
#workspace .sidebar.history-open #chat-history-panel{flex:1 1 0;min-height:0}
#workspace .sidebar.history-open .history-panel-header{display:none}
'''
j+='\n// '+marker+'\n'
subprocess.run(['node','--check','-'],input=j,encoding='utf-8',check=True)
b=Path('backups')/('before-history-workspace-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'));b.mkdir(parents=True)
for f in (p,c): shutil.copy2(f,b/f.name)
try:
 p.write_text(j,encoding='utf-8');c.write_text(s,encoding='utf-8')
except Exception:
 for f in (p,c): shutil.copy2(b/f.name,f)
 raise
print('SUCCESS: Workspace buttons now hide while Chat History is open')
print('Backup:',b)
