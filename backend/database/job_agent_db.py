"""Additive schema for the user-scoped job agent."""
from database.database_backend import execute


SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS job_agent_resumes (
        id TEXT PRIMARY KEY,
        user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        filename TEXT NOT NULL,
        encrypted_data TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS job_agent_preferences (
        user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        preferences_json TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS job_agent_discovered_jobs (
        id TEXT PRIMARY KEY,
        user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        source TEXT NOT NULL,
        external_id TEXT NOT NULL,
        title TEXT NOT NULL,
        company TEXT NOT NULL,
        location TEXT NOT NULL,
        job_data TEXT NOT NULL,
        first_seen_at TEXT NOT NULL,
        last_seen_at TEXT NOT NULL,
        UNIQUE(user_id, source, external_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS job_agent_saved_jobs (
        user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        job_id TEXT NOT NULL REFERENCES job_agent_discovered_jobs(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL,
        PRIMARY KEY(user_id, job_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS job_agent_application_drafts (
        id TEXT PRIMARY KEY,
        user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        job_id TEXT NOT NULL REFERENCES job_agent_discovered_jobs(id) ON DELETE CASCADE,
        encrypted_payload TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'draft'
            CHECK(status IN ('draft','ready_to_apply','awaiting_confirmation')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(user_id, job_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS job_agent_applications (
        id TEXT PRIMARY KEY,
        user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        job_id TEXT NOT NULL REFERENCES job_agent_discovered_jobs(id) ON DELETE CASCADE,
        draft_id TEXT NOT NULL REFERENCES job_agent_application_drafts(id) ON DELETE CASCADE,
        status TEXT NOT NULL
            CHECK(status IN ('saved','draft','ready_to_apply','awaiting_confirmation',
                'submitted','submission_failed','under_review','interview_scheduled',
                'rejected','selected','withdrawn')),
        status_note TEXT NOT NULL DEFAULT '',
        submitted_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(user_id, job_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS job_agent_execution_logs (
        id TEXT PRIMARY KEY,
        user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        action TEXT NOT NULL,
        status TEXT NOT NULL,
        details_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_job_agent_resumes_owner ON job_agent_resumes(user_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_job_agent_jobs_owner ON job_agent_discovered_jobs(user_id, last_seen_at)",
    "CREATE INDEX IF NOT EXISTS idx_job_agent_applications_owner ON job_agent_applications(user_id, updated_at)",
    "CREATE INDEX IF NOT EXISTS idx_job_agent_logs_owner ON job_agent_execution_logs(user_id, created_at)",
)


def init_schema(connection):
    for statement in SCHEMA:
        execute(connection, statement)
