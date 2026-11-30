from pathlib import Path
from datetime import datetime
import shutil
import sqlite3

root = Path.cwd()
path = root / 'scheduler' / 'task_storage.py'
if not path.exists() or not (root / 'app.py').exists():
    raise SystemExit('Run from the Search AI Pro project folder')
source = '''import sqlite3
from contextlib import closing
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "search_ai_pro.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS scheduled_tasks (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 name TEXT NOT NULL, prompt TEXT NOT NULL,
 schedule_type TEXT NOT NULL CHECK(schedule_type IN ('once','interval','daily','weekly')),
 schedule_config TEXT NOT NULL, timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
 enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scheduled_task_runs (
 id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES scheduled_tasks(id) ON DELETE CASCADE,
 status TEXT NOT NULL CHECK(status IN ('running','success','failed','interrupted')),
 result TEXT, error TEXT, started_at TEXT NOT NULL, finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_scheduled_tasks_owner ON scheduled_tasks(user_id);
CREATE INDEX IF NOT EXISTS idx_scheduled_runs_task ON scheduled_task_runs(task_id, started_at);
"""

def connect(db_path=DB):
    conn = sqlite3.connect(db_path, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    return conn

def initialize_storage(db_path=DB):
    if not Path(db_path).is_file():
        raise RuntimeError('Existing database not found')
    with closing(connect(db_path)) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
            raise RuntimeError('Users table not found')
        conn.executescript('BEGIN;\\n' + SCHEMA + '\\nCOMMIT;')

def list_tasks(user_id):
    with closing(connect()) as conn:
        return [dict(r) for r in conn.execute('SELECT * FROM scheduled_tasks WHERE user_id=? ORDER BY id DESC', (user_id,))]

def list_runs(user_id, task_id):
    with closing(connect()) as conn:
        return [dict(r) for r in conn.execute('SELECT r.* FROM scheduled_task_runs r JOIN scheduled_tasks t ON t.id=r.task_id WHERE t.user_id=? AND t.id=? ORDER BY r.id DESC LIMIT 100', (user_id,task_id))]

if __name__ == '__main__':
    initialize_storage()
    print('SUCCESS: Scheduler storage initialized')
'''
compile(source, str(path), 'exec')
if path.read_text(encoding='utf-8-sig').strip() and path.read_text(encoding='utf-8-sig') != source:
    raise SystemExit('task_storage.py is not empty; refusing to overwrite')
db = root / 'search_ai_pro.db'
if not db.is_file():
    raise SystemExit('Existing database not found')
backup = root / 'backups' / ('before-scheduler-storage-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir(parents=True)
shutil.copy2(path, backup / path.name)
with sqlite3.connect(db) as src, sqlite3.connect(backup / db.name) as dst:
    src.backup(dst)
path.write_text(source, encoding='utf-8')
namespace = {'__file__': str(path), '__name__': 'scheduler.task_storage'}
exec(compile(source, str(path), 'exec'), namespace)
namespace['initialize_storage']()
print('SUCCESS: Scheduler storage installed')
print('Backup:', backup)
