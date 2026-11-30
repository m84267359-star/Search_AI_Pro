from pathlib import Path
import sqlite3, shutil, datetime, tempfile
ROOT=Path.cwd()
DB=ROOT/'search_ai_pro.db'
STORAGE='''from pathlib import Path
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
DB=Path(__file__).resolve().parent.parent/'search_ai_pro.db'

def stamp():
    return datetime.now(timezone.utc).isoformat()

@contextmanager
def connect(db_path=DB):
    c=sqlite3.connect(db_path, timeout=20)
    c.row_factory=sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    try:
        with c:
            yield c
    finally:
        c.close()

def initialize_storage(db_path=DB):
    with connect(db_path) as c:
        c.execute(''' + repr('CREATE TABLE IF NOT EXISTS notifications (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, title TEXT NOT NULL, message TEXT NOT NULL, notification_type TEXT NOT NULL, is_read INTEGER NOT NULL DEFAULT 0 CHECK(is_read IN (0,1)), created_at TEXT NOT NULL)') + ''')
        c.execute(''' + repr('CREATE TABLE IF NOT EXISTS notification_deliveries (id INTEGER PRIMARY KEY, notification_id INTEGER NOT NULL REFERENCES notifications(id) ON DELETE CASCADE, channel TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, error TEXT, created_at TEXT NOT NULL, delivered_at TEXT, UNIQUE(notification_id,channel))') + ''')
        c.execute('CREATE INDEX IF NOT EXISTS idx_notifications_owner ON notifications(user_id,is_read,id)')

def create_notification(user_id,title,message,notification_type='info',db_path=DB):
    if type(user_id) is not int or user_id<=0: raise ValueError('Invalid user')
    if not isinstance(title,str) or not 1<=len(title.strip())<=200: raise ValueError('Invalid title')
    if not isinstance(message,str) or not 1<=len(message.strip())<=20000: raise ValueError('Invalid message')
    if notification_type not in ('info','success','warning','error'): raise ValueError('Invalid type')
    with connect(db_path) as c:
        now=stamp()
        nid=c.execute('INSERT INTO notifications(user_id,title,message,notification_type,created_at) VALUES(?,?,?,?,?)',(user_id,title,message,notification_type,now)).lastrowid
        c.execute('INSERT INTO notification_deliveries(notification_id,channel,status,attempts,created_at,delivered_at) VALUES(?,?,?,?,?,?)',(nid,'in_app','delivered',1,now,now))
        return nid

def list_notifications(user_id,db_path=DB):
    with connect(db_path) as c:
        return [dict(r) for r in c.execute('SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 100',(user_id,))]

def unread_count(user_id,db_path=DB):
    with connect(db_path) as c:
        return c.execute('SELECT count(*) FROM notifications WHERE user_id=? AND is_read=0',(user_id,)).fetchone()[0]

def mark_read(user_id,notification_id,db_path=DB):
    with connect(db_path) as c:
        return bool(c.execute('UPDATE notifications SET is_read=1 WHERE user_id=? AND id=?',(user_id,notification_id)).rowcount)

def mark_all_read(user_id,db_path=DB):
    with connect(db_path) as c:
        return c.execute('UPDATE notifications SET is_read=1 WHERE user_id=? AND is_read=0',(user_id,)).rowcount

def delete_notification(user_id,notification_id,db_path=DB):
    with connect(db_path) as c:
        return bool(c.execute('DELETE FROM notifications WHERE user_id=? AND id=?',(user_id,notification_id)).rowcount)

if __name__=='__main__':
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'test.db'
        with connect(p) as c:
            c.execute('CREATE TABLE users(id INTEGER PRIMARY KEY)')
            c.executemany('INSERT INTO users VALUES(?)',[(1,),(2,)])
        initialize_storage(p)
        n=create_notification(1,'Test','Hello',db_path=p)
        assert unread_count(1,p)==1 and not list_notifications(2,p)
        assert not mark_read(2,n,p) and not delete_notification(2,n,p)
        assert mark_read(1,n,p) and unread_count(1,p)==0
        assert delete_notification(1,n,p)
        with connect(p) as c: assert c.execute('SELECT count(*) FROM notification_deliveries').fetchone()[0]==0
    print('SUCCESS: Notification storage and owner isolation tests passed')
'''
MANAGER='''from .notification_storage import create_notification

def notify(user_id,title,message,notification_type='info'):
    """Create an in-app notification for a trusted user ID."""
    return create_notification(user_id,title,message,notification_type)
'''
def main():
    if not DB.is_file() or not (ROOT/'app.py').is_file(): raise SystemExit('Run from project root')
    targets={ROOT/'notifications'/'notification_storage.py':STORAGE,ROOT/'notifications'/'notification_manager.py':MANAGER}
    for p,s in targets.items():
        compile(s,str(p),'exec')
        if not p.is_file() or p.read_text(encoding='utf-8-sig').strip(): raise SystemExit(f'Expected empty file: {p}')
    backup=ROOT/'backups'/('before-notification-storage-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir(parents=True)
    for p in targets: shutil.copy2(p,backup/p.name)
    with sqlite3.connect(DB) as src, sqlite3.connect(backup/DB.name) as dst:
        if not any(r[1]=='id' for r in src.execute('PRAGMA table_info(users)')): raise SystemExit('Missing users.id')
        src.backup(dst)
    for p,s in targets.items(): p.write_text(s,encoding='utf-8')
    import sys
    sys.path.insert(0,str(ROOT))
    from notifications.notification_storage import initialize_storage
    initialize_storage()
    print('SUCCESS: Notification storage and manager installed')
    print('Backup:',backup)
if __name__=='__main__': main()
