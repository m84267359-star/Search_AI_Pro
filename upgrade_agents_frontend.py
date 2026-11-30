from pathlib import Path
from datetime import datetime
import shutil, subprocess
root=Path.cwd()
paths=[root/'templates/index.html',root/'static/app.js',root/'static/style.css']
h,j,c=[p.read_text(encoding='utf-8') for p in paths]
if 'AI_AGENTS_UI_V1' in j: raise SystemExit('Already installed')
def replace(s,a,b):
    if s.count(a)!=1: raise SystemExit('Unexpected source: '+a)
    return s.replace(a,b,1)
h=replace(h,'<button id="github-tab"','<button id="agents-tab" type="button">✦ AI Agents</button><button id="github-tab"')
h=replace(h,'<section id="github-page"', '''<section id="agents-page" class="page panel" hidden>
<div class="agent-heading"><h2>AI Agents</h2><p class="hint">Specialized assistants for your tasks.</p></div>
<p id="agents-status" role="status"></p><div id="agents-grid" class="agents-grid"></div>
<section id="agent-work" class="agent-work" hidden><h3 id="agent-name"></h3><form id="agent-form"><label>Task<textarea id="agent-prompt" rows="5" maxlength="8000" required placeholder="Describe your task..."></textarea></label><div class="agent-actions"><button class="primary" id="agent-run" type="submit">Run agent</button><button id="agent-clear" type="button">Clear</button></div></form><p id="agent-meta" class="hint" role="status"></p><div id="agent-answer" class="message-content"></div><button id="agent-copy" type="button" disabled>Copy response</button></section>
</section><section id="github-page"''')
j=replace(j,"'admin','github'])", "'admin','github','agents'])")
j=replace(j,"github:'GitHub Repository'})", "github:'GitHub Repository',agents:'AI Agents'})")
j+='''
// AI_AGENTS_UI_V1
(function(){
 let selected=null, running=false, epoch=0;
 const icons={research:'◎',coding:'⌘',document:'▤',data:'▥',email:'✉',automation:'↻',github:'◇',sql:'▦'};
 function reset(){ $('agent-prompt').value=''; $('agent-answer').replaceChildren(); delete $('agent-answer').dataset.raw; $('agent-meta').textContent=''; $('agent-copy').disabled=true; }
 function lock(on){running=on;$('agent-run').disabled=on;$('agent-clear').disabled=on;$('agent-prompt').disabled=on;for(const b of $('agents-grid').querySelectorAll('button'))b.disabled=on||b.dataset.enabled!=='true';}
 async function load(){const v=epoch; $('agents-status').textContent='Loading agents…';try{const d=await api('/api/agents');if(v!==epoch)return;const grid=$('agents-grid');grid.replaceChildren();for(const a of d.agents){const card=document.createElement('article');card.className='agent-card';const icon=document.createElement('span');icon.className='agent-icon';icon.textContent=icons[a.id]||'✦';const title=document.createElement('h3');title.textContent=a.name;const desc=document.createElement('p');desc.textContent=a.description;const status=document.createElement('small');status.textContent=a.enabled?'Available':'Coming soon';status.className=a.enabled?'agent-ready':'hint';const b=document.createElement('button');b.type='button';b.dataset.enabled=String(a.enabled);b.disabled=!a.enabled||running;b.textContent=a.enabled?'Open agent':'Coming soon';b.onclick=()=>{if(running)return;selected=a.id;reset();$('agent-name').textContent=a.name;$('agent-work').hidden=false;$('agent-prompt').focus();};card.append(icon,title,desc,status,b);grid.append(card);} $('agents-status').textContent='';}catch(e){if(v===epoch)$('agents-status').textContent=e.message;}}
 $('agents-tab').onclick=()=>{showPage('agents');if(!running)load();};
 $('agent-form').onsubmit=async e=>{e.preventDefault();if(running||!selected)return;const prompt=$('agent-prompt').value.trim();if(!prompt)return;const v=epoch;lock(true);$('agent-answer').replaceChildren();delete $('agent-answer').dataset.raw;$('agent-copy').disabled=true;$('agent-meta').textContent='Generating response…';try{const d=await api('/api/agents/run',json('POST',{agent_id:selected,prompt}));if(v!==epoch)return;renderMarkdown($('agent-answer'),d.answer);$('agent-meta').textContent=d.model+' · Input: '+(d.input_tokens??'Unknown')+' · Output: '+(d.output_tokens??'Unknown')+' · Thinking: '+(d.thinking_tokens??'Not reported');$('agent-copy').disabled=false;}catch(err){if(v===epoch)$('agent-meta').textContent=err.message;}finally{if(v===epoch)lock(false);}};
 $('agent-clear').onclick=reset;
 $('agent-copy').onclick=()=>navigator.clipboard.writeText($('agent-answer').dataset.raw||$('agent-answer').textContent).then(()=>toast('Copied')).catch(()=>toast('Copy failed'));
 $('logout').addEventListener('click',()=>{epoch++;selected=null;reset();$('agent-work').hidden=true;$('agents-grid').replaceChildren();$('agents-status').textContent='';lock(false);});
})();
'''
c+='''
/* AI_AGENTS_UI_V1 */
#agents-page{overflow:auto}.agents-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:16px;margin:18px 0}.agent-card,.agent-work{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:20px}.agent-card{display:flex;flex-direction:column;gap:10px;transition:transform .18s,border-color .18s}.agent-card:hover{transform:translateY(-2px);border-color:var(--accent)}.agent-card h3,.agent-card p{margin:0}.agent-card p{color:var(--muted);flex:1}.agent-icon{font-size:28px;color:var(--accent)}.agent-ready{color:#16a34a}.agent-card button{margin-top:6px}.agent-card button:disabled{cursor:not-allowed}.agent-work{margin-top:20px}.agent-work[hidden]{display:none!important}.agent-work textarea{width:100%}.agent-actions{display:flex;gap:10px;flex-wrap:wrap}.agent-work .message-content{overflow-wrap:anywhere;margin:16px 0}.agent-heading h2{margin-bottom:4px}
'''
subprocess.run(['node','--check','-'],input=j,encoding='utf-8',check=True)
backup=root/'backups'/('before-agents-ui-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
for p in paths:
    dest=backup/p.relative_to(root);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
try:
    for p,s in zip(paths,[h,j,c]):p.write_text(s,encoding='utf-8')
except Exception:
    for p in paths:shutil.copy2(backup/p.relative_to(root),p)
    raise
print('SUCCESS: AI Agents dashboard installed')
print('Backup:',backup)
