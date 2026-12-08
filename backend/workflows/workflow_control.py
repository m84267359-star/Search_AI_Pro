"""Cooperative cancellation; no automatic delivery replay."""
import json
from datetime import datetime, timezone
from database.database_backend import execute, fetch_one, database_session

STOP_REQUESTED = 'Stop requested.'
RETRY_TYPES = {'trigger','end','mcp','condition','switch','filter','edit_fields','json_parser','sort','merge','agent','search'}

def now():
    return datetime.now(timezone.utc).isoformat()

def stop_requested(conn, run_id):
    row=fetch_one(conn,'SELECT status,error FROM visual_workflow_runs WHERE id=:id',{'id':run_id})
    return bool(row and row['status']=='running' and row['error']==STOP_REQUESTED)

def deactivate_triggers(conn,wid):
    for sql in ('UPDATE visual_workflow_schedules SET enabled=0 WHERE workflow_id=:wid',
                'UPDATE visual_workflow_webhooks SET enabled=0 WHERE workflow_id=:wid',
                "UPDATE visual_workflows SET status='draft' WHERE id=:wid"):
        execute(conn,sql,{'wid':wid})

def cancel_run(conn,run_id):
    stamp=now(); params={'run':run_id,'stamp':stamp}
    execute(conn,"UPDATE visual_workflow_approvals SET status='rejected',updated_at=:stamp WHERE run_id=:run AND status='pending'",params)
    execute(conn,"UPDATE visual_workflow_step_runs SET status='cancelled',finished_at=:stamp WHERE run_id=:run AND status IN ('waiting_approval','pending')",params)
    execute(conn,"UPDATE visual_workflow_runs SET status='cancelled',result=NULL,error=NULL,finished_at=:stamp WHERE id=:run AND status IN ('running','waiting_approval','queued')",params)

def request_stop(conn,uid,wid,rid):
    row=fetch_one(conn,"""SELECT r.status,r.error FROM visual_workflow_runs r JOIN visual_workflows w ON w.id=r.workflow_id
        WHERE r.id=:rid AND w.id=:wid AND w.user_id=:uid""",{'rid':rid,'wid':wid,'uid':uid})
    if not row: return 'Run not found.',404
    if row['status']=='cancelled': return 'cancelled',200
    if row['status'] in ('waiting_approval','queued'):
        cancel_run(conn,rid)
        return 'cancelled',200
    if row['status']=='running':
        execute(conn,'UPDATE visual_workflow_runs SET error=:error WHERE id=:id',{'error':STOP_REQUESTED,'id':rid})
        return 'stop_requested',200
    return 'Run is not active.',409

def retry_snapshot(row):
    if row['status'] not in ('failed','cancelled','interrupted'):
        raise ValueError('Only failed, cancelled or interrupted runs can be retried.')
    workflow=json.loads(row['definition_snapshot'])
    if any(n['node_type'] not in RETRY_TYPES for n in workflow['nodes']):
        raise ValueError('Retry is restricted to read-only workflows without delivery or document nodes.')
    if any(n['node_type']=='mcp' and n['config'].get('tool')!='calculate' for n in workflow['nodes']):
        raise ValueError('Only Calculator MCP is allowed on retry.')
    return workflow

def recover_interrupted(conn,rid):
    # Offline operator action: all application and scheduler workers MUST be stopped.
    row=fetch_one(conn,'SELECT workflow_id,status FROM visual_workflow_runs WHERE id=:id',{'id':rid})
    if not row or row['status']!='running':
        raise ValueError('Expected an abandoned running execution.')
    params={'run':rid,'stamp':now()}
    execute(conn,"UPDATE visual_workflow_approvals SET status='unconfirmed',updated_at=:stamp WHERE run_id=:run AND status='sending'",params)
    execute(conn,"UPDATE visual_workflow_approvals SET status='rejected',updated_at=:stamp WHERE run_id=:run AND status='pending'",params)
    execute(conn,"UPDATE visual_workflow_step_runs SET status='failed',error='Execution interrupted',finished_at=:stamp WHERE run_id=:run AND status='running'",params)
    execute(conn,"UPDATE visual_workflow_step_runs SET status='cancelled',finished_at=:stamp WHERE run_id=:run AND status IN ('waiting_approval','pending')",params)
    execute(conn,"UPDATE visual_workflow_runs SET status='interrupted',result=NULL,error='Recovered offline; verify external effects before any new run.',finished_at=:stamp WHERE id=:run",params)
    deactivate_triggers(conn,row['workflow_id'])

if __name__=='__main__':
    import argparse
    from dotenv import load_dotenv
    load_dotenv()
    parser=argparse.ArgumentParser(description='Offline recovery only; stop every application and scheduler worker first.')
    parser.add_argument('--recover',required=True,help='Exact abandoned run ID')
    parser.add_argument('--all-workers-stopped',action='store_true',required=True)
    args=parser.parse_args()
    with database_session(write_lock=True) as conn:
        recover_interrupted(conn,args.recover)
    print('SUCCESS: Run marked interrupted; automatic triggers disabled. No delivery retried.')
