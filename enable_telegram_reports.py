"""Enable scheduled Telegram reports for exactly one linked local account.
No messages are sent, no credentials are printed, and no source files are changed.
Stop the local Flask server before running this utility.
"""
from pathlib import Path
import sys


def enable(service, storage, delivery, confirm=input):
    if not service.telegram_enabled():
        raise ValueError('TELEGRAM_ENABLED must be true in .env.')
    with storage.connect() as c:
        rows = c.execute('SELECT user_id, bot_id, chat_id FROM telegram_links LIMIT 2').fetchall()
    if len(rows) != 1:
        raise ValueError('Exactly one linked account is required for this local utility.')
    uid, bid, cid = tuple(rows[0])
    if any(type(v) is not int or not 0 < v < 2**63 for v in (uid,bid,cid)):
        raise ValueError('Invalid account link.')
    bot = service.get_bot_info()
    if bot.get('id') != bid:
        raise ValueError('Linked bot does not match the configured bot. Check your account link.')
    if delivery.preference(uid):
        print('Scheduled Telegram reports are already enabled.')
        return True
    print('One linked private Telegram account found and bot identity verified.')
    print('Future scheduled task results may include private information and will be sent to Telegram.')
    if confirm('Enable scheduled Telegram reports for this account? Type YES: ').strip().upper() != 'YES':
        print('Cancelled. No settings changed.')
        return False
    # Recheck the same destination and enable atomically.
    with storage.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        current = c.execute('SELECT user_id, bot_id, chat_id FROM telegram_links LIMIT 2').fetchall()
        if len(current) != 1 or tuple(current[0]) != (uid,bid,cid):
            raise ValueError('Account link changed. Nothing enabled.')
        c.execute('INSERT INTO telegram_delivery_preferences(user_id,enabled) VALUES (?,1) ON CONFLICT(user_id) DO UPDATE SET enabled=1', (uid,))
    if not delivery.preference(uid):
        raise ValueError('Could not verify delivery permission.')
    print('SUCCESS: Scheduled Telegram reports enabled')
    print('Accounts opted in: 1')
    print('No messages sent. Only future completed tasks will trigger delivery.')
    return True


def main():
    root = Path(__file__).resolve().parent
    if not (root/'app.py').is_file() or not (root/'search_ai_pro.db').is_file():
        print('ERROR: Copy this file to your Search AI Pro project root.')
        return 1
    try:
        from dotenv import load_dotenv
        load_dotenv(root/'.env', override=True)
        from notifications import telegram_service as service, notification_storage as storage, telegram_delivery as delivery
        enable(service, storage, delivery)
        return 0
    except ValueError as exc:
        print('ERROR:', exc)
        return 1
    except Exception:
        print('ERROR: Could not enable delivery. Check the local database, Telegram connection and configuration. No credentials displayed.')
        return 1

if __name__ == '__main__':
    sys.exit(main())
