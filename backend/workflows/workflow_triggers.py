"""Persistent visual workflow schedules, polled by the existing scheduler."""
import json
import logging
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from database.database_backend import database_session, execute, fetch_one

log = logging.getLogger(__name__)

def init_trigger_schema(conn):
    execute(conn, """CREATE TABLE IF NOT EXISTS visual_workflow_schedules (
        workflow_id TEXT PRIMARY KEY REFERENCES visual_workflows(id) ON DELETE CASCADE,
        config TEXT NOT NULL, next_at TEXT NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1))
    )""")
    execute(conn, "CREATE INDEX IF NOT EXISTS idx_visual_schedule_due ON visual_workflow_schedules(enabled,next_at)")

def next_daily(config, current):
    zone = ZoneInfo(config['timezone'])
    clock = datetime.strptime(config['daily_time'], '%H:%M').time()
    local = current.astimezone(zone)
    # Keep the same local clock time rather than adding 24 hours to the actual run.
    for offset in range(3):
        day = local.date() + timedelta(days=offset)
        candidate = datetime.combine(day, clock, tzinfo=zone).astimezone(timezone.utc)
        if candidate > current:
            return candidate
    raise ValueError('Cannot calculate next daily run.')


def schedule_config(config, current=None):
    current = current or datetime.now(timezone.utc)
    kind = config.get('trigger_mode', 'manual')
    if kind == 'daily':
        try:
            value = config.get('daily_time', '09:00')
            if not isinstance(value, str) or len(value) != 5:
                raise ValueError('Invalid time')
            zone = config.get('timezone') or 'Asia/Kolkata'
            cfg = {'kind': 'daily', 'daily_time': value, 'timezone': zone}
            return cfg, next_daily(cfg, current)
        except (ValueError, TypeError, KeyError, OverflowError):
            raise ValueError('Enter a valid daily time and timezone (Asia/Kolkata).') from None
    if kind == 'interval':
        raw = config.get('minutes', '')
        if type(raw) not in (str,int) or not str(raw).isdigit():
            raise ValueError('Enter interval minutes as a whole number.')
        minutes = int(raw)
        if not 15 <= minutes <= 10080:
            raise ValueError('Interval must be 15 to 10080 minutes.')
        return {'kind':kind,'minutes':minutes}, current + timedelta(minutes=minutes)
    if kind == 'schedule':
        try:
            zone = ZoneInfo(config.get('timezone') or 'Asia/Kolkata')
            dt = datetime.fromisoformat(config.get('run_at',''))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=zone)
            dt = dt.astimezone(timezone.utc)
        except (ValueError,TypeError,KeyError,OverflowError):
            raise ValueError('Enter a valid date/time and timezone.') from None
        if dt <= current:
            raise ValueError('Schedule must be in the future.')
        return {'kind':kind,'run_at':dt.isoformat()}, dt
    raise ValueError('Select Schedule, Interval or Daily Trigger first.')

def advance(config, current):
    if config['kind'] == 'schedule':
        return 0, current.isoformat()
    if config['kind'] == 'daily':
        return 1, next_daily(config, current).isoformat()
    return 1, (current + timedelta(minutes=config['minutes'])).isoformat()

def register_schedule_routes(app, limiter, csrf_required):
    from workflows.workflow_schedule_dashboard import register_schedule_dashboard
    register_schedule_dashboard(app, limiter)
    from flask import jsonify, request
    from flask_login import login_required, current_user
    from workflows.visual_workflow_routes import details
    from workflows.visual_workflow_engine import validate_execution

    @app.get('/api/visual-workflows/<wid>/schedule')
    @login_required
    def visual_workflow_schedule_get(wid):
        with database_session(read_only=True) as conn:
            if details(conn,int(current_user.id),wid) is None:
                return jsonify(error='Workflow not found.'),404
            row = fetch_one(conn,'SELECT enabled,next_at,config FROM visual_workflow_schedules WHERE workflow_id=:wid',{'wid':wid})
        return jsonify(schedule=row)

    @app.post('/api/visual-workflows/<wid>/schedule')
    @login_required
    @csrf_required
    @limiter.limit('10 per minute')
    def visual_workflow_schedule_set(wid):
        body = request.get_json(silent=True)
        if not isinstance(body,dict) or type(body.get('enabled')) is not bool:
            return jsonify(error='Invalid schedule request.'),400
        uid = int(current_user.id)
        with database_session(write_lock=True) as conn:
            workflow = details(conn,uid,wid)
            if workflow is None:
                return jsonify(error='Workflow not found.'),404
            if not body['enabled']:
                execute(conn,'UPDATE visual_workflow_schedules SET enabled=0 WHERE workflow_id=:wid',{'wid':wid})
                execute(conn,"UPDATE visual_workflows SET status='draft' WHERE id=:wid AND NOT EXISTS (SELECT 1 FROM visual_workflow_webhooks WHERE workflow_id=:wid AND enabled=1)",{'wid':wid})
                return jsonify(enabled=False)
            try:
                ordered = validate_execution(workflow)
                node = next(n for n in ordered if n['node_type']=='trigger')
                config, due = schedule_config(node['config'])
            except (ValueError,TypeError,KeyError,OverflowError) as exc:
                return jsonify(error=str(exc)),400
            execute(conn,"""INSERT INTO visual_workflow_schedules(workflow_id,config,next_at,enabled)
                VALUES(:wid,:config,:due,1) ON CONFLICT(workflow_id) DO UPDATE SET
                config=excluded.config,next_at=excluded.next_at,enabled=1""",
                {'wid':wid,'config':json.dumps(config),'due':due.isoformat()})
            execute(conn,"UPDATE visual_workflow_webhooks SET enabled=0 WHERE workflow_id=:wid",{"wid":wid})
            execute(conn,"UPDATE visual_workflows SET status='active' WHERE id=:wid",{'wid':wid})
        return jsonify(enabled=True,next_at=due.isoformat())

def tick(app):
    # One due workflow per tick. Claim and advance in the same transaction as run creation.
    from workflows.visual_workflow_routes import details, now
    from workflows.visual_workflow_engine import validate_execution
    from uuid import uuid4
    with app.app_context():
        current = datetime.now(timezone.utc)
        with database_session(write_lock=True) as conn:
            row = fetch_one(conn,"""SELECT s.*,w.user_id FROM visual_workflow_schedules s
                JOIN visual_workflows w ON w.id=s.workflow_id
                WHERE s.enabled=1 AND s.next_at<=:now ORDER BY s.next_at,s.workflow_id LIMIT 1""",{'now':current.isoformat()})
            if row is None:
                return
            wid,uid = row['workflow_id'],int(row['user_id'])
            config = json.loads(row['config'])
            busy = fetch_one(conn,"SELECT id FROM visual_workflow_runs WHERE workflow_id=:wid AND status IN ('running','waiting_approval','queued')",{'wid':wid})
            if busy and config['kind']=='schedule':
                # Defer one-time jobs until the existing run finishes.
                execute(conn,'UPDATE visual_workflow_schedules SET next_at=:due WHERE workflow_id=:wid',{'wid':wid,'due':(current+timedelta(minutes=1)).isoformat()})
                return
            enabled,due = advance(config,current)
            execute(conn,'UPDATE visual_workflow_schedules SET enabled=:enabled,next_at=:due WHERE workflow_id=:wid',{'enabled':enabled,'due':due,'wid':wid})
            if not enabled:
                execute(conn,"UPDATE visual_workflows SET status='draft' WHERE id=:wid",{'wid':wid})
            if busy:
                return
            workflow = details(conn,uid,wid)
            try:
                ordered = validate_execution(workflow)
            except (ValueError,TypeError,KeyError,OverflowError):
                execute(conn,'UPDATE visual_workflow_schedules SET enabled=0 WHERE workflow_id=:wid',{'wid':wid})
                execute(conn,"UPDATE visual_workflows SET status='draft' WHERE id=:wid",{'wid':wid})
                log.warning('Invalid scheduled workflow disabled')
                return
            run_id = uuid4().hex
            execute(conn,"""INSERT INTO visual_workflow_runs(id,workflow_id,status,definition_snapshot,started_at)
                VALUES(:id,:wid,'queued',:snapshot,:started)""",{'id':run_id,'wid':wid,'snapshot':json.dumps({**workflow,'_run_origin':config['kind']},allow_nan=False),'started':now()})

def install_scheduler(app, engine):
    engine.scheduler.add_job(tick,'interval',seconds=20,id='nexus_visual_workflow_tick',args=[app],replace_existing=True,max_instances=1,coalesce=True)

if __name__ == '__main__':
    from dotenv import load_dotenv
    load_dotenv()
    with database_session(write_lock=True) as conn:
        init_trigger_schema(conn)
    print('SUCCESS: Workflow schedule schema ready.')
