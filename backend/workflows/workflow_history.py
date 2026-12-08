"""Owner-scoped execution history, with bounded node inspection."""
import json
from datetime import datetime
from database.database_backend import fetch_one, fetch_all, execute
from workflows.workflow_control import retry_snapshot

STATUSES = {'queued','running','completed','failed','cancelled','waiting_approval','interrupted'}
TERMINAL = {'completed','failed','cancelled','interrupted'}
ORIGINS = {'manual','schedule','interval','daily','webhook','retry'}
PAGE_SIZE = 20

def owned(conn,uid,wid):
    return fetch_one(conn,'SELECT id FROM visual_workflows WHERE id=:wid AND user_id=:uid',{'wid':wid,'uid':uid})

def duration(row):
    try:
        return max(0,round((datetime.fromisoformat(row['finished_at'])-datetime.fromisoformat(row['started_at'])).total_seconds(),2))
    except (TypeError,ValueError,KeyError):
        return None

def summarize(row):
    snapshot=json.loads(row['definition_snapshot'])
    origin=snapshot.get('_run_origin','unknown')
    result={k:row[k] for k in ('id','status','started_at','finished_at')}
    result.update(origin=origin if origin in ORIGINS else 'unknown',duration_seconds=duration(row),node_count=len(snapshot['nodes']))
    return result

def list_runs(conn,uid,wid,status='',page=1):
    if status and status not in STATUSES: raise ValueError('Invalid status filter.')
    if type(page) is not int or not 1<=page<=10000: raise ValueError('Invalid history page.')
    if not owned(conn,uid,wid): return None
    params={'wid':wid,'uid':uid,'status':status,'limit':PAGE_SIZE+1,'offset':(page-1)*PAGE_SIZE}
    sql="""SELECT r.id,r.status,r.started_at,r.finished_at,r.definition_snapshot
        FROM visual_workflow_runs r JOIN visual_workflows w ON w.id=r.workflow_id
        WHERE w.id=:wid AND w.user_id=:uid"""
    if status: sql+=' AND r.status=:status'
    rows=fetch_all(conn,sql+' ORDER BY r.started_at DESC,r.id DESC LIMIT :limit OFFSET :offset',params)
    return {'runs':[summarize(r) for r in rows[:PAGE_SIZE]],'page':page,'has_more':len(rows)>PAGE_SIZE}

def get_run(conn,uid,wid,rid):
    return fetch_one(conn,"""SELECT r.* FROM visual_workflow_runs r JOIN visual_workflows w ON w.id=r.workflow_id
        WHERE w.id=:wid AND w.user_id=:uid AND r.id=:rid""",{'wid':wid,'uid':uid,'rid':rid})

def protected(conn,rid):
    # Do not remove idempotency keys or delivery audit records via history deletion.
    return bool(fetch_one(conn,'SELECT run_id FROM visual_workflow_webhook_requests WHERE run_id=:rid LIMIT 1',{'rid':rid}) or
                fetch_one(conn,'SELECT run_id FROM visual_workflow_approvals WHERE run_id=:rid LIMIT 1',{'rid':rid}))

def detail_run(conn,uid,wid,rid):
    row=get_run(conn,uid,wid,rid)
    if not row: return None
    snapshot=json.loads(row['definition_snapshot'])
    summary=summarize(row)
    summary['error']=row['error']
    summary['delete_allowed']=row['status'] in TERMINAL and not protected(conn,rid)
    try:
        retry_snapshot(row); summary['retry_allowed']=True
    except (ValueError,TypeError,KeyError): summary['retry_allowed']=False
    records=fetch_all(conn,"""SELECT id,node_id,node_type,status,error,started_at,finished_at
        FROM visual_workflow_step_runs WHERE run_id=:rid ORDER BY started_at,id""",{'rid':rid})
    labels={n['id']:n['label'] for n in snapshot['nodes']}
    seen=set()
    for step in records:
        seen.add(step['node_id']); step['label']=labels.get(step['node_id'],step['node_id']); step['duration_seconds']=duration(step)
    for n in snapshot['nodes']:
        if n['id'] not in seen:
            records.append({'id':None,'node_id':n['id'],'label':n['label'],'node_type':n['node_type'],'status':'cancelled' if row['status']=='cancelled' else 'not_executed' if row['status'] in TERMINAL else 'pending','error':None,'duration_seconds':None})
    documents=fetch_all(conn,'SELECT id,filename,format,size_bytes FROM visual_workflow_documents WHERE run_id=:rid ORDER BY id',{'rid':rid})
    return {'run':summary,'steps':records,'documents':documents}

def step_detail(conn,uid,wid,rid,sid):
    row=fetch_one(conn,"""SELECT s.input_data,s.output_data FROM visual_workflow_step_runs s
        JOIN visual_workflow_runs r ON r.id=s.run_id JOIN visual_workflows w ON w.id=r.workflow_id
        WHERE s.id=:sid AND r.id=:rid AND w.id=:wid AND w.user_id=:uid""",{'sid':sid,'rid':rid,'wid':wid,'uid':uid})
    if not row: return None
    # Per-field preview limit; do not return unlimited historical payloads.
    result={}
    for key in ('input_data','output_data'):
        raw=row[key] or ''
        result[key]={'text':raw[:65536],'truncated':len(raw)>65536}
    return result

def delete_run(conn,uid,wid,rid):
    row=get_run(conn,uid,wid,rid)
    if not row: return 'Run not found.',404
    if row['status'] not in TERMINAL or protected(conn,rid):
        return 'Active runs and delivery or webhook audit records cannot be deleted here.',409
    execute(conn,'DELETE FROM visual_workflow_runs WHERE id=:rid AND workflow_id=:wid',{'rid':rid,'wid':wid})
    return 'deleted',200
