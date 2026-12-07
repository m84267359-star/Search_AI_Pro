import pytest

from uuid import uuid4

from sqlalchemy import create_engine, text

from backend.database.website_testing_db import WebsiteTestingDB


@pytest.fixture
def database():

    engine = create_engine("sqlite:///:memory:")

    try:

        with engine.begin() as connection:

            connection.execute(text(
                "PRAGMA foreign_keys = ON"
            ))

            connection.execute(text("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY
                )
            """))

            connection.execute(text("""
                INSERT INTO users (id)
                VALUES (1), (2)
            """))

            db = WebsiteTestingDB(connection)

            db.init_schema()

            yield db

    finally:

        engine.dispose()


def make_report():

    return {
        "report_id": uuid4().hex,
        "website_url": "https://example.com",
        "status": "completed",
        "mode": "static_html_analysis",
        "summary": {
            "total_findings": 5
        },
        "execution_time_ms": 1200,
        "findings": []
    }


def test_save_report(database):

    report = make_report()

    result = database.save_report(1, report)

    assert result == report["report_id"]


def test_list_reports(database):

    database.save_report(1, make_report())

    reports = database.list_reports(1)

    assert len(reports) == 1

    assert reports[0]["total_findings"] == 5


def test_get_report(database):

    report = make_report()

    report_id = database.save_report(1, report)

    result = database.get_report(1, report_id)

    assert result["website_url"] == "https://example.com"

    assert result["summary"]["total_findings"] == 5


def test_user_history_isolation(database):

    database.save_report(1, make_report())

    assert len(database.list_reports(1)) == 1

    assert database.list_reports(2) == []


def test_unauthorized_report_access(database):

    report_id = database.save_report(
        1, make_report()
    )

    assert database.get_report(2, report_id) is None


def test_unauthorized_delete(database):

    report_id = database.save_report(
        1, make_report()
    )

    assert database.delete_report(2, report_id) is False

    assert database.get_report(1, report_id) is not None


def test_delete_report(database):

    report_id = database.save_report(
        1, make_report()
    )

    assert database.delete_report(1, report_id) is True

    assert database.get_report(1, report_id) is None


def test_statistics(database):

    database.save_report(1, make_report())

    database.save_report(1, make_report())

    stats = database.get_statistics(1)

    assert stats["total_reports"] == 2

    assert stats["total_findings"] == 10


def test_statistics_isolation(database):

    database.save_report(1, make_report())

    stats = database.get_statistics(2)

    assert stats["total_reports"] == 0

    assert stats["total_findings"] == 0


def test_invalid_report_id(database):

    with pytest.raises(ValueError):

        database.get_report(1, "invalid-id")


def test_invalid_user_id(database):

    with pytest.raises(ValueError):

        database.list_reports(0)


def test_history_limit(database):

    for i in range(5):

        database.save_report(1, make_report())

    assert len(database.list_reports(1, limit=2)) == 2


def test_screenshot_directory_removed(database):

    report = make_report()

    report["modules"] = {
        "screenshots": {
            "directory": "private-test-directory",
            "screenshots": []
        }
    }

    report_id = database.save_report(1, report)

    result = database.get_report(1, report_id)

    assert "directory" not in result["modules"]["screenshots"]


def test_user_deletion_cascade(database):

    report_id = database.save_report(
        1, make_report()
    )

    database.connection.execute(text(
        "DELETE FROM users WHERE id = 1"
    ))

    assert database.get_report(1, report_id) is None


def test_schema_idempotent(database):

    database.init_schema()

    assert database.list_reports(1) == []
