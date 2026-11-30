"""Authenticated API endpoints for the AI Agents workspace."""
from flask import jsonify, request, current_app
from flask_login import login_required, current_user
from .agent_registry import list_agents
from .agent_router import run_agent


def register_agent_routes(app, limiter, csrf_required, db, price, stamp):
    @app.get('/api/agents')
    @login_required
    def agents_list():
        return jsonify({'agents': list_agents()})

    @app.post('/api/agents/run')
    @login_required
    @csrf_required
    @limiter.limit('15 per hour')
    def agents_run():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error='A JSON object is required'), 400
        agent_id = data.get('agent_id')
        prompt = data.get('prompt')
        if not isinstance(agent_id, str) or not isinstance(prompt, str):
            return jsonify(error='Agent ID and prompt must be strings'), 400
        if not 1 <= len(prompt.strip()) <= 8000 or not 1 <= len(agent_id) <= 40:
            return jsonify(error='Invalid agent ID or prompt length'), 400
        try:
            result = run_agent(agent_id, prompt.strip())
        except ValueError:
            return jsonify(error='Invalid request or agent is not available'), 400
        except Exception as exc:
            current_app.logger.warning('Agent execution failed: %s', type(exc).__name__)
            return jsonify(error='Agent execution failed. Please try again later.'), 503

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
