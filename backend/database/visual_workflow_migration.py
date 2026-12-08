
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import inspect

from database.database_backend import (
    database_session,
    selected_engine
)
from database.visual_workflow_db import init_schema


TABLES = {
    "visual_workflows",
    "visual_workflow_nodes",
    "visual_workflow_edges",
    "visual_workflow_runs",
    "visual_workflow_step_runs"
}


def main():
    root = Path(__file__).resolve().parents[2]
    load_dotenv(root / ".env", override=False)

    print("Active database engine:", selected_engine())

    with database_session(write_lock=True) as connection:
        if connection.dialect.name == "postgresql":
            connection.exec_driver_sql(
                "SET LOCAL search_path TO public"
            )
            identity = tuple(
                connection.exec_driver_sql(
                    "SELECT current_database(), current_user"
                ).one()
            )
            if identity != ("search_ai_pro", "search_ai_user"):
                raise RuntimeError("Unexpected PostgreSQL target.")

        inspector = inspect(connection)

        if not inspector.has_table("users"):
            raise RuntimeError("Existing users table not found.")

        init_schema(connection)

        inspector = inspect(connection)

        for table in sorted(TABLES):
            if not inspector.has_table(table):
                raise RuntimeError("Missing table: " + table)

            print("VERIFIED:", table)

    print("SUCCESS: Visual workflow migration completed.")


if __name__ == "__main__":
    main()
