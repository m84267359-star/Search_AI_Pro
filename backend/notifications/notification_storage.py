from pathlib import Path
import sqlite3
import os
from database.core_database import CoreConnection
from database.database_backend import selected_engine, WRITE_LOCK_KEY
from contextlib import contextmanager
from datetime import datetime, timezone
DB=Path(os.getenv('DATABASE_PATH', str(Path(__file__).resolve().parents[2]/'search_ai_pro.db')))

def stamp():
    return datetime.now(timezone.utc).isoformat()

class NotificationConnection(CoreConnection):
    def begin_write(self):
        if self._conn.in_transaction():
            raise RuntimeError('Notification write lock must be acquired before queries.')
        if self.dialect == 'sqlite':
            self._conn.exec_driver_sql('BEGIN IMMEDIATE')
        else:
            self._conn.exec_driver_sql("SET LOCAL lock_timeout = '20s'")
            self.execute('SELECT pg_advisory_xact_lock(:key)', {'key': WRITE_LOCK_KEY}).fetchone()


@contextmanager
def connect(db_path=DB):
    name = selected_engine()
    if name == 'postgresql' and Path(db_path) != DB:
        raise ValueError('Explicit SQLite test path requires DATABASE_ENGINE=sqlite.')
    c = NotificationConnection(db_path if name == 'sqlite' else None, engine=name)
    try:
        with c:
            yield c
    finally:
        c.close()

def initialize_storage(db_path=DB):
    if selected_engine() == 'postgresql':
        if Path(db_path) != DB:
            raise ValueError('Explicit SQLite test path requires DATABASE_ENGINE=sqlite.')
        from database.core_database import require_postgres_schema
        require_postgres_schema()
        return
    with connect(db_path) as c:
        c.execute('CREATE TABLE IF NOT EXISTS notifications (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, title TEXT NOT NULL, message TEXT NOT NULL, notification_type TEXT NOT NULL, is_read INTEGER NOT NULL DEFAULT 0 CHECK(is_read IN (0,1)), created_at TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS notification_deliveries (id INTEGER PRIMARY KEY, notification_id INTEGER NOT NULL REFERENCES notifications(id) ON DELETE CASCADE, channel TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, error TEXT, created_at TEXT NOT NULL, delivered_at TEXT, UNIQUE(notification_id,channel))')
        c.execute('CREATE INDEX IF NOT EXISTS idx_notifications_owner ON notifications(user_id,is_read,id)')

def create_notification(user_id,title,message,notification_type='info',db_path=DB):
    if type(user_id) is not int or user_id<=0: raise ValueError('Invalid user')
    if not isinstance(title,str) or not 1<=len(title.strip())<=200: raise ValueError('Invalid title')
    if not isinstance(message,str) or not 1<=len(message.strip())<=20000: raise ValueError('Invalid message')
    if notification_type not in ('info','success','warning','error'): raise ValueError('Invalid type')
    with connect(db_path) as c:
        now=stamp()
        nid=c.execute('INSERT INTO notifications(user_id,title,message,notification_type,created_at) VALUES(:p0,:p1,:p2,:p3,:p4) RETURNING id', dict(zip(('p0', 'p1', 'p2', 'p3', 'p4'), (user_id, title, message, notification_type, now), strict=True))).lastrowid
        c.execute('INSERT INTO notification_deliveries(notification_id,channel,status,attempts,created_at,delivered_at) VALUES(:p0,:p1,:p2,:p3,:p4,:p5)', dict(zip(('p0', 'p1', 'p2', 'p3', 'p4', 'p5'), (nid, 'in_app', 'delivered', 1, now, now), strict=True)))
        return nid

def list_notifications(user_id,db_path=DB):
    with connect(db_path) as c:
        return [dict(r) for r in c.execute('SELECT * FROM notifications WHERE user_id=:p0 ORDER BY id DESC LIMIT 100', dict(zip(('p0',), (user_id,), strict=True)))]

def unread_count(user_id,db_path=DB):
    with connect(db_path) as c:
        return c.execute('SELECT count(*) FROM notifications WHERE user_id=:p0 AND is_read=0', dict(zip(('p0',), (user_id,), strict=True))).fetchone()[0]

def mark_read(user_id,notification_id,db_path=DB):
    with connect(db_path) as c:
        return bool(c.execute('UPDATE notifications SET is_read=1 WHERE user_id=:p0 AND id=:p1', dict(zip(('p0', 'p1'), (user_id, notification_id), strict=True))).rowcount)

def mark_all_read(user_id,db_path=DB):
    with connect(db_path) as c:
        return c.execute('UPDATE notifications SET is_read=1 WHERE user_id=:p0 AND is_read=0', dict(zip(('p0',), (user_id,), strict=True))).rowcount

def delete_notification(user_id,notification_id,db_path=DB):
    with connect(db_path) as c:
        return bool(c.execute('DELETE FROM notifications WHERE user_id=:p0 AND id=:p1', dict(zip(('p0', 'p1'), (user_id, notification_id), strict=True))).rowcount)

if __name__=='__main__':
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'test.db'
        p.touch()
        with connect(p) as c:
            c.execute('CREATE TABLE users(id INTEGER PRIMARY KEY)')
            
            for test_uid in (1,2): c.execute('INSERT INTO users VALUES(:uid)', {'uid': test_uid})
        initialize_storage(p)
        n=create_notification(1,'Test','Hello',db_path=p)
        assert unread_count(1,p)==1 and not list_notifications(2,p)
        assert not mark_read(2,n,p) and not delete_notification(2,n,p)
        assert mark_read(1,n,p) and unread_count(1,p)==0
        assert delete_notification(1,n,p)
        with connect(p) as c: assert c.execute('SELECT count(*) FROM notification_deliveries').fetchone()[0]==0
    print('SUCCESS: Notification storage and owner isolation tests passed')
