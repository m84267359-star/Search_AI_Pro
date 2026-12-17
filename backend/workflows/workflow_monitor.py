"""Read-only owner-scoped execution metadata. Never return inputs or outputs."""
import json
from database.database_backend import fetch_one, fetch_all

def monitor_snapshot(conn, uid, wid, run_id=None):
    if not fetch_one(conn,'SELECT id FROM visual_workflows WHERE id=:wid AND user_id=:uid',{'wid':wid,'uid':uid}):
        return None
    params={'wid':wid,'uid':uid,'run':run_id}
    query="""SELECT r.id,r.status,r.started_at,r.finished_at,r.definition_snapshot,r.error
        FROM visual_workflow_runs r JOIN visual_workflows w ON w.id=r.workflow_id
        WHERE w.id=:wid AND w.user_id=:uid"""
    if run_id is not None: query+=' AND r.id=:run'
    row=fetch_one(conn,query+' ORDER BY r.started_at DESC,r.id DESC LIMIT 1',params)
    if row is None: return {'run':None} if run_id is None else None
    from workflows.workflow_control import STOP_REQUESTED, retry_snapshot
    row['stop_requested']=row.pop('error')==STOP_REQUESTED and row['status']=='running'
    snapshot=row.pop('definition_snapshot')
    row['retry_allowed']=False
    try:
        retry_snapshot({'status':row['status'],'definition_snapshot':snapshot})
        row['retry_allowed']=True
    except (ValueError,TypeError,KeyError):
        pass
    definition=json.loads(snapshot)
    from workflows.visual_workflow_routes import details
    current=details(conn,uid,wid)
    def signature(w):
        return (w['name'],w.get('description',''),
                sorted((n['id'],n['node_type'],n['label'],n['config'],n['position_x'],n['position_y']) for n in w['nodes']),
                sorted((e['source_node'],e['target_node'],e.get('condition_value','')) for e in w['edges']))
    matches=bool(current and signature(current)==signature(definition))
    nodes=definition['nodes']
    records=fetch_all(conn,"""SELECT s.node_id,s.status,s.started_at,s.finished_at
        FROM visual_workflow_step_runs s JOIN visual_workflow_runs r ON r.id=s.run_id
        JOIN visual_workflows w ON w.id=r.workflow_id
        WHERE s.run_id=:run AND w.id=:wid AND w.user_id=:uid""",{**params,'run':row['id']})
    by_id={r['node_id']:r for r in records}
    steps=[{'node_id':n['id'],'label':n['label'],'status':'pending','started_at':None,'finished_at':None,**by_id.get(n['id'],{})} for n in nodes]
    if row['status']=='cancelled':
        for step in steps:
            if step['status']=='pending': step['status']='cancelled'
    terminal={'completed','failed','skipped','cancelled'}
    from datetime import datetime, timezone
    current_time = datetime.now(timezone.utc)
    def parse_time(value):
        return datetime.fromisoformat(value) if value else None
    submitted = parse_time(row['started_at'])
    finished = parse_time(row['finished_at']) or current_time
    starts = [parse_time(s['started_at']) for s in steps if s['started_at']]
    first_step = min(starts) if starts else None
    queue_seconds = max(0, (min(first_step or finished, finished) - submitted).total_seconds())
    execution_seconds = max(0, (finished - first_step).total_seconds()) if first_step else 0
    # This is wall time after the first step, including any approval pauses.
    from workflows.workflow_worker import worker_status
    workers = worker_status(conn)['workers']
    available = any(w['state'] in ('idle', 'busy') and not w['stale'] for w in workers)
    return {'run':row,'steps':steps,'processed':sum(s['status'] in terminal for s in steps),'total':len(steps),'definition_matches':matches,
            'worker_online':available,'queue_seconds':round(queue_seconds,2),'execution_seconds':round(execution_seconds,2)}
