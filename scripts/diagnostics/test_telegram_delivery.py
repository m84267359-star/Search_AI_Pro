"""Send one fixed test message from a local, single-user Search AI Pro project.
Does not modify .env, the application, or the database.
"""
import os
import sys
from pathlib import Path
from unittest.mock import patch

MESSAGE = 'Search AI Pro\n\nTelegram test notification received successfully!\nYour Telegram account is connected. Automatic report delivery is still disabled.'


def deliver(service, storage, *, db_path, confirm=input):
    bot = service.get_bot_info()
    bot_id = bot.get('id')
    if type(bot_id) is not int or bot_id <= 0:
        raise ValueError('Invalid bot identity.')
    with storage.connect(db_path) as c:
        rows = c.execute('SELECT bot_id, chat_id FROM telegram_links LIMIT 2').fetchall()
    if len(rows) != 1:
        raise ValueError('This local test requires exactly one linked account. Use an authenticated web test if multiple users are linked.')
    if rows[0]['bot_id'] != bot_id:
        raise ValueError('The linked account belongs to another bot. Unlink and link again.')
    chat_id = rows[0]['chat_id']
    if type(chat_id) is not int or not 0 < chat_id < 2**63:
        raise ValueError('Invalid linked private chat.')
    if confirm('Send one test message to the linked Telegram account? Type YES: ').strip() != 'YES':
        print('Cancelled. No message sent.')
        return False
    # Only this standalone process is affected; never change .env or server state.
    with patch.dict(os.environ, {'TELEGRAM_ENABLED': 'true'}):
        result = service.send_message(chat_id, MESSAGE)
    if type(result.get('message_id')) is not int:
        raise ValueError('Telegram did not return a message ID. Check your bot before retrying.')
    print('SUCCESS: Telegram accepted the test message')
    print('Automatic delivery configuration unchanged.')
    return True


def self_test():
    import sqlite3
    import tempfile
    from contextlib import contextmanager
    from types import SimpleNamespace
    from unittest.mock import Mock
    @contextmanager
    def connect(path):
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()
    storage = SimpleNamespace(connect=connect)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'test.db'
        with connect(path) as c:
            c.execute('CREATE TABLE telegram_links (bot_id INTEGER, chat_id INTEGER)')
            c.execute('INSERT INTO telegram_links VALUES (123,456)')
        def send(cid, text):
            assert os.environ['TELEGRAM_ENABLED'] == 'true'
            assert cid == 456 and text == MESSAGE
            return {'message_id': 1}
        service = SimpleNamespace(get_bot_info=Mock(return_value={'id':123}), send_message=Mock(side_effect=send))
        with patch.dict(os.environ, {'TELEGRAM_ENABLED':'false'}):
            assert not deliver(service, storage, db_path=path, confirm=lambda _: 'NO')
            service.send_message.assert_not_called()
            assert deliver(service, storage, db_path=path, confirm=lambda _: 'YES')
            assert os.environ['TELEGRAM_ENABLED'] == 'false'
        service.get_bot_info.return_value = {'id':999}
        try:
            deliver(service, storage, db_path=path, confirm=lambda _: 'YES')
        except ValueError:
            pass
        else:
            raise AssertionError('Wrong bot accepted')
        service.get_bot_info.return_value = {'id':123}
        with connect(path) as c:
            c.execute('INSERT INTO telegram_links VALUES (123,789)')
        try:
            deliver(service, storage, db_path=path, confirm=lambda _: 'YES')
        except ValueError:
            pass
        else:
            raise AssertionError('Multiple linked accounts accepted')
        assert service.send_message.call_count == 1
    print('SUCCESS: Mock delivery, cancellation, bot identity, single-account and environment restoration tests passed')


def main():
    if sys.argv[1:] == ['--self-test']:
        self_test()
        return 0
    if sys.argv[1:]:
        print('Usage: python test_telegram_delivery.py [--self-test]')
        return 1
    root = Path(__file__).resolve().parents[2]
    if not (root / 'app.py').is_file() or not (root / 'search_ai_pro.db').is_file():
        print('ERROR: Copy this script into your Search AI Pro project root first.')
        return 1
    from dotenv import load_dotenv
    from notifications import telegram_service as service, notification_storage as storage
    import sqlite3
    load_dotenv(root / '.env', override=True)
    if service.telegram_enabled():
        print('ERROR: Set TELEGRAM_ENABLED=false before this test.')
        return 1
    try:
        deliver(service, storage, db_path=root / 'search_ai_pro.db')
        return 0
    except (service.TelegramError, ValueError) as exc:
        print('ERROR:', exc)
        return 1
    except sqlite3.Error:
        print('ERROR: Cannot read Telegram linking data. Check the project database and complete account linking.')
        return 1
    except Exception:
        print('ERROR: Test failed. Check local configuration without sharing your token.')
        return 1


if __name__ == '__main__':
    sys.exit(main())
