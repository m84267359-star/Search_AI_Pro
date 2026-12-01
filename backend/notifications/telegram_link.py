"""One-time Telegram pairing for a single-process local Flask app."""
import hashlib
import re
import secrets
import time
from threading import Lock
from .notification_storage import DB, connect
from .telegram_service import get_bot_info, get_updates, TelegramError

LOCK = Lock()
TTL = 600


def initialize(db_path=DB):
    from database.database_backend import selected_engine
    if selected_engine() == 'postgresql':
        from database.core_database import require_postgres_schema
        require_postgres_schema()
        return
    with connect(db_path) as c:
        c.execute('CREATE TABLE IF NOT EXISTS telegram_links (user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, bot_id INTEGER NOT NULL, chat_id INTEGER NOT NULL, linked_at INTEGER NOT NULL, UNIQUE(bot_id,chat_id))')
        c.execute('CREATE TABLE IF NOT EXISTS telegram_pairing (user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, bot_id INTEGER NOT NULL, digest TEXT NOT NULL UNIQUE, created INTEGER NOT NULL, expires INTEGER NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS telegram_cursor (bot_id INTEGER PRIMARY KEY, next_offset INTEGER NOT NULL, seen_at INTEGER NOT NULL)')

    from .telegram_delivery import initialize as initialize_delivery
    initialize_delivery(db_path)


def digest(code):
    return hashlib.sha256(code.encode('ascii')).hexdigest()


def status(user_id, db_path=DB):
    with connect(db_path) as c:
        linked = c.execute('SELECT 1 FROM telegram_links WHERE user_id=:p0', dict(zip(('p0',), (user_id,), strict=True))).fetchone()
        pending = c.execute('SELECT 1 FROM telegram_pairing WHERE user_id=:p0 AND expires>:p1', dict(zip(('p0', 'p1'), (user_id, int(time.time())), strict=True))).fetchone()
    from .telegram_delivery import preference
    from .telegram_service import telegram_enabled
    opted_in = preference(user_id, db_path) if linked else False
    return {'linked': bool(linked), 'pending': bool(pending), 'delivery_opt_in': opted_in, 'automatic_delivery': opted_in and telegram_enabled(), 'delivery_available': telegram_enabled()}


def begin(user_id, db_path=DB):
    bot = get_bot_info()
    if type(bot['id']) is not int or not re.fullmatch(r'[A-Za-z0-9_]{5,32}', bot.get('username') or ''):
        raise TelegramError('Invalid bot identity.')
    code = secrets.token_urlsafe(24)
    now = int(time.time())
    with connect(db_path) as c:
        c.begin_write()
        if c.execute('SELECT 1 FROM telegram_links WHERE user_id=:p0', dict(zip(('p0',), (user_id,), strict=True))).fetchone():
            raise ValueError('Unlink your existing Telegram account first.')
        c.execute('DELETE FROM telegram_pairing WHERE expires<=:p0 OR user_id=:p1', dict(zip(('p0', 'p1'), (now, user_id), strict=True)))
        c.execute('INSERT INTO telegram_pairing VALUES(:p0,:p1,:p2,:p3,:p4)', dict(zip(('p0', 'p1', 'p2', 'p3', 'p4'), (user_id, bot['id'], digest(code), now, now + TTL), strict=True)))
    return {'command':'/start '+code,'bot_username':bot['username'],'expires_in':TTL}


def process_updates(bot_id, updates, db_path=DB):
    now = int(time.time())
    with connect(db_path) as c:
        c.begin_write()
        c.execute('DELETE FROM telegram_pairing WHERE expires<=:p0', dict(zip(('p0',), (now,), strict=True)))
        for update in updates:
            if not isinstance(update,dict): continue
            m = update.get('message')
            if not isinstance(m,dict): continue
            chat, sender = m.get('chat'), m.get('from')
            if not isinstance(chat,dict) or not isinstance(sender,dict): continue
            cid = chat.get('id')
            if chat.get('type') != 'private' or type(cid) is not int or not 0<cid<2**63 or sender.get('id')!=cid or sender.get('is_bot') is not False: continue
            if 'forward_origin' in m or 'forward_date' in m: continue
            text = m.get('text')
            match = re.fullmatch(r'/start ([A-Za-z0-9_-]{32})', text) if isinstance(text,str) else None
            if not match: continue
            row = c.execute('SELECT * FROM telegram_pairing WHERE digest=:p0 AND bot_id=:p1 AND expires>:p2', dict(zip(('p0', 'p1', 'p2'), (digest(match[1]), bot_id, now), strict=True))).fetchone()
            date = m.get('date')
            if not row or type(date) is not int or not row['created']-5<=date<=now+30: continue
            # Never replace an existing mapping, even when another user knows a code.
            inserted = c.execute('INSERT INTO telegram_links VALUES(:p0,:p1,:p2,:p3) ON CONFLICT DO NOTHING', dict(zip(('p0', 'p1', 'p2', 'p3'), (row['user_id'], bot_id, cid, now), strict=True))).rowcount
            if inserted: c.execute('DELETE FROM telegram_pairing WHERE user_id=:p0', dict(zip(('p0',), (row['user_id'],), strict=True)))
        ids = [u['update_id'] for u in updates if isinstance(u,dict) and type(u.get('update_id')) is int and u['update_id']>=0]
        if ids:
            c.execute('INSERT INTO telegram_cursor VALUES(:p0,:p1,:p2) ON CONFLICT(bot_id) DO UPDATE SET next_offset=excluded.next_offset, seen_at=excluded.seen_at', dict(zip(('p0', 'p1', 'p2'), (bot_id, max(ids) + 1, now), strict=True)))


def verify(user_id, db_path=DB):
    with LOCK:
        state = status(user_id,db_path)
        if state['linked'] or not state['pending']: return state
        bot = get_bot_info()
        with connect(db_path) as c:
            pending = c.execute('SELECT bot_id FROM telegram_pairing WHERE user_id=:p0', dict(zip(('p0',), (user_id,), strict=True))).fetchone()
            if not pending or pending['bot_id']!=bot['id']: raise ValueError('Bot changed. Generate a new linking code.')
            cursor = c.execute('SELECT * FROM telegram_cursor WHERE bot_id=:p0', dict(zip(('p0',), (bot['id'],), strict=True))).fetchone()
        # Telegram update IDs may reset after prolonged inactivity.
        offset = cursor['next_offset'] if cursor and time.time()-cursor['seen_at']<86400 else None
        updates = get_updates(offset)
        process_updates(bot['id'],updates,db_path)
        return status(user_id,db_path)


def unlink(user_id, db_path=DB):
    with connect(db_path) as c:
        c.begin_write()
        c.execute('DELETE FROM telegram_pairing WHERE user_id=:p0', dict(zip(('p0',), (user_id,), strict=True)))
        c.execute('DELETE FROM telegram_links WHERE user_id=:p0', dict(zip(('p0',), (user_id,), strict=True)))


if __name__=='__main__':
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    with TemporaryDirectory() as tmp:
        p=Path(tmp)/'test.db'
        p.touch()
        with connect(p) as c:
            c.execute('CREATE TABLE users(id INTEGER PRIMARY KEY)')
            
            for test_uid in (1,2,3): c.execute('INSERT INTO users VALUES(:uid)', {'uid': test_uid})
        initialize(p)
        with patch(__name__+'.get_bot_info',return_value={'id':123,'username':'example_bot'}):
            a=begin(1,p)['command']; b=begin(2,p)['command']; expired=begin(3,p)['command']
        def update(i,command,chat_id,kind='private'):
            return {'update_id':i,'message':{'text':command,'date':int(time.time()),'chat':{'type':kind,'id':chat_id},'from':{'id':chat_id,'is_bot':False}}}
        with connect(p) as c: c.execute('UPDATE telegram_pairing SET expires=0 WHERE user_id=3')
        process_updates(123,[update(1,a,111,'group'),update(2,expired,333)],p)
        assert not status(1,p)['linked'] and not status(3,p)['linked']
        with patch(__name__+'.get_bot_info',return_value={'id':123}),patch(__name__+'.get_updates',return_value=[update(3,a,111),update(4,b,111)]) as get:
            assert verify(1,p)['linked']; get.assert_called_once_with(3)
        assert not status(2,p)['linked']
        process_updates(123,[update(5,b,222),update(6,a,444)],p)
        assert status(2,p)['linked']
        unlink(1,p); assert not status(1,p)['linked'] and status(2,p)['linked']
        process_updates(123,[update(7,a,444)],p); assert not status(1,p)['linked']
    print('SUCCESS: Telegram linking, private chat, expiry, replay and owner isolation tests passed')
