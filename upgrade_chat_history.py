from pathlib import Path
from datetime import datetime
import shutil, subprocess
p=Path('static/app.js'); c=Path('static/style.css')
j=p.read_text(encoding='utf-8-sig'); s=c.read_text(encoding='utf-8-sig')
marker='SEARCH_AI_HISTORY_V16'
if marker in j or marker in s: raise SystemExit('Upgrade already present; no changes made.')
if 'SEARCH_AI_FRONTEND_V14' not in j or "const list=$('chat-list');list.replaceChildren();for(const c of chats)" not in j: raise SystemExit('Frontend differs from inspected version; no changes made.')
j=j.replace("const list=$('chat-list');list.replaceChildren();for(const c of chats)","const list=$('chat-list');list.replaceChildren();let previousGroup=null;for(const c of chats)",1)
j=j.replace("for(const c of chats){const row=", "for(const c of chats){const group=historyDateGroup(c.updated_at||c.created_at);if(group!==previousGroup){const heading=document.createElement('div');heading.className='history-date';heading.textContent=group;list.append(heading);previousGroup=group;}const row=",1)
j += '''
// SEARCH_AI_HISTORY_V16
function historyDateGroup(value){
 const date=new Date(value);if(!value||!Number.isFinite(date.getTime()))return 'Conversations';
 const now=new Date();const day=d=>Date.UTC(d.getFullYear(),d.getMonth(),d.getDate());
 const diff=(day(now)-day(date))/86400000;
 return diff<=0?'Today':diff===1?'Yesterday':diff<=7?'Previous 7 days':'Older';
}
(function(){
 const side=document.querySelector('#workspace .sidebar'), filter=$('chat-filter'), list=$('chat-list');
 const label=side.querySelector(':scope > .side-label');
 const toggle=document.createElement('button');toggle.type='button';toggle.id='chat-history-toggle';toggle.setAttribute('aria-controls','chat-history-panel');
 const panel=document.createElement('section');panel.id='chat-history-panel';
 toggle.innerHTML='<span aria-hidden="true">&#8634;</span><span>Chat History</span><span class="history-chevron" aria-hidden="true">&#8250;</span>';
 side.insertBefore(toggle,side.querySelector('.side-bottom'));toggle.after(panel);
 panel.append(filter,label,list);label.textContent='SAVED CONVERSATIONS';filter.placeholder='Search chat history';filter.setAttribute('aria-label','Search chat history');
 function setOpen(open){panel.hidden=!open;toggle.setAttribute('aria-expanded',String(open));if(open){refreshChats().catch(e=>toast(e.message));}}
 toggle.onclick=()=>setOpen(panel.hidden);setOpen(false);
 $('logout').addEventListener('click',()=>{setOpen(false);filter.value='';list.replaceChildren();});
})();
'''
s+='''
/* SEARCH_AI_HISTORY_V16 */
#workspace #chat-history-toggle {display:flex;align-items:center;gap:10px;min-height:44px;flex-shrink:0;text-align:left;background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:11px 12px;font-weight:600;color:inherit;transition:background .18s,border-color .18s}
#workspace #chat-history-toggle:hover,#workspace #chat-history-toggle[aria-expanded=true]{background:var(--hover);border-color:var(--accent)}
#chat-history-toggle .history-chevron{margin-left:auto;font-size:22px;line-height:1;transition:transform .18s}
#chat-history-toggle[aria-expanded=true] .history-chevron{transform:rotate(90deg)}
#workspace #chat-history-panel{display:flex;flex-direction:column;gap:8px;min-height:0;flex:1 1 180px;overflow:hidden;border:1px solid var(--line);border-radius:10px;padding:8px;background:var(--bg)}
#workspace #chat-history-panel[hidden]{display:none!important}
#workspace #chat-history-panel #chat-filter{width:100%;min-width:0;box-sizing:border-box;flex-shrink:0;font-size:13px}
#workspace #chat-history-panel #chat-list{min-height:40px;flex:1;overflow:auto}
#workspace .history-date{font-size:10px;font-weight:700;color:var(--muted);padding:10px 5px 5px;text-transform:uppercase;letter-spacing:.7px}
#workspace #chat-history-panel #chat-list:empty::after{content:'No conversations found';font-size:12px;color:var(--muted);padding:8px;display:block}
#workspace .sidebar .side-bottom{flex-shrink:0}
#workspace .sidebar #logout{margin-top:auto}
@media(prefers-reduced-motion:reduce){#chat-history-toggle .history-chevron{transition:none}}
'''
subprocess.run(['node','--check','-'],input=j,encoding='utf-8',check=True)
b=Path('backups')/('before-chat-history-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'));b.mkdir(parents=True)
for f in (p,c): shutil.copy2(f,b/f.name)
try:
 p.write_text(j,encoding='utf-8');c.write_text(s,encoding='utf-8')
except Exception:
 for f in (p,c):shutil.copy2(b/f.name,f)
 raise
print('SUCCESS: Chat History button installed; JavaScript syntax checked')
print('Backup:',b)
