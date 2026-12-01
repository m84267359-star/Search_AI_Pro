from flask import jsonify, request, current_app
from flask_login import login_required, current_user
from sqlalchemy import text

from database.postgres_connection import get_postgres_engine
from notifications import telegram_service as telegram


def register_delivery_routes(app, limiter, csrf_required):

    @app.post("/api/agents/delivery/telegram")
    @login_required
    @csrf_required
    @limiter.limit("10 per hour")
    def agent_telegram_send():

        # TELEGRAM_REAL_SSE_V1
        from services.live_progress import publish_progress

        publish_progress("Validating Telegram delivery request")

        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return jsonify(error="Invalid request"), 400

        if data.get("confirmed") is not True:
            return jsonify(error="Confirmation required"), 400

        agent_id = data.get("agent_id")

        if agent_id not in (
            "automation", "research", "coding", "sql",
            "chat", "github", "document",
            "data_analyst", "email"
        ):
            return jsonify(error="Unsupported agent"), 400

        content = data.get("content")
        delivery_format = data.get("delivery_format", "text")

        if delivery_format not in ("pdf", "text"):
            return jsonify(error="Invalid delivery format"), 400
        request_id = data.get("request_id")

        if not isinstance(content, str) or not content.strip():
            return jsonify(error="Message is required"), 400

        if delivery_format == "pdf" and len(content) > 100000:
            return jsonify(error="PDF content too long"), 400

        if delivery_format == "text" and len(content.encode("utf-16-le")) // 2 > 4096:
            return jsonify(
                error="Telegram message exceeds 4096 characters. Shorten it."
            ), 400

        if not isinstance(request_id, str) or not 16 <= len(request_id) <= 100:
            return jsonify(error="Invalid request ID"), 400

        if not telegram.telegram_enabled():
            return jsonify(error="Telegram delivery is disabled"), 503

        publish_progress("Checking linked Telegram account")

        uid = int(current_user.id)
        engine = get_postgres_engine()

        with engine.begin() as conn:

            linked = conn.execute(text("""
                SELECT bot_id, chat_id
                FROM telegram_links
                WHERE user_id = :uid
            """), {"uid": uid}).mappings().first()

            if not linked:
                return jsonify(error="Link your Telegram account first"), 403

            record = conn.execute(text("""
                INSERT INTO agent_delivery_history
                    (user_id, agent_id, channel, content,
                     request_id, status, delivery_format)
                VALUES
                    (:uid, :agent_id, 'telegram',
                     :content, :rid, 'pending', :delivery_format)
                ON CONFLICT (user_id, request_id)
                DO NOTHING
                RETURNING id
            """), {
                "uid": uid,
                "content": content,
                "agent_id": agent_id,
                "rid": request_id,
                "delivery_format": delivery_format
            }).first()

            if not record:
                return jsonify(
                    error="Request already attempted. Check delivery history."
                ), 409

            history_id = record[0]

        try:
            publish_progress("Verifying Telegram bot identity")

            if telegram.get_bot_info().get("id") != linked["bot_id"]:
                raise telegram.TelegramError("Bot identity changed")

            with engine.connect() as conn:

                verified = conn.execute(text("""
                    SELECT 1 FROM telegram_links
                    WHERE user_id = :uid
                    AND bot_id = :bot
                    AND chat_id = :chat
                """), {
                    "uid": uid,
                    "bot": linked["bot_id"],
                    "chat": linked["chat_id"]
                }).first()

            if not verified:
                raise telegram.TelegramError("Telegram link removed")

            if not telegram.telegram_enabled():
                raise telegram.TelegramError("Delivery disabled")

            if delivery_format == "pdf":

                from .delivery_pdf import create_delivery_pdf

                publish_progress("Generating PDF attachment")

                filename, pdf_data = create_delivery_pdf(
                    "Search AI Pro Report",
                    content
                )

                publish_progress("PDF generated. Sending document to Telegram")

                result = telegram.send_document(
                    int(linked["chat_id"]),
                    filename,
                    pdf_data
                )

            else:

                publish_progress("Sending text message to Telegram")

                result = telegram.send_message(
                    int(linked["chat_id"]),
                    content
                )

            publish_progress("Checking Telegram delivery confirmation")

            if type(result.get("message_id")) is not int:
                raise telegram.TelegramError("Missing delivery confirmation")

        except Exception as exc:

            publish_progress("Delivery could not be confirmed")

            current_app.logger.warning(
                "Telegram delivery failed: %s",
                type(exc).__name__
            )

            if isinstance(exc, telegram.TelegramError):
                current_app.logger.warning(
                    "Telegram error reason: %s",
                    str(exc)
                )

            with engine.begin() as conn:
                conn.execute(text("""
                    UPDATE agent_delivery_history
                    SET status = 'unconfirmed'
                    WHERE id = :id AND user_id = :uid
                """), {"id": history_id, "uid": uid})

            return jsonify(
                error="Telegram delivery could not be confirmed. Check Telegram before retrying."
            ), 502

        with engine.begin() as conn:

            conn.execute(text("""
                UPDATE agent_delivery_history
                SET status = 'delivered',
                    provider_message_id = :mid,
                    delivered_at = NOW()
                WHERE id = :id AND user_id = :uid
            """), {
                "mid": str(result["message_id"]),
                "id": history_id,
                "uid": uid
            })

        publish_progress("Telegram delivery confirmed and history saved")

        return jsonify(
            success=True,
            channel="telegram",
            history_id=history_id
        )


    @app.get("/api/agents/delivery/history")
    @login_required
    def delivery_history():

        with get_postgres_engine().connect() as conn:

            rows = conn.execute(text("""
                SELECT id, agent_id, channel, content,
                       status, created_at, delivered_at, delivery_format
                FROM agent_delivery_history
                WHERE user_id = :uid
                ORDER BY created_at DESC
                LIMIT 100
            """), {
                "uid": int(current_user.id)
            }).mappings().all()

        return jsonify(history=[dict(row) for row in rows])
