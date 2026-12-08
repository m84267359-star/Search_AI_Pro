"""Read-only, owner-scoped dashboard for retained scheduled executions."""
import json
from database.database_backend import fetch_all, database_session


def dashboard(conn, uid):
    schedules = fetch_all(conn, """SELECT w.id AS workflow_id,w.name,s.enabled,s.next_at,s.config
        FROM visual_workflow_schedules s JOIN visual_workflows w ON w.id=s.workflow_id
        WHERE w.user_id=:uid ORDER BY s.enabled DESC,w.name,w.id""", {'uid':uid})
    if not schedules:
        return []
    origin = ("CAST(r.definition_snapshot AS jsonb) ->> '_run_origin'" if conn.dialect.name == 'postgresql'
              else "CASE WHEN json_valid(r.definition_snapshot) THEN json_extract(r.definition_snapshot, '$._run_origin') END")
    base = f"""FROM visual_workflow_runs r
        JOIN visual_workflows w ON w.id=r.workflow_id
        JOIN visual_workflow_schedules s ON s.workflow_id=w.id
        WHERE w.user_id=:uid AND ({origin}) IN ('schedule','interval','daily')"""
    counts = fetch_all(conn, 'SELECT r.workflow_id,r.status,COUNT(*) AS total ' + base + ' GROUP BY r.workflow_id,r.status', {'uid':uid})
    recent = fetch_all(conn, """SELECT workflow_id,id,status,started_at,finished_at,origin FROM (
        SELECT r.workflow_id,r.id,r.status,r.started_at,r.finished_at,""" + origin + """ AS origin,
        ROW_NUMBER() OVER(PARTITION BY r.workflow_id ORDER BY r.started_at DESC,r.id DESC) AS seq """ + base + ') q WHERE seq<=10 ORDER BY workflow_id,seq', {'uid':uid})
    by_id = {s['workflow_id']:s for s in schedules}
    for s in schedules:
        cfg = json.loads(s.pop('config'))
        s.update(kind=cfg.get('kind','unknown'), timezone=cfg.get('timezone','Asia/Kolkata'),
                 daily_time=cfg.get('daily_time'), minutes=cfg.get('minutes'),
                 enabled=bool(s['enabled']), counts={}, recent=[])
        if not s['enabled']:
            s['next_at'] = None
    for r in counts:
        by_id[r['workflow_id']]['counts'][r['status']] = int(r['total'])
    for r in recent:
        by_id[r['workflow_id']]['recent'].append(r)
    for s in schedules:
        s['total_runs'] = sum(s['counts'].values())
        s['last_run'] = s['recent'][0] if s['recent'] else None
    return schedules


def register_schedule_dashboard(app, limiter):
    from flask import jsonify
    from flask_login import login_required, current_user
    @app.get('/api/visual-workflows/schedules')
    @login_required
    @limiter.limit('30 per minute')
    def visual_workflow_schedule_dashboard():
        with database_session(read_only=True) as conn:
            rows = dashboard(conn, int(current_user.id))
        response = jsonify(schedules=rows)
        response.headers['Cache-Control'] = 'private, no-store'
        return response
