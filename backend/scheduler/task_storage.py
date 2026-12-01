import sqlite3
import os
from database.core_database import CoreConnection
from database.database_backend import selected_engine, WRITE_LOCK_KEY
from contextlib import closing
from pathlib import Path

DB = Path(os.getenv("DATABASE_PATH", str(Path(__file__).resolve().parents[2] / "search_ai_pro.db")))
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

class SchedulerConnection(CoreConnection):
    def begin_write(self):
        if self._conn.in_transaction():
            raise RuntimeError('Scheduler write lock must be acquired before queries.')
        if self.dialect == 'sqlite':
            self._conn.exec_driver_sql('BEGIN IMMEDIATE')
        else:
            self._conn.exec_driver_sql("SET LOCAL lock_timeout = '20s'")
            self.execute('SELECT pg_advisory_xact_lock(:key)', {'key': WRITE_LOCK_KEY}).fetchone()


def connect(db_path=DB):
    name = selected_engine()
    if name == 'postgresql' and Path(db_path) != DB:
        raise ValueError('Explicit SQLite test path requires DATABASE_ENGINE=sqlite.')
    return SchedulerConnection(db_path if name == 'sqlite' else None, engine=name)

def initialize_storage(db_path=DB):
    if selected_engine() == 'postgresql':
        if Path(db_path) != DB:
            raise ValueError('Explicit SQLite test path requires DATABASE_ENGINE=sqlite.')
        from database.core_database import require_postgres_schema
        require_postgres_schema()
        return
    if not Path(db_path).is_file():
        raise RuntimeError('Existing database not found')
    with closing(sqlite3.connect(db_path, timeout=20)) as conn:
        conn.execute('PRAGMA foreign_keys=ON')
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
            raise RuntimeError('Users table not found')
        conn.executescript('BEGIN;\n' + SCHEMA + '\nCOMMIT;')

def list_tasks(user_id):
    with closing(connect()) as conn:
        return [dict(r) for r in conn.execute('SELECT * FROM scheduled_tasks WHERE user_id=:p0 ORDER BY id DESC', dict(zip(('p0',), (user_id,), strict=True)))]

def list_runs(user_id, task_id):
    with closing(connect()) as conn:
        return [dict(r) for r in conn.execute('SELECT r.* FROM scheduled_task_runs r JOIN scheduled_tasks t ON t.id=r.task_id WHERE t.user_id=:p0 AND t.id=:p1 ORDER BY r.id DESC LIMIT 100', dict(zip(('p0', 'p1'), (user_id, task_id), strict=True)))]

if __name__ == '__main__':
    initialize_storage()
    print('SUCCESS: Scheduler storage initialized')
