"""Fixed, read-only MCP database queries for both supported engines."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from dotenv import dotenv_values


ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / 'search_ai_pro.db'
ALLOWED_TABLES = ('chats', 'usage')
_CONFIG_KEYS = ('DATABASE_ENGINE', 'DATABASE_PATH', 'POSTGRES_HOST', 'POSTGRES_PORT',
                'POSTGRES_DB', 'POSTGRES_USER', 'POSTGRES_PASSWORD')


def _load_config():
    # The stdio child receives a restricted environment. Read the same local
    # database settings as the Flask application, without logging credentials.
    path = ROOT / '.env'
    if path.is_file():
        values = dotenv_values(path)
        for key in _CONFIG_KEYS:
            if values.get(key) is not None:
                os.environ[key] = values[key]


@contextmanager
def connect(*, engine=None):
    from database.database_backend import database_session, selected_engine
    _load_config()
    name = selected_engine(engine)
    opts = {'engine': name, 'read_only': True}
    if name == 'sqlite':
        opts['sqlite_path'] = os.getenv('DATABASE_PATH', str(DB))
    with database_session(**opts) as conn:
        yield conn


def database_info() -> dict:
    """Return database engine information without exposing user records."""
    with connect() as conn:
        if conn.dialect.name == 'sqlite':
            return {'engine': 'SQLite', 'version': sqlite3.sqlite_version,
                    'read_only': bool(conn.exec_driver_sql('PRAGMA query_only').scalar_one()),
                    'permitted_tables': len(ALLOWED_TABLES)}
        return {'engine': 'PostgreSQL',
                'version': conn.exec_driver_sql('SHOW server_version').scalar_one(),
                'read_only': conn.exec_driver_sql('SHOW transaction_read_only').scalar_one() == 'on',
                'permitted_tables': len(ALLOWED_TABLES)}


def database_list_tables() -> dict:
    """List only permitted database tables."""
    from database.database_backend import fetch_all
    with connect() as conn:
        params = {'a': ALLOWED_TABLES[0], 'b': ALLOWED_TABLES[1]}
        if conn.dialect.name == 'sqlite':
            sql = "SELECT name FROM sqlite_master WHERE type='table' AND name IN (:a,:b) ORDER BY name"
        else:
            sql = "SELECT table_name AS name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' AND table_name IN (:a,:b) ORDER BY table_name"
        return {'tables': [r['name'] for r in fetch_all(conn, sql, params)]}


def database_table_schema(table: str) -> dict:
    """Return column names and types for a permitted table, never row data."""
    from database.database_backend import fetch_all
    if table not in ALLOWED_TABLES:
        raise ValueError('Table not permitted')
    with connect() as conn:
        if conn.dialect.name == 'sqlite':
            sql = 'SELECT name, type FROM pragma_table_info(:table) ORDER BY cid'
        else:
            sql = "SELECT column_name AS name, data_type AS type FROM information_schema.columns WHERE table_schema='public' AND table_name=:table ORDER BY ordinal_position"
        return {'table': table, 'columns': fetch_all(conn, sql, {'table': table})}
