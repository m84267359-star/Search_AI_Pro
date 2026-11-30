from pathlib import Path
from datetime import datetime
import shutil

p = Path('static/style.css')
old = p.read_text(encoding='utf-8-sig')
marker = '/* SEARCH_AI_SIDEBAR_V15 */'
if marker in old:
    raise SystemExit('Sidebar upgrade already installed.')
if 'SEARCH_AI_FRONTEND_V14' not in old:
    raise SystemExit('Install frontend V14 first.')
css = r'''
/* SEARCH_AI_SIDEBAR_V15 */
#workspace header .search-ai-brand-logo {display:none!important}
#workspace .sidebar {box-sizing:border-box;padding:16px 12px 12px;gap:10px;overflow-y:auto}
#workspace .sidebar .brand {padding:4px 4px 10px}
#workspace .sidebar #new-chat {min-height:44px;flex-shrink:0}
#workspace .sidebar .side-bottom {display:grid;gap:7px;padding:12px 0 16px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);flex-shrink:0}
#workspace .sidebar .side-label {font-size:10px;letter-spacing:1.4px;font-weight:800;padding:4px 7px;color:var(--muted)}
#workspace .sidebar > .side-label {margin-top:5px;border-left:3px solid var(--accent);padding-left:9px}
#workspace .sidebar .side-bottom button {text-align:left;background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:11px 12px;min-height:43px;font-size:14px;font-weight:600;transition:background .18s,border-color .18s,transform .18s}
#workspace .sidebar .side-bottom button[hidden] {display:none!important}
#workspace .sidebar .side-bottom button:hover {background:var(--hover);border-color:var(--accent);transform:translateX(2px)}
#workspace .sidebar .side-bottom button.workspace-active {background:var(--hover);border-color:var(--accent);box-shadow:inset 3px 0 var(--accent)}
#workspace .sidebar .chat-list {flex:1 1 100px;min-height:65px;padding:2px 3px;overflow:auto;scrollbar-width:thin}
#workspace .sidebar .chat-item {background:transparent;border:1px solid transparent;border-radius:8px;margin-bottom:3px;gap:2px}
#workspace .sidebar .chat-item:hover {background:var(--hover)}
#workspace .sidebar .chat-item.active {background:var(--hover);border-color:var(--line)}
#workspace .sidebar .chat-open {flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;text-align:left;border:0;background:transparent;font-size:13px;font-weight:400;padding:9px 7px}
#workspace .sidebar .chat-action {flex-shrink:0;padding:5px 6px;background:transparent;border:0;color:var(--muted)}
#workspace .sidebar .chat-action:hover {color:var(--accent);background:var(--panel)}
#workspace .sidebar #logout {margin-top:auto;flex-shrink:0;min-height:42px;border:1px solid var(--line);background:var(--panel);border-radius:9px;text-align:left;padding:10px 12px}
#workspace .sidebar #logout:hover {color:#ef4444;border-color:#ef4444}
@media(prefers-reduced-motion:reduce){#workspace .sidebar button{transition:none!important;transform:none!important}}
'''
backup = Path('backups') / ('before-sidebar-v15-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir(parents=True)
shutil.copy2(p, backup / p.name)
try:
    p.write_text(old+'\n'+css,encoding='utf-8')
except Exception:
    shutil.copy2(backup/p.name,p)
    raise
print('SUCCESS: Sidebar improved and duplicate header logo hidden')
print('Backup:',backup)
