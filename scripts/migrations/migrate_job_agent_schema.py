"""Install the additive Agentic Nexus job-agent schema."""
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import inspect

from database.database_backend import database_session, selected_engine
from database.job_agent_db import init_schema


def main():
    root = Path(__file__).resolve().parents[2]
    load_dotenv(root / ".env", override=False)
    with database_session(write_lock=True) as connection:
        if connection.dialect.name == "postgresql":
            identity = tuple(connection.exec_driver_sql(
                "SELECT current_database(), current_user"
            ).one())
            if identity != ("search_ai_pro", "search_ai_user"):
                raise RuntimeError("Unexpected PostgreSQL target.")
        if not inspect(connection).has_table("users"):
            raise RuntimeError("Existing users table is required.")
        init_schema(connection)
    print("SUCCESS: Job-agent schema is installed on " + selected_engine() + ".")


if __name__ == "__main__":
    main()
