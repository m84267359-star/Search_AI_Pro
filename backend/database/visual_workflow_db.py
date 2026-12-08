from database.database_backend import execute

SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS visual_workflows (
        id TEXT PRIMARY KEY,
        user_id BIGINT NOT NULL
            REFERENCES users(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'draft'
            CHECK(status IN ('draft', 'active', 'archived')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS visual_workflow_nodes (
        id TEXT NOT NULL,
        workflow_id TEXT NOT NULL
            REFERENCES visual_workflows(id) ON DELETE CASCADE,
        node_type TEXT NOT NULL,
        label TEXT NOT NULL,
        config TEXT NOT NULL DEFAULT '{}',
        position_x DOUBLE PRECISION NOT NULL DEFAULT 0,
        position_y DOUBLE PRECISION NOT NULL DEFAULT 0,
        PRIMARY KEY (workflow_id, id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS visual_workflow_edges (
        id TEXT PRIMARY KEY,
        workflow_id TEXT NOT NULL
            REFERENCES visual_workflows(id) ON DELETE CASCADE,
        source_node TEXT NOT NULL,
        target_node TEXT NOT NULL,
        condition_value TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (workflow_id, source_node)
            REFERENCES visual_workflow_nodes(workflow_id, id)
            ON DELETE CASCADE,
        FOREIGN KEY (workflow_id, target_node)
            REFERENCES visual_workflow_nodes(workflow_id, id)
            ON DELETE CASCADE,
        CHECK(source_node <> target_node),
        UNIQUE(workflow_id, source_node, target_node, condition_value)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS visual_workflow_runs (
        id TEXT PRIMARY KEY,
        workflow_id TEXT NOT NULL
            REFERENCES visual_workflows(id) ON DELETE CASCADE,
        status TEXT NOT NULL
            CHECK(status IN (
                'queued', 'running', 'completed', 'failed',
                'cancelled', 'waiting_approval', 'interrupted'
            )),
        definition_snapshot TEXT NOT NULL,
        result TEXT,
        error TEXT,
        started_at TEXT NOT NULL,
        finished_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS visual_workflow_step_runs (
        id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL
            REFERENCES visual_workflow_runs(id) ON DELETE CASCADE,
        node_id TEXT NOT NULL,
        node_type TEXT NOT NULL,
        status TEXT NOT NULL
            CHECK(status IN (
                'pending', 'running', 'completed', 'failed',
                'skipped', 'cancelled', 'waiting_approval'
            )),
        input_data TEXT,
        output_data TEXT,
        error TEXT,
        started_at TEXT,
        finished_at TEXT
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_visual_workflows_owner
    ON visual_workflows(user_id, updated_at)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_visual_edges_workflow
    ON visual_workflow_edges(workflow_id)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_visual_runs_workflow
    ON visual_workflow_runs(workflow_id, started_at)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_visual_step_runs_run
    ON visual_workflow_step_runs(run_id)
    """
)


def init_schema(connection):
    for statement in SCHEMA:
        execute(connection, statement)
    from workflows.workflow_documents import init_document_schema
    init_document_schema(connection)
    from workflows.workflow_approvals import init_approval_schema
    init_approval_schema(connection)
    from workflows.workflow_triggers import init_trigger_schema
    init_trigger_schema(connection)
    from workflows.workflow_webhooks import init_webhook_schema
    init_webhook_schema(connection)
    from workflows.workflow_worker import init_schema as init_worker_schema
    init_worker_schema(connection)
