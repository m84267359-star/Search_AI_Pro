"""Opt-in Telegram delivery for completed scheduler notifications."""
import json
from .notification_storage import DB, connect, stamp
from . import telegram_service as service


def initialize(db_path=DB):
    from database.database_backend import selected_engine
    if selected_engine() == 'postgresql':
        from database.core_database import require_postgres_schema
        require_postgres_schema()
        return
    with connect(db_path) as c:
        c.execute('CREATE TABLE IF NOT EXISTS telegram_delivery_preferences (user_id INTEGER PRIMARY KEY REFERENCES telegram_links(user_id) ON DELETE CASCADE, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)))')


def preference(user_id, db_path=DB):
    with connect(db_path) as c:
        row = c.execute('SELECT enabled FROM telegram_delivery_preferences WHERE user_id=:p0', dict(zip(('p0',), (user_id,), strict=True))).fetchone()
    return bool(row and row['enabled'])


def set_preference(user_id, enabled, db_path=DB):
    if type(enabled) is not bool:
        raise ValueError('Expected a boolean enabled value.')
    with connect(db_path) as c:
        c.begin_write()
        if not c.execute('SELECT 1 FROM telegram_links WHERE user_id=:p0', dict(zip(('p0',), (user_id,), strict=True))).fetchone():
            raise ValueError('Link Telegram first.')
        c.execute('INSERT INTO telegram_delivery_preferences(user_id,enabled) VALUES (:p0,:p1) ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled', dict(zip(('p0', 'p1'), (user_id, int(enabled)), strict=True)))


def format_report(name, status, result):
    text = f'Agentic Nexus\nScheduled task: {str(name)[:200]}\nStatus: {status}'
    if status == 'success':
        try:
            data = json.loads(result)
            answer = data.get('answer') if isinstance(data,dict) else None
            if not isinstance(answer,str) or not answer.strip():
                answer = json.dumps(data,ensure_ascii=False,indent=2)
            text += '\n\n' + answer
        except (ValueError,TypeError):
            text += '\n\nReport is available in Workflow Scheduler history.'
    else:
        text += '\n\nTask failed. Check Workflow Scheduler history.'
    # One plain-text message, leaving space for a truncation notice.
    raw = text.encode('utf-16-le',errors='replace')
    if len(raw)>7800:
        text=raw[:7600].decode('utf-16-le',errors='ignore')+'\n\n[Shortened; full report in Workflow Scheduler history.]'
    return text


def deliver_scheduled(user_id, notification_id, name, status, result, db_path=DB):
    if not service.telegram_enabled():
        return 'disabled'
    with connect(db_path) as c:
        c.begin_write()
        row=c.execute('SELECT l.bot_id,l.chat_id FROM telegram_links l JOIN telegram_delivery_preferences p ON p.user_id=l.user_id JOIN notifications n ON n.user_id=l.user_id WHERE l.user_id=:p0 AND n.id=:p1 AND p.enabled=1', dict(zip(('p0', 'p1'), (user_id, notification_id), strict=True))).fetchone()
        if not row: return 'not opted in'
        inserted=c.execute("INSERT INTO notification_deliveries(notification_id,channel,status,attempts,created_at) VALUES (:p0,'telegram','sending',1,:p1) ON CONFLICT DO NOTHING", dict(zip(('p0', 'p1'), (notification_id, stamp()), strict=True))).rowcount
        if not inserted: return 'already attempted'
        bot_id,chat_id=row['bot_id'],row['chat_id']
    outcome,error='failed','Telegram delivery failed. Check configuration and connection.'
    try:
        if service.get_bot_info().get('id') != bot_id:
            raise service.TelegramError('Bot identity changed.')
        # Recheck current consent and destination after the network request.
        with connect(db_path) as c:
            current=c.execute('SELECT 1 FROM telegram_links l JOIN telegram_delivery_preferences p ON p.user_id=l.user_id JOIN notifications n ON n.user_id=l.user_id WHERE l.user_id=:p0 AND l.bot_id=:p1 AND l.chat_id=:p2 AND p.enabled=1 AND n.id=:p3', dict(zip(('p0', 'p1', 'p2', 'p3'), (user_id, bot_id, chat_id, notification_id), strict=True))).fetchone()
        if not current or not service.telegram_enabled():
            outcome,error='cancelled','Delivery disabled or link removed.'
        else:
            response=service.send_message(chat_id,format_report(name,status,result))
            if type(response.get('message_id')) is not int:
                raise service.TelegramError('Missing message confirmation.')
            outcome,error='delivered',None
    except Exception:
        # Never store URLs, tokens, report contents or exception details.
        pass
    with connect(db_path) as c:
        c.execute("UPDATE notification_deliveries SET status=:p0,error=:p1,delivered_at=:p2 WHERE notification_id=:p3 AND channel='telegram'", dict(zip(('p0', 'p1', 'p2', 'p3'), (outcome, error, stamp() if outcome == 'delivered' else None, notification_id), strict=True)))
    return outcome


if __name__=='__main__':
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    from . import telegram_link as link
    from .notification_storage import initialize_storage,create_notification
    with TemporaryDirectory() as tmp:
        p=Path(tmp)/'test.db'
        p.touch()
        with connect(p) as c:
            c.execute('CREATE TABLE users(id INTEGER PRIMARY KEY)')
            
            for test_uid in (1,2): c.execute('INSERT INTO users VALUES(:uid)', {'uid': test_uid})
        initialize_storage(p);link.initialize(p);initialize(p)
        with connect(p) as c: c.execute('INSERT INTO telegram_links VALUES (1,123,456,0)')
        n=create_notification(1,'test','test',db_path=p)
        with patch.object(service,'telegram_enabled',return_value=True),patch.object(service,'get_bot_info',return_value={'id':123}),patch.object(service,'send_message',return_value={'message_id':1}) as send:
            assert deliver_scheduled(1,n,'Calculator','success','{"answer":"6000"}',p)=='not opted in'
            set_preference(1,True,p)
            assert deliver_scheduled(2,n,'Calculator','success','{}',p)=='not opted in'
            with patch.object(service,'telegram_enabled',return_value=False):
                assert deliver_scheduled(1,n,'Calculator','success','{}',p)=='disabled'
            assert deliver_scheduled(1,n,'Calculator','success','{"answer":"6000"}',p)=='delivered'
            assert send.call_args.args[0]==456 and '6000' in send.call_args.args[1]
            assert deliver_scheduled(1,n,'Calculator','success','{}',p)=='already attempted'
            n2=create_notification(1,'test','test',db_path=p)
            with patch.object(service,'get_bot_info',return_value={'id':999}):
                assert deliver_scheduled(1,n2,'Calculator','success','{}',p)=='failed'
            assert send.call_count==1
            n3=create_notification(1,'test','test',db_path=p)
            with patch.object(service,'send_message',side_effect=service.TelegramError('mock')):
                assert deliver_scheduled(1,n3,'Calculator','success','{}',p)=='failed'
            link.unlink(1,p)
            assert not preference(1,p)
        assert len(format_report('x','success',json.dumps({'answer':'😀'*5000})).encode('utf-16-le'))//2<=4096
    print('SUCCESS: Telegram consent, owner isolation, bot identity, duplicate prevention, failure and length tests passed')
