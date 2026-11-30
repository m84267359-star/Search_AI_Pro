from pathlib import Path
from datetime import datetime
import shutil, subprocess

CSS = r'''
/* SEARCH_AI_FRONTEND_V14 */
body.dark {--bg:#0e1220;--side:#111625;--panel:#171e30;--line:#29334a;--hover:#222b42;--accent:#7965e8}
body.light {--bg:#f8f9fc;--side:#f0f2f8;--panel:#fff;--line:#dce1ec;--hover:#e9e7fa;--accent:#6955d5}
#workspace .sidebar {width:270px;padding:20px 14px 12px;gap:12px}
#workspace .sidebar .brand {padding:4px 5px 10px}
#workspace .side-bottom {border-top:0;padding-top:4px;gap:5px}
#workspace .side-bottom button {background:transparent;border:1px solid transparent;border-radius:9px;padding:10px 12px}
#workspace .side-bottom button:hover,#workspace .side-bottom button.workspace-active {background:var(--hover);border-color:var(--line)}
#workspace .side-bottom button.workspace-active {box-shadow:inset 3px 0 var(--accent)}
#workspace .chat-list {min-height:60px;flex:1}
#workspace .chat-item {margin-bottom:3px}
#workspace .chat-open {padding:9px 10px;font-size:14px;min-width:0}
#workspace #logout {margin-top:auto;text-align:left;color:var(--muted)}
#workspace header {height:70px;flex-shrink:0;gap:12px}
#workspace header small {font-size:12px}
#chat-page {position:relative;background:radial-gradient(ellipse at 50% 0%,rgba(121,101,232,.07),transparent 55%)}
#chat-page .messages {padding:24px max(20px,calc((100% - 850px)/2));min-height:0}
#chat-page .empty {margin:clamp(18px,7vh,80px) auto 16px;max-width:720px}
#chat-page .sparkle {display:grid;place-items:center;width:66px;height:66px;margin:0 auto 22px;border:1px solid var(--line);border-radius:22px;background:var(--panel);font-size:38px;box-shadow:0 10px 35px rgba(121,101,232,.14)}
#chat-page .empty h1 {font-size:clamp(24px,3vw,34px);letter-spacing:-1px;margin:0 0 12px;line-height:1.2}
#chat-page .empty p {font-size:15px;line-height:1.6;margin:0 0 24px}
#chat-page .suggestions {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;max-width:600px;margin:26px auto 0}
#chat-page .suggestions button {display:flex;flex-direction:column;align-items:flex-start;text-align:left;gap:7px;background:var(--panel);padding:16px;border-radius:14px;min-width:0}
#chat-page .suggestions button:hover {border-color:var(--accent);transform:translateY(-2px)}
#chat-page .suggestions strong {font-size:14px}
#chat-page .suggestions small {color:var(--muted);font-size:12px;line-height:1.4}
#chat-page .suggestion-icon {color:var(--accent);font-size:22px;line-height:1}
#chat-page .composer {max-width:900px;padding:12px 24px 16px;flex-shrink:0}
#chat-page .composer-tools {justify-content:flex-start;gap:8px;padding:10px 12px 0;margin:0;background:var(--panel);border:1px solid var(--line);border-bottom:0;border-radius:18px 18px 0 0}
#chat-page .composer-tools select {max-width:100%;min-width:0;font-size:12px;padding:7px 9px}
#chat-page .composer-tools label {display:flex;align-items:center;gap:6px;font-size:12px}
#chat-page .composer-tools button {font-size:12px;padding:8px 10px}
#chat-page .compose-row {border-top:0;border-radius:0 0 18px 18px;padding:12px;gap:8px}
#chat-page .compose-row textarea {min-width:0;resize:vertical;padding:10px;line-height:1.6}
#chat-page .compose-row textarea:focus {outline:0}
#chat-page .composer:focus-within .compose-row,#chat-page .composer:focus-within .composer-tools {border-color:var(--accent)}
#chat-page #send,#chat-page #voice {width:44px;height:44px;flex-shrink:0;padding:8px;display:grid;place-items:center}
#chat-page .message.user {margin-left:auto;max-width:85%;width:fit-content;border:1px solid var(--line);border-radius:18px 18px 5px 18px}
#chat-page .message.assistant {padding:18px 0;border-bottom:1px solid var(--line)}
#chat-page .role {letter-spacing:.6px;font-size:11px}
#workspace button:focus-visible,#workspace select:focus-visible {outline:2px solid var(--accent);outline-offset:2px}
#workspace .panel:not(.github-page) {padding-top:32px}
#workspace .stat {box-shadow:0 5px 20px rgba(0,0,0,.04)}
@media(max-width:780px){#workspace .sidebar{width:min(270px,85vw);left:-300px}#workspace .sidebar.open{left:0}#workspace header{height:60px;padding:0 10px;gap:8px}#workspace header small{display:none}#chat-page .composer{padding:8px 12px 12px}#chat-page .messages{padding:16px}#chat-page .empty{margin-top:20px}#chat-page .suggestions{gap:8px}#chat-page .suggestions button{padding:12px}#chat-page .composer-tools{gap:6px}#chat-page .composer-tools select{max-width:100%}}
@media(max-width:380px){#chat-page .suggestions{grid-template-columns:1fr}#chat-page .message.user{max-width:95%}}
@media(prefers-reduced-motion:reduce){#workspace button{transition:none!important;transform:none!important}}
'''
JS = r'''
// SEARCH_AI_FRONTEND_V14
(function(){
 const side=document.querySelector('#workspace .sidebar');
 const nav=side.querySelector('.side-bottom');
 const label=side.querySelector(':scope > .side-label');
 const logout=document.getElementById('logout');
 side.insertBefore(nav,label); side.append(logout);
 // Keep original navigation elements and all registered handlers.
 const cards=[['◎','Search the web','Find relevant information','Search the web for recent developments in AI agents.'],['⌘','Write code','Build and debug projects','Help me build a Python Flask API step by step.'],['▤','Analyze documents','Explore your uploaded files',null],['◇','Explore repositories','Understand source code',null]];
 function decorate(){
  const empty=document.querySelector('#messages .empty');
  if(!empty||empty.dataset.frontendV14)return;
  empty.dataset.frontendV14='1';
  const old=empty.querySelector('.suggestions'); if(old)old.remove();
  const grid=document.createElement('div');grid.className='suggestions';
  cards.forEach(([icon,title,description,prompt],i)=>{
   const b=document.createElement('button');b.type='button';
   const a=document.createElement('span');a.className='suggestion-icon';a.textContent=icon;a.setAttribute('aria-hidden','true');
   const t=document.createElement('strong');t.textContent=title;
   const d=document.createElement('small');d.textContent=description;b.append(a,t,d);
   b.onclick=()=>{if(busy)return;if(i===2){document.getElementById('documents-tab').click();return;}if(i===3){document.getElementById('github-tab').click();return;}const field=document.getElementById('prompt');field.value=prompt;field.focus();};
   grid.append(b);
  });empty.append(grid);
 }
 decorate();new MutationObserver(decorate).observe(document.getElementById('messages'),{childList:true});
})();
'''

def main():
    root=Path.cwd(); paths=[root/'static/style.css',root/'static/app.js']
    old=[p.read_text(encoding='utf-8-sig') for p in paths]
    if any('SEARCH_AI_FRONTEND_V14' in s for s in old):
        raise SystemExit('Upgrade already present; no files changed.')
    html=(root/'templates/index.html').read_text(encoding='utf-8-sig')
    for anchor in ['class="sidebar"','class="side-bottom"','id="messages"','id="logout"','class="composer-tools"']:
        if anchor not in html: raise SystemExit('Missing expected HTML: '+anchor)
    new=[old[0]+'\n'+CSS,old[1]+'\n'+JS]
    subprocess.run(['node','--check','-'],input=new[1],encoding='utf-8',check=True)
    backup=root/'backups'/('before-frontend-v14-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'));backup.mkdir(parents=True)
    for p in paths: shutil.copy2(p,backup/p.name)
    try:
        for p,s in zip(paths,new):p.write_text(s,encoding='utf-8')
    except Exception:
        for p in paths:shutil.copy2(backup/p.name,p)
        raise
    print('SUCCESS: Frontend V14 installed; JavaScript syntax checked')
    print('Backup:',backup.relative_to(root))
if __name__=='__main__':main()
