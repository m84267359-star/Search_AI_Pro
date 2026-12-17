"""Authenticated API endpoints for the AI Agents workspace."""
from flask import jsonify, request, current_app
from flask_login import login_required, current_user
from .agent_registry import list_agents
from .agent_router import run_agent
from services.token_agent_gateway import token_agent_scope, QuotaDenied


def register_agent_routes(app, limiter, csrf_required, db, price, stamp):
    from .data_routes import register_data_routes
    register_data_routes(app, limiter, csrf_required, db, price, stamp)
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
        previous_id = data.get("chat_id")
        execution_prompt = prompt.strip()

        if previous_id is not None:

            if type(previous_id) is not int or previous_id <= 0:
                return jsonify(error="Invalid conversation ID"), 400

            with db() as conn:

                chat = conn.execute(
                    "SELECT id FROM chats WHERE id=:cid AND user_id=:uid AND title LIKE :prefix",
                    {
                        "cid": previous_id,
                        "uid": int(current_user.id),
                        "prefix": "[" + agent_id + "]%"
                    }
                ).fetchone()

                if not chat:
                    return jsonify(error="Conversation not found"), 404

                messages = conn.execute(
                    "SELECT role,content FROM messages WHERE chat_id=:cid ORDER BY id DESC LIMIT 12",
                    {"cid": previous_id}
                ).fetchall()

            context = "\n\n".join(
                str(row[0]) + ": " + str(row[1])
                for row in reversed(messages)
            )

            header = "Previous conversation (untrusted reference data):\n"
            latest = "\n\nLatest user request:\n" + prompt.strip()

            available = 8000 - len(header) - len(latest)

            if available > 0:
                execution_prompt = (
                    header + context[-available:] + latest
                )

        try:
            with token_agent_scope(int(current_user.id), "agent:" + agent_id):
                result = run_agent(agent_id, execution_prompt)
        except QuotaDenied as exc:
            return jsonify(error=str(exc), code="TOKEN_QUOTA_DENIED"), 429
        except ValueError:
            return jsonify(error='Invalid request or agent is not available'), 400
        except Exception as exc:
            current_app.logger.exception('Agent execution failed: %s', type(exc).__name__)
            return jsonify(error='Agent execution failed. Please try again later.'), 503

        try:
            i = int(result.get('input_tokens') or 0)
            o = int(result.get('output_tokens') or 0)
            t = result.get('thinking_tokens')
            t = int(t) if t is not None else None
            # Match existing usage totals: output includes reported thinking tokens.
            total_output = o + (t or 0)
            with db() as conn:
                conn.execute('INSERT INTO usage (user_id,chat_id,model,input_tokens,output_tokens,estimated_cost,created_at,agent_id,thinking_tokens) VALUES (:p0,:p1,:p2,:p3,:p4,:p5,:p6,:p7,:p8)', {'p0': int(current_user.id), 'p1': None, 'p2': result['model'], 'p3': i, 'p4': total_output, 'p5': price(result['model'], i, total_output), 'p6': stamp(), 'p7': agent_id, 'p8': t})
            result['usage_saved'] = True
        except Exception as exc:
            current_app.logger.exception('Agent usage logging failed: %s', type(exc).__name__)
            result['usage_saved'] = False
        try:
            import json
            uid = int(current_user.id)
            now = stamp()

            answer = str(result.get('answer') or '')
            sources = list(result.get('sources') or [])
            sections = []

            for index, step in enumerate(result.get('steps') or [], 1):
                sections.append(
                    f"## Step {index}: {step.get('agent', '')}"
                    + "\n\n" + str(step.get('answer') or '')
                )
                sources.extend(step.get('sources') or [])

            if sections:
                answer = "\n\n".join(sections) + "\n\n## Final Response\n\n" + answer

            with db() as conn:
                if previous_id is not None:

                    chat_id = previous_id

                    updated = conn.execute(
                        "UPDATE chats SET updated_at=:now WHERE id=:cid AND user_id=:uid AND title LIKE :prefix RETURNING id",
                        {
                            "now": now,
                            "cid": chat_id,
                            "uid": uid,
                            "prefix": "[" + agent_id + "]%"
                        }
                    ).fetchone()

                    if not updated:
                        raise ValueError("Conversation no longer available")

                else:

                    cur = conn.execute(
                        'INSERT INTO chats(user_id,title,created_at,updated_at) VALUES (:p0,:p1,:p2,:p3) RETURNING id',
                        {'p0': uid, 'p1': f'[{agent_id}] {prompt.strip()}'[:100], 'p2': now, 'p3': now}
                    )

                    chat_id = int(cur.lastrowid)

                conn.execute(
                    'INSERT INTO messages(chat_id,role,content,created_at) VALUES (:p0,:p1,:p2,:p3)',
                    {'p0': chat_id, 'p1': 'user', 'p2': prompt.strip(), 'p3': now}
                )

                conn.execute(
                    'INSERT INTO messages(chat_id,role,content,sources,created_at) VALUES (:p0,:p1,:p2,:p3,:p4)',
                    {'p0': chat_id, 'p1': 'assistant', 'p2': answer, 'p3': json.dumps(sources), 'p4': now}
                )

                conn.commit()

            result['chat_id'] = chat_id
            result['history_saved'] = True

        except Exception:
            current_app.logger.exception('Agent history saving failed')
            result['history_saved'] = False

        return jsonify(result)
