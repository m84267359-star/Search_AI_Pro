"""Standalone PostgreSQL connection layer; does not replace the SQLite app backend."""
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[2]


def database_url():
    """Build a URL without interpolating or exposing password characters."""
    load_dotenv(ROOT / '.env', override=False)
    names = ('POSTGRES_HOST', 'POSTGRES_PORT', 'POSTGRES_DB',
             'POSTGRES_USER', 'POSTGRES_PASSWORD')
    values = {name: os.getenv(name) for name in names}
    missing = [name for name in names if not values[name]]
    if missing:
        raise ValueError('Missing configuration: ' + ', '.join(missing))
    try:
        port = int(values['POSTGRES_PORT'])
        if not 1 <= port <= 65535:
            raise ValueError()
    except ValueError:
        raise ValueError('Invalid POSTGRES_PORT') from None
    return URL.create('postgresql+psycopg',
                      username=values['POSTGRES_USER'],
                      password=values['POSTGRES_PASSWORD'],
                      host=values['POSTGRES_HOST'], port=port,
                      database=values['POSTGRES_DB'])


@lru_cache(maxsize=1)
def get_postgres_engine():
    """Lazily create a bounded pool. No schema creation or data migration."""
    return create_engine(database_url(), pool_pre_ping=True, pool_size=5,
                         max_overflow=5, pool_timeout=10,
                         connect_args={'connect_timeout': 5},
                         echo=False, hide_parameters=True)


def postgres_healthcheck():
    """Read-only test of server identity and existing public tables."""
    with get_postgres_engine().begin() as connection:
        connection.execute(text('SET TRANSACTION READ ONLY'))
        info = connection.execute(text(
            'SELECT current_database() AS database_name, current_user AS database_user'
        )).mappings().one()
        count = connection.execute(text(
            "SELECT count(*) FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
        )).scalar_one()
        return dict(info), count


def main():
    # Match the local application's explicit .env loading for this CLI only.
    load_dotenv(ROOT / '.env', override=True)
    try:
        info, count = postgres_healthcheck()
        print('SUCCESS: SQLAlchemy PostgreSQL connection established')
        print('Database:', info['database_name'])
        print('User:', info['database_user'])
        print('Public tables:', count)
        print('Configured application engine:', 'sqlite' if os.getenv('DATABASE_ENGINE', 'sqlite') == 'sqlite' else 'non-SQLite (check configuration)')
        print('No schema or application data changed.')
        return 0
    except Exception as exc:
        # Avoid printing connection URLs, credentials or raw driver exceptions.
        print('ERROR: PostgreSQL connection check failed (' + type(exc).__name__ + ').')
        print('Check .env configuration, PostgreSQL service and installed packages.')
        return 1
    finally:
        if get_postgres_engine.cache_info().currsize:
            get_postgres_engine().dispose()
            get_postgres_engine.cache_clear()


if __name__ == '__main__':
    raise SystemExit(main())
