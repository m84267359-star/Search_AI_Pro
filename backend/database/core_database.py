"""Request-scoped database connections, using the central SQLAlchemy backend."""
from collections.abc import Mapping
from decimal import Decimal
from contextlib import closing
from database.database_backend import selected_engine, _sqlite_engine, execute as execute_bound


class Row(Mapping):
    """Retain the existing application's name and integer column access."""
    def __init__(self, row):
        def normalize(value):
            # SUM(bigint) is numeric in PostgreSQL. The current schema has
            # integer counters and floating-point cost, not decimal columns.
            if isinstance(value, Decimal):
                return int(value) if value == value.to_integral_value() else float(value)
            return value
        self.values = tuple(normalize(v) for v in row)
        self.mapping = {k: normalize(v) for k, v in row._mapping.items()}

    def __getitem__(self, key):
        return self.values[key] if isinstance(key, int) else self.mapping[key]

    def __iter__(self):
        return iter(self.mapping)

    def __len__(self):
        return len(self.mapping)


class Result:
    def __init__(self, result, generated_id=False):
        self._result = result
        self.rowcount = result.rowcount
        self.lastrowid = None
        if generated_id:
            try:
                self.lastrowid = result.scalar_one()
                if type(self.lastrowid) is not int:
                    raise RuntimeError('Expected an integer generated ID.')
            finally:
                result.close()

    def fetchone(self):
        row = self._result.fetchone()
        return None if row is None else Row(row)

    def fetchall(self):
        return [Row(r) for r in self._result.fetchall()]

    def __iter__(self):
        return (Row(r) for r in self._result)


class CoreConnection:
    def __init__(self, path=None, *, engine=None):
        self.dialect = selected_engine(engine)
        if self.dialect == 'sqlite':
            self._engine = _sqlite_engine(path)
        else:
            if path is not None:
                raise ValueError('SQLite path cannot be used in PostgreSQL mode.')
            from database.postgres_connection import get_postgres_engine
            self._engine = get_postgres_engine()
        try:
            self._conn = self._engine.connect()
        except Exception:
            if self.dialect == 'sqlite':
                self._engine.dispose()
            raise

    def execute(self, sql, params=None):
        # Only trusted source SQL reaches this method; data is always bound.
        if params is not None and not isinstance(params, dict):
            raise TypeError('Expected named bind parameters.')
        generated = sql.rstrip().upper().endswith('RETURNING ID')
        return Result(execute_bound(self._conn, sql, params), generated)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        try:
            self._conn.close()
        finally:
            if self.dialect == 'sqlite':
                self._engine.dispose()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            try:
                self.commit()
            except Exception:
                self.rollback()
                raise
        else:
            self.rollback()
        return False


def open_core_connection(sqlite_path):
    name = selected_engine()
    return CoreConnection(sqlite_path if name == 'sqlite' else None, engine=name)


def require_postgres_schema():
    from database.postgres_connection import get_postgres_engine
    from scripts.migrations.prepare_postgres_schema import METADATA
    from sqlalchemy import inspect
    with get_postgres_engine().connect() as conn:
        conn.exec_driver_sql('SET TRANSACTION READ ONLY')
        if tuple(conn.exec_driver_sql('SELECT current_database(), current_user').one()) != ('search_ai_pro','search_ai_user'):
            raise RuntimeError('Unexpected PostgreSQL database or user.')
        inspector = inspect(conn)
        names = set(inspector.get_table_names(schema='public'))
        for table in METADATA.sorted_tables:
            if table.name not in names:
                raise RuntimeError('Missing PostgreSQL table: ' + table.name)
            actual = {c['name'] for c in inspector.get_columns(table.name, schema='public')}
            if actual != set(table.columns.keys()):
                raise RuntimeError('PostgreSQL columns differ: ' + table.name)




        # GITHUB_HISTORY_SCHEMA_V1
        history_table = 'github_repository_history'

        if history_table not in names:
            raise RuntimeError(
                'Missing PostgreSQL table: ' + history_table
            )

        expected_columns = {
            'id',
            'user_id',
            'repository_key',
            'repository_name',
            'repository_url',
            'analyzed',
            'created_at',
            'updated_at'
        }

        actual_columns = {
            c['name']
            for c in inspector.get_columns(
                history_table, schema='public'
            )
        }

        if actual_columns != expected_columns:
            raise RuntimeError(
                'PostgreSQL columns differ: ' + history_table
            )


def self_test():
    import sqlite3
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from sqlalchemy.exc import IntegrityError
    with TemporaryDirectory() as tmp:
        p = Path(tmp) / 'isolated.db'
        with closing(sqlite3.connect(p)) as raw, raw:
            raw.executescript('CREATE TABLE users(id INTEGER PRIMARY KEY, email TEXT UNIQUE); CREATE TABLE chats(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,title TEXT);')
        with closing(CoreConnection(p, engine='sqlite')) as c:
            with c:
                result = c.execute('INSERT INTO users(email) VALUES (:p0) RETURNING id', {'p0': 'test@example.invalid'})
                assert result.lastrowid == 1
                assert c.execute('INSERT INTO chats(user_id,title) VALUES (:p0,:p1) RETURNING id', {'p0': 1, 'p1': "O'Reilly ? :value %"}).lastrowid == 1
            row = c.execute('SELECT * FROM chats WHERE user_id=:p0', {'p0': 1}).fetchone()
            assert row[0] == row['id'] == 1 and dict(row)['title'] == "O'Reilly ? :value %"
            assert len(c.execute('SELECT * FROM chats').fetchall()) == 1
            assert len(list(c.execute('SELECT * FROM chats'))) == 1
            try:
                with c:
                    c.execute('INSERT INTO chats(user_id,title) VALUES (:u,:t)', {'u': 999, 't': 'invalid'})
            except IntegrityError:
                pass
            else:
                raise AssertionError('Foreign keys not enforced')
            try:
                with c:
                    c.execute('DELETE FROM chats')
                    raise ValueError('test rollback')
            except ValueError:
                pass
            assert c.execute('SELECT count(*) FROM chats').fetchone()[0] == 1
            with c:
                assert c.execute('INSERT INTO users(email) VALUES (:p0) ON CONFLICT DO NOTHING', {'p0': 'test@example.invalid'}).rowcount == 0
                c.execute('DELETE FROM users WHERE id=:p0', {'p0': 1})
            assert c.execute('SELECT count(*) FROM chats').fetchone()[0] == 0
    print('SUCCESS: Core SQLite connection, named binds, rows, generated IDs, foreign keys and rollback tests passed.')


if __name__ == '__main__':
    self_test()
