"""Persistent visual workflow queue. One execution per worker process at a time."""
import argparse
import json
import logging
import signal
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from database.database_backend import database_session, execute, fetch_one, fetch_all

log = logging.getLogger(__name__)


def now():
    return datetime.now(timezone.utc).isoformat()


def init_schema(conn):
    execute(conn, """CREATE TABLE IF NOT EXISTS visual_workflow_workers (
        id TEXT PRIMARY KEY, state TEXT NOT NULL CHECK(state IN ('idle','busy','stopped')),
        run_id TEXT, heartbeat_at TEXT NOT NULL
    )""")
    execute(conn, "CREATE INDEX IF NOT EXISTS idx_visual_runs_queue ON visual_workflow_runs(status,started_at,id)")


def claim_next(conn):
    """Caller must hold the shared database write lock until commit."""
    row = fetch_one(conn, """SELECT r.id,r.workflow_id,r.definition_snapshot,w.user_id
        FROM visual_workflow_runs r JOIN visual_workflows w ON w.id=r.workflow_id
        WHERE r.status='queued' AND NOT EXISTS (
            SELECT 1 FROM visual_workflow_runs other
            WHERE other.workflow_id=r.workflow_id AND other.id<>r.id
            AND other.status IN ('running','waiting_approval'))
        ORDER BY r.started_at,r.id LIMIT 1""")
    if row is None:
        return None
    changed = execute(conn, "UPDATE visual_workflow_runs SET status='running' WHERE id=:id AND status='queued'", {'id':row['id']})
    if changed.rowcount != 1:
        return None
    return row


def heartbeat(conn, worker_id, state, run_id=None):
    execute(conn, """INSERT INTO visual_workflow_workers(id,state,run_id,heartbeat_at)
        VALUES(:id,:state,:run,:stamp) ON CONFLICT(id) DO UPDATE SET
        state=excluded.state,run_id=excluded.run_id,heartbeat_at=excluded.heartbeat_at""",
        {'id':worker_id,'state':state,'run':run_id,'stamp':now()})


def worker_status(conn):
    current = datetime.now(timezone.utc)
    workers = fetch_all(conn, 'SELECT id,state,run_id,heartbeat_at FROM visual_workflow_workers ORDER BY heartbeat_at DESC LIMIT 100')
    for row in workers:
        age = max(0, int((current - datetime.fromisoformat(row['heartbeat_at'])).total_seconds()))
        row['heartbeat_age_seconds'] = age
        row['stale'] = row['state'] != 'stopped' and age > 45
    counts = fetch_all(conn, "SELECT status,COUNT(*) AS total FROM visual_workflow_runs WHERE status IN ('queued','running','waiting_approval') GROUP BY status")
    return {'counts':{r['status']:r['total'] for r in counts},'workers':workers}


def run_job(app, runner, job):
    from workflows.visual_workflow_engine import validate_execution
    rid, wid, uid = job['id'], job['workflow_id'], int(job['user_id'])
    try:
        workflow = json.loads(job['definition_snapshot'])
        ordered = validate_execution(workflow)
        with app.app_context():
            runner(uid, wid, rid, workflow, ordered)
        # Never update the run after the runner returns. An approval can already
        # have been processed and another worker may own the next continuation.
    except Exception:
        # Do not blindly rewrite or replay a run that may have changed ownership.
        # Offline operator recovery remains the safe option for abandoned runs.
        log.warning('Workflow worker execution interrupted: %s; inspect run before offline recovery', rid)


def serve(app, runner, stop=None, managed=False):
    worker_id = uuid4().hex
    stop = stop if stop is not None else threading.Event()
    heartbeat_stop = threading.Event()
    state_lock = threading.Lock()
    active = None
    # Signal handlers only request graceful shutdown; a started node may finish.
    if not managed:
        for signum in (signal.SIGINT, signal.SIGTERM):
            signal.signal(signum, lambda *_: stop.set())

    def publish():
        # Serialize state changes and heartbeat writes to avoid stale state overwrites.
        with state_lock:
            with database_session(write_lock=True) as conn:
                heartbeat(conn, worker_id, 'busy' if active else 'idle', active)

    def pulse():
        while not heartbeat_stop.wait(10):
            try:
                publish()
            except Exception:
                log.warning('Workflow worker heartbeat unavailable')

    if managed:
        # Check and register under the same shared database write lock.
        with database_session(write_lock=True) as conn:
            status = worker_status(conn)
            if any(row['state'] != 'stopped' and not row['stale'] for row in status['workers']):
                return False
            heartbeat(conn, worker_id, 'idle')
    else:
        publish()  # Fail before claiming work if schema/configuration is missing.
    thread = threading.Thread(target=pulse, name='workflow-heartbeat', daemon=True)
    thread.start()
    print('Workflow worker started:', worker_id, flush=True)
    try:
        while not stop.is_set():
            try:
                with state_lock:
                    with database_session(write_lock=True) as conn:
                        job = None if stop.is_set() else claim_next(conn)
                        if job:
                            heartbeat(conn, worker_id, 'busy', job['id'])
                    active = job['id'] if job else None
                if not job:
                    stop.wait(0.5)
                    continue
                print('Claimed workflow run:', job['id'], flush=True)
                try:
                    run_job(app, runner, job)
                finally:
                    with state_lock:
                        active = None
                    publish()
            except Exception:
                log.warning('Workflow worker operation failed; inspect status before recovery')
                stop.wait(5)
    finally:
        heartbeat_stop.set()
        thread.join(timeout=25)
        with state_lock:
            with database_session(write_lock=True) as conn:
                heartbeat(conn, worker_id, 'stopped')
        print('Workflow worker stopped.', flush=True)
    return True


def result_snapshot(conn, uid, wid, rid):
    """Bounded owner-only async result, compatible with the existing result panel."""
    row = fetch_one(conn, """SELECT r.* FROM visual_workflow_runs r JOIN visual_workflows w ON w.id=r.workflow_id
        WHERE r.id=:rid AND w.id=:wid AND w.user_id=:uid""", {'rid':rid,'wid':wid,'uid':uid})
    if row is None:
        return None
    snapshot = json.loads(row['definition_snapshot'])
    records = fetch_all(conn, """SELECT node_id,status,input_data,output_data,error FROM visual_workflow_step_runs
        WHERE run_id=:rid ORDER BY started_at,id""", {'rid':rid})
    labels = {n['id']:n['label'] for n in snapshot['nodes']}
    budget = 2 * 1024 * 1024

    def decode(raw):
        nonlocal budget
        if not raw:
            return {}, False
        size = len(raw.encode('utf-8'))
        if size > budget:
            return {}, True
        budget -= size
        return json.loads(raw), False

    # Prioritize final and node outputs; history still stores the original data.
    result, result_omitted = decode(row['result']) if row['result'] else (None, False)
    if result_omitted:
        result = {'answer':'Final output preview exceeds limit. Inspect Execution History.'}
    steps = []
    for s in records:
        output, omitted = decode(s['output_data'])
        steps.append({'node_id':s['node_id'],'label':labels.get(s['node_id'],s['node_id']),
                      'status':s['status'],'error':s['error'],'output':output,'preview_omitted':omitted})
    for s, record in zip(steps, records):
        s['input'], omitted = decode(record['input_data'])
        s['input_omitted'] = omitted
    approval = None
    if row['status'] == 'waiting_approval':
        a = fetch_one(conn, "SELECT id,payload FROM visual_workflow_approvals WHERE run_id=:rid AND status='pending'", {'rid':rid})
        if a:
            approval = {'id':a['id'], **json.loads(a['payload'])}
    # Compare the run definition with the saved graph, to avoid treating old outputs as fresh.
    from workflows.visual_workflow_routes import details
    def signature(workflow):
        nodes = sorted((n['id'],n['node_type'],n['label'],n['config'],n['position_x'],n['position_y']) for n in workflow['nodes'])
        edges = sorted((e['source_node'],e['target_node'],e.get('condition_value','')) for e in workflow['edges'])
        return workflow['name'],workflow.get('description',''),nodes,edges
    current = details(conn,uid,wid)
    return {'run_id':rid,'status':row['status'],'steps':steps,'result':result,'approval':approval,
            'error':row['error'],'definition_matches':bool(current and signature(current)==signature(snapshot))}


def self_test():
    """Isolated SQLite test. Never touches the configured application database."""
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    from database.visual_workflow_db import SCHEMA
    from workflows.workflow_control import request_stop
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'worker-test.db'
        path.touch()
        def db(**kw):
            return database_session(engine='sqlite',sqlite_path=path,**kw)
        with db(write_lock=True) as conn:
            execute(conn,'CREATE TABLE users(id BIGINT PRIMARY KEY)')
            execute(conn,'INSERT INTO users(id) VALUES(1),(2)')
            for sql in SCHEMA:
                execute(conn,sql)
            # Only columns needed by the real cancellation helper.
            execute(conn,'CREATE TABLE visual_workflow_approvals(run_id TEXT,status TEXT,updated_at TEXT)')
            init_schema(conn)
            for wid,uid in [('w1',1),('w2',2),('w3',1)]:
                execute(conn,"INSERT INTO visual_workflows(id,user_id,name,status,created_at,updated_at) VALUES(:wid,:uid,:wid,'draft',:stamp,:stamp)",{'wid':wid,'uid':uid,'stamp':now()})
            for rid,wid in [('r1','w1'),('r2','w2'),('r3','w3'),('r4','w1')]:
                execute(conn,"INSERT INTO visual_workflow_runs(id,workflow_id,status,definition_snapshot,started_at) VALUES(:rid,:wid,'queued','{}',:stamp)",{'rid':rid,'wid':wid,'stamp':now()})
            assert request_stop(conn,2,'w3','r3')[1]==404
            assert request_stop(conn,1,'w3','r3')==('cancelled',200)
        print('PASS: Queued cancellation and ownership')
        def claim():
            with db(write_lock=True) as conn:
                item=claim_next(conn)
                return item['id'] if item else None
        with ThreadPoolExecutor(max_workers=4) as pool:
            claims=list(pool.map(lambda _:claim(),range(4)))
        assert sorted(r for r in claims if r)==['r1','r2'], claims
        print('PASS: Atomic concurrent claiming and same-workflow exclusion')
        with db(write_lock=True) as conn:
            execute(conn,"UPDATE visual_workflow_runs SET status='completed' WHERE id='r1'")
            heartbeat(conn,'test-worker','busy','r2')
            execute(conn,"UPDATE visual_workflow_workers SET heartbeat_at='2000-01-01T00:00:00+00:00' WHERE id='test-worker'")
        assert claim()=='r4'
        print('PASS: Persistent queue and next eligible run')
        with db(read_only=True) as conn:
            status=worker_status(conn)
            assert status['workers'][0]['stale'] is True
            assert status['counts']['running']==2
        print('PASS: Worker heartbeat and stale-worker detection')
        assert claim() is None
        print('SUCCESS: All isolated workflow queue tests passed.')


def main():
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[2]/'.env',override=False)
    parser=argparse.ArgumentParser(description=__doc__)
    flags=parser.add_mutually_exclusive_group()
    flags.add_argument('--init',action='store_true',help='Create queue index and heartbeat table')
    flags.add_argument('--status',action='store_true',help='Report queue and heartbeat metadata')
    flags.add_argument('--self-test',action='store_true',help='Test using a temporary SQLite database')
    args=parser.parse_args()
    if args.self_test:
        self_test()
    elif args.init:
        with database_session(write_lock=True) as conn:
            init_schema(conn)
        print('SUCCESS: Workflow worker schema ready.')
    elif args.status:
        with database_session(read_only=True) as conn:
            print(json.dumps(worker_status(conn),indent=2))
    else:
        # Importing the Flask application does not start its scheduler or HTTP server.
        from app import app, _visual_runner
        serve(app,_visual_runner)


if __name__=='__main__':
    main()
