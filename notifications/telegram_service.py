"""Telegram Bot API client. Automatic delivery is disabled by default."""
import os
import re
import sys
from pathlib import Path

import requests


class TelegramError(RuntimeError):
    """Safe error message: never includes request URL, token or response body."""


def telegram_enabled():
    return os.getenv('TELEGRAM_ENABLED', 'false').strip().lower() == 'true'


def _request(method, data=None):
    if method not in {'getMe', 'sendMessage', 'getUpdates'}:
        raise TelegramError('Unsupported Telegram method.')
    token = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
    if not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]+', token):
        raise TelegramError('Missing or invalid TELEGRAM_BOT_TOKEN in .env.')
    try:
        with requests.Session() as session:
            session.trust_env = False
            response = session.post(
                f'https://api.telegram.org/bot{token}/{method}',
                json=data or {}, timeout=(5, 15), allow_redirects=False,
            )
        if response.status_code in (401, 404):
            raise TelegramError('Telegram token rejected. Check your current token.')
        if response.status_code == 429:
            raise TelegramError('Telegram rate limit reached. Try again later.')
        if response.status_code != 200:
            raise TelegramError(f'Telegram request failed (HTTP {response.status_code}).')
        result = response.json()
    except (requests.RequestException, ValueError):
        raise TelegramError('Telegram connection or response failed. Check your network.') from None
    if not isinstance(result, dict) or result.get('ok') is not True or not isinstance(result.get('result'), list if method == 'getUpdates' else dict):
        raise TelegramError('Telegram returned an unsuccessful response.')
    return result['result']


def get_bot_info():
    """Check the token without enabling delivery or sending any messages."""
    info = _request('getMe')
    return {'id': info.get('id'), 'username': info.get('username'), 'name': info.get('first_name')}


def get_updates(offset=None):
    data = {'timeout': 0, 'limit': 100, 'allowed_updates': ['message']}
    if offset is not None:
        if type(offset) is not int or offset < 0:
            raise TelegramError('Invalid update offset.')
        data['offset'] = offset
    return _request('getUpdates', data)


def send_message(chat_id, text):
    """Internal helper: caller must supply a verified, opted-in private chat ID."""
    if not telegram_enabled():
        raise TelegramError('Telegram delivery is disabled.')
    if type(chat_id) is not int or not 0 < chat_id < 2**63:
        raise TelegramError('Invalid private Telegram chat ID.')
    if not isinstance(text, str) or not text.strip() or len(text.encode('utf-16-le')) // 2 > 4096:
        raise TelegramError('Message must contain 1 to 4096 UTF-16 code units.')
    result = _request('sendMessage', {'chat_id': chat_id, 'text': text, 'link_preview_options': {'is_disabled': True}})
    return {'message_id': result.get('message_id')}


def main():
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / '.env', override=True)
    try:
        info = get_bot_info()
        print('SUCCESS: Telegram Bot API connected')
        print('Bot name:', info['name'])
        print('Bot username: @' + str(info['username']))
        print('Automatic delivery:', 'enabled' if telegram_enabled() else 'disabled')
        return 0
    except TelegramError as exc:
        print('ERROR:', exc)
        return 1


if __name__ == '__main__':
    sys.exit(main())
