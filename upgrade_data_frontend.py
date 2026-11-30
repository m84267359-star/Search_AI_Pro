from pathlib import Path
from datetime import datetime
import ast, shutil, subprocess, re
from plotly.offline import get_plotlyjs
root=Path.cwd()
paths=[Path('templates/index.html'),Path('static/app.js'),Path('static/style.css'),Path('agents/agent_registry.py')]
h,j,c,r=[p.read_text(encoding='utf-8') for p in paths]
def rep(s,a,b):
    if s.count(a)!=1: raise SystemExit('Unexpected source: '+a[:100])
    return s.replace(a,b,1)
if 'DATA_ANALYST_UI_V1' in j: raise SystemExit('Already installed')
if not Path('agents/data_routes.py').exists(): raise SystemExit('Install data API first')
h=rep(h,'<section id="agent-work"', '''<section id="data-work" class="agent-work" hidden>
<h3>Data Analyst Agent</h3><p class="hint">CSV or XLSX, up to 5 MB. Files are processed for each request. AI analysis sends computed statistics to Gemini.</p>
<label>Dataset<input id="data-file" type="file" accept=".csv,.xlsx"></label>
<div class="agent-actions"><button id="data-preview" type="button" class="primary">Preview dataset</button><button id="data-clear" type="button">Clear</button></div>
<p id="data-status" role="status"></p><div id="data-stats" class="stats"></div><div id="data-table" class="data-scroll"></div>
<div id="data-controls" hidden><h3>Visualization</h3><div class="data-options"><label>Category / X<select id="data-x"></select></label><label>Numeric value / Y<select id="data-y"></select></label><label>Chart<select id="data-kind"><option value="bar">Bar</option><option value="line">Line</option><option value="scatter">Scatter</option><option value="pie">Pie</option></select></label></div><button id="data-chart" type="button">Generate chart</button><div id="data-plot"></div><h3>AI insights</h3><label>Question<textarea id="data-prompt" rows="4" maxlength="8000">Analyze this dataset and explain the key findings.</textarea></label><button id="data-analyze" class="primary" type="button">Analyze data</button><p id="data-meta" class="hint"></p><div id="data-answer" class="message-content"></div></div></section><section id="agent-work"''')
h=rep(h,'<script src="/static/app.js">','<script src="/static/vendor/plotly.min.js"></script><script src="/static/app.js">')
j=rep(j,"selected=a.id;reset();", "selected=a.id;reset();$('data-work').hidden=a.id!=='data';if(a.id==='data'){$('agent-work').hidden=true;$('data-file').focus();return;}")
j+=r'''
// DATA_ANALYST_UI_V1
(function(){
let epoch=0, controller=null, ready=false;
const ids=['data-file','data-preview','data-chart','data-analyze','data-x','data-y','data-kind','data-prompt'];
function lock(on){for(const id of ids)$(id).disabled=on;}
function clear(){epoch++;controller?.abort();controller=null;ready=false;lock(false);$('data-file').value='';$('data-controls').hidden=true;for(const id of ['data-stats','data-table','data-answer','data-meta','data-status'])$(id).replaceChildren();delete $('data-answer').dataset.raw;if(window.Plotly)Plotly.purge($('data-plot'));}
async function run(action,extra,render){const file=$('data-file').files[0];if(!file){$('data-status').textContent='Choose a dataset first.';return;}if(file.size>5*1024*1024){$('data-status').textContent='File exceeds 5 MB.';return;}if(controller)return;const v=epoch;controller=new AbortController();const form=new FormData();form.append('file',file);for(const [k,val] of Object.entries(extra))form.append(k,val);lock(true);$('data-status').textContent='Processing…';try{const d=await api('/api/agents/data/'+action,{method:'POST',body:form,signal:controller.signal});if(v!==epoch)return;await render(d);if(v===epoch)$('data-status').textContent='Completed.';}catch(e){if(v===epoch)$('data-status').textContent=e.message;}finally{if(v===epoch){controller=null;lock(false);}}}
$('data-clear').onclick=clear;
$('data-file').onchange=()=>{ready=false;$('data-controls').hidden=true;for(const id of ['data-stats','data-table','data-answer','data-meta','data-status'])$(id).replaceChildren();delete $('data-answer').dataset.raw;if(window.Plotly)Plotly.purge($('data-plot'));};
$('data-preview').onclick=()=>run('preview',{},d=>{const s=d.summary;const stats=$('data-stats');stats.replaceChildren();for(const [k,val] of [['Rows',s.rows],['Columns',s.columns],['Missing values',s.missing_values],['Duplicate rows',s.duplicate_rows]]){const b=document.createElement('div');b.className='stat';const n=document.createElement('b');n.textContent=val;const l=document.createElement('span');l.textContent=k;b.append(n,l);stats.append(b);}const table=document.createElement('table');const head=table.createTHead().insertRow();for(const k of s.column_names){const th=document.createElement('th');th.textContent=k;head.append(th);}const body=table.createTBody();for(const row of d.preview){const tr=body.insertRow();for(const k of s.column_names)tr.insertCell().textContent=row[k]??'';}$('data-table').replaceChildren(table);$('data-x').replaceChildren(...s.column_names.map(k=>new Option(k,k)));$('data-y').replaceChildren(...Object.keys(s.statistics).map(k=>new Option(k,k)));ready=true;$('data-controls').hidden=false;});
$('data-chart').onclick=()=>{if(!ready)return;run('chart',{x:$('data-x').value,y:$('data-y').value,kind:$('data-kind').value},async d=>{if(!window.Plotly)throw Error('Plotly did not load');await Plotly.react($('data-plot'),d.chart.data,{...d.chart.layout,autosize:true,height:380,template:undefined,paper_bgcolor:'transparent',plot_bgcolor:'transparent',font:{color:getComputedStyle($('data-work')).color}},{responsive:true,displaylogo:false});$('data-meta').textContent=d.sampled?'Chart uses first 500 rows.':'';});};
$('data-analyze').onclick=()=>{if(!ready)return;const prompt=$('data-prompt').value.trim();if(!prompt)return;run('analyze',{prompt},d=>{renderMarkdown($('data-answer'),d.answer);$('data-meta').textContent=d.model+' · Input: '+(d.input_tokens??'Unknown')+' · Output: '+(d.output_tokens??'Unknown')+' · Usage saved: '+(d.usage_saved?'Yes':'No');});};
$('logout').addEventListener('click',()=>{clear();$('data-work').hidden=true;});
})();
'''
c+='\n/* DATA_ANALYST_UI_V1 */\n#data-work[hidden],#data-controls[hidden]{display:none!important}.data-scroll{overflow:auto;max-height:340px;margin:16px 0}.data-scroll table{border-collapse:collapse;width:100%;font-size:13px}.data-scroll th,.data-scroll td{padding:9px;border:1px solid var(--line);text-align:left;white-space:nowrap}.data-options{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}#data-plot{min-width:0;width:100%;overflow:hidden}#data-work input[type=file]{max-width:100%}\n'
r,n=re.subn(r"('data':\s*\{[^\n]*?'enabled':\s*)False",r'\g<1>True',r)
if n!=1: raise SystemExit('Unexpected data registry')
# Data uses multipart endpoints, not generic text dispatch.
r=rep(r,"    if agent_id == 'research':", "    if agent_id == 'data':\n        raise ValueError('Use the dataset upload endpoints for Data Analyst')\n    if agent_id == 'research':")
ast.parse(r)
subprocess.run(['node','--check','-'],input=j,encoding='utf-8',check=True)
v=Path('static/vendor/plotly.min.js')
if v.exists(): raise SystemExit('Plotly vendor file already exists; no changes made')
plot=get_plotlyjs()
b=Path('backups')/('before-data-ui-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
for p in paths:
    dest=b/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
try:
    v.parent.mkdir(parents=True,exist_ok=True);v.write_text(plot,encoding='utf-8')
    for p,s in zip(paths,[h,j,c,r]):p.write_text(s,encoding='utf-8')
except Exception:
    for p in paths:shutil.copy2(b/p,p)
    v.unlink(missing_ok=True)
    raise
print('SUCCESS: Data Analyst dashboard installed and enabled. Backup:',b)
