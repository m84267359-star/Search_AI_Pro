from datetime import datetime, timezone
from contextlib import contextmanager

from sqlalchemy import text

from database.database_backend import database_session
from notifications import telegram_service as telegram

from .email_delivery import (
    get_owned_report,
    create_website_attachment
)


@contextmanager
def delivery_session(read_only=False):

    with database_session(read_only=read_only) as conn:

        if conn.dialect.name == "postgresql":
            conn.execute(text(
                "SET LOCAL search_path TO public"
            ))

        yield conn


def init_schema():

    with delivery_session() as conn:

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS website_telegram_deliveries (
                report_id TEXT PRIMARY KEY
                    REFERENCES website_testing_reports(id)
                    ON DELETE CASCADE,
                user_id BIGINT NOT NULL,
                status TEXT NOT NULL,
                message_id BIGINT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """))


def timestamp():

    return datetime.now(timezone.utc).isoformat()


def get_destination(user_id):

    with delivery_session(read_only=True) as conn:

        row = conn.execute(text("""
            SELECT bot_id, chat_id
            FROM telegram_links
            WHERE user_id = :uid
        """), {"uid": user_id}).first()

    if not row:
        raise ValueError(
            "Connect your Telegram account from Settings first."
        )

    bot_id, chat_id = row

    if any(
        type(value) is not int or not 0 < value < 2**63
        for value in (bot_id, chat_id)
    ):
        raise ValueError("Invalid Telegram account link.")

    return bot_id, chat_id


def delivery_status(user_id, report_id):

    get_owned_report(user_id, report_id)

    with delivery_session(read_only=True) as conn:

        row = conn.execute(text("""
            SELECT status, message_id, updated_at
            FROM website_telegram_deliveries
            WHERE report_id = :rid AND user_id = :uid
        """), {
            "rid": report_id,
            "uid": user_id
        }).mappings().first()

    return dict(row) if row else {
        "status": "not_sent"
    }


def reserve_delivery(user_id, report_id):

    with delivery_session() as conn:

        row = conn.execute(text("""
            INSERT INTO website_telegram_deliveries (
                report_id, user_id, status,
                created_at, updated_at
            )
            VALUES (
                :rid, :uid, 'pending', :stamp, :stamp
            )
            ON CONFLICT (report_id) DO NOTHING
            RETURNING report_id
        """), {
            "rid": report_id,
            "uid": user_id,
            "stamp": timestamp()
        }).first()

    return row is not None


def update_delivery(user_id, report_id, status, message_id=None):

    with delivery_session() as conn:

        conn.execute(text("""
            UPDATE website_telegram_deliveries
            SET status = :status,
                message_id = :message_id,
                updated_at = :stamp
            WHERE report_id = :rid AND user_id = :uid
        """), {
            "status": status,
            "message_id": message_id,
            "stamp": timestamp(),
            "rid": report_id,
            "uid": user_id
        })


def send_report(user_id, report_id):

    if not telegram.telegram_enabled():
        raise ValueError("Telegram delivery is disabled.")

    report = get_owned_report(user_id, report_id)

    if delivery_status(user_id, report_id)["status"] != "not_sent":
        raise ValueError(
            "A delivery attempt already exists for this report."
        )

    bot_id, chat_id = get_destination(user_id)

    bot = telegram.get_bot_info()

    if bot.get("id") != bot_id:
        raise ValueError(
            "Telegram connection changed. Reconnect your account."
        )

    filename, pdf = create_website_attachment(report)

    if get_destination(user_id) != (bot_id, chat_id):
        raise ValueError("Telegram account link changed.")

    if not reserve_delivery(user_id, report_id):
        raise ValueError(
            "A delivery attempt already exists for this report."
        )

    try:

        if get_destination(user_id) != (bot_id, chat_id):
            raise ValueError("Telegram account link changed.")

        result = telegram.send_document(
            chat_id,
            filename,
            pdf,
            expected_bot_id=bot_id
        )

        update_delivery(
            user_id,
            report_id,
            "sent",
            result["message_id"]
        )

        return {
            "success": True,
            "status": "sent"
        }

    except Exception:

        update_delivery(
            user_id,
            report_id,
            "unconfirmed"
        )

        raise telegram.TelegramError(
            "Delivery could not be confirmed. "
            "Check Telegram before requesting another report."
        ) from None
