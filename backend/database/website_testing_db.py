import json
import re

from copy import deepcopy
from datetime import datetime, timezone

from sqlalchemy import text


class WebsiteTestingDB:
    """User-specific website testing report storage."""

    MAX_REPORT_BYTES = 2 * 1024 * 1024

    def __init__(self, connection):

        self.connection = connection

    def init_schema(self):

        self.connection.execute(text("""
            CREATE TABLE IF NOT EXISTS website_testing_reports (
                id TEXT PRIMARY KEY,
                user_id BIGINT NOT NULL
                    REFERENCES users(id) ON DELETE CASCADE,
                website_url TEXT NOT NULL,
                status TEXT NOT NULL,
                mode TEXT NOT NULL,
                total_findings INTEGER NOT NULL DEFAULT 0,
                report_data TEXT NOT NULL,
                execution_time_ms DOUBLE PRECISION NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
        """))

        self.connection.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_website_reports_user
            ON website_testing_reports (user_id, created_at)
        """))

    @staticmethod
    def validate_user(user_id):

        if type(user_id) is not int or user_id <= 0:
            raise ValueError("Invalid user ID.")

    @staticmethod
    def validate_report_id(report_id):

        if (
            not isinstance(report_id, str)
            or not re.fullmatch(r"[a-f0-9]{32}", report_id)
        ):
            raise ValueError("Invalid report ID.")

    def save_report(self, user_id, report):

        self.validate_user(user_id)

        report_id = report["report_id"]

        self.validate_report_id(report_id)

        data = deepcopy(report)

        # Do not expose internal screenshot directory paths.
        screenshots = data.get(
            "modules", {}
        ).get("screenshots", {})

        screenshots.pop("directory", None)

        created_at = datetime.now(
            timezone.utc
        ).isoformat()

        data["created_at"] = created_at

        report_json = json.dumps(
            data,
            ensure_ascii=False,
            allow_nan=False
        )

        if len(report_json.encode("utf-8")) > self.MAX_REPORT_BYTES:
            raise ValueError("Report size limit exceeded.")

        self.connection.execute(text("""
            INSERT INTO website_testing_reports (
                id,
                user_id,
                website_url,
                status,
                mode,
                total_findings,
                report_data,
                execution_time_ms,
                created_at
            )
            VALUES (
                :id,
                :user_id,
                :website_url,
                :status,
                :mode,
                :total_findings,
                :report_data,
                :execution_time_ms,
                :created_at
            )
        """), {
            "id": report_id,
            "user_id": user_id,
            "website_url": data["website_url"],
            "status": data.get("status", "completed"),
            "mode": data.get("mode", "unknown"),
            "total_findings": data.get(
                "summary", {}
            ).get("total_findings", 0),
            "report_data": report_json,
            "execution_time_ms": data.get(
                "execution_time_ms", 0
            ),
            "created_at": created_at
        })

        return report_id

    def list_reports(self, user_id, limit=50):

        self.validate_user(user_id)

        limit = max(1, min(int(limit), 100))

        rows = self.connection.execute(text("""
            SELECT
                id,
                website_url,
                status,
                mode,
                total_findings,
                execution_time_ms,
                created_at
            FROM website_testing_reports
            WHERE user_id = :user_id
            ORDER BY created_at DESC, id DESC
            LIMIT :limit
        """), {
            "user_id": user_id,
            "limit": limit
        }).mappings().all()

        return [dict(row) for row in rows]

    def get_report(self, user_id, report_id):

        self.validate_user(user_id)

        self.validate_report_id(report_id)

        row = self.connection.execute(text("""
            SELECT report_data
            FROM website_testing_reports
            WHERE id = :report_id
            AND user_id = :user_id
        """), {
            "report_id": report_id,
            "user_id": user_id
        }).mappings().first()

        if row is None:
            return None

        return json.loads(row["report_data"])

    def delete_report(self, user_id, report_id):

        self.validate_user(user_id)

        self.validate_report_id(report_id)

        result = self.connection.execute(text("""
            DELETE FROM website_testing_reports
            WHERE id = :report_id
            AND user_id = :user_id
        """), {
            "report_id": report_id,
            "user_id": user_id
        })

        return result.rowcount > 0

    def get_statistics(self, user_id):

        self.validate_user(user_id)

        row = self.connection.execute(text("""
            SELECT
                COUNT(*) AS total_reports,
                COALESCE(SUM(total_findings), 0)
                    AS total_findings
            FROM website_testing_reports
            WHERE user_id = :user_id
        """), {
            "user_id": user_id
        }).mappings().one()

        return {
            "total_reports": int(row["total_reports"]),
            "total_findings": int(row["total_findings"])
        }
