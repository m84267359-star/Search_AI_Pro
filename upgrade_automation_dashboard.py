from pathlib import Path
from datetime import datetime
import shutil, subprocess
root=Path.cwd()
js=root/'static/app.js'
css=root/'static/style.css'
s=js.read_text(encoding='utf-8')
c=css.read_text(encoding='utf-8')
marker='// AUTOMATION_DASHBOARD_V1'
if marker in s:
    print('Already installed'); raise SystemExit(0)
anchor='function reset(){ $(\'agent-prompt\').value=' 
if s.count(anchor)!=1: raise SystemExit('Agent reset anchor not found; no changes made')
helper=r'''
// AUTOMATION_DASHBOARD_V1
function clearWorkflow(){document.getElementById('automation-summary')?.remove();}
function showWorkflow(d){
 clearWorkflow();
 if(!Array.isArray(d.steps))return;
 const panel=document.createElement('section');panel.id='automation-summary';panel.className='automation-summary';
 function el(tag,text,parent){const n=document.createElement(tag);n.textContent=text;parent.append(n);return n;}
 el('h3','Workflow execution summary',panel);
 el('p',`Completed · ${d.steps.length} tasks · ${d.elapsed_seconds??'Unknown'} seconds`,panel);
 el('p',`Input: ${d.input_tokens??'Unknown'} · Output: ${d.output_tokens??'Unknown'} · Thinking: ${d.thinking_tokens??'Not reported'} · Usage saved: ${d.usage_saved?'Yes':'No'}`,panel);
 const planner=el('details','',panel);el('summary','Task planner',planner);
 for(const p of d.plan||[])el('p',`${p.agent}: ${p.task}`,planner);
 if(d.planner_usage){const p=d.planner_usage;el('p',`${p.model} · Input: ${p.input_tokens??'Unknown'} · Output: ${p.output_tokens??'Unknown'}`,planner);}
 d.steps.forEach((step,i)=>{
 const detail=el('details','',panel);el('summary',`${i+1}. ${step.agent} — Completed · ${step.elapsed_seconds??'Unknown'}s`,detail);
 el('p',`${step.model} · Input: ${step.input_tokens??'Unknown'} · Output: ${step.output_tokens??'Unknown'} · Thinking: ${step.thinking_tokens??'Not reported'}`,detail);
 const answer=el('div','',detail);answer.className='message-content';renderMarkdown(answer,String(step.answer||''));
 for(const source of step.sources||[]){try{const u=new URL(source.url);if(!['https:','http:'].includes(u.protocol))continue;const a=el('a',source.title||u.href,detail);a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';a.className='automation-source';}catch{}}
 });
 $('agent-answer').before(panel);
}
'''
s=s.replace(anchor,helper+anchor,1)
s=s.replace(anchor,anchor.replace('reset(){','reset(){ clearWorkflow();'),1)
start=s.index("$('agent-form').onsubmit=")
end=s.index("$('agent-clear').onclick=reset;",start)
part=s[start:end]
a='lock(true);'; b="renderMarkdown($('agent-answer'),d.answer);"
if part.count(a)!=1 or part.count(b)!=1: raise SystemExit('Agent submit anchors changed; no changes made')
part=part.replace(a,a+'clearWorkflow();').replace(b,b+"if(selected==='automation')showWorkflow(d);")
s=s[:start]+part+s[end:]
c+='\n/* AUTOMATION_DASHBOARD_V1 */\n.automation-summary{border:1px solid currentColor;border-radius:12px;padding:16px;margin:16px 0;overflow-wrap:anywhere}.automation-summary details{border:1px solid #80808055;border-radius:8px;padding:12px;margin:8px 0}.automation-summary summary{cursor:pointer;font-weight:600}.automation-summary p{margin:8px 0}.automation-source{display:block;margin:6px 0}\n'
subprocess.run(['node','--check','-'],input=s,encoding='utf-8',check=True)
backup=root/'backups'/('before-automation-dashboard-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'));backup.mkdir(parents=True)
for p in (js,css):shutil.copy2(p,backup/p.name)
try:
 js.write_text(s,encoding='utf-8');css.write_text(c,encoding='utf-8')
except Exception:
 for p in (js,css):shutil.copy2(backup/p.name,p)
 raise
print('SUCCESS: Automation dashboard installed. Backup:',backup)
