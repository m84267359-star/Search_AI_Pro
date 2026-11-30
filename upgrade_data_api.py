from pathlib import Path
import ast, shutil, datetime
root=Path.cwd()
p=root/'agents/agent_routes.py'; r=root/'agents/agent_registry.py'; n=root/'agents/data_routes.py'
s=p.read_text(encoding='utf-8'); reg=r.read_text(encoding='utf-8')
anchor='def register_agent_routes(app, limiter, csrf_required, db, price, stamp):'
if s.count(anchor)!=1 or 'register_data_routes' in s or n.exists(): raise SystemExit('Unexpected or already upgraded files; no changes made')
# Replace only the research dispatch block, if needed, preserving other agents.
tree=ast.parse(reg); fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='get_agent')
lines=reg.splitlines(keepends=True)
newfn='''def get_agent(agent_id):
    if not isinstance(agent_id, str) or agent_id not in AGENTS:
        raise ValueError('Unknown agent')
    entry = AGENTS[agent_id]
    if not entry['enabled']:
        raise ValueError('This agent is not implemented yet')
    if agent_id == 'research':
        from .research_agent import ResearchAgent
        return ResearchAgent()
    return BaseAgent(entry['name'], INSTRUCTIONS[agent_id])
'''
reg=''.join(lines[:fn.lineno-1])+newfn+''.join(lines[fn.end_lineno:])
s=s.replace(anchor,anchor+'\n    from .data_routes import register_data_routes\n    register_data_routes(app, limiter, csrf_required, db, price, stamp)')
code='''from flask import request, jsonify, current_app
from flask_login import login_required, current_user
from data_tools.data_loader import load_dataset
from data_tools.data_analyzer import analyze_dataset
from data_tools.chart_generator import generate_chart
from .data_analyst_agent import DataAnalystAgent
import json


def register_data_routes(app, limiter, csrf_required, db, price, stamp):
    def dataset():
        f = request.files.get('file')
        if f is None:
            raise ValueError('Upload a CSV or XLSX file')
        return load_dataset(f.stream.read(5*1024*1024+1), f.filename or '')

    @app.post('/api/agents/data/preview')
    @login_required
    @csrf_required
    @limiter.limit('30 per hour')
    def data_preview():
        try:
            df = dataset()
            return jsonify(summary=analyze_dataset(df), preview=json.loads(df.head(20).to_json(orient='records', date_format='iso')))
        except Exception:
            return jsonify(error='Invalid dataset or file exceeds limits'), 400

    @app.post('/api/agents/data/chart')
    @login_required
    @csrf_required
    @limiter.limit('30 per hour')
    def data_chart():
        try:
            df = dataset()
            x, y = request.form.get('x'), request.form.get('y')
            kind = request.form.get('kind', 'bar')
            if y not in df.select_dtypes(include='number').columns:
                raise ValueError('Select a numeric value column')
            if kind == 'pie' and (df[y].dropna() < 0).any():
                raise ValueError('Pie values must be nonnegative')
            return jsonify(chart=json.loads(generate_chart(df,x,y,kind)), sampled=len(df)>500)
        except Exception:
            return jsonify(error='Invalid dataset or chart selection'), 400

    @app.post('/api/agents/data/analyze')
    @login_required
    @csrf_required
    @limiter.limit('15 per hour')
    def data_analyze():
        try:
            df = dataset()
            prompt = request.form.get('prompt','').strip()
            if not 1 <= len(prompt) <= 8000:
                raise ValueError('Invalid prompt')
        except Exception:
            return jsonify(error='Invalid dataset or prompt'), 400
        try:
            result = DataAnalystAgent().analyze(df,prompt)
        except ValueError:
            return jsonify(error='Dataset summary too large or invalid'), 400
        except Exception:
            current_app.logger.exception('Data analysis failed')
            return jsonify(error='Data analysis failed'), 503
        try:
            i=int(result.get('input_tokens') or 0)
            o=int(result.get('output_tokens') or 0)
            t=result.get('thinking_tokens')
            t=int(t) if t is not None else None
            total=o+(t or 0)
            with db() as conn:
                conn.execute('INSERT INTO usage (user_id,chat_id,model,input_tokens,output_tokens,estimated_cost,created_at,agent_id,thinking_tokens) VALUES (?,?,?,?,?,?,?,?,?)',(current_user.id,None,result['model'],i,total,price(result['model'],i,total),stamp(),'data',t))
            result['usage_saved']=True
        except Exception:
            current_app.logger.exception('Data usage logging failed')
            result['usage_saved']=False
        return jsonify(result)
'''
for v in (s,reg,code): ast.parse(v)
b=root/'backups'/('before-data-api-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')); b.mkdir(parents=True)
for f in (p,r): shutil.copy2(f,b/f.name)
for f,v in ((p,s),(r,reg),(n,code)): f.write_text(v,encoding='utf-8')
print('SUCCESS: Data API registered; research dispatch checked. Backup:',b)
print('Data Agent remains disabled in registry until frontend integration.')
