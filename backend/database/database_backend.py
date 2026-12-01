"""Staged dual-database interface for Search AI Pro.
Not wired into app.py yet. SQL uses named binds (:name), not SQLite '?'.
Dialect-specific SQL is explicit at the call site; no automatic SQL rewriting.
"""
import argparse
import os
import sqlite3
import tempfile
from contextlib import contextmanager, closing
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool
from sqlalchemy.exc import DBAPIError

ROOT = Path(__file__).resolve().parents[2]
# All cooperating PostgreSQL critical sections must acquire this same lock.
WRITE_LOCK_KEY = 240727


def selected_engine(override=None):
    name = override if override is not None else os.getenv('DATABASE_ENGINE', 'sqlite')
    name = name.strip().lower()
    if name not in ('sqlite', 'postgresql'):
        raise ValueError('DATABASE_ENGINE must be sqlite or postgresql.')
    return name


def _sqlite_engine(path):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError('Existing SQLite database not found.')
    engine = create_engine(URL.create('sqlite', database=str(path)),
                           poolclass=NullPool, connect_args={'timeout': 20},
                           hide_parameters=True)

    @event.listens_for(engine, 'connect')
    def enable_foreign_keys(dbapi_connection, _):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute('PRAGMA foreign_keys=ON')
        finally:
            cursor.close()
    return engine


@contextmanager
def database_session(*, engine=None, sqlite_path=None, read_only=False,
                     write_lock=False):
    """Yield one SQLAlchemy connection; commit on success, rollback on error.

    write_lock is for cooperating critical sections (scheduler, pairing etc.).
    PostgreSQL advisory locks are not a replacement for all row/constraint locks.
    Explicit SQLite paths are allowed only for SQLite, including isolated tests.
    """
    name = selected_engine(engine)
    if read_only and write_lock:
        raise ValueError('Read-only and write-lock modes are mutually exclusive.')
    if name == 'sqlite':
        path = sqlite_path if sqlite_path is not None else os.getenv(
            'DATABASE_PATH', str(ROOT / 'search_ai_pro.db'))
        db_engine = _sqlite_engine(path)
    else:
        if sqlite_path is not None:
            raise ValueError('SQLite paths are not permitted in PostgreSQL mode.')
        from database.postgres_connection import get_postgres_engine
        db_engine = get_postgres_engine()
    try:
        with db_engine.begin() as conn:
            if name == 'sqlite':
                if read_only:
                    conn.exec_driver_sql('PRAGMA query_only=ON')
                if write_lock:
                    conn.exec_driver_sql('BEGIN IMMEDIATE')
            else:
                if read_only:
                    conn.exec_driver_sql('SET TRANSACTION READ ONLY')
                else:
                    conn.exec_driver_sql("SET LOCAL lock_timeout = '20s'")
                if write_lock:
                    conn.execute(text('SELECT pg_advisory_xact_lock(:key)'),
                                 {'key': WRITE_LOCK_KEY})
            yield conn
    finally:
        if name == 'sqlite':
            db_engine.dispose()


def execute(conn, sql, params=None):
    """Execute trusted application SQL with named bound parameters."""
    return conn.execute(text(sql), {} if params is None else params)


def fetch_one(conn, sql, params=None):
    row = execute(conn, sql, params).mappings().first()
    return dict(row) if row is not None else None


def fetch_all(conn, sql, params=None):
    return [dict(row) for row in execute(conn, sql, params).mappings()]


def insert_id(conn, sql, params=None):
    """SQL must explicitly use RETURNING id (SQLite >= 3.35 or PostgreSQL)."""
    value = execute(conn, sql, params).scalar_one()
    if type(value) is not int:
        raise RuntimeError('Insert did not return an integer ID.')
    return value


def _exercise(conn, table):
    # table is a fixed internal test name, never user input.
    value = "O'Reilly :literal ? % -- sample"
    ident = insert_id(conn, f'INSERT INTO {table}(content) VALUES (:value) RETURNING id', {'value': value})
    assert ident == 1
    assert fetch_one(conn, f'SELECT id,content FROM {table} WHERE id=:id', {'id': ident}) == {'id': 1, 'content': value}
    assert execute(conn, f'INSERT INTO {table}(content) VALUES (:value) ON CONFLICT DO NOTHING', {'value': value}).rowcount == 0
    assert len(fetch_all(conn, f'SELECT id FROM {table}')) == 1


def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'isolated.db'
        with closing(sqlite3.connect(path)) as raw, raw:
            raw.execute('CREATE TABLE probe (id INTEGER PRIMARY KEY, content TEXT UNIQUE NOT NULL)')
        opts = {'engine': 'sqlite', 'sqlite_path': path}
        with database_session(**opts, write_lock=True) as conn:
            assert conn.exec_driver_sql('PRAGMA foreign_keys').scalar_one() == 1
            _exercise(conn, 'probe')
        try:
            with database_session(**opts, write_lock=True) as conn:
                execute(conn, 'INSERT INTO probe(content) VALUES (:value)', {'value': 'rollback'})
                raise ValueError('test rollback')
        except ValueError:
            pass
        with database_session(**opts, read_only=True) as conn:
            assert len(fetch_all(conn, 'SELECT id FROM probe')) == 1
            try:
                execute(conn, 'DELETE FROM probe')
            except DBAPIError:
                pass
            else:
                raise AssertionError('Read-only mode allowed a write')
        with database_session(**opts, read_only=True) as conn:
            assert len(fetch_all(conn, 'SELECT id FROM probe')) == 1
    try:
        selected_engine('unknown')
    except ValueError:
        pass
    else:
        raise AssertionError('Invalid engine accepted')
    print('SUCCESS: Isolated SQLite tests passed (binds, generated IDs, conflict handling, rollback, read-only mode).')


def postgres_test():
    from dotenv import load_dotenv
    from database.postgres_connection import get_postgres_engine
    load_dotenv(ROOT / '.env', override=True)
    try:
        with database_session(engine='postgresql', read_only=True) as conn:
            info = fetch_one(conn, 'SELECT current_database() AS db, current_user AS usr')
            if info != {'db': 'search_ai_pro', 'usr': 'search_ai_user'}:
                raise RuntimeError('Unexpected PostgreSQL target.')
            assert conn.exec_driver_sql('SHOW transaction_read_only').scalar_one() == 'on'
        # Temporary table is private to this connection and dropped at commit.
        with database_session(engine='postgresql', write_lock=True) as conn:
            conn.exec_driver_sql('CREATE TEMP TABLE search_ai_backend_probe (id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, content TEXT UNIQUE NOT NULL) ON COMMIT DROP')
            _exercise(conn, 'pg_temp.search_ai_backend_probe')
        # Test rollback without persisting a table or data.
        try:
            with database_session(engine='postgresql') as conn:
                conn.exec_driver_sql('CREATE TEMP TABLE search_ai_rollback_probe (id BIGINT) ON COMMIT DROP')
                execute(conn, 'INSERT INTO pg_temp.search_ai_rollback_probe VALUES (:id)', {'id': 1})
                raise ValueError('test rollback')
        except ValueError:
            pass
        with database_session(engine='postgresql', read_only=True) as conn:
            assert conn.exec_driver_sql("SELECT to_regclass('pg_temp.search_ai_rollback_probe')").scalar_one() is None
        print('SUCCESS: PostgreSQL connection, named binds, identity IDs, conflict handling, transaction rollback and read-only mode passed.')
        print('No public schema or application records changed. Active engine:', selected_engine())
    finally:
        if get_postgres_engine.cache_info().currsize:
            get_postgres_engine().dispose()
            get_postgres_engine.cache_clear()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--self-test', action='store_true')
    group.add_argument('--test-postgres', action='store_true')
    args = parser.parse_args()
    try:
        self_test() if args.self_test else postgres_test()
    except Exception as exc:
        # Do not print driver errors, SQL parameters, or connection credentials.
        print('ERROR: Database backend test failed (' + type(exc).__name__ + ').')
        raise SystemExit(1) from None
