from pathlib import Path
import shutil, datetime, subprocess
root=Path.cwd()
paths=[Path('templates/index.html'),Path('static/app.js'),Path('static/style.css'),Path('notifications/notification_routes.py')]
h,j,c,r=[p.read_text(encoding='utf-8-sig') for p in paths]
if 'id="notification-bell"' in h: raise SystemExit('Already installed')
anchor='<div class="user-pill" id="user-email"></div>'
assert h.count(anchor)==1, 'Header changed; no files modified'
h=h.replace(anchor,anchor+'''<div class="nt-wrap"><button type="button" id="notification-bell" aria-label="Notifications" aria-expanded="false">🔔 <span id="nt-count" hidden></span></button><section id="nt-panel" hidden aria-label="Notifications"><div class="nt-head"><strong>Notifications</strong><button type="button" id="nt-close" aria-label="Close">×</button></div><div class="nt-actions"><button type="button" id="nt-all">Mark all as read</button><button type="button" id="nt-test">Test notification</button></div><p id="nt-status" role="status"></p><div id="nt-list"></div></section></div>''')
anchor="@app.patch('/api/notifications/<int:nid>/read')\n"
assert r.count(anchor)==1
if not r.split(anchor,1)[1].startswith('    @login_required'):
    r=r.replace(anchor,anchor+'    @login_required\n')
j+='''
// Notification center
(()=>{
 const bell=$('notification-bell'),panel=$('nt-panel'),list=$('nt-list'),status=$('nt-status');
 let epoch=0, pending=false;
 const active=()=>!$('workspace').hidden;
 function close(){panel.hidden=true;bell.setAttribute('aria-expanded','false');}
 function reset(){epoch++;pending=false;close();list.replaceChildren();status.textContent='';$('nt-count').hidden=true;$('nt-count').textContent='';}
 async function refresh(){if(!active()||pending)return;pending=true;const e=epoch;try{
 const d=await api('/api/notifications/unread');if(e!==epoch||!active())return;
 $('nt-count').textContent=d.count>99?'99+':String(d.count);$('nt-count').hidden=!d.count;
 if(!panel.hidden){const data=await api('/api/notifications');if(e!==epoch||!active()||panel.hidden)return;list.replaceChildren();
 for(const n of data.notifications){const item=document.createElement('article');item.className='nt-item'+(n.is_read?'':' nt-unread');const title=document.createElement('strong');title.textContent=n.title;const msg=document.createElement('p');msg.textContent=n.message;const time=document.createElement('small');time.textContent=n.created_at||'';const actions=document.createElement('div');actions.className='nt-actions';
 if(!n.is_read){const b=document.createElement('button');b.textContent='Mark read';b.onclick=()=>change('/api/notifications/'+n.id+'/read','PATCH');actions.append(b);}
 const del=document.createElement('button');del.textContent='Delete';del.onclick=()=>change('/api/notifications/'+n.id,'DELETE');actions.append(del);item.append(title,msg,time,actions);list.append(item);}
 if(!data.notifications.length)list.textContent='No notifications yet.';}
 status.textContent='';
 }catch(err){if(e===epoch&&active())status.textContent=err.message;}finally{if(e===epoch)pending=false;}}
 async function change(url,method){const e=epoch;try{await api(url,{method,body:JSON.stringify({})});if(e===epoch)await refresh();}catch(err){if(e===epoch)status.textContent=err.message;}}
 bell.onclick=()=>{if(!panel.hidden){close();return;}panel.hidden=false;bell.setAttribute('aria-expanded','true');refresh();};
 $('nt-close').onclick=close;$('nt-all').onclick=()=>change('/api/notifications/read-all','POST');$('nt-test').onclick=()=>change('/api/notifications/test','POST');
 document.addEventListener('keydown',e=>{if(e.key==='Escape')close();});
 document.addEventListener('click',e=>{if(!e.target.closest('.nt-wrap'))close();});
 new MutationObserver(()=>{reset();if(active())refresh();}).observe($('workspace'),{attributes:true,attributeFilter:['hidden']});
 setInterval(()=>{if(active())refresh();},30000);if(active())refresh();
})();
'''
c+='''
/* Notification center */
.nt-wrap{position:relative;flex-shrink:0}#notification-bell{position:relative;white-space:nowrap}#nt-count{background:#b91c1c;color:white;border-radius:20px;padding:2px 6px;font-size:11px}#nt-panel[hidden],#nt-count[hidden]{display:none!important}#nt-panel{position:absolute;right:0;top:calc(100% + 10px);width:min(360px,85vw);max-height:70vh;overflow:auto;z-index:1000;background:#20232e;color:#f1f5f9;border:1px solid #475569;border-radius:12px;padding:14px;box-shadow:0 12px 32px #0004}html[data-theme="light"] #nt-panel,body[data-theme="light"] #nt-panel,body.light #nt-panel{background:#fff;color:#172033;border-color:#cbd5e1}.nt-head,.nt-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.nt-head{justify-content:space-between}.nt-actions button{font-size:12px;padding:5px 8px}.nt-item{padding:12px 0;border-top:1px solid #64748b66;overflow-wrap:anywhere}.nt-unread{border-left:3px solid #8175ef;padding-left:9px}.nt-item p{white-space:pre-wrap;margin:6px 0}.nt-item small{opacity:.8}.nt-item .nt-actions{margin-top:8px}#nt-status{font-size:12px}
'''
compile(r,str(paths[3]),'exec')
subprocess.run(['node','--check','-'],input=j,encoding='utf-8',check=True)
backup=Path('backups')/('before-notification-ui-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
for p in paths:
    dest=backup/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
try:
    for p,s in zip(paths,[h,j,c,r]):p.write_text(s,encoding='utf-8')
except Exception:
    for p in paths:shutil.copy2(backup/p,p)
    raise
print('SUCCESS: Notification UI installed and authentication checked')
print('Backup:',backup)
