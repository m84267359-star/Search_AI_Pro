from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import inspect

from database.database_backend import (
    database_session,
    selected_engine
)

from database.website_testing_db import WebsiteTestingDB


@contextmanager
def report_session(read_only=False):

    with database_session(
        read_only=read_only
    ) as connection:

        if connection.dialect.name == "postgresql":

            connection.exec_driver_sql(
                "SET LOCAL search_path TO public"
            )

        yield WebsiteTestingDB(connection)


def main():

    root = Path(__file__).resolve().parents[2]

    load_dotenv(root / ".env", override=True)

    engine = selected_engine()

    print("Active database engine:", engine)

    with report_session() as db:

        connection = db.connection

        if engine == "postgresql":

            identity = tuple(
                connection.exec_driver_sql(
                    "SELECT current_database(), current_user"
                ).one()
            )

            if identity != (
                "search_ai_pro", "search_ai_user"
            ):
                raise RuntimeError(
                    "Unexpected PostgreSQL database."
                )

        db.init_schema()

        inspector = inspect(connection)

        columns = {
            column["name"]
            for column in inspector.get_columns(
                "website_testing_reports"
            )
        }

        expected = {
            "id",
            "user_id",
            "website_url",
            "status",
            "mode",
            "total_findings",
            "report_data",
            "execution_time_ms",
            "created_at"
        }

        if columns != expected:
            raise RuntimeError(
                "Unexpected report table schema."
            )

    print("Table: website_testing_reports")
    print("Database migration: SUCCESS")


if __name__ == "__main__":
    main()
