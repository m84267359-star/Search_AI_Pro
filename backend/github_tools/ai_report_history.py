import json

from sqlalchemy import text
from database.postgres_connection import get_postgres_engine
from .github_client import parse_repository


def save_ai_report(user_id, repository, report_type,
                   result, question=None):

    owner, repo = parse_repository(repository)

    repository_key = f"{owner}/{repo}".lower()

    report = result.get("report") or result.get("answer")

    if not isinstance(report, str) or not report.strip():
        raise ValueError("Empty AI response cannot be saved")

    metadata = {
        key: value
        for key, value in result.items()
        if key not in ("report", "answer")
    }

    with get_postgres_engine().begin() as conn:

        report_id = conn.execute(text("""
            INSERT INTO public.github_ai_reports (
                user_id,
                repository_key,
                repository_name,
                report_type,
                question,
                report,
                model,
                metadata
            )
            VALUES (
                :uid,
                :repo_key,
                :repo_name,
                :report_type,
                :question,
                :report,
                :model,
                CAST(:metadata AS JSONB)
            )
            RETURNING id
        """), {
            "uid": int(user_id),
            "repo_key": repository_key,
            "repo_name": f"{owner}/{repo}",
            "report_type": report_type,
            "question": question,
            "report": report,
            "model": result.get("model"),
            "metadata": json.dumps(metadata)
        }).scalar_one()

    return report_id


def get_ai_reports(user_id, repository):

    owner, repo = parse_repository(repository)

    with get_postgres_engine().connect() as conn:

        rows = conn.execute(text("""
            SELECT id,
                   repository_name,
                   report_type,
                   question,
                   report,
                   model,
                   metadata,
                   created_at
            FROM public.github_ai_reports
            WHERE user_id = :uid
              AND repository_key = :repo_key
            ORDER BY created_at DESC, id DESC
            LIMIT 50
        """), {
            "uid": int(user_id),
            "repo_key": f"{owner}/{repo}".lower()
        }).mappings().all()

    return [dict(row) for row in rows]
