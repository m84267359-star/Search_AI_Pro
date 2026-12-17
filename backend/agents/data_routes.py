from flask import request, jsonify, current_app
from flask_login import login_required, current_user
from data_tools.data_loader import load_dataset
from data_tools.data_analyzer import analyze_dataset
from data_tools.chart_generator import generate_chart
from .data_analyst_agent import DataAnalystAgent
from services.token_agent_gateway import token_agent_scope, QuotaDenied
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
            with token_agent_scope(int(current_user.id), "agent:data"):
                result = DataAnalystAgent().analyze(df,prompt)
        except QuotaDenied as exc:
            return jsonify(error=str(exc), code="TOKEN_QUOTA_DENIED"), 429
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
                conn.execute('INSERT INTO usage (user_id,chat_id,model,input_tokens,output_tokens,estimated_cost,created_at,agent_id,thinking_tokens) VALUES (:p0,:p1,:p2,:p3,:p4,:p5,:p6,:p7,:p8)', {'p0': int(current_user.id), 'p1': None, 'p2': result['model'], 'p3': i, 'p4': total, 'p5': price(result['model'], i, total), 'p6': stamp(), 'p7': 'data', 'p8': t})
            result['usage_saved']=True
        except Exception:
            current_app.logger.exception('Data usage logging failed')
            result['usage_saved']=False
        return jsonify(result)
