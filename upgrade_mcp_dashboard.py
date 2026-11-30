from pathlib import Path
import shutil, datetime, re, subprocess, sys
root=Path.cwd()
paths=[Path(x) for x in ('app.py','templates/index.html','static/app.js','static/style.css')]
old={p:p.read_text(encoding='utf-8') for p in paths}
app,html,js,css=[old[p] for p in paths]
assert 'MCP_DASHBOARD_V1' not in app, 'Already installed'
assert html.count('<button id="agents-tab"')==1
html=html.replace('<button id="agents-tab"','<button id="mcp-tab" type="button">⚙ MCP Tools</button><button id="agents-tab"',1)
assert '<section id="agents-page"' in html
html=html.replace('<section id="agents-page"','''<section id="mcp-page" class="page panel" hidden><h2>MCP Tools</h2><p class="hint">Discover and test permitted MCP tools.</p><button id="mcp-refresh" type="button">Test connection / Refresh tools</button><p id="mcp-status" role="status"></p><div id="mcp-list" class="mcp-grid"></div><form id="mcp-form"><h3>Manual tool test</h3><select id="mcp-select" required></select><label for="mcp-args">Arguments (JSON)</label><textarea id="mcp-args" rows="5" maxlength="2000">{}</textarea><button class="primary" id="mcp-run">Run tool</button></form><pre id="mcp-result" class="mcp-result"></pre></section><section id="agents-page"''',1)
assert "'github','agents']" in js and "agents:'AI Agents'" in js
js=js.replace("'github','agents']","'github','agents','mcp']",1).replace("agents:'AI Agents'","agents:'AI Agents',mcp:'MCP Tools'",1)
js+='''\n// MCP_DASHBOARD_V1
(()=>{let epoch=0,busy=false;const status=$('mcp-status'),result=$('mcp-result'),sel=$('mcp-select');function lock(v){busy=v;$('mcp-run').disabled=v;$('mcp-refresh').disabled=v;}async function load(){if(busy)return;const e=epoch;lock(true);status.textContent='Connecting…';try{const d=await api('/api/mcp/tools');if(e!==epoch)return;sel.replaceChildren();$('mcp-list').replaceChildren();for(const t of d.tools){const card=document.createElement('div');card.className='mcp-tool-card';const b=document.createElement('b');b.textContent=t.name;const p=document.createElement('p');p.textContent=t.permission;card.append(b,p);$('mcp-list').append(card);sel.add(new Option(t.name,t.name));}status.textContent='Connected · '+d.tools.length+' permitted tools';$('mcp-args').value='{}';}catch(err){if(e===epoch)status.textContent=err.message;}finally{if(e===epoch)lock(false);}}$('mcp-tab').onclick=()=>{showPage('mcp');load();};$('mcp-refresh').onclick=load;$('mcp-form').onsubmit=async e=>{e.preventDefault();if(busy)return;const v=epoch;lock(true);result.textContent='Running…';try{const args=JSON.parse($('mcp-args').value);const d=await api('/api/mcp/run',json('POST',{tool:sel.value,arguments:args}));if(v===epoch)result.textContent=JSON.stringify(d,null,2);}catch(err){if(v===epoch)result.textContent=err.message;}finally{if(v===epoch)lock(false);}};$('logout').addEventListener('click',()=>{epoch++;lock(false);result.textContent='';status.textContent='';sel.replaceChildren();$('mcp-list').replaceChildren();$('mcp-args').value='{}';});})();\n'''
css+='''\n/* MCP_DASHBOARD_V1 */\n.mcp-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:16px 0}.mcp-tool-card,.mcp-result{border:1px solid currentColor;border-radius:10px;padding:14px;overflow-wrap:anywhere}.mcp-tool-card p{opacity:.75;font-size:.85rem}.mcp-result{white-space:pre-wrap;max-height:420px;overflow:auto}#mcp-form{display:grid;gap:10px;max-width:680px}#mcp-page[hidden]{display:none!important}\n'''
route='''
# MCP_DASHBOARD_V1
from mcp_tools.client import ALLOWED as _mcp_allowed, call_tool as _mcp_call
from mcp_tools.auth_bridge import call_user_tool as _mcp_user_call
from workflows.mcp_executor import validate_tool as _mcp_validate
import asyncio as _mcp_async
import time as _mcp_time
from mcp import ClientSession as _McpSession, StdioServerParameters as _McpParams
from mcp.client.stdio import stdio_client as _mcp_stdio
from mcp_tools.client import SERVER as _mcp_server
import sys as _mcp_sys
_mcp_private = {'database_usage_stats','database_chat_stats','database_agent_stats'}
# Shared local workspace files are deliberately not exposed through this new HTTP API.
_mcp_files = {'list_files','search_files','read_file','get_file_info'}
async def _mcp_discover():
    params = _McpParams(command=_mcp_sys.executable,args=[str(_mcp_server)],env={'MCP_AUTH_USER_ID':''})
    async with _mcp_async.timeout(30):
        async with _mcp_stdio(params) as (r,w):
            async with _McpSession(r,w) as session:
                await session.initialize()
                return {t.name for t in (await session.list_tools()).tools}
@app.get('/api/mcp/tools')
@login_required
@limiter.limit('10 per minute')
def mcp_dashboard_tools():
    try:
        names = _mcp_async.run(_mcp_discover()) & _mcp_allowed
        return jsonify(tools=[{'name':n,'permission':'Current user only' if n in _mcp_private else 'Local CLI only' if n in _mcp_files else 'Public repository only' if n.startswith('github_') else 'Read-only'} for n in sorted(names)], executable=sorted(names-_mcp_files))
    except Exception:
        return jsonify(error='MCP connection failed'),503
@app.post('/api/mcp/run')
@login_required
@csrf_required
@limiter.limit('10 per minute')
def mcp_dashboard_run():
    data=request.get_json(silent=True)
    if not isinstance(data,dict) or set(data)!={'tool','arguments'}:
        return jsonify(error='Invalid request'),400
    name,args=data['tool'],data['arguments']
    if not isinstance(name,str) or name not in _mcp_allowed or name in _mcp_files or not isinstance(args,dict):
        return jsonify(error='Tool not permitted'),400
    try:
        if name in _mcp_private:
            if args: raise ValueError('No arguments permitted')
        else: _mcp_validate(name,args)
    except ValueError:
        return jsonify(error='Invalid tool arguments'),400
    start=_mcp_time.monotonic()
    try:
        r=_mcp_async.run(_mcp_user_call(name) if name in _mcp_private else _mcp_call(name,args))
        if r.is_error: return jsonify(error='MCP tool failed; GitHub tools may be rate limited'),503
        return jsonify(tool=name,elapsed_seconds=round(_mcp_time.monotonic()-start,2),result='\\n'.join(p.text for p in r.content if getattr(p,'type',None)=='text')[:12000])
    except Exception:
        return jsonify(error='MCP execution failed'),503

'''
# Hide non-executable tools from the manual selector while retaining discovery cards.
js=js.replace('sel.add(new Option(t.name,t.name));','if(d.executable.includes(t.name))sel.add(new Option(t.name,t.name));')
m=re.search(r'^if __name__\s*==\s*[\'\"]__main__[\'\"]\s*:',app,re.M)
assert m,'Main guard not found'
app=app[:m.start()]+route+app[m.start():]
compile(app,'app.py','exec')
subprocess.run(['node','--check','-'],input=js,encoding='utf-8',check=True)
backup=Path('backups')/('before-mcp-dashboard-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
for p in paths:
    dest=backup/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
try:
    for p,s in zip(paths,(app,html,js,css)):p.write_text(s,encoding='utf-8')
except Exception:
    for p in paths:shutil.copy2(backup/p,p)
    raise
print('SUCCESS: MCP dashboard installed. Backup:',backup)
