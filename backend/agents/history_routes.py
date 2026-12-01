from flask import jsonify, request
from flask_login import login_required, current_user
from sqlalchemy import text
from database.postgres_connection import get_postgres_engine


def register_agent_history_routes(app):

    @app.get("/api/agents/history/<agent_id>")
    @login_required
    def agent_history(agent_id):

        allowed = {
            "research",
            "coding",
            "email",
            "automation",
            "sql",
            "data",
            "document",
            "github"
        }

        if agent_id not in allowed:
            return jsonify(error="Invalid agent"), 400

        query = request.args.get("q", "").strip()[:254]

        with get_postgres_engine().connect() as conn:

            rows = conn.execute(text("""
                SELECT id, title, created_at, updated_at
                FROM chats
                WHERE user_id = :uid
                AND title LIKE :prefix
                AND (
                    title ILIKE :query
                    OR EXISTS (
                        SELECT 1 FROM messages
                        WHERE messages.chat_id = chats.id
                        AND messages.content ILIKE :query
                    )
                )
                ORDER BY updated_at DESC
                LIMIT 100
            """), {
                "uid": int(current_user.id),
                "prefix": "[" + agent_id + "]%",
                "query": "%" + query + "%"
            }).mappings().all()

        return jsonify(
            history=[dict(row) for row in rows]
        )


    @app.get("/api/agents/history/<agent_id>/<int:chat_id>")
    @login_required
    def agent_history_detail(agent_id, chat_id):

        with get_postgres_engine().connect() as conn:

            chat = conn.execute(text("""
                SELECT id, title, created_at
                FROM chats
                WHERE id = :cid
                AND user_id = :uid
                AND title LIKE :prefix
            """), {
                "cid": chat_id,
                "uid": int(current_user.id),
                "prefix": "[" + agent_id + "]%"
            }).mappings().first()

            if not chat:
                return jsonify(error="History not found"), 404

            messages = conn.execute(text("""
                SELECT role, content, created_at
                FROM messages
                WHERE chat_id = :cid
                ORDER BY id
            """), {
                "cid": chat_id
            }).mappings().all()

        return jsonify(
            chat=dict(chat),
            messages=[dict(row) for row in messages]
        )
