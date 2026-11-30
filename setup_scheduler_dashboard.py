from pathlib import Path
from datetime import datetime
import shutil, subprocess
root=Path.cwd()
paths=[root/'templates/index.html',root/'static/app.js',root/'static/style.css',root/'scheduler/scheduler_routes.py']
h,j,c,r=[p.read_text(encoding='utf-8-sig') for p in paths]
if 'id="scheduler-tab"' in h: raise SystemExit('Already installed')
def replace(s,a,b):
    if s.count(a)!=1: raise SystemExit('Unexpected project layout: '+a)
    return s.replace(a,b,1)
h=replace(h,'<button id="mcp-tab"','<button id="scheduler-tab" type="button">◷ Workflow Scheduler</button><button id="mcp-tab"')
page='''<section id="scheduler-page" class="page panel" hidden><h2>Workflow Scheduler</h2><p class="hint">Schedule read-only AI and MCP tasks. Keep the application running.</p><button id="sched-refresh" type="button">Refresh</button><p id="sched-status" role="status"></p><div id="sched-stats" class="sched-grid"></div><form id="sched-form"><h3 id="sched-heading">Create scheduled task</h3><label>Task name<input id="sched-name" maxlength="120" required></label><label>Capability<select id="sched-target"></select></label><label id="sched-prompt-label">Prompt<textarea id="sched-prompt" maxlength="8000" rows="4"></textarea></label><label id="sched-args-label" hidden>Arguments (JSON)<textarea id="sched-args" rows="3">{}</textarea></label><label>Schedule<select id="sched-type"><option value="interval">Interval</option><option value="once">One-time</option><option value="daily">Daily</option><option value="weekly">Weekly</option></select></label><label>Timezone<input id="sched-zone" value="Asia/Kolkata" required></label><label id="sched-min-label">Interval minutes<input id="sched-min" type="number" min="15" max="10080" value="30"></label><label id="sched-date-label" hidden>Run at (selected timezone)<input id="sched-date" type="datetime-local"></label><label id="sched-time-label" hidden>Time<input id="sched-time" type="time" value="09:00"></label><label id="sched-days-label" hidden>Days (mon,tue,wed,thu,fri,sat,sun)<input id="sched-days" value="mon,fri"></label><button class="primary" id="sched-save">Save task</button><button type="button" id="sched-cancel">Reset form</button></form><h3>Scheduled tasks</h3><div id="sched-list"></div><h3>Execution history</h3><div id="sched-history"></div></section>'''
h=replace(h,'<section id="mcp-page"',page+'<section id="mcp-page"')
j=replace(j,"'github','agents','mcp']","'github','agents','mcp','scheduler']")
j=replace(j,"mcp:'MCP Tools'","mcp:'MCP Tools',scheduler:'Workflow Scheduler'")
r=replace(r,'def scheduler_tasks(): return jsonify(tasks=list_tasks(owner()),running=ready())','''def scheduler_tasks():
        tasks=list_tasks(owner())
        with closing(connect()) as c:
            for task in tasks:
                job=engine.scheduler.get_job(str(task['id'])) if ready() else None
                next_run=getattr(job,'next_run_time',None)
                task['next_run']=next_run.isoformat() if next_run else None
                last=c.execute('SELECT status FROM scheduled_task_runs WHERE task_id=? ORDER BY id DESC LIMIT 1',(task['id'],)).fetchone()
                task['last_status']=last['status'] if last else None
        return jsonify(tasks=tasks,running=ready())''')
j+='''
;(()=>{
const el=id=>document.getElementById('sched-'+id), base='/api/scheduler/tasks';
let editing=null, busy=false, epoch=0;
const targets={agent:['research','coding','email','sql'],mcp:['calculate','get_current_datetime','get_project_info','github_repository_info','github_analyze_repository','github_languages','database_usage_stats','database_chat_stats','database_agent_stats']};
for(const [kind,names] of Object.entries(targets))for(const name of names)el('target').add(new Option(kind.toUpperCase()+' — '+name,kind+':'+name));
function fields(){const kind=el('target').value.split(':')[0],type=el('type').value;el('prompt-label').hidden=kind!=='agent';el('args-label').hidden=kind!=='mcp';el('min-label').hidden=type!=='interval';el('date-label').hidden=type!=='once';el('time-label').hidden=!['daily','weekly'].includes(type);el('days-label').hidden=type!=='weekly';}
function reset(){editing=null;el('form').reset();el('heading').textContent='Create scheduled task';fields();}
function node(tag,text){const n=document.createElement(tag);n.textContent=text;return n;}
function button(text,fn,disabled=false){const b=node('button',text);b.type='button';b.disabled=disabled;b.onclick=()=>act(fn);return b;}
async function act(fn){if(busy)return;busy=true;try{await fn();}catch(e){el('status').textContent=e.message;}finally{busy=false;}}
async function load(){const e=++epoch,d=await api(base);if(e!==epoch||$('scheduler-page').hidden)return;const ts=d.tasks;el('status').textContent=d.running?'Scheduler running':'Scheduler stopped';el('stats').replaceChildren(...[['Total',ts.length],['Active',ts.filter(t=>t.enabled).length],['Disabled',ts.filter(t=>!t.enabled).length],['Last run failed',ts.filter(t=>t.last_status==='failed').length]].map(([k,v])=>node('div',k+': '+v)));el('list').replaceChildren();for(const t of ts){const row=node('article','');row.className='sched-card';row.append(node('h4',t.name),node('p',t.target+' | '+t.schedule_type+' | '+(t.enabled?'Active':'Disabled')),node('p','Next run: '+(t.next_run?new Date(t.next_run).toLocaleString():'—')+' | Last status: '+(t.last_status||'—')));const actions=node('div','');actions.className='sched-actions';const change=async action=>{await api(base+'/'+t.id+'/'+action,{method:'POST',body:'{}'});await load();};actions.append(button(t.enabled?'Pause':'Resume',()=>change(t.enabled?'pause':'resume'),!d.running),button('Run Now',()=>change('run'),!d.running||!t.enabled||t.schedule_type==='once'),button('Edit',()=>edit(t)),button('History',()=>history(t)),button('Delete',async()=>{if(confirm('Delete task and its history?')){await api(base+'/'+t.id,{method:'DELETE'});el('history').replaceChildren();await load();}}));row.append(actions);el('list').append(row);}if(!ts.length)el('list').append(node('p','No scheduled tasks yet.'));}
function edit(t){editing=t.id;el('heading').textContent='Edit scheduled task';el('name').value=t.name;el('target').value=t.task_kind+':'+t.target;el('prompt').value=t.prompt;el('args').value=t.arguments;el('type').value=t.schedule_type;el('zone').value=t.timezone;const c=JSON.parse(t.schedule_config);el('min').value=c.minutes||30;el('date').value=(c.run_at||'').slice(0,16);el('time').value=String(c.hour??9).padStart(2,'0')+':'+String(c.minute??0).padStart(2,'0');el('days').value=c.days||'mon,fri';fields();el('form').scrollIntoView({behavior:'smooth'});}
async function history(t){const e=epoch,d=await api(base+'/'+t.id+'/history');if(e!==epoch||$('scheduler-page').hidden)return;el('history').replaceChildren(node('h4',t.name));for(const r of d.runs){let result=r.result||r.error||'';try{const parsed=JSON.parse(result);result=parsed.answer||JSON.stringify(parsed,null,2);}catch{}const details=node('details','');details.append(node('summary',r.status+' — '+r.started_at),node('pre',result));el('history').append(details);}if(!d.runs.length)el('history').append(node('p','No executions yet.'));}
el('form').onsubmit=e=>{e.preventDefault();act(async()=>{const [kind,target]=el('target').value.split(':'),type=el('type').value;let config={};if(type==='interval')config.minutes=Number(el('min').value);else if(type==='once')config.run_at=el('date').value;else{const [hour,minute]=el('time').value.split(':').map(Number);config={hour,minute};if(type==='weekly')config.days=el('days').value.trim();}const body={name:el('name').value,task_kind:kind,target,prompt:kind==='agent'?el('prompt').value:'',arguments:kind==='mcp'?JSON.parse(el('args').value):{},schedule_type:type,schedule_config:config,timezone:el('zone').value};await api(base+(editing===null?'':'/'+editing),{method:editing===null?'POST':'PATCH',body:JSON.stringify(body)});reset();await load();});};
el('target').onchange=fields;el('type').onchange=fields;el('cancel').onclick=reset;el('refresh').onclick=()=>act(load);$('scheduler-tab').onclick=()=>{showPage('scheduler');reset();el('history').replaceChildren();act(load);};$('logout').addEventListener('click',()=>{epoch++;reset();el('list').replaceChildren();el('history').replaceChildren();el('stats').replaceChildren();el('status').textContent='';});fields();
})();
'''
c+='''\n#scheduler-page [hidden]{display:none!important} #sched-form{display:grid;gap:12px;max-width:680px;margin:20px 0} #sched-form label{display:grid;gap:6px} #sched-form input,#sched-form select,#sched-form textarea{width:100%;box-sizing:border-box} .sched-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px;margin:16px 0} .sched-grid>div,.sched-card{border:1px solid var(--border,#8885);border-radius:12px;padding:14px;margin-bottom:10px} .sched-actions{display:flex;flex-wrap:wrap;gap:8px} #sched-history pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:400px;overflow:auto} #sched-history details{padding:10px;border-bottom:1px solid var(--border,#8885)}\n'''
compile(r,str(paths[3]),'exec')
subprocess.run(['node','--check','-'],input=j,encoding='utf-8',check=True)
b=root/'backups'/('before-scheduler-dashboard-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
for p in paths:
    dest=b/p.relative_to(root);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
for p,s in zip(paths,[h,j,c,r]):p.write_text(s,encoding='utf-8')
print('SUCCESS: Scheduler dashboard installed');print('Backup:',b)
