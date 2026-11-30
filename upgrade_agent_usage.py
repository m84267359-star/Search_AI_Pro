from pathlib import Path
import re, shutil, subprocess, datetime
paths=[Path(x) for x in ('app.py','agents/agent_routes.py','static/app.js')]
a,r,j=[p.read_text(encoding='utf-8') for p in paths]
if 'AGENT_USAGE_V1' in a: raise SystemExit('Already installed')
def replace(s,old,new):
    if s.count(old)!=1: raise SystemExit('Expected unique anchor not found: '+old[:100])
    return s.replace(old,new,1)
a=replace(a,'register_agent_routes(app, limiter, csrf_required)', '''# AGENT_USAGE_V1
with db() as _usage_conn:
    _columns = {row[1] for row in _usage_conn.execute('PRAGMA table_info(usage)')}
    if 'agent_id' not in _columns:
        _usage_conn.execute('ALTER TABLE usage ADD COLUMN agent_id TEXT')
    if 'thinking_tokens' not in _columns:
        _usage_conn.execute('ALTER TABLE usage ADD COLUMN thinking_tokens INTEGER')

register_agent_routes(app, limiter, csrf_required, db, price, stamp)''')
a=replace(a,"    return jsonify(**dict(r), chats=c['count'], currency='USD', estimated=True)",'''    groups = db().execute("SELECT agent_id, count(*) requests, sum(input_tokens) input_tokens, sum(output_tokens) output_tokens, sum(thinking_tokens) thinking_tokens, sum(estimated_cost) cost FROM usage WHERE user_id=? AND agent_id IS NOT NULL GROUP BY agent_id ORDER BY requests DESC", (current_user.id,)).fetchall()
    agents = [dict(row) for row in groups]
    return jsonify(**dict(r), chats=c['count'], currency='USD', estimated=True, agent_requests=sum(row['requests'] for row in agents), agent_usage=agents)''')
r=replace(r,'from flask_login import login_required','from flask_login import login_required, current_user')
r=replace(r,'def register_agent_routes(app, limiter, csrf_required):','def register_agent_routes(app, limiter, csrf_required, db, price, stamp):')
r=replace(r,'            return jsonify(run_agent(agent_id, prompt.strip()))','            result = run_agent(agent_id, prompt.strip())')
r+='''
        try:
            i = int(result.get('input_tokens') or 0)
            o = int(result.get('output_tokens') or 0)
            t = result.get('thinking_tokens')
            t = int(t) if t is not None else None
            # Match existing usage totals: output includes reported thinking tokens.
            total_output = o + (t or 0)
            with db() as conn:
                conn.execute('INSERT INTO usage (user_id,chat_id,model,input_tokens,output_tokens,estimated_cost,created_at,agent_id,thinking_tokens) VALUES (?,?,?,?,?,?,?,?,?)', (current_user.id,None,result['model'],i,total_output,price(result['model'],i,total_output),stamp(),agent_id,t))
            result['usage_saved'] = True
        except Exception as exc:
            current_app.logger.warning('Agent usage logging failed: %s', type(exc).__name__)
            result['usage_saved'] = False
        return jsonify(result)
'''
pattern=r"\$\('usage-tab'\)\.onclick=async\(\)=>\{[^\n]*\};"
new="""$('usage-tab').onclick=async()=>{showPage('usage');try{const u=await api('/api/usage');const root=$('usage-stats');root.replaceChildren(statCard('AI requests',u.requests),statCard('Agent requests',u.agent_requests),statCard('Chat requests',u.requests-u.agent_requests),statCard('Your chats',u.chats),statCard('Input tokens',u.input_tokens),statCard('Output tokens (incl. reported thinking)',u.output_tokens),statCard('Estimated token cost','$'+Number(u.cost).toFixed(5)));for(const a of u.agent_usage||[]){root.append(statCard(a.agent_id+' agent requests',a.requests),statCard(a.agent_id+' agent tokens',a.input_tokens+a.output_tokens),statCard(a.agent_id+' thinking tokens',a.thinking_tokens??'Not reported'),statCard(a.agent_id+' estimated cost','$'+Number(a.cost).toFixed(5)));}}catch(e){toast(e.message)}};"""
j,n=re.subn(pattern,lambda _:new,j)
if n!=1: raise SystemExit('Usage handler not found uniquely')
compile(a,'app.py','exec');compile(r,'agent_routes.py','exec')
subprocess.run(['node','--check','-'],input=j,encoding='utf-8',check=True)
b=Path('backups')/('before-agent-usage-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
for p in paths:
    dest=b/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
try:
    for p,s in zip(paths,[a,r,j]): p.write_text(s,encoding='utf-8')
except Exception:
    for p in paths: shutil.copy2(b/p,p)
    raise
print('SUCCESS: Agent usage integration installed. Migration runs at app startup.')
print('Backup:',b)
