"""Stage 24.7: prepare an empty PostgreSQL schema; do not copy or switch live data.
Run from Search AI Pro root. Default is a read-only preflight; --apply creates
16 tables in an empty public schema. --self-test compiles DDL offline.
"""
import argparse
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import (BigInteger, CheckConstraint, Column, Float, ForeignKey,
                        Identity, Index, Integer, MetaData, Table, Text,
                        UniqueConstraint, func, inspect, text)
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable, CreateIndex

ROOT = Path(__file__).resolve().parents[2]
METADATA = MetaData(schema='public')


def ident():
    return Column('id', BigInteger, Identity(always=False), primary_key=True)


def fk(name, parent, *, pk=False):
    return Column(name, BigInteger, ForeignKey(f'public.{parent}.id' if parent != 'telegram_links' else 'public.telegram_links.user_id', ondelete='CASCADE'),
                  primary_key=pk, nullable=False, autoincrement=False)


def txt(name, default=None, nullable=False):
    return Column(name, Text, nullable=nullable, server_default=default)


def num(name, default=None, nullable=False):
    return Column(name, BigInteger, nullable=nullable,
                  server_default=None if default is None else text(str(default)))


def flag(name, default=None):
    return Column(name, Integer, nullable=False,
                  server_default=None if default is None else text(str(default)))


def table(name, *cols):
    return Table(name, METADATA, *cols)


users = table('users', ident(), Column('email', Text, unique=True, nullable=False),
              txt('password_hash'), txt('created_at'), flag('is_admin', 0))
settings = table('settings', fk('user_id', 'users', pk=True),
                 txt('model', 'gpt-4.1-mini'), txt('instructions', ''), txt('theme', 'dark'))
chats = table('chats', ident(), fk('user_id', 'users'), txt('title', 'New chat'),
              txt('created_at'), txt('updated_at'))
messages = table('messages', ident(), fk('chat_id', 'chats'), txt('role'),
                 txt('content'), txt('sources', '[]'), txt('created_at'))
documents = table('documents', ident(), fk('user_id', 'users'), txt('name'),
                  txt('stored_name'), txt('extracted_text'), txt('created_at'))
usage = table('usage', ident(), fk('user_id', 'users'), num('chat_id', nullable=True),
              txt('model'), num('input_tokens'), num('output_tokens'),
              Column('estimated_cost', Float(precision=53), nullable=False), txt('created_at'),
              txt('agent_id', nullable=True), num('thinking_tokens', nullable=True))
memory_preferences = table('memory_preferences', fk('user_id', 'users', pk=True), flag('enabled', 0))
user_memories = table('user_memories', ident(), fk('user_id', 'users'), txt('content'))
# SQLite NOCASE folds ASCII letters only. Preserve that uniqueness rule explicitly.
Index('uq_user_memories_ascii_nocase', user_memories.c.user_id,
      func.translate(user_memories.c.content, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz').collate('C'), unique=True)
scheduled_tasks = table('scheduled_tasks', ident(), fk('user_id', 'users'), txt('name'), txt('prompt'),
                        txt('schedule_type'), txt('schedule_config'), txt('timezone', 'Asia/Kolkata'),
                        flag('enabled', 0), txt('created_at'), txt('updated_at'),
                        txt('task_kind', 'agent'), txt('target', 'coding'), txt('arguments', '{}'),
                        CheckConstraint("schedule_type IN ('once','interval','daily','weekly')"),
                        CheckConstraint('enabled IN (0,1)'))
scheduled_task_runs = table('scheduled_task_runs', ident(), fk('task_id', 'scheduled_tasks'),
                            txt('status'), txt('result', nullable=True), txt('error', nullable=True),
                            txt('started_at'), txt('finished_at', nullable=True),
                            CheckConstraint("status IN ('running','success','failed','interrupted')"))
notifications = table('notifications', ident(), fk('user_id', 'users'), txt('title'), txt('message'),
                      txt('notification_type'), flag('is_read', 0), txt('created_at'),
                      CheckConstraint('is_read IN (0,1)'))
notification_deliveries = table('notification_deliveries', ident(), fk('notification_id', 'notifications'),
                                txt('channel'), txt('status'), num('attempts', 0), txt('error', nullable=True),
                                txt('created_at'), txt('delivered_at', nullable=True),
                                UniqueConstraint('notification_id', 'channel'))
telegram_links = table('telegram_links', fk('user_id', 'users', pk=True), num('bot_id'), num('chat_id'),
                       num('linked_at'), UniqueConstraint('bot_id', 'chat_id'))
telegram_pairing = table('telegram_pairing', fk('user_id', 'users', pk=True), num('bot_id'),
                         Column('digest', Text, unique=True, nullable=False), num('created'), num('expires'))
telegram_cursor = table('telegram_cursor', Column('bot_id', BigInteger, primary_key=True, autoincrement=False),
                        num('next_offset'), num('seen_at'))
telegram_delivery_preferences = table('telegram_delivery_preferences', fk('user_id', 'telegram_links', pk=True),
                                      flag('enabled'), CheckConstraint('enabled IN (0,1)'))
Index('idx_notifications_owner', notifications.c.user_id, notifications.c.is_read, notifications.c.id)
Index('idx_scheduled_runs_task', scheduled_task_runs.c.task_id, scheduled_task_runs.c.started_at)
Index('idx_scheduled_tasks_owner', scheduled_tasks.c.user_id)


class PreflightError(RuntimeError):
    pass


def verify_source():
    original = ROOT / 'search_ai_pro.db'
    configured = Path(os.getenv('DATABASE_PATH', str(original))).resolve()
    if configured != original.resolve():
        raise PreflightError('DATABASE_PATH differs from the scheduler SQLite path. Resolve this before migration.')
    if not original.is_file():
        raise PreflightError('Source SQLite file is missing. Run from the project folder.')
    with closing(sqlite3.connect(original.resolve().as_uri() + '?mode=ro', uri=True)) as c:
        names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        expected = {t.name for t in METADATA.tables.values()}
        if names != expected:
            raise PreflightError('SQLite table names differ from the reviewed 16-table schema. No changes made.')
        for t in METADATA.tables.values():
            cols = [r[1] for r in c.execute(f'PRAGMA table_info("{t.name}")')]
            if cols != list(t.columns.keys()):
                raise PreflightError(f'SQLite columns differ for {t.name}. No changes made.')
    print('SUCCESS: SQLite source table and column names match the reviewed schema.')


def check_target(connection, apply=False):
    db, user = connection.execute(text('SELECT current_database(), current_user')).one()
    if (db, user) != ('search_ai_pro', 'search_ai_user'):
        raise PreflightError('Unexpected target database or user. No changes made.')
    if apply:
        # Serialize this installer, not other independent database clients.
        connection.execute(text('SELECT pg_advisory_xact_lock(240726)'))
    count = connection.execute(text("SELECT count(*) FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'")).scalar_one()
    if count != 0:
        raise PreflightError('Target public schema is not empty. Refusing to overwrite existing objects.')
    print('SUCCESS: PostgreSQL target verified; public schema is empty.')


def self_test():
    dialect = postgresql.dialect()
    tables = METADATA.sorted_tables
    assert len(tables) == 16
    assert len([c for t in tables for c in t.columns if c.identity is not None]) == 10
    for t in tables:
        ddl = str(CreateTable(t).compile(dialect=dialect))
        assert 'CREATE TABLE public.' in ddl
        for i in t.indexes:
            str(CreateIndex(i).compile(dialect=dialect))
    ddl = str(CreateIndex(next(iter(user_memories.indexes))).compile(dialect=dialect))
    assert 'translate' in ddl and 'UNIQUE INDEX' in ddl and 'COLLATE "C"' in ddl
    assert isinstance(telegram_links.c.chat_id.type, BigInteger)
    assert isinstance(telegram_cursor.c.bot_id.type, BigInteger)
    print('SUCCESS: Offline PostgreSQL DDL compilation, 16 tables, identity columns and memory uniqueness checks passed.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--apply', action='store_true', help='Create empty PostgreSQL tables after checks')
    group.add_argument('--self-test', action='store_true', help='Compile DDL offline')
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    load_dotenv(ROOT / '.env', override=True)
    if os.getenv('DATABASE_ENGINE', 'sqlite').strip().lower() != 'sqlite':
        print('ERROR: Keep DATABASE_ENGINE=sqlite until the migration and application tests are complete.')
        return 1
    engine = None
    try:
        verify_source()
        from database.postgres_connection import get_postgres_engine
        engine = get_postgres_engine()
        with engine.begin() as connection:
            if not args.apply:
                connection.execute(text('SET TRANSACTION READ ONLY'))
            check_target(connection, args.apply)
            if args.apply:
                METADATA.create_all(connection, checkfirst=False)
                found = set(inspect(connection).get_table_names(schema='public'))
                if found != {t.name for t in METADATA.tables.values()}:
                    raise PreflightError('Created table verification failed; transaction rolled back.')
        if args.apply:
            print('SUCCESS: 16 empty PostgreSQL tables created.')
            print('No records copied. SQLite and application code unchanged.')
        else:
            print('SUCCESS: Read-only preflight passed. Run with --apply to create the empty schema.')
        return 0
    except PreflightError as exc:
        print('ERROR:', exc)
        return 1
    except Exception as exc:
        # Driver error details can contain data/credentials. Never print them.
        print('ERROR: Schema preparation failed (' + type(exc).__name__ + '). No committed schema changes expected.')
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == '__main__':
    raise SystemExit(main())
